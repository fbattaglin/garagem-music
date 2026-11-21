"""The drummer: a groove from the table, a fill at the end, a crash at the start.

A verse keeps the hat closed; a chorus opens it on the eighths and crashes every phrase
(`groove.hat_for`, `groove.crash_on`, ADR-028). That one change is most of the difference
between an indie verse and an arena chorus, and it is a lookup, like everything else here.

Everything this engine decides comes from three fields of the briefing — `feel` picks
the pattern's shape, `dyn` its density, `tension` how hard the last bar pushes into the
next section. Nothing else, and no randomness beyond the humaniser, so the same briefing
and the same seed produce the same bar for the same reason every time.

**The crash is on bar 1, not after the fill.** A section ends with a fill and the next
one opens with a crash, so from inside a single section the crash belongs at the top.
Writing it the other way round would put a cymbal in a clip that has already been
written and fired (ADR-001), which is the one thing the scheduler cannot do.

The engine does not call the validator. Producing valid music is its job; checking is a
separate concern that has to be able to disagree with it.
"""

from __future__ import annotations

from collections.abc import Sequence
from random import Random

from garagem.domain import (
    BEATS_PER_BAR,
    SIXTEENTHS_PER_BAR,
    Instrument,
    Note,
    Part,
    Section,
    beats_of,
)
from garagem.engines.groove import (
    crash_on,
    fill_drum,
    fill_for,
    fill_weight,
    ghosts_for,
    groove_for,
    hat_for,
)
from garagem.engines.humanise import humanise, separate
from garagem.theory.percussion import CRASH, KICK, SNARE, SNARE_GHOST, TOMS
from garagem.theory.validator import grid_slots, nearest_slot

# A hit lasts long enough to be a hit and no longer: a drum's sound is its decay, not its
# note length, and a long MIDI note on a sampled kit changes nothing but the display.
HIT_BEATS = 0.125

BASE_VELOCITY = 46
DYN_VELOCITY = 13
DOWNBEAT_ACCENT = 12
HAT_DROP = 18

# Where one of these already is, a ghost note is not.
STRUCK = frozenset({KICK, SNARE, *TOMS})


def play(section: Section, rng: Random) -> Part:
    """One drum part for the whole section."""
    notes: list[Note] = []
    velocity = BASE_VELOCITY + DYN_VELOCITY * section.dyn
    groove = groove_for(section.feel, section.dyn, section.bpm)
    last_bar = section.bars - 1

    for bar in range(section.bars):
        offset = bar * SIXTEENTHS_PER_BAR
        filling = bar == last_bar and section.bars > 1

        for slot in range(SIXTEENTHS_PER_BAR):
            at = beats_of(offset + slot, section.feel)
            if groove.kick[slot]:
                notes.append(_hit(KICK, at, velocity, slot))
            if filling:
                if fill_for(section.tension)[slot]:
                    drum = fill_drum(section.tension, slot)
                    notes.append(_hit(drum, at, velocity + fill_weight(drum), slot))
                continue
            if groove.snare[slot]:
                notes.append(_hit(SNARE, at, velocity, slot))
            if groove.hat[slot]:
                hat = hat_for(section.feel, section.dyn, slot, hand_of(section))
                notes.append(_hit(hat, at, velocity - HAT_DROP, slot))

        if crash_on(section.dyn, bar):
            notes.append(_hit(CRASH, beats_of(offset, section.feel), velocity, 0))

    played = humanise(sorted(notes, key=_when), rng, feel=section.feel)
    return Part(instrument=Instrument.DRUMS, notes=separate(ghosted(played, section)))


def hand_of(section: Section) -> str:
    """Which cymbal the style's drummer keeps time on (`groove.hat_for`); "" for the band's."""
    return "" if section.players is None else section.players.hat


def ghosted(notes: Sequence[Note], section: Section) -> tuple[Note, ...]:
    """`notes` with the left hand's ghost notes between the backbeats (ADR-031 stage E).

    Added after the humaniser and drawing nothing from the section's `Random`, as the second
    guitar is: no other note of the song moves because these exist. Shared with
    `dsl/realise.py`, so a songwriter's take is ghosted like the floor's.

    Only in a bar that has a backbeat to play between: a bar the snare sits out stays empty,
    and so does the bar of the fill. A slot the hands or the kick are already on is left
    alone; a ghost under a kick is a flam nobody asked for.
    """
    if section.players is not None and not section.players.ghosts:
        return tuple(sorted(notes, key=_when))
    pattern = ghosts_for(section.feel, section.dyn)
    slots = grid_slots(section)
    busy = {nearest_slot(slots, note.start_beats) for note in notes if note.pitch in STRUCK}
    backbeats = {
        int(note.start_beats // BEATS_PER_BAR)
        for note in notes
        if note.pitch == SNARE and note.velocity > SNARE_GHOST
    }
    if section.bars > 1:
        backbeats.discard(section.bars - 1)
    ghosts = [
        Note(pitch=SNARE, start_beats=at, duration_beats=HIT_BEATS, velocity=SNARE_GHOST)
        for bar in sorted(backbeats)
        for slot in range(SIXTEENTHS_PER_BAR)
        if pattern[slot]
        and nearest_slot(slots, at := beats_of(bar * SIXTEENTHS_PER_BAR + slot, section.feel))
        not in busy
    ]
    return tuple(sorted((*notes, *ghosts), key=_when))


def _hit(pitch: int, at: float, velocity: int, slot: int) -> Note:
    """Downbeats are accented. A bar where every hit is equal is a machine."""
    accented = velocity + (DOWNBEAT_ACCENT if slot % 4 == 0 else 0)
    return Note(
        pitch=pitch,
        start_beats=at,
        duration_beats=HIT_BEATS,
        velocity=min(127, max(1, accented)),
    )


def _when(note: Note) -> tuple[float, int]:
    return note.start_beats, note.pitch
