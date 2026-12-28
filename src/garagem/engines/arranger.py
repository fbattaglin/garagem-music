"""The song's form: which sections, in which order, chosen from a seeded policy.

The phase's exit criterion asks for three minutes of **autonomous** arrangement, so the
form has to come from somewhere that is not a person typing it. It comes from here, and
it is reproducible: the same brief and the same seed give the same song, byte for byte,
which is invariant 7 and what puts a form in the event log as a single integer.

**A weighted transition table, not a random walk.** What may follow a chorus is a short,
arguable list — and it is written here as data precisely so it can be argued with. A walk
over all section kinds would produce sequences no band has ever played and give nobody
anything to disagree with.

**Charts are diatonic, derived from the brief's key and scale.** Nothing here writes
`Em`: it asks for degree 1 of the section's scale and lets `theory/` say what that chord
is. The same policy therefore works in every key and in both modalities, and a chart can
never fall outside its own key.

**A style may bring its own form** (ADR-032): a `Form`, laid out in place of the walk, with
three kinds only a written form reaches: the riff alone at the top, a pre-chorus, and the
break before the last chorus. A song that names no such style is walked as before, draw
for draw.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from random import Random
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from garagem.domain import (
    MAX_DYN,
    MIN_DYN,
    PITCH_CLASSES,
    Chart,
    Chord,
    Feel,
    Players,
    Quality,
    Section,
)
from garagem.theory.errors import TheoryError
from garagem.theory.scales import DEGREES, steps_of

FROZEN = ConfigDict(frozen=True, extra="forbid")

INTRO: Final = "intro"
VERSE: Final = "verse"
CHORUS: Final = "chorus"
BRIDGE: Final = "bridge"
SOLO: Final = "solo"
OUTRO: Final = "outro"
# Reached only from a style's written form (ADR-032), never by the walk.
RIFF: Final = "riff"
PRECHORUS: Final = "prechorus"
BREAK: Final = "break"


class Form(BaseModel):
    """A song's form as a style writes it (ADR-032): how it opens, what it goes round, how
    it ends.

    `top` and `end` are played once. `rounds` are played between them in the order written,
    again from the first when they run out, as many as the song's length asks for: the
    part of a song that can be longer or shorter without becoming another song.
    """

    model_config = FROZEN

    top: tuple[str, ...] = Field(min_length=1)
    rounds: tuple[tuple[str, ...], ...] = ()
    end: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _can_be_played(self) -> Self:
        for kind in (*self.top, *(kind for round_ in self.rounds for kind in round_), *self.end):
            if kind not in SHAPES:
                raise ValueError(
                    f"no section is called {kind!r}; a form is made of {', '.join(SHAPES)}"
                )
        if not all(self.rounds):
            raise ValueError("a round of a form needs at least one section")
        if self.end[-1] != OUTRO:
            # The cue that ends a song early lands on the outro, and so must the song.
            raise ValueError(f"a form ends on its {OUTRO}, not on {self.end[-1]!r}")
        return self


class SongBrief(BaseModel):
    """What the whole song is, before anyone decides what happens in it."""

    model_config = FROZEN

    key: int = Field(ge=0, le=PITCH_CLASSES - 1)
    scale: str = Field(min_length=1)
    bpm: float = Field(gt=20.0, lt=999.0)
    feel: Feel
    minimum_seconds: float = Field(gt=0.0)
    # The song's tune (`Section.tune`). `arrange` takes the song's seed when none is given.
    tune: int | None = None
    # A style's own charts (ADR-032): per kind of section, the chord rows a seed chooses
    # among, written as `chord_named` reads them. A kind left out keeps the diatonic table.
    charts: Mapping[str, tuple[tuple[str, ...], ...]] = Field(default_factory=dict)
    # A style's own forms (ADR-032): the seed chooses one, and it is laid out in place of the
    # walk. None, and the song is walked.
    forms: tuple[Form, ...] = ()
    # A style's players (ADR-032), carried by every section of the song.
    players: Players | None = None


class Shape(BaseModel):
    """What a kind of section is like. Read this table to know what the band plays."""

    model_config = FROZEN

    bars: int = Field(ge=1, le=32)
    dyn: int = Field(ge=1, le=5)
    tension: float = Field(ge=0.0, le=1.0)


SHAPES: Final[dict[str, Shape]] = {
    INTRO: Shape(bars=4, dyn=1, tension=0.20),
    VERSE: Shape(bars=8, dyn=2, tension=0.35),
    CHORUS: Shape(bars=8, dyn=4, tension=0.70),
    BRIDGE: Shape(bars=8, dyn=3, tension=0.55),
    # **A solo is not the loudest thing in the song, and that is the point** (ADR-027). The
    # chorus keeps `dyn` 4 so it still steps up from here, which is the Phase 4 property
    # `test_tension_rises_into_every_chorus` pins — a new kind should not need an approved
    # one relaxed to make room for it. And the band leaves the room: the solo is the one
    # voice nothing else is covering, so the section it owns plays under a chorus rather
    # than at one. Tension above a bridge's, because the section is a peak and not a rest.
    SOLO: Shape(bars=8, dyn=3, tension=0.65),
    OUTRO: Shape(bars=4, dyn=2, tension=0.15),
    # The riff alone: the guitar states it and the band has not come in (`band.SITS_OUT`).
    RIFF: Shape(bars=4, dyn=2, tension=0.30),
    # Half a verse long, between a verse and a chorus in size and nearer the chorus in
    # tension: it exists to make the chorus arrive.
    PRECHORUS: Shape(bars=4, dyn=3, tension=0.55),
    # The floor drops out from under the song so the last chorus has somewhere to land from.
    BREAK: Shape(bars=4, dyn=1, tension=0.40),
}

# What may follow what, and how often. No kind may follow itself: two identical adjacent
# sections is a repeat, and a repeat is what a longer section is for.
TRANSITIONS: Final[dict[str, tuple[tuple[str, int], ...]]] = {
    INTRO: ((VERSE, 1),),
    VERSE: ((CHORUS, 6), (BRIDGE, 1)),
    # A solo goes after a chorus and nowhere else: it is the answer to the song's loudest
    # statement, and a solo out of a verse would arrive before the song had made one.
    CHORUS: ((VERSE, 5), (BRIDGE, 3), (SOLO, 2)),
    BRIDGE: ((CHORUS, 7), (VERSE, 1)),
    SOLO: ((CHORUS, 7), (VERSE, 1)),
    # The walk never reaches these three. They are here for the tail after a jump out of a
    # written form (`continue_from`), which is walked from whatever kind was playing.
    RIFF: ((VERSE, 1),),
    PRECHORUS: ((CHORUS, 1),),
    BREAK: ((CHORUS, 1),),
}

# Kinds that break a run of verse and chorus. A solo breaks it by existing, which is half of
# why ADR-027 put the solo in a section of its own.
RELIEF: Final[frozenset[str]] = frozenset({BRIDGE, SOLO})

# How many sections of verse and chorus alone may pass before the next one must be
# something else (ADR-027).
#
# **The table above makes a long alternation likely, and it was heard.** A bridge is rare —
# one weight in seven out of a verse, three in eight out of a chorus — so once the walk is
# past one, the song alternates for as long as it lasts. Of the songwriter's three songs,
# the one Fabiano heard as *"mais chatinha e repetitiva"* ran **twelve** sections that way,
# and the one he did *not* single out is the only one with a bridge in the middle, running
# **five** (`phase-6-findings.md` §8).
#
# **Six, from those two numbers and nothing else:** just above what was heard to work. It is
# a musical choice settled by ear rather than a threshold derived from anything (ADR-019),
# and a rule rather than a weight because a weight would make a long run *less likely* and
# this one has to be impossible.
RELIEF_AFTER: Final = 6

# Chart shapes as scale degrees, per modality. Two per kind, so a seed has something to
# choose and a song does not always use the same four chords.
MINOR_CHARTS: Final[dict[str, tuple[tuple[int, ...], ...]]] = {
    INTRO: ((1, 1), (1, 7)),
    VERSE: ((1, 6, 3, 7), (1, 1, 6, 7)),
    CHORUS: ((6, 7, 1, 1), (4, 6, 7, 1)),
    BRIDGE: ((4, 7, 3, 6), (6, 3, 4, 7)),
    # Four chords, one a bar, all different: a solo needs the harmony to move under it or
    # there is nothing to play *over*. The first is the andalusian cadence, which rock has
    # been soloing over for sixty years.
    SOLO: ((1, 7, 6, 5), (1, 4, 5, 1)),
    OUTRO: ((1, 6, 1, 1), (1, 7, 1, 1)),
    RIFF: ((1, 1), (1, 7)),
    # A pre-chorus leaves on a chord that is not home, so the chorus is what resolves it.
    PRECHORUS: ((4, 4, 7, 7), (6, 6, 7, 7)),
    BREAK: ((1, 1), (1, 6)),
}

MAJOR_CHARTS: Final[dict[str, tuple[tuple[int, ...], ...]]] = {
    INTRO: ((1, 1), (1, 5)),
    VERSE: ((1, 5, 6, 4), (1, 6, 4, 5)),
    CHORUS: ((4, 5, 1, 1), (1, 4, 5, 5)),
    BRIDGE: ((6, 4, 1, 5), (2, 5, 1, 6)),
    SOLO: ((1, 4, 5, 4), (6, 4, 5, 1)),
    OUTRO: ((1, 4, 1, 1), (1, 5, 1, 1)),
    RIFF: ((1, 1), (1, 4)),
    PRECHORUS: ((4, 4, 5, 5), (2, 4, 5, 5)),
    BREAK: ((1, 1), (6, 4)),
}

MINOR_THIRD: Final = 3

# A chord as a rock chart writes it (ADR-032): a degree of the **major** scale, a `b` before
# it for a semitone lower, an `m` after it for a minor chord. `b6` in C is A flat major, `1m`
# is C minor, `4` is F major. Counted from the major scale whatever the song's own, so the
# same word is the same chord in every style file, and a chord from outside the key (the
# flat six and flat seven of a major-key rock chorus, the major four of a minor verse) is
# written the way a chord inside it is. A seventh is written after it (ADR-034): `1m7`,
# `4maj7`, and `57`, the five with a flat seventh.
CHORD_NAME: Final = re.compile(r"^(b?)([1-7])(m7|maj7|m|7|)$")
CHORD_QUALITIES: Final[dict[str, Quality]] = {
    "": Quality.MAJOR,
    "m": Quality.MINOR,
    "7": Quality.DOM7,
    "m7": Quality.MIN7,
    "maj7": Quality.MAJ7,
}
MAJOR_STEPS: Final = (0, 2, 4, 5, 7, 9, 11)

# How much bigger the last chorus is than the others: one step of `dyn`, a little more
# tension. One step, because `dyn` indexes the groove table and two would skip a pattern.
CLIMAX_DYN: Final = 1
CLIMAX_TENSION: Final = 0.1

# How far the MiniLab's knobs move the song from its plan (ADR-021, Stage 5). A knob is an
# offset around the plan, centred: at the middle of its travel the song is as arranged, and
# at either end every section is up to this much sparser or busier, tenser or calmer. An
# absolute knob would set a verse and a chorus to the same `dyn` and flatten the very shape
# the arrangement exists to give — so the shape is kept, and moved as a whole.
MACRO_DYN_RANGE: Final = 2
MACRO_TENSION_RANGE: Final = 0.3
SECONDS_PER_MINUTE: Final = 60.0
BEATS_PER_BAR: Final = 4.0


def arrange(brief: SongBrief, seed: int) -> tuple[Section, ...]:
    """A whole song's form: `intro verse chorus ... outro`, at least as long as asked.

    Length is met by adding sections, never by stretching one: the criterion counts
    section changes as well as seconds, and a single very long verse would satisfy the
    clock while proving nothing about the scheduler.
    """
    if brief.tune is None:
        brief = brief.model_copy(update={"tune": seed})
    charts = _charts_for(brief.scale)
    rng = Random(seed)

    if brief.forms:
        kinds = _laid_out(brief, rng.choice(brief.forms))
        return tuple(_section(brief, kind, charts, rng) for kind in kinds)

    kinds = [INTRO]
    run = 0
    seconds = _seconds(brief, INTRO)
    while seconds < brief.minimum_seconds:
        kind = _following(kinds[-1], run, rng)
        kinds.append(kind)
        run = _run_after(run, kind)
        seconds += _seconds(brief, kind)
    kinds.append(OUTRO)

    return tuple(_section(brief, kind, charts, rng) for kind in kinds)


def _laid_out(brief: SongBrief, form: Form) -> list[str]:
    """A written form at the song's length: rounds added, in order, until it is long enough.

    A form with no rounds is the length it was written, whatever was asked.
    """
    kinds = list(form.top)
    seconds = sum(_seconds(brief, kind) for kind in (*form.top, *form.end))
    turn = 0
    while form.rounds and seconds < brief.minimum_seconds:
        round_ = form.rounds[turn % len(form.rounds)]
        kinds.extend(round_)
        seconds += sum(_seconds(brief, kind) for kind in round_)
        turn += 1
    return [*kinds, *form.end]


def chord_named(key: int, name: str) -> Chord:
    """The chord a chart word names in `key`: `b7` in E is D major, `6m` is C sharp minor."""
    match = CHORD_NAME.match(name)
    if match is None:
        raise TheoryError(
            f"{name!r} is not a chord a chart can name: a degree 1 to 7, a b before it "
            "for flat, an m after it for minor, as in b7 or 6m, and then a 7 or a maj7"
        )
    flat, degree, quality = match.groups()
    root = key + MAJOR_STEPS[int(degree) - 1] - (1 if flat else 0)
    return Chord(root=root % PITCH_CLASSES, quality=CHORD_QUALITIES[quality])


def _following(last: str, run: int, rng: Random) -> str:
    """The next kind of section: the weighted walk, and the one rule it has.

    `run` is how many sections of verse and chorus alone have just passed. At `RELIEF_AFTER`
    the walk is overruled and the next kind is one that breaks the run — **chosen from the
    same table with the same weights**, so which relief the song gets is still the song's own
    choice and only its *timing* is forced.

    One draw either way, so a seed's stream stays aligned whichever branch it takes.
    """
    choices = TRANSITIONS[last]
    if run >= RELIEF_AFTER:
        relieving = tuple(pair for pair in choices if pair[0] in RELIEF)
        choices = relieving or choices
    options, weights = zip(*choices, strict=True)
    chosen: str = rng.choices(options, weights=weights, k=1)[0]
    return chosen


def _run_after(run: int, kind: str) -> int:
    """The run of verse-and-chorus-only sections, after `kind` is added to the form."""
    return run + 1 if kind in (VERSE, CHORUS) else 0


def with_climax(form: Sequence[Section]) -> tuple[Section, ...]:
    """The same song with its last chorus lifted above the others: the dynamics curve.

    Every chorus in `SHAPES` is the same size, so a song that repeats one five times has a
    level rather than a shape. Lifting the last is the smallest change that gives it a peak,
    and it is where a band would put one. A song with one chorus has nothing to rise above
    and comes back as it was.

    A separate function rather than a change to `arrange`, so the form a seed produced
    before Phase 4 stays reachable: `scripts/jam.py --plain` plays it.
    """
    choruses = [index for index, section in enumerate(form) if section.name == CHORUS]
    if len(choruses) < 2:
        return tuple(form)
    return _lift_last_chorus(form)


def candidate_for(form: Sequence[Section], kind: str, seed: int) -> Section:
    """The section a jump cue to `kind` lands on, decided before the song starts (ADR-022).

    It has to be written before the downbeat, so it cannot wait to see where the song is.
    It is the song's own first section of that kind, at that kind's ordinary size: the chorus
    the person has heard, or is about to, rather than a stranger. A form without one gets a
    fresh section of the kind from the seed, in the song's key.
    """
    for section in form:
        if section.name == kind:
            shape = SHAPES[kind]
            return section.model_copy(update={"dyn": shape.dyn, "tension": shape.tension})
    reference = form[0]
    rng = Random(seed)
    return _section(_brief_like(reference), kind, _charts_for(reference.scale), rng)


def continue_from(reference: Section, kind: str, seed: int, seconds: float) -> tuple[Section, ...]:
    """What follows a section of `kind`: sections lasting as close to `seconds` as the walk
    allows, *including* the outro that ends them.

    The same weighted walk as `arrange`, started from a kind instead of from the intro, in the
    reference section's key, scale, tempo and feel. Unlike `arrange`, which must reach its
    minimum, this aims at a length: a section is added only if it brings the tail closer to
    `seconds` than stopping would. No time left is still an ending — the outro alone.
    """
    brief = _brief_like(reference)
    charts = _charts_for(reference.scale)
    rng = Random(seed)
    budget = seconds - _seconds(brief, OUTRO)
    kinds: list[str] = []
    elapsed = 0.0
    last = kind
    # The section jumped to counts towards the run: a tail that starts on a chorus has
    # already used one of its six.
    run = _run_after(0, kind)
    while last in TRANSITIONS:
        following = _following(last, run, rng)
        length = _seconds(brief, following)
        if abs(budget - (elapsed + length)) >= abs(budget - elapsed):
            break
        kinds.append(following)
        run = _run_after(run, following)
        elapsed += length
        last = following
    kinds.append(OUTRO)
    return tuple(_section(brief, name, charts, rng) for name in kinds)


def jump_plan(
    form: Sequence[Section],
    playing: int,
    candidate: Section,
    seed: int,
    *,
    unplayed_seconds: float = 0.0,
) -> tuple[Section, ...]:
    """The form after a jump from section `playing` to `candidate`.

    What has played stays, the candidate comes next, and a new tail follows it. **A jump
    reshapes the song rather than lengthening it:** the tail, outro included, fills what the
    planned sections after `playing` would have lasted, plus `unplayed_seconds` — the part of
    the interrupted section the jump cut — less the candidate.

    Stage 3's gate is why that sentence has a clause for the outro. Before it, the tail's
    budget still counted the old outro and then added a new one, and the walk ran past its
    budget by up to a section: ten jumps turned a 102-second song into 216 seconds
    (`phase-4-findings.md` §9).

    The climax moves to the tail's last chorus — never onto the candidate, which was written
    before the song began and cannot be lifted after.
    """
    remaining = sum(section.total_seconds() for section in form[playing + 1 :])
    budget = remaining + unplayed_seconds - candidate.total_seconds()
    tail = continue_from(form[playing], candidate.name, seed, budget)
    return (*form[: playing + 1], candidate, *_lift_last_chorus(tail))


def density_offset(knob: float) -> int:
    """A knob position, 0 to 1, as whole steps of `dyn` around the plan: 0.5 is no change."""
    return round((knob - 0.5) * 2 * MACRO_DYN_RANGE)


def tension_offset(knob: float) -> float:
    """A knob position, 0 to 1, as tension around the plan, in steps of 0.05."""
    return round(round((knob - 0.5) * 2 * MACRO_TENSION_RANGE / 0.05) * 0.05, 2)


def shifted(section: Section, dyn: int, tension: float) -> Section:
    """`section` moved by the knobs' offsets, kept inside what a `Section` may be."""
    if dyn == 0 and tension == 0.0:
        return section
    return section.model_copy(
        update={
            "dyn": min(MAX_DYN, max(MIN_DYN, section.dyn + dyn)),
            "tension": min(1.0, max(0.0, round(section.tension + tension, 2))),
        }
    )


def _lift_last_chorus(form: Sequence[Section]) -> tuple[Section, ...]:
    choruses = [index for index, section in enumerate(form) if section.name == CHORUS]
    if not choruses:
        return tuple(form)
    last = choruses[-1]
    peak = form[last]
    lifted = peak.model_copy(
        update={
            "dyn": min(MAX_DYN, peak.dyn + CLIMAX_DYN),
            "tension": min(1.0, round(peak.tension + CLIMAX_TENSION, 2)),
        }
    )
    return (*form[:last], lifted, *form[last + 1 :])


def _brief_like(section: Section) -> SongBrief:
    """The song a section belongs to, as far as generating more of it needs."""
    return SongBrief(
        key=section.key,
        scale=section.scale,
        bpm=section.bpm,
        feel=section.feel,
        minimum_seconds=section.total_seconds(),
        tune=section.tune,
        players=section.players,
    )


def _section(
    brief: SongBrief,
    kind: str,
    charts: dict[str, tuple[tuple[int, ...], ...]],
    rng: Random,
) -> Section:
    shape = SHAPES[kind]
    # One draw either way, so a style's charts move no other choice the seed makes.
    if kind in brief.charts:
        chords = tuple(chord_named(brief.key, name) for name in rng.choice(brief.charts[kind]))
    else:
        chords = tuple(
            diatonic(brief.key, brief.scale, degree) for degree in rng.choice(charts[kind])
        )
    return Section(
        name=kind,
        bars=shape.bars,
        key=brief.key,
        scale=brief.scale,
        feel=brief.feel,
        bpm=brief.bpm,
        dyn=shape.dyn,
        tension=shape.tension,
        chart=Chart(chords=chords),
        tune=brief.tune,
        players=brief.players,
    )


def _seconds(brief: SongBrief, kind: str) -> float:
    return SHAPES[kind].bars * BEATS_PER_BAR * SECONDS_PER_MINUTE / brief.bpm


def is_minor(scale: str) -> bool:
    """Whether a scale's third is minor: which of a style's two sets of charts a song takes."""
    return steps_of(scale)[2] <= MINOR_THIRD


def _charts_for(scale: str) -> dict[str, tuple[tuple[int, ...], ...]]:
    steps = steps_of(scale)
    if len(steps) != DEGREES:
        raise TheoryError(
            f"a song needs a seven-note scale to build chords on, {scale!r} has {len(steps)}"
        )
    return MINOR_CHARTS if steps[2] <= MINOR_THIRD else MAJOR_CHARTS


def diatonic(key: int, scale: str, degree: int) -> Chord:
    """The triad on `degree` of `scale` in `key`. Stacked thirds, classified by ear.

    Public because the arranger is not the only thing that will want it: a chart written
    by hand, or by a model, is checked against the same notion of what is in the key.
    """
    steps = steps_of(scale)
    index = degree - 1
    root, third, fifth = (
        steps[(index + step) % DEGREES] + 12 * ((index + step) // DEGREES) for step in (0, 2, 4)
    )
    return Chord(root=(key + root) % PITCH_CLASSES, quality=_quality(third - root, fifth - root))


def _quality(third: int, fifth: int) -> Quality:
    if fifth == 6:
        return Quality.DIM
    if third == MINOR_THIRD:
        return Quality.MINOR
    if fifth == 8:
        # An augmented triad, which only the harmonic scales produce. Nothing in this
        # project's vocabulary can voice one, and a power chord is the honest reduction:
        # it drops the note that does not fit rather than pretending it does.
        return Quality.POWER
    return Quality.MAJOR
