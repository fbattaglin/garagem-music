"""The rhythmic vocabulary, as a table somebody can read and argue with.

Every pattern here is written as the DSL writes it — sixteen characters, `x` and `.` —
so what the engine plays and what a model would be asked to write are the same notation.
That is deliberate: when Phase 3 arrives, the deterministic floor and the generated
material are comparable by eye.

There is no cleverness in this file on purpose. A groove generator that derives patterns
from parameters produces music nobody chose and nobody can fix; a table produces music
someone can point at and say "that snare is wrong". Density comes from `dyn`, placement
from `feel`, and both are lookups.

`dyn` runs 1..5 and indexes straight into each feel's tuple. Rising `dyn` adds
subdivision, not volume: velocity is the humaniser's business and the arrangement's.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import Final

from garagem.domain import SIXTEENTHS_PER_BAR, SIXTEENTHS_PER_BEAT, Feel, Grid, parse_grid
from garagem.engines.humanise import MAX_TIMING_BEATS
from garagem.theory.percussion import (
    CLOSED_HAT,
    MIN_KICK_INTERVAL_MS,
    OPEN_HAT,
    RIDE,
    SNARE,
    TOM_FLOOR,
    TOM_HIGH,
    TOM_LOW,
    TOM_MID,
    TOMS,
)


@dataclass(frozen=True, slots=True)
class Groove:
    """One bar of drums: what each voice plays, and a name to argue with it by."""

    name: str
    kick: Grid
    snare: Grid
    hat: Grid


def _groove(name: str, kick: str, snare: str, hat: str) -> Groove:
    return Groove(name=name, kick=parse_grid(kick), snare=parse_grid(snare), hat=parse_grid(hat))


# Indexed by `dyn` - 1. Read down a column and the arrangement gets busier; read across
# and the feel changes where the same energy lands.
GROOVES: Final[dict[Feel, tuple[Groove, ...]]] = {
    Feel.STRAIGHT8: (
        # Quarter-note hats and a bare backbeat: the verse of a song that has somewhere
        # to go.
        _groove("eighths, held back", "x.......x.......", "....x.......x...", "x...x...x...x..."),
        _groove("eighths", "x.......x.......", "....x.......x...", "x.x.x.x.x.x.x.x."),
        _groove("eighths, pushed", "x.....x.x.......", "....x.......x...", "x.x.x.x.x.x.x.x."),
        # A chorus opens the hat on the eighths rather than closing it on the sixteenths:
        # sixteenth hats are a disco drummer's chorus, and a rock chorus is a wash (ADR-028,
        # `hat_for`).
        _groove("driving", "x.....x.x.....x.", "....x.......x...", "x.x.x.x.x.x.x.x."),
        _groove("flat out", "x..x..x.x..x..x.", "....x.......x...", "x.x.x.x.x.x.x.x."),
    ),
    Feel.STRAIGHT16: (
        _groove("sixteenths, sparse", "x.......x.......", "....x.......x...", "x.x.x.x.x.x.x.x."),
        _groove("sixteenths", "x......x........", "....x.......x...", "xxxxxxxxxxxxxxxx"),
        _groove(
            "sixteenths, syncopated", "x......x..x.....", "....x.......x...", "xxxxxxxxxxxxxxxx"
        ),
        _groove("sixteenths, driving", "x..x...x..x...x.", "....x.......x...", "xxxxxxxxxxxxxxxx"),
        _groove("sixteenths, flat out", "x.xx..x.x.xx..x.", "....x...x...x..x", "xxxxxxxxxxxxxxxx"),
    ),
    Feel.SHUFFLE: (
        # Hats on the eighths only: under a shuffle those eighths are already swung, so
        # the feel comes from `beats_of` rather than from a different pattern. What the other
        # three players do with those eighths is what stops the feel being a machine, and it
        # is their own tables' business (ADR-026): the bass takes the beats, the guitar the
        # swung offbeats and the keys the backbeat.
        _groove("shuffle, brushed", "x.......x.......", "....x.......x...", "x...x...x...x..."),
        _groove("shuffle", "x.......x.......", "....x.......x...", "x.x.x.x.x.x.x.x."),
        _groove("shuffle, pushed", "x.....x.x.......", "....x.......x...", "x.x.x.x.x.x.x.x."),
        _groove("shuffle, hard", "x.....x.x.....x.", "....x.......x...", "x.x.x.x.x.x.x.x."),
        # The kick stays on the swung eighths. It used to push three-by-three
        # (`x..x..x.x..x..x.`), which put two attacks a bar *between* them — the same figure
        # the model wrote on its hat and that straightening exists to remove
        # (`phase-5-findings.md` §2). Nobody is known to have heard it, and it is the one
        # place the floor contradicted its own shuffle.
        _groove("shuffle, flat out", "x.x...x.x.x...x.", "....x.......x...", "x.x.x.x.x.x.x.x."),
    ),
    Feel.HALFTIME: (
        # One backbeat instead of two, on beat 3. Everything sounds half as fast without
        # anything changing tempo — which is the whole trick.
        _groove("halftime, empty", "x...............", "........x.......", "x...x...x...x..."),
        _groove("halftime", "x.....x.........", "........x.......", "x...x...x...x..."),
        _groove("halftime, pushed", "x.....x.....x...", "........x.......", "x.x.x.x.x.x.x.x."),
        _groove("halftime, heavy", "x.....x.x...x...", "........x.......", "x.x.x.x.x.x.x.x."),
        _groove("halftime, flat out", "x..x..x.x...x..x", "........x.......", "x.x.x.x.x.x.x.x."),
    ),
}

# The last bar of a section. Ordered by density, so `tension` indexes into them: a fill
# is how a band says the next thing is coming, and a quiet section says it quietly.
#
# Written as what the hands hit (ADR-031 stage E): `s` the snare, then `h`, `m`, `l`, `f` down
# the toms to the floor. A quiet fill is a snare or two. From the third one up it ends by
# coming down the toms, which is the difference between a fill and a snare roll: until
# Phase 10 every one of these was all snare, and the kit's four toms were only ever heard
# from the fill pad.
FILL_HANDS: Final[tuple[str, ...]] = (
    "............s...",
    "............s.s.",
    "........s.s.h.l.",
    # Broken rather than rolled, and ending on the floor tom twice: the first versions ran
    # straight down in sixteenths and were heard as a real drummer who "um pouco mais pesada
    # e quebrada seriam mais cool" (2026-11-12). The gaps are the breaks.
    "........s.sh.lff",
    "....s.sh.hm.mlff",
)
# How much harder a tom in a fill is struck than the groove around it. The other half of
# "mais pesada": a fill at the groove's velocity is the groove on other drums.
FILL_WEIGHT: Final = 10
HAND_PITCHES: Final[dict[str, int]] = {
    "s": SNARE,
    "h": TOM_HIGH,
    "m": TOM_MID,
    "l": TOM_LOW,
    "f": TOM_FLOOR,
}
FILLS: Final[tuple[Grid, ...]] = tuple(
    parse_grid("".join("." if hand == "." else "x" for hand in hands)) for hands in FILL_HANDS
)


# From here a chorus is an arena chorus: the hat opens and a crash marks every phrase
# (ADR-028). Below it a verse keeps the closed hat, which is the indie half of the sound.
OPEN_HAT_DYN: Final = 4
PHRASE_BARS: Final = 4

# The feel whose sixteenth hats are its identity. Opening them would turn a funk hat into a
# cymbal wash, so it keeps the closed hat at every dynamic.
CLOSED_FEELS: Final[frozenset[Feel]] = frozenset({Feel.STRAIGHT16})

# Where the left hand drops a ghost note between the backbeats (ADR-031 stage E). Under a
# shuffle they sit on the swung eighths, and in halftime where the backbeat would have been.
GHOSTS: Final[dict[Feel, Grid]] = {
    Feel.STRAIGHT8: parse_grid(".......x.x......"),
    Feel.STRAIGHT16: parse_grid(".......x.x......"),
    Feel.SHUFFLE: parse_grid("......x...x....."),
    Feel.HALFTIME: parse_grid("....x.......x..."),
}
# An intro's bare backbeat stays bare.
GHOST_DYN: Final = 2
NO_GHOSTS: Final[Grid] = parse_grid("................")

# The climax, the one section a song lifts above its choruses (`arranger`): the right hand
# leaves the hat for the ride (ADR-031 stage E). Every chorus used to be the same open hat,
# so the last one had nothing left to add but volume.
RIDE_DYN: Final = 5


def hat_for(feel: Feel, dyn: int, slot: int, hand: str = "") -> int:
    """Which cymbal a hat attack is: open on a chorus's eighths, the ride at the climax, closed
    everywhere else.

    Shared by the floor and by `dsl/realise.py`, because the notation's `H` is "the hat" and
    the arrangement decides which one. A model's sixteenth hat in a chorus opens on the
    eighths and stays closed between them, which is what a drummer's foot does.
    """
    if hand == "closed":
        # A style whose drummer never opens the hat (ADR-032): verse and chorus alike.
        return CLOSED_HAT
    if hand == "ride" and dyn >= OPEN_HAT_DYN:
        return RIDE
    if feel in CLOSED_FEELS:
        return CLOSED_HAT
    if dyn >= RIDE_DYN:
        return RIDE
    return OPEN_HAT if dyn >= OPEN_HAT_DYN and slot % 2 == 0 else CLOSED_HAT


def ghosts_for(feel: Feel, dyn: int) -> Grid:
    """The slots a ghost note falls on in a bar of this feel, none in the quietest section."""
    return GHOSTS[feel] if dyn >= GHOST_DYN else NO_GHOSTS


def crash_on(dyn: int, bar: int) -> bool:
    """A crash opens every section, and every phrase of a chorus.

    Shared with `dsl/realise.py` for the same reason as `hat_for`: the crash is the
    arrangement's, not the take's.
    """
    return bar == 0 or (dyn >= OPEN_HAT_DYN and bar % PHRASE_BARS == 0)


def groove_for(feel: Feel, dyn: int, bpm: float | None = None) -> Groove:
    """The pattern for this feel at this dynamic level. `dyn` is the DSL's 1..5.

    With a `bpm`, the busiest pattern a human could actually play at that tempo: a
    drummer at 240 does not play the sixteenth-note kick they play at 120, because the
    beater cannot return in time (`MIN_KICK_INTERVAL_MS`). Choosing a simpler pattern is
    what a player does; writing the busy one and letting the repairer ghost half of it
    would be the engine leaning on a rule it is supposed to satisfy.
    """
    patterns = GROOVES[feel]
    wanted = min(max(dyn, 1), len(patterns))
    if bpm is None:
        return patterns[wanted - 1]
    for level in range(wanted, 0, -1):
        if _playable(patterns[level - 1], bpm):
            return patterns[level - 1]
    return patterns[0]


def _playable(groove: Groove, bpm: float) -> bool:
    """Whether every gap between kicks survives a beater's return *and* the humaniser.

    The bar loops, so the gap from the last kick back round to the first counts too.

    The margin is the part that is easy to miss and was: two adjacent kicks can be pushed
    in opposite directions by up to `MAX_TIMING_BEATS` each, so a pattern that is legal on
    the grid can be illegal once it is played. At 222 BPM a sixteenth is 67 ms and the
    humaniser can close it to 57 — under the limit, from a pattern that looked fine.
    Found by `tests/property/test_musical_invariants.py`, which is what it is for.
    """
    attacks = [index for index, slot in enumerate(groove.kick) if slot]
    if len(attacks) < 2:
        return True
    gaps = [after - before for before, after in pairwise(attacks)]
    gaps.append(SIXTEENTHS_PER_BAR - attacks[-1] + attacks[0])
    ms_per_beat = 60_000.0 / bpm
    ms_per_sixteenth = ms_per_beat / SIXTEENTHS_PER_BEAT
    margin = 2 * MAX_TIMING_BEATS * ms_per_beat
    return min(gaps) * ms_per_sixteenth >= MIN_KICK_INTERVAL_MS + margin


def fill_for(tension: float) -> Grid:
    """The fill a section with this much tension ends on."""
    return FILLS[_fill_index(tension)]


def fill_drum(tension: float, slot: int) -> int:
    """Which drum that fill strikes on `slot`: the snare, or a tom on the way down.

    Shared with `dsl/realise.py`, like `hat_for`: the fill is the arrangement's, so a
    model's take ends on the same hands as the floor's.
    """
    return HAND_PITCHES.get(FILL_HANDS[_fill_index(tension)][slot], SNARE)


def fill_weight(drum: int) -> int:
    """What a fill adds to a hit's velocity: a tom is leaned into, the snare is not."""
    return FILL_WEIGHT if drum in TOMS else 0


def _fill_index(tension: float) -> int:
    return min(int(tension * len(FILLS)), len(FILLS) - 1)
