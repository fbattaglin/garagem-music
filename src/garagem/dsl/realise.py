"""Parsed DSL to actual notes, reusing every primitive `theory/` already has.

The DSL gives grids, degrees and voicing names. The scheduler needs `Note`s. This is the
second caller of `degree_to_pitch`, `voice`, `fit_to_range`, `voice_lead` and
`DRUM_VOICES` — the engines were the first, and the fact that both need exactly the same
primitives is the strongest evidence available that `theory/` was cut in the right place.

**This is not a refactoring of the engines and must not become one.** The overlap is
real and the duplication is deliberate: the engines were approved by ear
(`STATUS.md`, Phase 2), and a shared constant is a shared constant — a change made here
for a model's output would silently move music a human already signed off on. Two
callers, one library, no merge.

**The chart is the briefing's, not the model's.** A `CHD` line that disagrees is already
a `section_mismatch` violation (ADR-011); realising against it as well would mean the
scheduler sized a clip from one harmony and wrote another into it.

**The model writes the groove; the arrangement decides where the bars differ.** Measured
across 85 sections and three prompts (`phase-3-findings.md` §11), the model writes one
bar-level line whatever the briefing asks for: zero responses with more than one line,
zero with a crash. So a realised section was a static loop, and the blind A/B that put it
against the engines' arranged eight bars was not comparing grooves — it was comparing
*form*, and form won nine of eleven. Composing the two is what makes that test measure
one variable.

The difference consists of exactly two decisions, both `engines/drums.py`'s and both pure
functions of the briefing: a crash on the first beat of bar 1, and `fill_for(tension)` in
place of the snare and hat of the last. Drums are the whole of it — bass varies with
`tension` but not with bar position, and guitar and keys do neither — so the arrangement
lives in `_drums` and nowhere else. The model keeps its kick, its snare and its hat in
every bar it is asked about.

This is not the merge the paragraph above forbids: `fill_for` is a lookup table that
`engines/groove.py` happens to hold, imported exactly as `humanise` and `separate`
already are. And it is P4 rather than a retreat from it — a variation the model proved it
will not write is a decision we take back, not one we trust it with.

It also closes something latent. `_for_bar` repeats a single line across every bar, so a
model that *did* write `C:x...............` would have put a crash on all eight. The
crash belongs to the arrangement now, and lands once.

Like every engine, this ends with `separate(humanise(...))`. A model's part needs the
release gap exactly as much as a generated one: Live silently truncates a note that
overlaps the next attack of the same pitch, and the write-then-confirm then fails
against a real Set and nowhere else (`phase-2-findings.md` §1).

**Under a shuffle, the swing is ours as well** (`straightened`, ADR-024). `beats_of` swings a
shuffle's eighths for everyone, and the prompt never told the model so: it writes attacks
between the eighths as well, and the system then swings those a second time
(`phase-4-findings.md` §16). On by default since the blind check preferred it in 5 of 5
pairs (`phase-5-findings.md` §3).

**A rule imposed on a take can be lifted, one at a time** (ADR-033). The songwriter is told
to put a fill in the last bar, and it writes one in 159 sections of 161: the fill above
replaces it in all but one. `as_written` names the rules that give way to what was written,
so each can be heard off in a song already composed before anyone decides whose it should be.
The fill was, on 2026-11-22, and the crash on 2026-11-24: both are lifted by default
(`AS_WRITTEN`), so a take ends on its own last bar and crashes where it wrote, a ridden crash
struck lighter after the bar's first. The two decisions above are the written takes' no more.
Next is the bass's length (`Imposed.STACCATO`), which no bass line says.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from enum import StrEnum
from random import Random
from typing import Final

from garagem.domain import (
    SIXTEENTHS_PER_BAR,
    Chord,
    Feel,
    Grid,
    Instrument,
    Note,
    Part,
    Section,
    SectionScore,
    beats_of,
    parse_grid,
)
from garagem.dsl.lines import (
    BarLine,
    BassLine,
    ChordLine,
    DrumLine,
    LeadLine,
    RiffLine,
    rhythm_of,
)
from garagem.dsl.stream import ORDER, ParsedSection
from garagem.engines.arranger import RIFF
from garagem.engines.drums import ghosted, hand_of
from garagem.engines.groove import (
    crash_on,
    fill_drum,
    fill_for,
    fill_weight,
    groove_for,
    hat_for,
)
from garagem.engines.humanise import humanise, separate
from garagem.theory.percussion import CLOSED_HAT, CRASH, GHOST_VELOCITY, KICK, SNARE
from garagem.theory.scales import (
    DEGREES,
    SEMITONES_PER_OCTAVE,
    degree_to_pitch,
    scale_pitch,
)
from garagem.theory.voicings import (
    RANGES,
    Register,
    fit_to_range,
    power_chord,
    voice,
    voice_lead,
)

# Deliberately a second copy of the engines' levels rather than a shared import. See the
# module docstring: sharing them would let a change made for model output move music a
# human already approved.
BASE_VELOCITY: Final = 48
DYN_VELOCITY: Final = 13
DOWNBEAT_ACCENT: Final = 10
ACCENT: Final = 14

HIT_BEATS: Final = 0.125
BASS_BEATS: Final = 0.45
# With `Imposed.STACCATO` lifted, how long before the next note a held one lets go. An
# eighth away, that leaves `BASS_BEATS`, so a line of eighths sounds as it always did and
# only a gap wider than an eighth rings longer.
BASS_RELEASE: Final = 0.05
# How much lighter than the bar's first crash every later one in it is struck: a drummer
# riding the crash leans into the stroke that opens the bar, not the others. Drum Kit
# Designer's crash has velocity layers, so a lighter stroke is a softer sample, not only a
# quieter one. Duo's choruses ride it, 2 to 8 strokes a bar (`phase-12-findings.md` §4).
RIDDEN_CRASH: Final = 30
MUTED_BEATS: Final = 0.12
RING_BEATS: Final = 0.5
# The longest a single note of a guitar riff rings when nothing follows it (ADR-032).
RIFF_BEATS: Final = 1.0
# How far from its slot a humanised note can be and still belong to it.
STOP_MARGIN: Final = 0.03
LEAD_BEATS: Final = 0.5

REGISTERS: Final[dict[str, Register]] = {
    "low": Register.LOW,
    "mid": Register.MID,
    "high": Register.HIGH,
}

DRUM_PITCHES: Final[tuple[tuple[str, int], ...]] = (
    ("kick", KICK),
    ("snare", SNARE),
    ("hat", CLOSED_HAT),
    ("crash", CRASH),
)

# The arrangement's two grids. Written as literals, like `engines/groove.py`'s fills, so
# a bar that stopped being sixteen slots long fails at import rather than in the music.
NO_ATTACKS: Final[Grid] = parse_grid("................")
CRASH_HEAD: Final[Grid] = parse_grid("x...............")


# Above the bass's ceiling, as in `engines/keys.py`: two instruments in one octave is mud.
KEYS_FLOOR: Final = RANGES[Instrument.BASS][1] + 1


class Imposed(StrEnum):
    """A rule the band imposes on what the songwriter wrote, and which can be lifted (ADR-033).

    `FILL`: the last bar's snare becomes `fill_for(tension)` down the toms, and its hat stops.
    `CRASH`: the crash opens the section and every phrase of a loud one (`crash_on`), wherever
    the songwriter put its own.
    `STACCATO`: every bass note stops after `BASS_BEATS`, however far away the next one is. A
    bass line says where each note starts and never how long it lasts; lifted, a note rings
    until the songwriter's next one, or the bar line.
    """

    FILL = "fill"
    CRASH = "crash"
    STACCATO = "staccato"


# Lifted for good, each on a verdict, in every style. The fill on 2026-11-22, heard in
# "Hypnotik Dreams": "as viradas do listen 16 written fill estão melhores. Tem um tom mais
# bluesy e parecem mais naturais de uma rock band." The crash on 2026-11-24, in the same song:
# "eu gostei da agressividade que estes pratos de ataque trazem", too loud, so a ridden
# crash is struck lighter after the bar's first (`RIDDEN_CRASH`).
AS_WRITTEN: Final[frozenset[Imposed]] = frozenset({Imposed.FILL, Imposed.CRASH})


def realise(
    parsed: ParsedSection,
    seed: int,
    *,
    straighten: bool = True,
    as_written: frozenset[Imposed] = AS_WRITTEN,
) -> SectionScore:
    """Everything that arrived, as a playable score. Seeded, pure, and total.

    `straighten` moves a shuffle's in-between attacks onto the eighths first
    (`straightened`), and every other feel is untouched by it. On by default, because every
    model take should get it; `False` is for reading a take exactly as written, which only the
    notation's own round trip and the audition's other side need.

    `as_written` lifts the rules it names (`Imposed`). `AS_WRITTEN` by default, the rules
    lifted for good; empty is every rule imposed, which is how the takes were digested when
    they were baked.

    Takes a seed rather than a `Random` for the same reason `engines.band.play_section`
    does: a `SectionScore` must be able to name what produced it (invariant 7), and a
    generator handed in mid-stream cannot be re-run. One `Random`, created here.

    Instruments that did not arrive are simply absent — the caller fills them from the
    deterministic engine, which is P2 and is already the scheduler's behaviour for a
    section that never arrived at all.
    """
    if straighten:
        parsed = straightened(parsed)
    section = parsed.section
    rng = Random(seed)
    stops = _stops(parsed.lines.get(Instrument.DRUMS, ()), section)
    parts = [
        part
        for instrument in ORDER
        if (
            part := _part(
                instrument,
                parsed.lines.get(instrument, ()),
                section,
                rng,
                straighten,
                stops,
                as_written,
            )
        )
        is not None
    ]
    return SectionScore(section=section, parts=tuple(parts), seed=seed)


def _stops(lines: tuple[BarLine, ...], section: Section) -> tuple[tuple[float, float], ...]:
    """Where the band stops (ADR-032): from a bar's `stop=` slot to the end of that bar."""
    windows = []
    for bar in range(min(section.bars, len(lines))):
        line = lines[bar]
        if isinstance(line, DrumLine) and line.stop is not None:
            offset = bar * SIXTEENTHS_PER_BAR
            windows.append(
                (
                    beats_of(offset + line.stop, section.feel),
                    beats_of(offset + SIXTEENTHS_PER_BAR, section.feel),
                )
            )
    return tuple(windows)


def _stopped(notes: Iterable[Note], stops: tuple[tuple[float, float], ...]) -> tuple[Note, ...]:
    """`notes` with the band's stops kept: nothing struck inside one, nothing ringing into it.

    Run after the humaniser and the ghost notes, so nothing the system adds fills a silence
    the songwriter wrote. A note is inside a stop when its grid slot is, which a humanised
    start can miss by `MAX_TIMING_BEATS` either way: hence the margin, which is far under
    the gap between two slots.
    """
    kept = []
    for note in notes:
        if any(start - STOP_MARGIN <= note.start_beats < end - STOP_MARGIN for start, end in stops):
            continue
        cut = min(
            (start for start, _ in stops if note.start_beats < start),
            default=note.start_beats + note.duration_beats,
        )
        length = min(note.duration_beats, cut - note.start_beats)
        kept.append(note if length == note.duration_beats else _shortened(note, length))
    return tuple(kept)


def _shortened(note: Note, length: float) -> Note:
    return note.model_copy(update={"duration_beats": max(HIT_BEATS / 2, length)})


def _part(
    instrument: Instrument,
    lines: tuple[BarLine, ...],
    section: Section,
    rng: Random,
    straighten: bool = False,
    stops: tuple[tuple[float, float], ...] = (),
    as_written: frozenset[Imposed] = frozenset(),
) -> Part | None:
    if not lines:
        return None
    if instrument is Instrument.DRUMS:
        played = _drums_played(lines, section, rng, straighten, as_written)
        played = ghosted(played, section)
    else:
        if instrument is Instrument.BASS:
            notes = _bass(lines, section, as_written)
        elif instrument is Instrument.LEAD:
            notes = _lead(lines, section)
        else:
            notes = _chordal(instrument, lines, section)
        played = humanise(notes, rng, feel=section.feel)
    if stops:
        played = _stopped(played, stops)
    if section.players is not None and instrument in section.players.sits_out:
        # Not in this style's band (ADR-032), whoever wrote it a part. Realised first all the
        # same, so the humaniser's draws for everybody else are where they would have been.
        return Part(instrument=instrument)
    return Part(instrument=instrument, notes=separate(played))


def _for_bar(lines: tuple[BarLine, ...], bar: int) -> BarLine:
    """One line covers every bar; N lines fill bars positionally and then repeat.

    Both forms are in the wild — a model writes one line for eight bars and
    `dsl/serialize.py` writes eight — and the modulo is what makes them the same rule.
    """
    return lines[bar % len(lines)]


# --------------------------------------------------------------------------------- drums


def _drums_played(
    lines: tuple[BarLine, ...],
    section: Section,
    rng: Random,
    straighten: bool,
    as_written: frozenset[Imposed],
) -> tuple[Note, ...]:
    """The drums, humanised. A lifted rule moves only the notes it wrote (ADR-033).

    The drums are humanised first, two draws a note, so drums with other notes in them would
    move every draw after them: the bass, the guitars and the lead would all land a little
    differently, and a listen meant for the drums would be judging a whole section. So the
    drums with every rule imposed are still drawn for, and the songwriter's are humanised from
    a copy of the generator as it stood. Up to the first note a lifted rule changes, the notes
    are the same in the same order, so they come out identical too: with the fill lifted,
    every bar but the last.

    Only a take with a line for each bar has its rules lifted. One line repeated over the
    section was written for none of them in particular: lifted, its last bar would have no
    fill at all and every bar would crash where its one line does. The live prompt's takes are
    all like that (`phase-3-findings.md` §11), and they keep the band's fill.
    """
    arranged = _drums(lines, section, straighten)
    if not as_written or len(lines) < section.bars:
        return humanise(arranged, rng, feel=section.feel)
    aside = Random()
    aside.setstate(rng.getstate())
    humanise(arranged, rng, feel=section.feel)
    written = _drums(lines, section, straighten, as_written=as_written)
    return humanise(written, aside, feel=section.feel)


def _drums(
    lines: tuple[BarLine, ...],
    section: Section,
    straighten: bool = False,
    *,
    as_written: frozenset[Imposed] = frozenset(),
) -> list[Note]:
    velocity = BASE_VELOCITY + DYN_VELOCITY * section.dyn
    filled = Imposed.FILL not in as_written and section.bars > 1
    crash_written = Imposed.CRASH in as_written
    notes: list[Note] = []
    for bar in range(section.bars):
        line = _for_bar(lines, bar)
        if not isinstance(line, DrumLine):
            continue
        offset = bar * SIXTEENTHS_PER_BAR
        fill = filled and bar == section.bars - 1
        for field, pitch in DRUM_PITCHES:
            grid = _arranged(
                line, field, bar, section, straighten, fill=fill, crash_written=crash_written
            )
            struck = 0
            for slot, attack in enumerate(grid):
                if not attack:
                    continue
                drum = _struck(field, pitch, slot, section, fill=fill)
                level = _accented(velocity + fill_weight(drum), slot)
                if field == "crash" and struck:
                    # The rule crashes once a bar at most, so only a written crash is ridden.
                    level = max(1, level - RIDDEN_CRASH)
                struck += 1
                notes.append(
                    Note(
                        pitch=drum,
                        start_beats=beats_of(offset + slot, section.feel),
                        duration_beats=HIT_BEATS,
                        velocity=level,
                    )
                )
    return notes


def _struck(field: str, pitch: int, slot: int, section: Section, *, fill: bool) -> int:
    """The drum an attack lands on: the arrangement picks the hat, and the fill's toms."""
    if field == "hat":
        return hat_for(section.feel, section.dyn, slot, hand_of(section))
    if field == "snare" and fill:
        return fill_drum(section.tension, slot)
    return pitch


def _arranged(
    line: DrumLine,
    field: str,
    bar: int,
    section: Section,
    straighten: bool = False,
    *,
    fill: bool,
    crash_written: bool = False,
) -> Grid:
    """The model's grid for this bar, with the section's form imposed on it.

    `engines/drums.py`'s two decisions and only those. The crash is the arrangement's
    outright — a section opens with one, a chorus crashes every phrase (`crash_on`), and a
    single bar-level line would otherwise repeat it through the section. The fill replaces
    the last bar's snare and silences its hat, and keeps the kick, which is what the engine
    does and what a drummer does.

    `fill` is false for a one-bar section, which has no last bar to fill: it *is* the
    section, and a fill would be the whole of it. Same guard as the engine's
    `section.bars > 1`. It is false as well when the fill is lifted (ADR-033), and then the
    last bar is the songwriter's own, its hat included: the prompt asks for "hats dropping
    out", and lifting them back to the engine's density would undo what was asked for.

    `crash_written` lifts the crash (ADR-033): each bar crashes where its line does. Only for
    a take written a line a bar, as every take in the show is (`_drums_played`).
    """
    if field == "crash":
        if section.name == RIFF:
            # The riff alone (ADR-032): nobody has come in, the cymbal included.
            return NO_ATTACKS
        if crash_written:
            return line.crash
        return CRASH_HEAD if crash_on(section.dyn, bar) else NO_ATTACKS
    if fill:
        if field == "snare":
            return fill_for(section.tension)
        if field == "hat":
            return NO_ATTACKS
    grid: Grid = getattr(line, field)
    if field == "hat":
        if bar == section.bars - 1 and section.bars > 1:
            return grid
        lifted = _lifted(grid, section)
        # Doubling fills the middle of each gap, and under a shuffle the middle of a
        # two-slot gap is between the eighths: lifting would put back what was straightened.
        return _onto_the_eighths(lifted) if straighten and section.feel is Feel.SHUFFLE else lifted
    return grid


def _lifted(grid: Grid, section: Section) -> Grid:
    """The hat at the subdivision the engine would play for this briefing, never past it.

    The model writes one density whatever `dyn` says — a median of 14 attacks per bar at
    dyn=2, 3 and 4 alike over 85 sections — so its chorus is its verse played louder
    (`phase-3-findings.md` §13). Saying what `dyn` means in the prompt fixes it and costs
    24 points of conformance (§14); composing it costs nothing.

    **The threshold is read off `groove_for`, not chosen.** A first attempt used
    `dyn >= 4`, which is right for straight8 (8 hat hits at dyn 2 and 3, 16 at 4 and 5) and wrong
    for every other feel: shuffle stays at eighths even at dyn=5, because sixteenths on a
    swung hat are not a louder shuffle, they are the end of one. halftime only reaches
    sixteenths at dyn=5. The round-trip property test caught it. So the question asked
    here is not "is dyn high" but "would the engine be playing something finer than this",
    and the engine answers it.

    **The floor is a fixed point by construction.** For an engine-produced section the
    model's hat *is* `groove_for`'s hat, so the first guard always holds and nothing is
    lifted — which is what keeps `test_dsl_round_trip.py` true.
    """
    floor = groove_for(section.feel, section.dyn, section.bpm).hat
    if sum(floor) <= sum(grid):
        return grid
    doubled = _doubled(grid)
    # One doubling at a time, and never denser than the engine itself would play.
    return doubled if sum(doubled) <= sum(floor) else grid


def _doubled(grid: Grid) -> Grid:
    """An attack at the midpoint of every gap: twice the density, the same shape.

    Measured over 85 sections, the model writes one density whatever `dyn` says — a
    median of 14 attacks per bar at dyn=2, dyn=3 and dyn=4 alike — so its chorus is its
    verse played louder (`phase-3-findings.md` §13). Stating what `dyn` means in the
    prompt does fix it and costs 24 points of conformance (§14), because a busier grid is
    a longer thing to miscount. Composing it costs nothing.

    **Doubling rather than overwriting.** Setting the hat to straight sixteenths would
    reach the floor's number and throw away the pattern the model wrote, which is the one
    thing ADR-017 says we keep. Filling the midpoints lifts an eighth-note hat to
    sixteenths (8 attacks to 16, exactly the floor's dyn=4 figure) and a quarter-note hat
    to eighths, in both cases keeping where the model put its accents.

    A gap of one is already maximal and a gap of three has no integer midpoint; neither is
    touched, because inventing a placement is the thing this whole file refuses to do.
    """
    attacks = [slot for slot, attack in enumerate(grid) if attack]
    if not attacks:
        return grid
    filled = set(attacks)
    wrapped = [*attacks[1:], attacks[0] + SIXTEENTHS_PER_BAR]
    for start, end in zip(attacks, wrapped, strict=True):
        gap = end - start
        if gap >= 2 and gap % 2 == 0:
            filled.add((start + gap // 2) % SIXTEENTHS_PER_BAR)
    return tuple(slot in filled for slot in range(SIXTEENTHS_PER_BAR))


# ---------------------------------------------------------------------------- straightening


def straightened(parsed: ParsedSection) -> ParsedSection:
    """Under a shuffle, every attack between two eighths moved back onto the eighth before it.

    **Why.** A shuffle is played by moving the grid, not the notes: `beats_of` puts each
    beat's "and" two thirds of the way through it, and the floor's shuffle grooves strike
    the eighths only. The prompt never says so, and the model writes the shuffle into the
    notes as well — `H:1,4,7,10,13,16`, an attack every three sixteenths — which the system
    then swings a second time. No two beats of that bar share a pattern, and its last hat
    lands a flam before the downbeat (`phase-4-findings.md` §16). Fabiano heard the model's
    shuffles as the messy ones.

    **The rule, one sentence and no judgement.** A sixteenth that is not an eighth moves one
    sixteenth earlier, onto the eighth it follows. So within a beat, the "e" joins the beat
    and the "a" joins the "and" — which is where a shuffle's short note already is. An attack
    never leaves its beat, and never its bar. Nothing is invented: attacks only move or merge.

    **Merging.** Two attacks that land together are one. The merged note keeps an accent if
    either had one, and is a ghost only if both were ghosts: a real attack is not quietened
    by a ghost beside it.

    **Everything else is untouched.** Other feels come back as they were, and so do the
    arrangement's own fill and crash, which `_arranged` composes after this runs. The floor
    never passes through here at all. Serialised and read back, its shuffles are a fixed
    point up to dyn 4; "shuffle, flat out" at dyn 5 is not, because its kick is
    `1,4,7,9,12,15` — the same figure (`phase-5-findings.md` §2).

    Straightening is composition, the way `_lifted` composes density: the model keeps where
    it put its accents and which beats it struck, and the swing is the system's alone.
    """
    if parsed.section.feel is not Feel.SHUFFLE:
        return parsed
    return parsed.model_copy(
        update={
            "lines": {
                instrument: tuple(_straight_line(line) for line in lines)
                for instrument, lines in parsed.lines.items()
            }
        }
    )


def _straight_line(line: BarLine) -> BarLine:
    if isinstance(line, DrumLine):
        return line.model_copy(
            update={
                "kick": _onto_the_eighths(line.kick),
                "snare": _onto_the_eighths(line.snare),
                "hat": _onto_the_eighths(line.hat),
                "crash": _onto_the_eighths(line.crash),
                "stop": None if line.stop is None else _eighth_of(line.stop),
            }
        )
    if isinstance(line, BassLine):
        degrees = _merged_degrees(line.degrees)
        return line.model_copy(
            update={
                "rhythm": _onto_the_eighths(line.rhythm),
                "ghosts": _merged(line.rhythm, line.ghosts, keep=all),
                "degrees": degrees,
                "pushes": _merged(line.rhythm, line.pushes, keep=any),
            }
        )
    if isinstance(line, RiffLine):
        degrees = _merged_degrees(line.degrees)
        return line.model_copy(
            update={
                "degrees": degrees,
                "rhythm": rhythm_of(degrees),
                "accents": _merged(line.rhythm, line.accents, keep=any),
                "pushes": _merged(line.rhythm, line.pushes, keep=any),
            }
        )
    if isinstance(line, LeadLine):
        degrees = _merged_degrees(line.degrees)
        return line.model_copy(
            update={
                "degrees": degrees,
                "rhythm": rhythm_of(degrees),
                "holds": _merged(line.rhythm, line.holds, keep=any),
            }
        )
    return line.model_copy(
        update={
            "rhythm": _onto_the_eighths(line.rhythm),
            "accents": _merged(line.rhythm, line.accents, keep=any),
            "pushes": _merged(line.rhythm, line.pushes, keep=any),
        }
    )


def _merged_degrees(degrees: tuple[tuple[int, int], ...]) -> tuple[tuple[int, int], ...]:
    """A degree map moved onto the eighths. Where two notes merge, the earlier one wins.

    The rule the rest of straightening follows — attacks move or merge, nothing is
    invented — needs an answer for which *pitch* survives a merge, and the earlier attack's
    is the one that was already sounding on that eighth. It is also the one a listener
    heard the beat start on.
    """
    merged: dict[int, int] = {}
    for slot, degree in degrees:
        merged.setdefault(_eighth_of(slot), degree)
    return tuple(sorted(merged.items()))


def _eighth_of(slot: int) -> int:
    """The eighth a sixteenth belongs to: itself, or the one just before it."""
    return slot - slot % 2


def _onto_the_eighths(grid: Grid) -> Grid:
    struck = {_eighth_of(slot) for slot, attack in enumerate(grid) if attack}
    return tuple(slot in struck for slot in range(len(grid)))


def _merged(
    rhythm: Grid, marked: tuple[int, ...], *, keep: Callable[[Iterable[bool]], bool]
) -> tuple[int, ...]:
    """Which straightened attacks keep a mark, when every attack merged into one must (`all`)
    or any may (`any`). Marks on slots with no attack mean nothing and are dropped."""
    merged: dict[int, list[bool]] = {}
    for slot, attack in enumerate(rhythm):
        if attack:
            merged.setdefault(_eighth_of(slot), []).append(slot in marked)
    return tuple(slot for slot in sorted(merged) if keep(merged[slot]))


# ---------------------------------------------------------------------------------- bass


def _bass(
    lines: tuple[BarLine, ...], section: Section, as_written: frozenset[Imposed] = frozenset()
) -> list[Note]:
    low, high = RANGES[Instrument.BASS]
    velocity = BASE_VELOCITY + DYN_VELOCITY * section.dyn
    held = Imposed.STACCATO in as_written
    # (absolute slot, pushed, ghost, the note at its shortest), in the order they sound.
    struck: list[tuple[int, bool, bool, Note]] = []
    for bar in range(section.bars):
        line = _for_bar(lines, bar)
        if not isinstance(line, BassLine):
            continue
        chord, ahead = section.chart.at(bar), _chord_ahead(section, bar)
        # A degree per slot where the line has one, the bar's degree everywhere else. A
        # GARAGEM/0.1 line has an empty map, so every slot takes `line.degree` and the
        # music is what it was before ADR-026 — which is what the golden files say.
        per_slot = dict(line.degrees)
        offset = bar * SIXTEENTHS_PER_BAR
        for slot, attack in enumerate(line.rhythm):
            if not attack:
                continue
            ghost = slot in line.ghosts
            pushed = slot in line.pushes
            degree = per_slot.get(slot, line.degree)
            at = beats_of(offset + slot, section.feel)
            note = Note(
                pitch=_inside(
                    _at_degree(ahead if pushed else chord, degree, line.octave), low, high
                ),
                start_beats=at,
                # A pushed note is held over the bar line it reaches for (ADR-032).
                duration_beats=(
                    beats_of(offset + SIXTEENTHS_PER_BAR, section.feel) - at + BASS_BEATS
                    if pushed
                    else BASS_BEATS
                ),
                velocity=GHOST_VELOCITY - 1 if ghost else _accented(velocity, slot),
            )
            struck.append((offset + slot, pushed, ghost, note))
    notes = [note for *_, note in struck]
    if not held or not notes:
        return notes
    starts: list[float | None] = [note.start_beats for note in notes[1:]]
    starts.append(None)
    return [
        note if pushed or ghost else _held(note, following, slot, section)
        for (slot, pushed, ghost, note), following in zip(struck, starts, strict=True)
    ]


def _held(note: Note, following: float | None, slot: int, section: Section) -> Note:
    """`note` ringing until the next one starts or its bar ends, never shorter than it was.

    The bar line is where the songwriter's bar ends: a bar it began off the downbeat starts
    with the silence it wrote, and a bar with no bass in it stays empty.
    """
    bar_end = beats_of((slot // SIXTEENTHS_PER_BAR + 1) * SIXTEENTHS_PER_BAR, section.feel)
    until = bar_end if following is None else min(following, bar_end)
    length = max(note.duration_beats, until - note.start_beats - BASS_RELEASE)
    return (
        note
        if length == note.duration_beats
        else note.model_copy(update={"duration_beats": length})
    )


# ---------------------------------------------------------------------------------- lead


def _lead(lines: tuple[BarLine, ...], section: Section) -> list[Note]:
    """The hook, a degree at a time (ADR-026).

    One note per struck slot, at the degree the line names, in the octave it names. A slot
    named in `hold=` rings until the next attack — which is how a phrase lands instead of
    stopping, and the only thing in this line form that is not a pitch or a place.
    """
    low, high = RANGES[Instrument.LEAD]
    velocity = BASE_VELOCITY + DYN_VELOCITY * section.dyn
    notes: list[Note] = []
    for bar in range(section.bars):
        line = _for_bar(lines, bar)
        if not isinstance(line, LeadLine):
            continue
        chord = section.chart.at(bar)
        offset = bar * SIXTEENTHS_PER_BAR
        struck = [slot for slot, _ in line.degrees]
        placed = _placed_bar(
            tuple(_sounds(line, chord, section, degree) for _, degree in line.degrees), low, high
        )
        for index, (slot, _) in enumerate(line.degrees):
            at = beats_of(offset + slot, section.feel)
            # The bar's end when nothing follows: a held last note rings into the next bar,
            # which is what holding one is for.
            after = struck[index + 1] if index + 1 < len(struck) else SIXTEENTHS_PER_BAR
            held = beats_of(offset + after, section.feel) - at
            notes.append(
                Note(
                    pitch=placed[index],
                    start_beats=at,
                    duration_beats=max(LEAD_BEATS, held) if slot in line.holds else LEAD_BEATS,
                    velocity=_accented(velocity, slot),
                )
            )
    return notes


# ------------------------------------------------------------------------ guitar and keys


def _chordal(instrument: Instrument, lines: tuple[BarLine, ...], section: Section) -> list[Note]:
    velocity = BASE_VELOCITY + DYN_VELOCITY * section.dyn
    notes: list[Note] = []
    previous: tuple[int, ...] = ()
    for bar in range(section.bars):
        line = _for_bar(lines, bar)
        if isinstance(line, RiffLine):
            notes.extend(_riff(line, bar, section, velocity))
            continue
        if not isinstance(line, ChordLine):
            continue
        shape = _shape(section.chart.at(bar), line, instrument, previous)
        previous = shape
        # A pushed attack is the next bar's chord, struck early and left to ring over the bar
        # line (ADR-032). A line with no push never asks, so nothing written before moves.
        pushed = (
            _shape(_chord_ahead(section, bar), line, instrument, shape) if line.pushes else shape
        )
        offset = bar * SIXTEENTHS_PER_BAR
        length = MUTED_BEATS if line.palm_muted else RING_BEATS
        bar_end = beats_of(offset + SIXTEENTHS_PER_BAR, section.feel)
        for slot, attack in enumerate(line.rhythm):
            if not attack:
                continue
            at = beats_of(offset + slot, section.feel)
            level = velocity + (ACCENT if slot in line.accents else 0)
            push = slot in line.pushes
            notes.extend(
                Note(
                    pitch=pitch,
                    start_beats=at,
                    duration_beats=bar_end - at + RING_BEATS if push else length,
                    velocity=min(127, max(1, level)),
                )
                for pitch in (pushed if push else shape)
            )
    return notes


def _chord_ahead(section: Section, bar: int) -> Chord:
    """The chord a push reaches for: the next bar's, or this one's in the section's last bar,
    where what comes next is another section's to say."""
    return section.chart.at(min(bar + 1, section.bars - 1))


def _riff(line: RiffLine, bar: int, section: Section, velocity: int) -> list[Note]:
    """A bar of guitar a note at a time (ADR-032): each rings until the next, or is muted."""
    low, high = RANGES[Instrument.GUITAR]
    chord, ahead = section.chart.at(bar), _chord_ahead(section, bar)
    offset = bar * SIXTEENTHS_PER_BAR
    bar_end = beats_of(offset + SIXTEENTHS_PER_BAR, section.feel)
    starts = [beats_of(offset + slot, section.feel) for slot, _ in line.degrees]
    notes = []
    for index, (slot, degree) in enumerate(line.degrees):
        at = starts[index]
        until = starts[index + 1] if index + 1 < len(starts) else bar_end
        push = slot in line.pushes
        ring = until - at + (RING_BEATS if push and index + 1 == len(starts) else 0.0)
        notes.append(
            Note(
                pitch=_inside(_at_degree(ahead if push else chord, degree, line.octave), low, high),
                start_beats=at,
                duration_beats=MUTED_BEATS if line.palm_muted else min(ring, RIFF_BEATS),
                velocity=min(127, max(1, velocity + (ACCENT if slot in line.accents else 0))),
            )
        )
    return notes


def _shape(
    chord: Chord, line: ChordLine, instrument: Instrument, previous: tuple[int, ...]
) -> tuple[int, ...]:
    """Voiced, led from the last chord, and fitted to what the instrument can play.

    A guitar's `voi=pow` is the floor guitarist's own hand shape: root, fifth and octave on the
    low strings, slid rather than voice-led (`theory.power_chord`, ADR-028). It is the same
    chord the serializer reads back as `pow`, so the round trip still holds.
    """
    if instrument is Instrument.GUITAR and line.voicing == "pow":
        return power_chord(chord)
    shape = fit_to_range(voice(chord, line.voicing, REGISTERS[line.reg]), instrument)
    shape = fit_to_range(voice_lead(previous, shape), instrument)
    if instrument is Instrument.KEYS:
        shape = _above_the_bass(shape)
    return shape


def _above_the_bass(pitches: tuple[int, ...]) -> tuple[int, ...]:
    ceiling = RANGES[Instrument.KEYS][1]
    while pitches and pitches[0] < KEYS_FLOOR and pitches[-1] + 12 <= ceiling:
        pitches = tuple(pitch + 12 for pitch in pitches)
    return pitches


# -------------------------------------------------------------------------------- helpers


def _accented(velocity: int, slot: int) -> int:
    return min(127, max(1, velocity + (DOWNBEAT_ACCENT if slot % 4 == 0 else 0)))


def _at_degree(chord: Chord, degree: int, octave: int) -> int:
    """Degree 1..14 of `chord`, where 8 is the root an octave up and 14 the seventh above it.

    `degree_to_pitch` takes 1..7 because a scale has seven notes; a melody counts past
    them, and the notation lets it (`dsl/lines.TOP_DEGREE`). The division belongs here
    rather than in `theory/`, which is right to say that a scale has seven degrees.
    """
    step, octaves = (degree - 1) % DEGREES, (degree - 1) // DEGREES
    return degree_to_pitch(chord, step + 1, octave + octaves)


def _sounds(line: LeadLine, chord: Chord, section: Section, degree: int) -> int:
    """What one written degree of a lead line actually is (ADR-027).

    `rel=chord` asks the bar's chord, which is the only thing GARAGEM/0.1 ever meant and still
    the default. `rel=key` asks the section's scale, so `oct=` is one register for the whole
    section and nothing re-roots at a bar line — which is what a solo needs and what two paid
    probes showed no prompt could substitute for (`phase-7-findings.md` §4).
    """
    if line.relative == "key":
        return scale_pitch(section.key, section.scale, degree - 1, line.octave)
    return _at_degree(chord, degree, line.octave)


def _placed_bar(pitches: tuple[int, ...], low: int, high: int) -> tuple[int, ...]:
    """One bar of a lead line moved **bodily** by octaves into the range.

    `_inside` folds a note at a time, which is right for a chord and wrong for a phrase. The
    first paid solo probe wrote `… 8, 9, 8 …` over a `Bm` whose ninth is `85`, one semitone
    above the lead's ceiling of `84`: the one note that did not fit dropped an octave and left
    a ten-semitone hole in a run of sixteenths, and nothing complained
    (`phase-7-findings.md` §4).

    **A bodily octave keeps every interval in the bar; folding one note destroys two.** That
    is the same call `engines/lead._in_range` makes for the floor's own figures, and for the
    same reason — a sorted voicing is nothing to a chord and everything to a melody.

    A bar whose own line is wider than the instrument has no octave that holds all of it, and
    only then is it folded note by note, as before.
    """
    if not pitches:
        return ()
    shift = 0
    while min(pitches) + shift < low:
        shift += SEMITONES_PER_OCTAVE
    while max(pitches) + shift > high:
        shift -= SEMITONES_PER_OCTAVE
    if min(pitches) + shift < low:
        return tuple(_inside(pitch, low, high) for pitch in pitches)
    return tuple(pitch + shift for pitch in pitches)


def _inside(pitch: int, low: int, high: int) -> int:
    while pitch < low:
        pitch += SEMITONES_PER_OCTAVE
    while pitch > high:
        pitch -= SEMITONES_PER_OCTAVE
    return pitch
