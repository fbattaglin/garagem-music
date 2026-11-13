"""How one section hands over to the next: a fill, a build, a stop, or the last chord.

ADR-000 §7 asks Phase 4 for *"a dynamics curve and transitions between sections (fills,
breaks, builds)"*. ADR-017 made that composition rather than generation; ADR-020 says why
it lives here, over a finished score, rather than inside the generators.

**Four endings, and the first is what the band already plays.**

- `FILL` — the last bar is `fill_for(tension)` on the snare, which the engines and the
  realiser already do. **What this adds is the bar before it** (ADR-027): the snare leans into
  the fill on the last beat and the hats stop for that beat, so the fill is heard coming rather
  than arriving. That is `phase-5-findings.md` §10's open question answered in the one place it
  is answerable — *"whether it should grow out of the bar before it"* — because a section is
  written whole. The pad's fill cue cannot have it: a cue costs a fire and never a write
  (ADR-022), so its variant exists for every bar and there is no bar known to come before.
- `BUILD` — into a bigger section. The snare rolls over the last bars, quarters to eighths
  to sixteenths, with the hats out; the whole band dips and swells; and everyone but the
  drummer lets go of the final beat, so the roll is alone before the crash.
- `STOP` — the band hits the downbeat of the last bar together and cuts. The drummer alone
  picks up into the next section on the last beat.
- `FINAL` — the song ends: one hit on the downbeat of the last bar, left to ring.

**It takes notes away, moves velocities, lengthens a hit, and adds drums. It never invents
a pitch.** Which chord rings at a stop is the groove's, and the chart is the briefing's. That
is what lets one composition sit over a model's section and over the floor without becoming
a third source of harmony, and it keeps most validator rules true by construction: no pitch
moves, so nothing leaves its range; no kick is added, so no beater is asked to return
faster than it can; a note on a downbeat is never removed, so a root under a chord change
stays under it.

**What is not true by construction is checked by whoever applies it.** Removing notes can
raise a part's share of chromatic notes, and a model's section is only as valid as its
repair left it. The scheduler validates what this returns, and plays the section as it was
generated if composing it broke a rule.

Pure and seeded like every engine: added drum hits are humanised from the score's own seed.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from enum import StrEnum
from random import Random
from typing import Final

from garagem.domain import (
    BEATS_PER_BAR,
    SIXTEENTHS_PER_BAR,
    Grid,
    Instrument,
    Note,
    Part,
    Section,
    SectionScore,
    beats_of,
    parse_grid,
)
from garagem.engines.arranger import BRIDGE, CHORUS, PRECHORUS, SOLO, VERSE
from garagem.engines.groove import fill_for
from garagem.engines.humanise import MIN_DURATION_BEATS, RELEASE_BEATS, humanise, separate
from garagem.theory.percussion import CRASH, GHOST_VELOCITY, KICK, SNARE, TIMEKEEPERS
from garagem.theory.validator import grid_slots


class Ending(StrEnum):
    """How a section hands over to the one after it."""

    FILL = "fill"
    BUILD = "build"
    STOP = "stop"
    FINAL = "final"


# Where two kinds of section meet. Anything not listed ends on a fill. Data rather than
# logic, like `arranger.TRANSITIONS`, so it can be argued with by ear.
ENDINGS: Final[dict[tuple[str, str], Ending]] = {
    # The move a rock chorus is announced with.
    (VERSE, CHORUS): Ending.BUILD,
    # A bridge exists to set up a chorus, and a stop is the bluntest way to say it is here.
    (BRIDGE, CHORUS): Ending.STOP,
    # A solo hands the song back, and it hands it back rising: the roll under the last bars
    # is the band coming up under the soloist's last phrase. The stop is still saved for the
    # last chorus, whatever came before it — `endings_for` sees to that.
    (SOLO, CHORUS): Ending.BUILD,
    # What a pre-chorus is for. A break is not listed: it comes before the last chorus,
    # which `endings_for` reaches with a stop.
    (PRECHORUS, CHORUS): Ending.BUILD,
}

# Two bars of an eight-bar section swell, and one of anything shorter: a two-bar build in a
# four-bar intro would be half of it.
LONG_BUILD_BARS: Final = 2
LONG_BUILD_MIN_BARS: Final = 8

# The snare roll, last bar last. A one-bar build plays only the last row.
ROLL: Final[tuple[Grid, ...]] = (
    parse_grid("x...x...x.x.x.x."),
    parse_grid("x.x.x.x.xxxxxxxx"),
)
# Off the beat a roll is quieter, which is what makes it a roll and not a buzz.
ROLL_OFFBEAT_DROP: Final = 12

# The build starts a little under the groove and ends above it. Starting under is what
# makes the rise heard as a rise rather than as a section that got louder.
SWELL_FROM: Final = 0.8
SWELL_TO: Final = 1.15

# A hit left ringing at a stop: long enough to be a chord, short enough to leave a silence
# before the pickup.
STOP_RING_BEATS: Final = 1.5

# How long the song's last chord goes on ringing after its section is over. Without it the
# chord rings to the section's last beat and the transport stops on that beat, so it is cut
# instead of decaying: Fabiano heard that as *"o fim é meio brusco"* on 2026-09-17
# (`phase-5-findings.md` §10). One bar is what a band does with the last chord of a song —
# nobody mutes it on the beat.
FINAL_TAIL_BARS: Final = 1

# The last beat of a bar, in sixteenths. Where a pickup lives and what a build lets go of.
LAST_BEAT_SLOT: Final = 12

# How the bar before a fill leans into it: the offbeat eighths the snare adds on its last beat.
#
# **Offbeats only, and never a downbeat**, which is what keeps this module's promises true by
# construction here too: nothing the groove plays on a beat is taken away, no kick is added or
# moved, so kick spacing and the root under a chord change cannot break.
#
# Two entries rather than five, indexed by tension the way `FILLS` is, because a fill a quiet
# section plays quietly should be announced quietly: one stroke under `PICKUP_TENSION`, two
# over it. `FILLS` has five because a fill is the event; this is only the run-up to it.
PICKUP_SLOTS: Final[tuple[tuple[int, ...], ...]] = ((14,), (10, 14))
PICKUP_TENSION: Final = 0.5

# The run-up sits under the fill it leads into, because that is what makes it a run-up. Deeper
# than `ROLL_OFFBEAT_DROP`: a roll's offbeats are inside the event, and these are before it.
PICKUP_DROP: Final = 18

# Sixteenths in a beat. The hats stop for the beat the snare leans in on — the gesture the
# fill bar makes anyway, a beat early.
SIXTEENTHS_PER_BEAT: Final = SIXTEENTHS_PER_BAR // 4

# What a stop keeps of the drums on its downbeat. Hats are the groove, not the hit.
HIT_VOICES: Final[frozenset[int]] = frozenset({KICK, SNARE, CRASH})

HIT_BEATS: Final = 0.125
# Only reached by a part with no notes at all, where the velocity is moot.
DEFAULT_VELOCITY: Final = 100
TOP_VELOCITY: Final = 127


def endings_for(form: Sequence[Section]) -> tuple[Ending, ...]:
    """One ending per section of a song, in play order.

    The last section ends the song. **The step into the last chorus is a stop, whatever the
    table says**, when there is more than one chorus: a song that builds into every chorus
    the same way needs the last one to arrive differently, and saving the stop for it is
    part of what makes it the peak. `arranger.with_climax` lifts that same chorus.
    """
    choruses = [index for index, section in enumerate(form) if section.name == CHORUS]
    last_chorus = choruses[-1] if len(choruses) > 1 else None
    endings: list[Ending] = []
    for index, section in enumerate(form):
        if index == len(form) - 1:
            endings.append(Ending.FINAL)
        elif index + 1 == last_chorus:
            endings.append(Ending.STOP)
        else:
            endings.append(ENDINGS.get((section.name, form[index + 1].name), Ending.FILL))
    return tuple(endings)


def tail_bars(ending: Ending) -> int:
    """Bars of silence this ending rings into, past its own section's last bar.

    The clip has to be that much longer than the section or the ring has nowhere to go, and
    the scheduler has to wait that much longer before the song is over. Both read it here.
    """
    return FINAL_TAIL_BARS if ending is Ending.FINAL else 0


def compose(score: SectionScore, ending: Ending, *, into: Section | None = None) -> SectionScore:
    """`score` with `ending` composed over its last bars. A fill returns `score` itself.

    `into` is the section that follows, and only a stop's pickup reads it: the drummer picks
    up with the last beat of the fill the *next* section's tension calls for. A one-bar
    section comes back unchanged, for the engines' reason — its last bar is also its first.
    """
    section = score.section
    if section.bars < 2:
        return score
    slots = grid_slots(section)
    rng = Random(score.seed)
    parts = tuple(
        part.model_copy(update={"notes": separate(_ended(part, ending, section, into, slots, rng))})
        for part in score.parts
    )
    return score.model_copy(update={"parts": parts})


def _ended(
    part: Part,
    ending: Ending,
    section: Section,
    into: Section | None,
    slots: tuple[float, ...],
    rng: Random,
) -> list[Note]:
    if ending is Ending.FILL:
        return _announced(part, section, slots, rng)
    if ending is Ending.BUILD:
        return _build(part, section, slots, rng)
    final = ending is Ending.FINAL
    return _hit(part, section, slots, rng, final=final, into=None if final else into)


# ---------------------------------------------------------------------------------- fill


def _announced(part: Part, section: Section, slots: tuple[float, ...], rng: Random) -> list[Note]:
    """The fill the engines wrote, with the bar before it leaning into it. Drums only.

    The other four players are untouched: what was heard as bolted on is a drum fill, and a
    band that all lifted off together would be a break rather than an announcement.
    """
    if part.instrument is not Instrument.DRUMS:
        return list(part.notes)

    beat = (section.bars - 2) * SIXTEENTHS_PER_BAR + LAST_BEAT_SLOT
    kept = [
        note
        for note in part.notes
        if note.pitch not in TIMEKEEPERS
        or not beat <= slot_of(slots, note) < beat + SIXTEENTHS_PER_BEAT
    ]
    velocity = max(1, reference_velocity(part, SNARE) - PICKUP_DROP)
    leaning = [
        drum_hit(
            SNARE,
            beats_of((section.bars - 2) * SIXTEENTHS_PER_BAR + slot, section.feel),
            velocity,
        )
        for slot in PICKUP_SLOTS[section.tension >= PICKUP_TENSION]
    ]
    return kept + list(humanise(leaning, rng, feel=section.feel))


# --------------------------------------------------------------------------------- build


def _build(part: Part, section: Section, slots: tuple[float, ...], rng: Random) -> list[Note]:
    bars = LONG_BUILD_BARS if section.bars >= LONG_BUILD_MIN_BARS else 1
    first = section.bars - bars
    start = first * BEATS_PER_BAR
    end = section.total_beats()

    if part.instrument is Instrument.DRUMS:
        kept = [
            note
            for note in part.notes
            if _bar(slots, note) < first or (note.pitch != SNARE and note.pitch not in TIMEKEEPERS)
        ]
        notes = kept + list(humanise(_roll(part, section, first), rng, feel=section.feel))
    else:
        notes = _let_go_of_the_last_beat(part, section, slots)
    return [_swelled(note, start, end) for note in notes]


def _roll(part: Part, section: Section, first: int) -> list[Note]:
    velocity = reference_velocity(part, SNARE)
    rows = ROLL[len(ROLL) - (section.bars - first) :]
    return [
        Note(
            pitch=SNARE,
            start_beats=beats_of(bar * SIXTEENTHS_PER_BAR + slot, section.feel),
            duration_beats=HIT_BEATS,
            velocity=max(1, velocity - (0 if slot % 4 == 0 else ROLL_OFFBEAT_DROP)),
        )
        for bar, row in zip(range(first, section.bars), rows, strict=True)
        for slot, attack in enumerate(row)
        if attack
    ]


def _let_go_of_the_last_beat(part: Part, section: Section, slots: tuple[float, ...]) -> list[Note]:
    """Nothing starts on the final beat, and nothing still sounding reaches into it."""
    last_beat = (section.bars - 1) * SIXTEENTHS_PER_BAR + LAST_BEAT_SLOT
    cut = beats_of(last_beat, section.feel) - RELEASE_BEATS
    notes: list[Note] = []
    for note in part.notes:
        if slot_of(slots, note) >= last_beat:
            continue
        notes.append(_ending_by(note, cut))
    return notes


def _swelled(note: Note, start: float, end: float) -> Note:
    """Dip, then rise, across the build. Ghost strokes stay ghosts.

    A ghost lifted past `GHOST_VELOCITY` would become a full stroke the kick-spacing rule
    counts, which is the one way a velocity change could make a legal part illegal.
    """
    if note.start_beats < start or note.velocity < GHOST_VELOCITY:
        return note
    progress = min(1.0, (note.start_beats - start) / (end - start))
    factor = SWELL_FROM + (SWELL_TO - SWELL_FROM) * progress
    velocity = min(TOP_VELOCITY, max(1, round(note.velocity * factor)))
    return note.model_copy(update={"velocity": velocity})


# ----------------------------------------------------------------------------- stop, final


def _hit(
    part: Part,
    section: Section,
    slots: tuple[float, ...],
    rng: Random,
    *,
    final: bool,
    into: Section | None,
) -> list[Note]:
    """The downbeat of the last bar, and nothing after it but a pickup if there is one.

    `final` is the song's last chord: every pitched note on the downbeat rings to the end
    of the section and on through `FINAL_TAIL_BARS` past it. A stop rings for
    `STOP_RING_BEATS` and leaves a silence, and picks up only when there is a section to pick
    up into.
    """
    last = section.bars - 1
    downbeat_slot = last * SIXTEENTHS_PER_BAR
    downbeat = last * BEATS_PER_BAR
    before = [note for note in part.notes if slot_of(slots, note) < downbeat_slot]
    on = [note for note in part.notes if slot_of(slots, note) == downbeat_slot]

    if part.instrument is Instrument.DRUMS:
        hit = [note for note in on if note.pitch in HIT_VOICES]
        added: list[Note] = []
        if not any(note.pitch == CRASH for note in hit):
            added.append(drum_hit(CRASH, downbeat, reference_velocity(part, CRASH)))
        if into is not None:
            pickup = fill_for(into.tension)
            velocity = reference_velocity(part, SNARE)
            added.extend(
                drum_hit(SNARE, beats_of(downbeat_slot + slot, section.feel), velocity)
                for slot in range(LAST_BEAT_SLOT, SIXTEENTHS_PER_BAR)
                if pickup[slot]
            )
        return before + hit + list(humanise(added, rng, feel=section.feel))

    end = section.total_beats() + (FINAL_TAIL_BARS * BEATS_PER_BAR if final else 0.0)
    ringing = [
        note.model_copy(
            update={
                "duration_beats": max(
                    MIN_DURATION_BEATS,
                    end - note.start_beats - RELEASE_BEATS if final else STOP_RING_BEATS,
                )
            }
        )
        for note in on
    ]
    return [_ending_by(note, downbeat - RELEASE_BEATS) for note in before] + ringing


# -------------------------------------------------------------------------------- helpers


def slot_of(slots: tuple[float, ...], note: Note) -> int:
    """Which sixteenth of the section a note belongs to, humanisation undone."""
    index = bisect_left(slots, note.start_beats)
    if index == 0:
        return 0
    if index == len(slots):
        return len(slots) - 1
    below, above = slots[index - 1], slots[index]
    return index - 1 if note.start_beats - below <= above - note.start_beats else index


def _bar(slots: tuple[float, ...], note: Note) -> int:
    return slot_of(slots, note) // SIXTEENTHS_PER_BAR


def _ending_by(note: Note, cut: float) -> Note:
    """`note`, shortened so it has stopped sounding by `cut`. Untouched if it already has."""
    if note.start_beats + note.duration_beats <= cut:
        return note
    return note.model_copy(
        update={"duration_beats": max(MIN_DURATION_BEATS, cut - note.start_beats)}
    )


def reference_velocity(part: Part, pitch: int) -> int:
    """How hard this drummer already hits `pitch`, or anything, in this section."""
    same = [note.velocity for note in part.notes if note.pitch == pitch]
    if same:
        return max(same)
    return max((note.velocity for note in part.notes), default=DEFAULT_VELOCITY)


def drum_hit(pitch: int, at: float, velocity: int) -> Note:
    return Note(pitch=pitch, start_beats=at, duration_beats=HIT_BEATS, velocity=velocity)
