"""The guitarist: power chords on the low strings, palm-muted when the section holds back.

Power chords at every dynamic, because that is what rock is: no third, so the same shape sits
over a major and a minor bar, and the harmony comes from the bass and the organ. A chorus gets
bigger by ringing, and by a second guitar joining it (`engines/double.py`), not by adding a
third to the chord. Close triads in a chorus were a keyboard player's idea of "opening up", and
they sat in the same octave as the keys (ADR-028).

**The shape moves along the neck, not between inversions.** `theory.power_chord` puts each root
on the low E or A string, and the hand slides the whole shape from chord to chord. Voice leading
is what a pianist does, and on a power chord it produced fourths.

**A palm mute is a short note and a soft one, not a flag.** Nothing downstream has to interpret
it: the renderer writes a duration and a velocity, Live plays exactly that, and a muted chug is
audibly a muted chug. A boolean would have to be understood by every layer between here and the
audio engine.
"""

from __future__ import annotations

from collections.abc import Iterable
from random import Random
from typing import Final

from garagem.domain import (
    SIXTEENTHS_PER_BAR,
    Feel,
    Instrument,
    Note,
    Part,
    Section,
    beats_of,
)
from garagem.engines.humanise import humanise, separate
from garagem.theory.voicings import power_chord

# Which sixteenths get a strum, per feel. The DSL's own `rhy:` line, chosen rather than
# generated.
RHYTHMS: dict[Feel, str] = {
    Feel.STRAIGHT8: "x.x.x.x.x.x.x.x.",
    Feel.STRAIGHT16: "xx.xxx.xxx.xx.x.",
    # The swung offbeats, and only those: the chop that makes a shuffle swing. The bass has
    # the beats and the hats have both, so the three interlock instead of doubling each other
    # (ADR-026). Under `beats_of` these four attacks are the late half of each beat.
    Feel.SHUFFLE: "..x...x...x...x.",
    Feel.HALFTIME: "x.......x.......",
}

# A style's own figure (ADR-032), by the name its file gives: where the strokes fall, and how
# long each lasts. "" in a style file is the chords above, muted or ringing by dynamic.
CLIPPED_BEATS: Final = 0.25
FIGURES: Final[dict[str, dict[Feel, str]]] = {
    # Short strokes with holes in them, for the bass and the lead to speak in.
    "clipped": {
        Feel.STRAIGHT8: "x.x...x.x.x...x.",
        Feel.STRAIGHT16: "x.xx..x.x.xx..x.",
        Feel.SHUFFLE: "..x...x...x...x.",
        Feel.HALFTIME: "x.....x.x.......",
    },
    # A few strokes a bar, each left to ring into the next: room rather than a wall.
    "ringing": {
        Feel.STRAIGHT8: "x.....x.....x...",
        Feel.STRAIGHT16: "x.....x.....x...",
        Feel.SHUFFLE: "x.....x.......x.",
        Feel.HALFTIME: "x.......x.......",
    },
}

# Below this the section is holding back and the right hand stays on the strings.
MUTED_DYN = 3
MUTED_BEATS = 0.12
RING_BEATS = 0.5
MUTED_DROP = 14

# Up to this long a guitar note is a palm mute, wherever it came from: the floor's chug, a
# model's `palm=on`, a stop's downbeat is not. The serializer reads the notation by the
# same length (`dsl/serialize.PALM_MUTE_BEATS`).
PALM_MUTE_BEATS: Final = 0.2

# From here the chord rings into the next strum instead of stopping on the eighth. That
# sustain is the arena half of the sound in a chorus (ADR-028), and in a half-time chorus it
# is the difference between two stabs a bar and two chords a bar.
SUSTAIN_DYN = 4

BASE_VELOCITY = 48
DYN_VELOCITY = 13
DOWNBEAT_ACCENT = 10


def play(section: Section, rng: Random) -> Part:
    """One guitar part for the whole section."""
    figure = "" if section.players is None else section.players.guitar
    muted = section.dyn < MUTED_DYN and not figure
    velocity = BASE_VELOCITY + DYN_VELOCITY * section.dyn - (MUTED_DROP if muted else 0)
    rhythm = FIGURES[figure][section.feel] if figure else RHYTHMS[section.feel]
    attacks = [slot for slot, mark in enumerate(rhythm) if mark == "x"]

    notes: list[Note] = []
    for bar in range(section.bars):
        shape = power_chord(section.chart.at(bar))
        offset = bar * SIXTEENTHS_PER_BAR

        for slot in attacks:
            at = beats_of(offset + slot, section.feel)
            accent = DOWNBEAT_ACCENT if slot % 4 == 0 else 0
            length = _length(section, attacks, slot, muted=muted, figure=figure)
            for pitch in shape:
                notes.append(
                    Note(
                        pitch=pitch,
                        start_beats=at,
                        duration_beats=length,
                        velocity=min(127, max(1, velocity + accent)),
                    )
                )

    return Part(
        instrument=Instrument.GUITAR, notes=separate(humanise(notes, rng, feel=section.feel))
    )


def _length(
    section: Section, attacks: list[int], slot: int, *, muted: bool, figure: str = ""
) -> float:
    """Muted, ringing for an eighth, or sustained until the next strum."""
    if muted:
        return MUTED_BEATS
    if figure == "clipped":
        return CLIPPED_BEATS
    if section.dyn < SUSTAIN_DYN and figure != "ringing":
        return RING_BEATS
    later = [other for other in attacks if other > slot]
    following = later[0] if later else attacks[0] + SIXTEENTHS_PER_BAR
    return beats_of(following, section.feel) - beats_of(slot, section.feel)


def articulated(notes: Iterable[Note], below: int) -> tuple[Note, ...]:
    """Every palm mute under `below` and every ringing note at or over it.

    For a sampled guitar that picks its articulation by velocity (ADR-028): the
    humaniser moves velocities by up to 12, which carries a loud chug over the split and a
    quiet strum under it, and the sampler would play each as the other. Clamped here, on the
    way out, the split is a contract rather than a likelihood. `below` is the Set's own
    number, declared in `session.toml` beside the instrument it describes.
    """
    return tuple(
        note.model_copy(
            update={
                "velocity": min(note.velocity, below - 1)
                if note.duration_beats <= PALM_MUTE_BEATS
                else max(note.velocity, below)
            }
        )
        for note in notes
    )
