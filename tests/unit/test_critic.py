"""The producer's round (ADR-033 stage D): one reading of a whole song, its notes, the sections
written again from them, and the song as it was before, to be heard and taken back.

Never on the network: the paid reading is a `FakeProvider` streaming the tool's input, and the
rewrite is the floor answering the songwriter's questions, as `--fake` does.
"""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from pathlib import Path

from garagem.agents import composer, songwriter
from garagem.agents.critic import (
    NOTES,
    SECTIONS,
    SYSTEM_CRITIC,
    TOOL_CRITIC,
    critic_message,
    critic_request_for,
    critique,
    critique_estimate,
    floor_critique,
    kept_notes,
    plan_round,
    revise,
    writable,
)
from garagem.agents.songwriter import (
    compose_song,
    floor_answers,
    floor_sections,
    plan_song,
    planned_from,
)
from garagem.dsl.schema import SYSTEM_SONGWRITER
from garagem.llm import (
    BakedProvider,
    FakeProvider,
    FakeResponse,
    LLMProvider,
    ProviderError,
    StopReason,
    Usage,
    load_catalog,
)
from garagem.llm.anthropic import _tool_payload
from garagem.setlist import (
    CritiqueNote,
    CritiqueVerdict,
    Song,
    SongSpec,
    before_round,
    load_styles,
    open_round,
)

ROOT = Path(__file__).resolve().parents[2]
CATALOG = load_catalog(ROOT / "config" / "models.toml")
MODEL = composer(CATALOG)
STYLES = load_styles(ROOT / "styles")
SPEC = SongSpec(title="Red Dirt", key=2, seconds=120, seed=5, style="southern")
PLANNED = plan_song(SPEC, 132.0, STYLES)
QUIET = lambda text: None  # noqa: E731


def guarded(inner: LLMProvider, cap: str = "1.00") -> LLMProvider:
    return songwriter.guarded(inner, CATALOG, Decimal(cap))


def composed() -> Song:
    provider = BakedProvider(floor_answers([PLANNED], songwriter=True), name="fake")
    return asyncio.run(compose_song(guarded(provider), MODEL, PLANNED, QUIET))


SONG = composed()
PLAN = planned_from(SONG, PLANNED.direction)


def answered(notes: object, usage: Usage | None = None) -> FakeProvider:
    return FakeProvider(
        [
            FakeResponse(
                tool_name=TOOL_CRITIC.name,
                tool_input=json.dumps({"notes": notes}),
                stop=StopReason.TOOL_USE,
                usage=usage or Usage(input_tokens=6000, output_tokens=2500),
            )
        ]
    )


# ------------------------------------------------------------------ what the producer reads


def test_the_producer_reads_every_take_the_direction_and_the_material() -> None:
    message = critic_message(SONG, PLAN)
    assert PLANNED.direction in message
    assert SONG.theme.strip() in message
    for take in SONG.takes:
        assert take.dsl.strip() in message
    kinds = writable(SONG)
    assert f"chorus ({len(kinds['chorus'])})" in message
    assert f"at most {SECTIONS} takes" in message


def test_the_brief_is_the_same_for_every_song_so_the_cache_holds() -> None:
    other = plan_song(SongSpec(title="Other", key=9, seconds=90, seed=11, style="desert"), 120.0)
    first = critic_request_for(MODEL, critic_message(SONG, PLAN))
    second = critic_request_for(MODEL, "anything else")
    assert first.system == second.system == SYSTEM_CRITIC
    assert SYSTEM_SONGWRITER in SYSTEM_CRITIC
    assert other.spec.title not in SYSTEM_CRITIC and SONG.title not in SYSTEM_CRITIC
    assert first.cache_system and first.force_tool is MODEL.forced_tool


def test_the_notes_tool_is_strict_ready() -> None:
    payload = _tool_payload(TOOL_CRITIC)
    assert payload["strict"] is True
    schema = json.loads(json.dumps(TOOL_CRITIC.input_schema))
    assert schema["properties"]["notes"]["items"]["additionalProperties"] is False


def test_the_estimate_is_one_call_and_its_bound_is_under_the_rounds_cap() -> None:
    expected, bound = critique_estimate(MODEL)
    assert Decimal("0.05") < expected < bound < Decimal("0.60")


# ----------------------------------------------------------------- what comes back


def test_notes_are_kept_only_when_a_round_can_act_on_them() -> None:
    kinds = ["verse", "chorus", "bridge", "solo"]
    notes, left = kept_notes(
        [
            CritiqueNote(section=" Chorus ", change="lift  it"),
            CritiqueNote(section="intro", change="x"),
            CritiqueNote(section="chorus", change="again"),
            CritiqueNote(section="verse", change="   "),
            CritiqueNote(section="verse", change="v" * 900),
            CritiqueNote(section="bridge", change="b"),
            CritiqueNote(section="solo", change="s"),
        ],
        kinds,
    )
    assert [note.section for note in notes] == ["chorus", "verse", "bridge"]
    assert notes[0].change == "lift it" and len(notes[1].change) == 400
    assert len(notes) == NOTES and len(left) == 4


def test_a_reading_returns_its_notes_and_what_it_cost() -> None:
    provider = answered([{"section": "chorus", "change": "Let the bass drive the eighths."}])
    reading, left = asyncio.run(critique(guarded(provider), MODEL, SONG, PLAN))
    assert reading is not None and left == []
    assert reading.notes == (
        CritiqueNote(section="chorus", change="Let the bass drive the eighths."),
    )
    assert reading.cost_usd == MODEL.price.cost_of(Usage(input_tokens=6000, output_tokens=2500))
    assert provider.calls[0].system == SYSTEM_CRITIC


def test_an_answer_with_no_notes_says_so_and_is_still_paid_for() -> None:
    prose = FakeProvider([FakeResponse(text="Looks great!", usage=Usage(output_tokens=100))])
    reading, left = asyncio.run(critique(guarded(prose), MODEL, SONG, PLAN))
    assert reading is not None and reading.notes == () and reading.cost_usd > 0
    assert left == ["the producer answered without its notes"]

    broken = FakeProvider([FakeResponse(tool_name=TOOL_CRITIC.name, tool_input='{"notes": [')])
    reading, left = asyncio.run(critique(guarded(broken), MODEL, SONG, PLAN))
    assert reading is not None and reading.notes == ()
    assert left[0].startswith("the notes could not be read")


def test_a_reading_that_never_arrived_costs_nothing_and_is_not_recorded() -> None:
    failing = FakeProvider([FakeResponse()], fail_with=ProviderError("credit balance is too low"))
    reading, left = asyncio.run(critique(guarded(failing), MODEL, SONG, PLAN))
    assert reading is None and "credit balance" in left[0]


# --------------------------------------------------------------------------- the round


def test_a_round_rewrites_whole_kinds_in_the_producers_order_up_to_its_sections() -> None:
    kinds = writable(SONG)
    assert len(kinds["chorus"]) + len(kinds["verse"]) > SECTIONS
    notes = [CritiqueNote(section=kind, change="x") for kind in ("chorus", "verse", "bridge")]
    round_, over = plan_round(notes, SONG)
    assert [note.section for note, _ in round_] == ["chorus", "bridge"]
    assert [note.section for note in over] == ["verse"]
    assert sum(len(sections) for _, sections in round_) <= SECTIONS


def rewritten() -> Song:
    note = CritiqueNote(section="chorus", change="Let the bass drive the eighths.")
    song = SONG.model_copy(
        update={"critiques": (floor_critique(SONG).model_copy(update={"notes": (note,)}),)}
    )
    round_, _ = plan_round((note,), song)
    sections = round_[0][1]
    answers = floor_sections(PLAN, sections, song.theme, note.change)
    return asyncio.run(revise(guarded(BakedProvider(answers)), MODEL, song, PLAN, round_, QUIET))


def test_a_round_records_what_it_wrote_and_keeps_what_it_replaced() -> None:
    song = rewritten()
    last = song.critiques[-1]
    choruses = writable(SONG)["chorus"]
    assert last.revised == tuple(choruses)
    assert len(song.retired) == len(choruses)
    assert open_round(song) is last


def test_the_song_before_the_round_plays_the_takes_it_replaced() -> None:
    song = rewritten()
    earlier = before_round(song)
    assert earlier is not None
    old = {take.section: take for take in SONG.takes}
    assert {take.section: take for take in earlier.takes} == old
    assert earlier.critiques[-1].verdict is CritiqueVerdict.BACK
    assert open_round(earlier) is None
    assert len(earlier.retired) == len(song.retired)


def test_a_later_rewrite_closes_the_round() -> None:
    song = rewritten()
    chorus = writable(SONG)["chorus"][0]
    moved = tuple(
        take.model_copy(update={"digest": "elsewhere"}) if take.section == chorus else take
        for take in song.takes
    )
    assert open_round(song.model_copy(update={"takes": moved})) is None


def test_the_floor_producer_is_free_and_always_the_same() -> None:
    assert floor_critique(SONG) == floor_critique(SONG)
    assert floor_critique(SONG).cost_usd == 0
    assert floor_critique(SONG).notes[0].section in writable(SONG)


def test_a_round_never_spends_past_its_cap() -> None:
    """Every reservation is `max_tokens` of output: the governor refuses a call that could
    cross the cap before it is sent, and a refused section keeps its take."""
    note = CritiqueNote(section="chorus", change="x")
    song = SONG.model_copy(update={"critiques": (floor_critique(SONG),)})
    round_, _ = plan_round((note,), song)
    answers = floor_sections(PLAN, round_[0][1], song.theme, note.change)
    provider = guarded(BakedProvider(answers), "0.10")
    again = asyncio.run(revise(provider, MODEL, song, PLAN, round_, QUIET))
    assert again.critiques[-1].revised == ()
    assert again.takes == song.takes
