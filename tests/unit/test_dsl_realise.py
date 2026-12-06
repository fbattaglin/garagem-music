"""Parsed DSL to notes, against the same `theory/` the engines use.

The point of this module is that it needed no new musical knowledge: `degree_to_pitch`,
`voice`, `fit_to_range` and `voice_lead` were already there because the engines needed
them, and a model's part needs exactly the same ones. These tests check that the reuse is
real — the pitches, the ranges and the release gap all come out the way they do for a
generated part.
"""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

import pytest

from garagem.domain import (
    SIXTEENTHS_PER_BAR,
    Feel,
    Grid,
    Instrument,
    Part,
    Section,
    beats_of,
    render_grid,
)
from garagem.dsl import AS_WRITTEN, WIRE_INSTRUMENTS, Imposed, ParsedSection, parse_section, realise
from garagem.dsl.realise import BASS_BEATS, BASS_RELEASE, RIDDEN_CRASH
from garagem.engines import MAX_TIMING_BEATS
from garagem.engines.groove import fill_for, groove_for
from garagem.engines.humanise import MAX_VELOCITY
from garagem.llm import EVENT_ADAPTER, StreamEvent
from garagem.theory import POWER_ROOTS, RANGES, parse_chart, validate
from garagem.theory.percussion import (
    CLOSED_HAT,
    CRASH,
    GHOST_VELOCITY,
    KICK,
    OPEN_HAT,
    RIDE,
    SNARE,
    SNARE_GHOST,
    TOM_HIGH,
    TOM_LOW,
    TOMS,
)

ROOT = Path(__file__).resolve().parents[2]
CASSETTES = ("anthropic_section", "google_section", "google_section_flash")


def a_section(**extra: object) -> Section:
    base: dict[str, object] = {
        "name": "verse",
        "bars": 8,
        "key": 4,
        "scale": "minor",
        "feel": Feel.STRAIGHT8,
        "bpm": 132.0,
        "dyn": 3,
        "tension": 0.4,
        "chart": parse_chart("| Em | Em | C | D | Em | Em | C | B7 |"),
    }
    return Section.model_validate(base | extra)


def parsed_from(dsl: str, section: Section | None = None) -> ParsedSection:
    section = section or a_section()
    body = json.dumps({"dsl": dsl})
    from garagem.llm import StreamDone, ToolInputDelta, ToolUseStart

    events: list[StreamEvent] = [
        ToolUseStart(id="t", name="write_section"),
        ToolInputDelta(fragment=body),
        StreamDone(stop="tool_use"),
    ]
    return parse_section(events, section)


def recorded(name: str) -> list[StreamEvent]:
    lines = (ROOT / "cassettes" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
    return [EVENT_ADAPTER.validate_json(line) for line in lines[1:]]


def slots(
    part: Part, bar: int, pitch: int | None = None, feel: Feel = Feel.STRAIGHT8
) -> tuple[int, ...]:
    """Which sixteenths of `bar` the part attacks, read back through humanisation.

    Inverted through `beats_of` rather than by dividing, because **a swung feel is not
    linear in time**: under shuffle, slot 2 sounds at beat 0.667, and `round(0.667 * 4)`
    calls it slot 3. A first version divided, and every shuffle assertion here was quietly
    measuring the wrong slot. Pass the section's own feel.

    The humaniser moves a note by at most `MAX_TIMING_BEATS` — 0.02 beats — so the nearest
    grid position is unambiguous. Deduplicated, because a chord is several notes on one
    slot.
    """
    grid = [beats_of(bar * SIXTEENTHS_PER_BAR + slot, feel) for slot in range(SIXTEENTHS_PER_BAR)]
    limit = beats_of((bar + 1) * SIXTEENTHS_PER_BAR, feel)
    found: set[int] = set()
    for note in part.notes:
        if note.pitch == SNARE and note.velocity <= SNARE_GHOST:
            # The drummer's ghost notes (ADR-031 stage E) are not what a line wrote.
            continue
        if pitch is not None and note.pitch != pitch:
            continue
        if not grid[0] - 0.1 <= note.start_beats < limit - 0.1:
            continue
        at = note.start_beats
        nearest = min(range(SIXTEENTHS_PER_BAR), key=lambda slot: abs(grid[slot] - at))
        found.add(nearest)
    return tuple(sorted(found))


def attacks_of(grid: Grid) -> tuple[int, ...]:
    return tuple(index for index, attack in enumerate(grid) if attack)


# Every rule imposed, as every take was played until ADR-033 lifted the fill.
EVERY_RULE: frozenset[Imposed] = frozenset()
# The fill lifted and the crash still the arrangement's, as between the two listens.
FILL_ONLY: frozenset[Imposed] = frozenset({Imposed.FILL})


# --------------------------------------------------------------------------------- drums


def test_a_drum_line_becomes_notes_on_the_general_midi_map() -> None:
    parsed = parsed_from("DRM K:x...............\nS:....x...........\n", a_section(bars=1))
    part = realise(parsed, 7, as_written=EVERY_RULE).part(Instrument.DRUMS)
    # The crash is the arrangement's, not the line's. See `test_the_section_opens_…`.
    assert {note.pitch for note in part.notes} == {KICK, CRASH}


def test_every_drum_voice_reaches_its_own_pitch() -> None:
    parsed = parsed_from(
        "DRM K:x............... S:....x........... H:x.x.x.x.x.x.x.x.\n", a_section(bars=1)
    )
    part = realise(parsed, 7, as_written=EVERY_RULE).part(Instrument.DRUMS)
    assert {note.pitch for note in part.notes} == {KICK, SNARE, CLOSED_HAT, CRASH}


def test_one_line_fills_every_bar_of_the_section() -> None:
    parsed = parsed_from("DRM K:x...............\n", a_section(bars=4))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert [slots(part, bar, KICK) for bar in range(4)] == [(0,), (0,), (0,), (0,)]


# ----------------------------------------------------------------------- drums: the form
#
# The model writes the groove and the arrangement decides where the bars differ. Measured
# over 85 sections (`phase-3-findings.md` §11), the model writes one bar-level line
# whatever the prompt asks, so without this the realised section is a static loop — which
# is what the blind A/B was actually measuring when it lost nine of eleven.


def test_the_section_opens_with_a_crash_the_model_never_wrote() -> None:
    parsed = parsed_from("DRM K:x...............\n", a_section(bars=4))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert [slots(part, bar, CRASH) for bar in range(4)] == [(0,), (), (), ()]


def test_a_crash_the_model_wrote_does_not_repeat_through_the_section() -> None:
    """`_for_bar` repeats one line across every bar; a crash must not repeat with it."""
    parsed = parsed_from("DRM K:x............... C:x...............\n", a_section(bars=4))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert sum(note.pitch == CRASH for note in part.notes) == 1


def test_the_last_bar_is_a_fill_and_not_the_models_snare() -> None:
    parsed = parsed_from(
        "DRM K:x............... S:....x...........\n", a_section(bars=4, tension=0.4)
    )
    part = realise(parsed, 7, as_written=EVERY_RULE).part(Instrument.DRUMS)
    assert slots(part, 0, SNARE) == (4,)
    assert slots(part, 3, SNARE) == (8, 10)
    # The floor's fill, hands included: it ends by coming down the toms (ADR-031 stage E).
    assert slots(part, 3, TOM_HIGH) == (12,)
    assert slots(part, 3, TOM_LOW) == (14,)
    struck = tuple(
        sorted(slots(part, 3, SNARE) + slots(part, 3, TOM_HIGH) + slots(part, 3, TOM_LOW))
    )
    assert struck == attacks_of(fill_for(0.4))


def test_the_fill_keeps_the_models_kick_and_silences_the_hat() -> None:
    """What `engines/drums.py` does, and what a drummer does: the kick plays through."""
    parsed = parsed_from("DRM K:x.......x....... H:x.x.x.x.x.x.x.x.\n", a_section(bars=2))
    part = realise(parsed, 7, as_written=EVERY_RULE).part(Instrument.DRUMS)
    assert slots(part, 1, KICK) == (0, 8)
    assert slots(part, 1, CLOSED_HAT) == ()
    assert slots(part, 0, CLOSED_HAT) != ()


def test_a_one_bar_section_has_no_last_bar_to_fill() -> None:
    """It *is* the section — a fill would be the whole of it. The engine's own guard."""
    parsed = parsed_from("DRM S:....x...........\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, SNARE) == (4,)


def test_more_tension_gives_a_denser_fill() -> None:
    dsl = "DRM K:x...............\n"
    calm = realise(parsed_from(dsl, a_section(bars=4, tension=0.1)), 7, as_written=EVERY_RULE)
    pushed = realise(parsed_from(dsl, a_section(bars=4, tension=0.9)), 7, as_written=EVERY_RULE)
    drums = Instrument.DRUMS
    assert len(slots(pushed.part(drums), 3, SNARE)) > len(slots(calm.part(drums), 3, SNARE))


# ------------------------------------------------------------ drums: the fill lifted
#
# ADR-033. The songwriter is asked for a fill in the last bar and writes one in 159 sections
# of 161; the arrangement's replaced it. With the rule lifted the last bar is what it wrote,
# and nothing else in the section moves, so the listen judged that bar and only that bar.
# Lifted for good on 2026-11-22: it is the default now.

# Four bars as the songwriter writes them: one line a bar, its own fill at the end.
WRITTEN = (
    "DRM K:1,9 S:5,13 H:1,3,5,7,9,11,13,15\n"
    "DRM K:1,9,11 S:5,13 H:1,3,5,7,9,11,13,15\n"
    "DRM K:1,9 S:5,13 H:1,3,5,7,9,11,13,15\n"
    "DRM K:1,4 S:9,11,12,13,14,15,16 H:1,5\n"
    "BAS oct=1 deg:1=1,9=1\n"
    "GTR voi=pow rhy:1,3,5,7,9,11,13,15 palm=on\n"
    "KEY voi=sus2 rhy:1 reg=mid\n"
    "LED oct=4 deg:1=1,5=3,9=5\n"
)


def test_the_fill_and_the_crash_are_lifted_by_default() -> None:
    assert frozenset({Imposed.FILL, Imposed.CRASH}) == AS_WRITTEN


def test_with_the_fill_lifted_the_last_bar_is_the_songwriters() -> None:
    parsed = parsed_from(WRITTEN, a_section(bars=4, tension=0.7))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 3, SNARE) == (8, 10, 11, 12, 13, 14, 15)
    assert slots(part, 3, KICK) == (0, 3)
    assert not any(pitch in TOMS for pitch in pitches_in(part, 3))


def test_with_the_fill_lifted_its_hats_drop_out_where_it_dropped_them() -> None:
    """The prompt asks for "hats dropping out"; lifting them back would undo the request."""
    parsed = parsed_from(WRITTEN, a_section(bars=4, dyn=4, tension=0.7))
    ours = realise(parsed, 7, as_written=EVERY_RULE).part(Instrument.DRUMS)
    theirs = realise(parsed, 7).part(Instrument.DRUMS)
    hats = (CLOSED_HAT, OPEN_HAT)
    assert [slot for hat in hats for slot in slots(ours, 3, hat)] == []
    # Lifted to the chorus's density, as every other bar is, it would be 1, 3, 5 and 11.
    assert sorted(slot for hat in hats for slot in slots(theirs, 3, hat)) == [0, 4]


def test_lifting_the_fill_moves_nothing_but_the_last_bar_of_the_drums() -> None:
    """Humanised from the same draws: the bass, the guitars, the lead and bars 1 to 3 are
    note for note what they are with the rule in place."""
    section = a_section(bars=4, tension=0.7)
    parsed = parsed_from(WRITTEN, section)
    ours = realise(parsed, 7, as_written=EVERY_RULE)
    theirs = realise(parsed, 7, as_written=FILL_ONLY)
    for instrument in ours.instruments() - {Instrument.DRUMS}:
        assert theirs.part(instrument) == ours.part(instrument)
    last = 3 * 4.0 - 0.1
    before = [note for note in ours.part(Instrument.DRUMS).notes if note.start_beats < last]
    after = [note for note in theirs.part(Instrument.DRUMS).notes if note.start_beats < last]
    assert before == after
    assert theirs.part(Instrument.DRUMS) != ours.part(Instrument.DRUMS)


def test_lifting_the_fill_leaves_the_crash_to_the_arrangement() -> None:
    """One rule at a time: the crash is the next listen's, not this one's."""
    dsl = WRITTEN.replace("DRM K:1,4 S:9", "DRM K:1,4 C:1 S:9")
    parsed = parsed_from(dsl, a_section(bars=4, dyn=2, tension=0.7))
    part = realise(parsed, 7, as_written=FILL_ONLY).part(Instrument.DRUMS)
    assert [slots(part, bar, CRASH) for bar in range(4)] == [(0,), (), (), ()]


def test_one_line_for_every_bar_keeps_the_bands_fill() -> None:
    """The live prompt's take: one line, written for no bar in particular. Lifting would leave
    the section with no fill at all, which is not the songwriter's fill but none."""
    parsed = parsed_from("DRM K:x.......x....... S:....x.......x...\n", a_section(bars=4))
    assert realise(parsed, 7) == realise(parsed, 7, as_written=EVERY_RULE)


def test_a_one_bar_section_is_the_same_whichever_fill_is_asked_for() -> None:
    parsed = parsed_from("DRM K:1 S:5,13 H:1,3,5,7\n", a_section(bars=1))
    assert realise(parsed, 7, as_written=FILL_ONLY) == realise(parsed, 7, as_written=EVERY_RULE)


# ----------------------------------------------------------- drums: the crash lifted
#
# ADR-033 stage B. The songwriter wrote 344 crashes in the show; `crash_on` kept 215, dropped
# 129 and added 6. Lifted, each bar crashes where its line does, and only the crashes move.

# Lifted for good on 2026-11-24, so the default now; named for what these tests compare.
CRASH_LIFTED = FILL_ONLY | {Imposed.CRASH}

# Crashes on bars 1 and 3 and on the "and" of beat 4 in bar 4, none on the section's downbeat.
CRASHED = WRITTEN.replace("DRM K:1,9,11 S:5,13", "DRM K:1,9,11 C:1 S:5,13").replace(
    "DRM K:1,4 S:9", "DRM K:1,4 C:15 S:9"
)


def test_with_the_crash_lifted_it_lands_where_the_songwriter_wrote_it() -> None:
    parsed = parsed_from(CRASHED, a_section(bars=4, dyn=2, tension=0.7))
    ours = realise(parsed, 7, as_written=FILL_ONLY).part(Instrument.DRUMS)
    theirs = realise(parsed, 7, as_written=CRASH_LIFTED).part(Instrument.DRUMS)
    assert [slots(ours, bar, CRASH) for bar in range(4)] == [(0,), (), (), ()]
    assert [slots(theirs, bar, CRASH) for bar in range(4)] == [(), (0,), (), (14,)]


def test_with_the_crash_lifted_a_loud_section_crashes_only_where_written() -> None:
    """The rule crashes every phrase of a chorus; the songwriter's crash is the only one."""
    section = a_section(name="chorus", bars=8, dyn=4, tension=0.7)
    drums = [line for line in CRASHED.splitlines(keepends=True) if line.startswith("DRM")]
    others = [line for line in CRASHED.splitlines(keepends=True) if not line.startswith("DRM")]
    parsed = parsed_from("".join(drums * 2 + others), section)
    ours = realise(parsed, 7, as_written=FILL_ONLY).part(Instrument.DRUMS)
    theirs = realise(parsed, 7, as_written=CRASH_LIFTED).part(Instrument.DRUMS)
    assert [bar for bar in range(8) if slots(ours, bar, CRASH)] == [0, 4]
    assert [bar for bar in range(8) if slots(theirs, bar, CRASH)] == [1, 3, 5, 7]


def test_lifting_the_crash_moves_nothing_but_the_crashes() -> None:
    """The other players are note for note the same, and so is every drum but the crash
    where it strikes; after a crash that moved, the humaniser's draws are the next ones."""
    section = a_section(bars=4, dyn=2, tension=0.7)
    parsed = parsed_from(CRASHED, section)
    ours = realise(parsed, 7, as_written=FILL_ONLY)
    theirs = realise(parsed, 7, as_written=CRASH_LIFTED)
    for instrument in ours.instruments() - {Instrument.DRUMS}:
        assert theirs.part(instrument) == ours.part(instrument)
    drums = Instrument.DRUMS
    for bar in range(4):
        for pitch in pitches_in(ours.part(drums), bar) - {CRASH}:
            assert slots(theirs.part(drums), bar, pitch) == slots(ours.part(drums), bar, pitch)


def test_one_line_for_every_bar_keeps_the_bands_crash() -> None:
    """Lifted, a crash in a line repeated over eight bars would crash in all eight."""
    parsed = parsed_from("DRM K:x............... C:x...............\n", a_section(bars=4))
    part = realise(parsed, 7, as_written=CRASH_LIFTED).part(Instrument.DRUMS)
    assert sum(note.pitch == CRASH for note in part.notes) == 1


def test_the_crash_is_the_songwriters_by_default() -> None:
    parsed = parsed_from(CRASHED, a_section(bars=4, dyn=2, tension=0.7))
    assert realise(parsed, 7) == realise(parsed, 7, as_written=CRASH_LIFTED)


# Duo's chorus: the crash where a hi-hat would be, on every beat, and no hat.
RIDDEN = "DRM K:1,9 S:5,13 C:1,5,9,13\n" * 4 + "BAS oct=1 deg:1=1,9=1\n"


def test_a_ridden_crash_is_struck_lighter_after_the_bars_first() -> None:
    """The first stroke of each bar is the accent; every later one is ridden, `RIDDEN_CRASH`
    lighter, give or take what the humaniser adds."""
    parsed = parsed_from(RIDDEN, a_section(name="chorus", bars=4, dyn=4, tension=0.7))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    for bar in range(4):
        start, end = bar * 4.0 - 0.1, (bar + 1) * 4.0 - 0.1
        crashes = [n for n in part.notes if n.pitch == CRASH and start <= n.start_beats < end]
        first, *ridden = (note.velocity for note in crashes)
        assert len(ridden) == 3
        assert all(velocity < first for velocity in ridden)
        gap = first - sum(ridden) / len(ridden)
        assert abs(gap - RIDDEN_CRASH) <= MAX_VELOCITY


def test_the_first_crash_of_a_bar_is_struck_as_hard_as_a_crash_alone() -> None:
    """Only the strokes after it are lighter. Up to bar 1's first crash the notes are the same
    in the same order, so the humaniser gives it the same draw either way."""
    alone = RIDDEN.replace("C:1,5,9,13", "C:1")
    section = a_section(name="chorus", bars=4, dyn=4, tension=0.7)
    ridden = realise(parsed_from(RIDDEN, section), 7).part(Instrument.DRUMS)
    lone = realise(parsed_from(alone, section), 7).part(Instrument.DRUMS)
    first = next(note for note in ridden.notes if note.pitch == CRASH)
    assert first == next(note for note in lone.notes if note.pitch == CRASH)


def test_the_riff_has_no_crash_even_with_the_crash_lifted() -> None:
    """The riff alone (ADR-032) is a form's rule, not the crash's: nobody has come in."""
    parsed = parsed_from(CRASHED, a_section(name="riff", bars=4, dyn=2))
    part = realise(parsed, 7, as_written=CRASH_LIFTED).part(Instrument.DRUMS)
    assert not any(note.pitch == CRASH for note in part.notes)


def pitches_in(part: Part, bar: int) -> set[int]:
    start, end = bar * 4.0 - 0.1, (bar + 1) * 4.0 - 0.1
    return {note.pitch for note in part.notes if start <= note.start_beats < end}


def test_the_arrangement_touches_the_drums_and_nothing_else() -> None:
    """Bass varies with `tension` but not with bar position; guitar and keys do neither."""
    parsed = parsed_from(
        "BAS deg=1 oct=2 rhy:x.......x.......\nGTR voi=pow rhy:x...............\n",
        a_section(bars=4),
    )
    score = realise(parsed, 7)
    assert [slots(score.part(Instrument.BASS), bar) for bar in range(4)] == [(0, 8)] * 4
    assert [slots(score.part(Instrument.GUITAR), bar) for bar in range(4)] == [(0,)] * 4


# ---------------------------------------------------------------------------------- bass


def test_degree_one_in_octave_two_under_em_is_e2() -> None:
    parsed = parsed_from("BAS deg=1 oct=2 rhy:x...............\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.BASS)
    assert part.notes[0].pitch == 40


def test_the_degree_follows_the_chart_bar_by_bar() -> None:
    """Bar 3 of the briefing is C, so degree 1 there is C and not E."""
    parsed = parsed_from("BAS deg=1 oct=2 rhy:x...............\n", a_section(bars=4))
    part = realise(parsed, 7).part(Instrument.BASS)
    assert [note.pitch % 12 for note in part.notes] == [4, 4, 0, 2]


def test_ghost_positions_become_ghost_velocities() -> None:
    parsed = parsed_from("BAS deg=1 oct=2 rhy:x.x.x.x.x.x.x.x. ghost=3\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.BASS)
    ghosts = [note for note in part.notes if note.velocity < GHOST_VELOCITY]
    assert len(ghosts) == 1


@pytest.mark.parametrize("octave", [0, 1, 2, 5, 8])
def test_every_bass_note_is_pulled_inside_the_instrument(octave: int) -> None:
    """A model asking for octave 8 gets the nearest one the bass can actually play."""
    low, high = RANGES[Instrument.BASS]
    parsed = parsed_from(f"BAS deg=1 oct={octave} rhy:x...............\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.BASS)
    assert all(low <= note.pitch <= high for note in part.notes)


# ------------------------------------------------------------------ bass: the length lifted
#
# ADR-033. A bass line says where a note starts and never how long it lasts, and every note
# stopped after `BASS_BEATS`: a line of three notes a bar, as the arena songs of 2026-11-24
# were written, is silent for most of it. Lifted, a note rings until the next one.

HELD = AS_WRITTEN | {Imposed.STACCATO}
# Humanised starts move either way; a length is computed from the grid, then the start moves.
SLACK = 2 * MAX_TIMING_BEATS


def lengths(dsl: str, as_written: frozenset[Imposed], bars: int = 1) -> list[float]:
    part = realise(parsed_from(dsl, a_section(bars=bars)), 7, as_written=as_written)
    return [note.duration_beats for note in part.part(Instrument.BASS).notes]


def test_a_bass_note_stops_short_however_far_away_the_next_one_is() -> None:
    assert lengths("BAS oct=1 deg:1=1,11=5\n", AS_WRITTEN) == [BASS_BEATS, BASS_BEATS]


def test_with_the_bass_held_a_note_rings_until_the_next_one_or_the_bar_line() -> None:
    first, second = lengths("BAS oct=1 deg:1=1,11=5\n", HELD)
    assert abs(first - (2.5 - BASS_RELEASE)) <= SLACK
    assert abs(second - (4.0 - 2.5 - BASS_RELEASE)) <= SLACK


def test_held_eighths_sound_as_they_always_did() -> None:
    """An eighth away, a held note lets go exactly where a short one stopped."""
    dsl = "BAS deg=1 oct=2 rhy:x.x.x.x.x.x.x.x.\n"
    parsed = parsed_from(dsl, a_section(bars=4))
    assert realise(parsed, 7, as_written=HELD) == realise(parsed, 7)


def test_a_held_note_does_not_ring_into_a_bar_the_songwriter_began_late() -> None:
    first, _ = lengths("BAS oct=1 deg:1=1\nBAS oct=1 deg:5=5\n", HELD, bars=2)
    assert abs(first - (4.0 - BASS_RELEASE)) <= SLACK


def test_a_bass_with_nothing_in_it_is_held_as_nothing() -> None:
    """The riff opens alone (ADR-032), and the songwriter writes its bass as `deg:` and no note."""
    assert lengths("BAS oct=1 deg:\n", HELD, bars=2) == []


def test_a_pushed_note_and_a_ghost_keep_their_lengths() -> None:
    pushed = "BAS oct=1 deg:1=1,15=5 push=15\nBAS oct=1 deg:5=1\n"
    assert lengths(pushed, HELD, bars=2)[1] == lengths(pushed, AS_WRITTEN, bars=2)[1]
    ghosted = "BAS deg=1 oct=2 rhy:x...x........... ghost=5\n"
    assert lengths(ghosted, HELD)[1] == BASS_BEATS


def test_holding_the_bass_moves_nothing_but_its_lengths() -> None:
    """The humaniser draws as it did: every other player is note for note the same, and the
    bass starts where it started, at the pitch and the force it had."""
    parsed = parsed_from(WRITTEN, a_section(bars=4, tension=0.7))
    ours, theirs = realise(parsed, 7), realise(parsed, 7, as_written=HELD)
    for instrument in ours.instruments() - {Instrument.BASS}:
        assert theirs.part(instrument) == ours.part(instrument)
    short, held = ours.part(Instrument.BASS).notes, theirs.part(Instrument.BASS).notes
    assert [(n.pitch, n.start_beats, n.velocity) for n in short] == [
        (n.pitch, n.start_beats, n.velocity) for n in held
    ]
    assert [n.duration_beats for n in held] != [n.duration_beats for n in short]


# ------------------------------------------------------------------------ guitar and keys


def test_a_guitar_power_chord_is_root_fifth_and_octave_on_the_low_strings() -> None:
    """The floor guitarist's own shape, so `voi=pow` reads back as what it was (ADR-028)."""
    low, high = RANGES[Instrument.GUITAR]
    parsed = parsed_from("GTR voi=pow rhy:x...............\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.GUITAR)
    pitches = sorted(note.pitch for note in part.notes)
    assert pitches == [pitches[0], pitches[0] + 7, pitches[0] + 12]
    assert POWER_ROOTS[0] <= pitches[0] <= POWER_ROOTS[1]
    assert all(low <= pitch <= high for pitch in pitches)


def test_a_palm_mute_is_a_short_note() -> None:
    ringing = parsed_from("GTR voi=pow rhy:x............... palm=off\n", a_section(bars=1))
    muted = parsed_from("GTR voi=pow rhy:x............... palm=on\n", a_section(bars=1))
    long = realise(ringing, 7).part(Instrument.GUITAR).notes[0].duration_beats
    short = realise(muted, 7).part(Instrument.GUITAR).notes[0].duration_beats
    assert short < long


def test_an_accent_is_louder() -> None:
    plain = parsed_from("GTR voi=pow rhy:x.x.............\n", a_section(bars=1))
    accented = parsed_from("GTR voi=pow rhy:x.x............. acc=3\n", a_section(bars=1))
    quiet = max(n.velocity for n in realise(plain, 7).part(Instrument.GUITAR).notes)
    loud = max(n.velocity for n in realise(accented, 7).part(Instrument.GUITAR).notes)
    assert loud > quiet


def test_the_keys_never_go_below_the_bass_ceiling() -> None:
    """Two instruments in one octave is mud, exactly as in `engines/keys.py`."""
    parsed = parsed_from("KEY voi=triad rhy:x............... reg=low\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.KEYS)
    assert all(note.pitch > RANGES[Instrument.BASS][1] for note in part.notes)


def test_voice_leading_runs_across_chord_changes() -> None:
    """Otherwise four chords sound like four chords."""
    parsed = parsed_from("GTR voi=triad rhy:x...............\n", a_section(bars=4))
    part = realise(parsed, 7).part(Instrument.GUITAR)
    downbeats = [
        sorted(n.pitch for n in part.notes if abs(n.start_beats - bar * 4) < 0.1)
        for bar in range(4)
    ]
    moved = sum(
        abs(a - b)
        for before, after in pairwise(downbeats)
        for a, b in zip(before, after, strict=True)
    )
    assert moved <= 3 * 12


# ------------------------------------------------------------------------------ the whole


def test_only_the_instruments_that_arrived_are_present() -> None:
    """The caller fills the rest from the deterministic engine. That is P2."""
    parsed = parsed_from("DRM K:x...............\n", a_section(bars=1))
    score = realise(parsed, 7)
    assert score.instruments() == {Instrument.DRUMS}


def test_the_score_carries_the_seed_it_was_given() -> None:
    parsed = parsed_from("DRM K:x...............\n", a_section(bars=1))
    assert realise(parsed, 1234).seed == 1234


def test_the_same_parse_and_seed_give_an_identical_score() -> None:
    parsed = parsed_from("DRM K:x..x..x...x..x..\nBAS deg=1 oct=2 rhy:x.x.x.x.x.x.x.x.\n")
    assert realise(parsed, 7) == realise(parsed, 7)


def test_different_seeds_differ() -> None:
    parsed = parsed_from("DRM K:x..x..x...x..x..\n")
    assert realise(parsed, 7) != realise(parsed, 8)


def test_the_release_gap_is_applied_to_a_models_part_too() -> None:
    """Live truncates an overlapping note and the write-then-confirm then fails."""
    parsed = parsed_from("KEY voi=triad rhy:x.......x.......\n", a_section(bars=2))
    part = realise(parsed, 7).part(Instrument.KEYS)
    by_pitch: dict[int, list[tuple[float, float]]] = {}
    for note in part.notes:
        by_pitch.setdefault(note.pitch, []).append((note.start_beats, note.duration_beats))
    for spans in by_pitch.values():
        spans.sort()
        for (start, length), (next_start, _) in pairwise(spans):
            assert start + length <= next_start


def test_humanisation_moved_the_notes_but_not_far() -> None:
    parsed = parsed_from("DRM K:x...x...x...x...\n", a_section(bars=1))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    starts = [note.start_beats for note in part.notes]
    assert starts != [0.0, 1.0, 2.0, 3.0]
    assert all(abs(start - round(start)) <= MAX_TIMING_BEATS for start in starts)


# --------------------------------------------------------------------- the real cassettes


@pytest.mark.parametrize("name", CASSETTES)
def test_every_recorded_response_realises_into_a_valid_score(name: str) -> None:
    """Three real models, replayed with no network, straight through to notes."""
    parsed = parse_section(recorded(name), a_section())
    score = realise(parsed, 7)
    assert validate(score) == ()


def test_the_anthropic_cassette_realises_all_four_parts() -> None:
    """Four. A take carries no lead, and `engines.completed` is what adds the floor's."""
    parsed = parse_section(recorded("anthropic_section"), a_section())
    score = realise(parsed, 7)
    assert score.instruments() == frozenset(WIRE_INSTRUMENTS)
    assert all(part.notes for part in score.parts)


# ------------------------------------------------- drums: the density the briefing asked


def test_a_sparse_hat_is_lifted_where_the_engine_would_play_sixteenths() -> None:
    """straight16 at dyn=2: `groove_for` plays 16 hat hits and the model writes 8."""
    parsed = parsed_from("DRM H:x.x.x.x.x.x.x.x.\n", a_section(bars=1, dyn=2, feel=Feel.STRAIGHT16))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert len(slots(part, 0, CLOSED_HAT, Feel.STRAIGHT16)) == 16


def test_a_chorus_opens_the_hat_on_the_eighths() -> None:
    """The arena half of the sound (ADR-028): the notation's `H` is "the hat", and the
    arrangement decides which one."""
    parsed = parsed_from("DRM H:x.x.x.x.x.x.x.x.\n", a_section(bars=1, dyn=4, feel=Feel.STRAIGHT8))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, OPEN_HAT) == (0, 2, 4, 6, 8, 10, 12, 14)
    assert slots(part, 0, CLOSED_HAT) == ()


def test_a_sixteenth_hat_in_a_chorus_opens_on_the_eighths_and_closes_between() -> None:
    parsed = parsed_from("DRM H:xxxxxxxxxxxxxxxx\n", a_section(bars=1, dyn=4, feel=Feel.STRAIGHT8))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, OPEN_HAT) == (0, 2, 4, 6, 8, 10, 12, 14)
    assert slots(part, 0, CLOSED_HAT) == (1, 3, 5, 7, 9, 11, 13, 15)


def test_at_the_climax_the_hand_leaves_the_hat_for_the_ride() -> None:
    """ADR-031 stage E: the last chorus has a cymbal the others did not."""
    parsed = parsed_from("DRM H:x.x.x.x.x.x.x.x.\n", a_section(bars=1, dyn=5, feel=Feel.STRAIGHT8))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, RIDE) == (0, 2, 4, 6, 8, 10, 12, 14)
    assert slots(part, 0, OPEN_HAT) == slots(part, 0, CLOSED_HAT) == ()


def test_sixteenth_hats_that_are_the_feel_stay_closed_even_at_the_climax() -> None:
    parsed = parsed_from("DRM H:xxxxxxxxxxxxxxxx\n", a_section(bars=1, dyn=5, feel=Feel.STRAIGHT16))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, RIDE, Feel.STRAIGHT16) == ()
    assert len(slots(part, 0, CLOSED_HAT, Feel.STRAIGHT16)) == 16


def test_a_chorus_crashes_every_phrase_and_a_verse_only_its_first_bar() -> None:
    line = "DRM K:x.......x....... S:....x.......x... H:x.x.x.x.x.x.x.x.\n"
    chorus = realise(parsed_from(line, a_section(bars=8, dyn=4)), 7).part(Instrument.DRUMS)
    verse = realise(parsed_from(line, a_section(bars=8, dyn=2)), 7).part(Instrument.DRUMS)
    assert [bar for bar in range(8) if slots(chorus, bar, CRASH)] == [0, 4]
    assert [bar for bar in range(8) if slots(verse, bar, CRASH)] == [0]


def test_a_swung_hat_is_left_alone_however_loud_the_section() -> None:
    """shuffle stays at eighths even at dyn=5 — sixteenths there end the shuffle.

    The rule that broke on this: `dyn >= 4` is right for straight8 and wrong for every
    other feel. The threshold belongs to `groove_for`, which already knows it.
    """
    parsed = parsed_from("DRM H:x.x.x.x.x.x.x.x.\n", a_section(bars=1, dyn=5, feel=Feel.SHUFFLE))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, RIDE, Feel.SHUFFLE) == (0, 2, 4, 6, 8, 10, 12, 14)


def test_a_quiet_section_keeps_the_hat_the_model_wrote() -> None:
    parsed = parsed_from("DRM H:x.x.x.x.x.x.x.x.\n", a_section(bars=1, dyn=2, feel=Feel.STRAIGHT8))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert len(slots(part, 0, CLOSED_HAT)) == 8


def test_the_lift_never_goes_denser_than_the_engine_itself_would() -> None:
    """One doubling at a time. A quarter-note hat under a sixteenth floor becomes eighths."""
    parsed = parsed_from("DRM H:x...x...x...x...\n", a_section(bars=1, dyn=4))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, OPEN_HAT) == (0, 2, 4, 6, 8, 10, 12, 14)


def test_the_lift_keeps_the_attacks_the_model_wrote() -> None:
    """Doubling, not overwriting: every original hit survives, the midpoints are added."""
    parsed = parsed_from("DRM H:x.x.x.x.x.x.x.x.\n", a_section(bars=1, dyn=2, feel=Feel.STRAIGHT16))
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert set(range(0, 16, 2)) <= set(slots(part, 0, CLOSED_HAT, Feel.STRAIGHT16))


def test_the_lift_touches_neither_kick_nor_snare() -> None:
    """The groove is the model's. Only the subdivision is the arrangement's."""
    parsed = parsed_from(
        "DRM K:x...x...x...x... S:....x.......x... H:x.x.x.x.x.x.x.x.\n",
        a_section(bars=1, dyn=5),
    )
    part = realise(parsed, 7).part(Instrument.DRUMS)
    assert slots(part, 0, KICK) == (0, 4, 8, 12)
    assert slots(part, 0, SNARE) == (4, 12)


@pytest.mark.parametrize("feel", list(Feel))
@pytest.mark.parametrize("dyn", [1, 2, 3, 4, 5])
def test_an_engine_section_is_never_lifted(feel: Feel, dyn: int) -> None:
    """The fixed point, stated directly rather than only through the round trip.

    The engine's own hat *is* `groove_for`'s hat, so there is nothing finer to lift it to
    — in every feel and at every dynamic. If this ever fails, the composition has started
    disagreeing with the music a human approved by ear in Phase 2.
    """
    section = a_section(bars=1, dyn=dyn, feel=feel)
    engine_hat = groove_for(feel, dyn, section.bpm)
    parsed = parsed_from(f"DRM H:{render_grid(engine_hat.hat)}\n", section)
    part = realise(parsed, 7).part(Instrument.DRUMS)
    hats = {
        slot for cymbal in (CLOSED_HAT, OPEN_HAT, RIDE) for slot in slots(part, 0, cymbal, feel)
    }
    assert tuple(sorted(hats)) == attacks_of(engine_hat.hat)


# ---------------------------------------------------------------------------- ghost notes


def ghost_slots(part: Part, bar: int) -> tuple[int, ...]:
    return tuple(
        round((note.start_beats - bar * 4) * 4)
        for note in part.notes
        if note.pitch == SNARE
        and note.velocity == SNARE_GHOST
        and bar * 4 <= note.start_beats < bar * 4 + 4
    )


def test_a_take_with_a_backbeat_gets_ghost_notes_between_its_strokes() -> None:
    line = "DRM K:x.......x....... S:....x.......x... H:x.x.x.x.x.x.x.x.\n"
    part = realise(parsed_from(line, a_section(bars=4, dyn=2)), 7).part(Instrument.DRUMS)
    assert ghost_slots(part, 0) == (7, 9)
    assert ghost_slots(part, 3) == (), "the fill's bar is the fill's"


def test_a_ghost_never_lands_where_the_take_already_strikes() -> None:
    line = "DRM K:x........x...... S:....x..x....x...\n"
    part = realise(parsed_from(line, a_section(bars=2, dyn=3)), 7).part(Instrument.DRUMS)
    assert ghost_slots(part, 0) == ()


def test_a_bar_the_snare_sits_out_and_an_intro_stay_bare() -> None:
    kick_only = "DRM K:x.......x.......\n"
    part = realise(parsed_from(kick_only, a_section(bars=2, dyn=3)), 7).part(Instrument.DRUMS)
    assert ghost_slots(part, 0) == ()
    line = "DRM K:x.......x....... S:....x.......x...\n"
    intro = realise(parsed_from(line, a_section(bars=2, dyn=1)), 7).part(Instrument.DRUMS)
    assert ghost_slots(intro, 0) == ()


def test_ghost_notes_move_no_other_note_of_the_take() -> None:
    """They are added after the humaniser and draw nothing from the seed."""
    line = "DRM K:x.......x....... S:....x.......x... H:x.x.x.x.x.x.x.x.\n"
    part = realise(parsed_from(line, a_section(bars=4, dyn=2)), 7).part(Instrument.DRUMS)
    full = [
        note for note in part.notes if not (note.pitch == SNARE and note.velocity == SNARE_GHOST)
    ]
    assert len(full) + 6 == len(part.notes)
