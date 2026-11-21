"""A style's own form (ADR-032): the written form, the three kinds only it reaches, and the
path a four-bar take travels from the songwriter to the show."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from garagem.agents import songwriter, structural, worth_asking
from garagem.agents.producer import Producer
from garagem.agents.routing import only
from garagem.agents.songwriter import compose_song, floor_answers, plan_song, section_message
from garagem.domain import Feel, Instrument
from garagem.engines import Form, SongBrief, arrange, endings_for, play_section
from garagem.engines.arranger import BREAK, CHORUS, OUTRO, PRECHORUS, RIFF, SHAPES, continue_from
from garagem.engines.transitions import Ending
from garagem.llm import BakedProvider, load_catalog
from garagem.obs import EventLog
from garagem.setlist import SetlistError, SongSpec, arranged, load_styles
from garagem.setlist.setlist import answers
from garagem.stage.band import prime
from garagem.theory import validate
from garagem.transport import ScoreBuffer

ROOT = Path(__file__).resolve().parents[2]
CATALOG = load_catalog(ROOT / "config" / "models.toml")
STYLES = load_styles(ROOT / "styles")
BPM = 132.0
ARENA = SongSpec(
    title="Long Way", key=3, scale="minor", seconds=200, seed=51, bpm=144, style="arena"
)
FORM = Form(top=("riff", "verse"), rounds=(("chorus",), ("bridge", "chorus")), end=("outro",))


def brief(**changes: object) -> SongBrief:
    fields: dict[str, object] = {
        "key": 4,
        "scale": "minor",
        "bpm": 136.0,
        "feel": Feel.STRAIGHT8,
        "minimum_seconds": 100.0,
    }
    return SongBrief.model_validate({**fields, **changes})


def names(form: object) -> list[str]:
    return [section.name for section in form]  # type: ignore[attr-defined]


# ------------------------------------------------------------------------- the written form


def test_a_written_form_is_laid_out_in_place_of_the_walk() -> None:
    form = arrange(brief(forms=(FORM,)), 7)
    assert names(form)[:2] == ["riff", "verse"]
    assert names(form)[2:7] == ["chorus", "bridge", "chorus", "chorus", "bridge"]
    assert names(form)[-1] == OUTRO


def test_rounds_are_added_until_the_song_is_as_long_as_it_was_asked() -> None:
    short = arrange(brief(forms=(FORM,), minimum_seconds=60.0), 7)
    long = arrange(brief(forms=(FORM,), minimum_seconds=240.0), 7)
    assert sum(section.total_seconds() for section in short) >= 60.0
    assert sum(section.total_seconds() for section in long) >= 240.0
    assert len(long) > len(short)


def test_a_form_with_no_rounds_is_the_length_it_was_written() -> None:
    fixed = Form(top=("riff", "verse", "chorus"), end=("outro",))
    assert names(arrange(brief(forms=(fixed,), minimum_seconds=600.0), 7)) == [
        "riff",
        "verse",
        "chorus",
        "outro",
    ]


def test_the_same_seed_lays_out_the_same_song() -> None:
    assert arrange(brief(forms=(FORM,)), 7) == arrange(brief(forms=(FORM,)), 7)


def test_a_song_with_no_written_form_is_walked_as_it_always_was() -> None:
    """Desert has no form of its own: what its style adds to the plan is nothing."""
    spec = ARENA.model_copy(update={"style": "desert"})
    assert not STYLES["desert"].forms
    walked = plan_song(spec, BPM, STYLES).form
    assert tuple(s.model_copy(update={"players": None}) for s in walked) == arranged(spec, BPM)[0]


@pytest.mark.parametrize(
    "form",
    [
        {"top": ["riff"], "end": ["chorus"]},
        {"top": ["riff"], "end": ["coda", "outro"]},
        {"top": ["riff"], "rounds": [[]], "end": ["outro"]},
        {"top": [], "end": ["outro"]},
    ],
)
def test_a_form_that_cannot_be_played_is_refused(form: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Form.model_validate(form)


def test_a_style_file_with_a_wrong_form_says_so_when_it_is_loaded(tmp_path: Path) -> None:
    text = (ROOT / "styles" / "desert.toml").read_text(encoding="utf-8")
    (tmp_path / "odd.toml").write_text(
        text + '\n[[forms]]\ntop = ["riff"]\nend = ["refrain", "outro"]\n', encoding="utf-8"
    )
    with pytest.raises(SetlistError, match="refrain"):
        load_styles(tmp_path)


# ---------------------------------------------------------------------------------- arena


def test_an_arena_song_opens_on_the_riff_and_reaches_its_last_chorus_through_a_break() -> None:
    planned = plan_song(ARENA, BPM, STYLES)
    kinds = names(planned.form)
    assert kinds[:4] == [RIFF, "verse", PRECHORUS, CHORUS]
    assert kinds[-3:] == [BREAK, CHORUS, OUTRO]
    assert sum(section.total_seconds() for section in planned.form) >= ARENA.seconds
    for index, kind in enumerate(kinds):
        if kind == CHORUS and kinds[index - 1] != BREAK:
            assert kinds[index - 1] in (PRECHORUS, "solo")
    # The pre-chorus climbs into its chorus, and the break stops before the last one.
    assert planned.endings[kinds.index(PRECHORUS)] is Ending.BUILD
    assert planned.endings[-3] is Ending.STOP


def test_the_last_chorus_is_still_the_biggest() -> None:
    form = plan_song(ARENA, BPM, STYLES).form
    choruses = [section for section in form if section.name == CHORUS]
    assert choruses[-1].dyn > max(section.dyn for section in choruses[:-1])


# ---------------------------------------------------------------- who plays the new kinds


def played(kind: str) -> set[Instrument]:
    form = arrange(brief(forms=(Form(top=(kind,), end=(OUTRO,)),)), 7)
    score = play_section(form[0], 7)
    assert validate(score) == ()
    return {part.instrument for part in score.parts if part.notes}


def test_the_riff_is_the_guitars_alone() -> None:
    assert played(RIFF) == {Instrument.GUITAR}


def test_the_break_is_the_drums_and_the_bass() -> None:
    assert played(BREAK) == {Instrument.DRUMS, Instrument.BASS}


def test_a_prechorus_sits_between_its_verse_and_its_chorus() -> None:
    assert SHAPES["verse"].dyn < SHAPES[PRECHORUS].dyn < SHAPES[CHORUS].dyn
    assert SHAPES["verse"].tension < SHAPES[PRECHORUS].tension < SHAPES[CHORUS].tension


@pytest.mark.parametrize("kind", [RIFF, PRECHORUS, BREAK])
def test_a_jump_out_of_a_written_form_still_finds_its_way_to_an_ending(kind: str) -> None:
    reference = arrange(brief(forms=(Form(top=(kind,), end=(OUTRO,)),)), 7)[0]
    tail = continue_from(reference, kind, 3, 60.0)
    assert names(tail)[-1] == OUTRO
    assert len(endings_for(tail)) == len(tail)


# --------------------------------------------------- from the songwriter to the show


def test_the_songwriter_is_asked_for_the_kinds_too_short_for_a_live_call() -> None:
    planned = plan_song(ARENA, BPM, STYLES)
    asked = {planned.form[index].name for index in planned.asked}
    assert {RIFF, PRECHORUS, BREAK} <= asked
    assert not worth_asking(planned.form[0])


def test_each_new_kind_is_told_what_it_is_and_the_old_ones_nothing_new() -> None:
    planned = plan_song(ARENA, BPM, STYLES)
    told = {planned.form[i].name: section_message(planned, i, "") for i in planned.asked}
    assert "riff alone" in told[RIFF]
    assert "pre-chorus" in told[PRECHORUS]
    assert "break before the last chorus" in told[BREAK]
    for kind in ("verse", CHORUS):
        assert "riff alone" not in told[kind]
        assert "pre-chorus" not in told[kind]


def test_an_arena_song_is_composed_whole_and_its_riff_reaches_the_show() -> None:
    """The floor's own answers through the songwriter's path, then the first section through
    the producer: a take for a four-bar riff is written, read back, and served."""
    planned = plan_song(ARENA, BPM, STYLES)
    model = structural(CATALOG)
    provider = songwriter.guarded(
        BakedProvider(floor_answers([planned], songwriter=True), name="fake"),
        CATALOG,
        Decimal("1.00"),
    )
    song = asyncio.run(compose_song(provider, model, planned, lambda text: None))
    assert not song.missed
    assert [take.section for take in song.takes] == list(planned.asked)

    held = only([take.briefing for take in song.takes])
    buffer, log = ScoreBuffer(), EventLog(None)
    baked = BakedProvider(answers(song), name="show")
    producer = Producer(
        baked, buffer, log, song.form, model=model, seed=song.seed, route=held, on_disk=True
    )
    assert asyncio.run(producer.produce(0))
    score = buffer.take(0)
    assert score is not None
    first = song.form[0]
    drums = score.part(Instrument.DRUMS)
    last_bar = (first.bars - 1) * 4.0
    # The guitar alone, until the fill that brings the band in.
    assert all(note.start_beats >= last_bar for note in drums.notes)
    assert {part.instrument for part in score.parts if part.notes} <= {
        Instrument.GUITAR,
        Instrument.GUITAR_DOUBLE,
        Instrument.DRUMS,
    }


def test_a_short_section_the_setlist_does_not_hold_is_still_the_floors() -> None:
    planned = plan_song(ARENA, BPM, STYLES)
    log = EventLog(None)
    producer = Producer(
        BakedProvider({}, name="show"),
        ScoreBuffer(),
        log,
        planned.form,
        model=structural(CATALOG),
        route=only([]),
        on_disk=True,
    )
    assert not asyncio.run(producer.produce(0))
    assert [event.detail["reason"] for event in log.of_kind("fallback")] == ["no_time"]


def test_priming_waits_for_a_short_first_section_only_when_its_take_is_on_disk() -> None:
    first = plan_song(ARENA, BPM, STYLES).form[0]
    assert prime(ScoreBuffer(), first) == 0.0
    assert prime(ScoreBuffer(), first, margin_s=-100.0, on_disk=True) > 0.0


@pytest.mark.parametrize("bpm", [96, 132, 153, 154, 162, 172])
def test_a_fast_song_is_asked_for_as_many_sections_as_a_slow_one(bpm: int) -> None:
    """Above 153 BPM the live rule asked for none: "Midnight Drive", at 162, was composed
    with no takes at all and was heard as the floor (`phase-11-findings.md` §6)."""
    spec = SongSpec(
        title="t", key=9, scale="minor", seconds=200, seed=58, bpm=bpm, style="riff-stops"
    )
    planned = plan_song(spec, BPM, STYLES)
    asked = {planned.form[index].name for index in planned.asked}
    assert {"verse", CHORUS} <= asked
    assert not asked & {"intro", OUTRO}
    assert all(planned.form[index].bars >= 8 for index in planned.asked)
