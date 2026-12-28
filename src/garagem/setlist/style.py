"""A style: what kind of song, said once and read by whoever needs it (ADR-030).

One file per style in `styles/`. Today a style has two readers:

- **the songwriter**, which is told the style's `direction` in words with every question it
  is asked about the song;
- **the studio**, which starts a new song from the style's palette: a feel, a tempo and a
  scale the style would choose.

And (ADR-032) **the arranger**, which takes the style's own chords and its own form where
the style wrote them.

And **the players**, through `[players]`: the hat, the ghost notes, the floor guitarist's
figure and who is not in the band, for a songwriter's take as for the floor.

**A style is described by its traits, never by a song.** The direction is written in what the
band does, because that is the only thing the notation can carry. `reference` names the band
it is for: the studio shows it, and since ADR-034 the songwriter is told it, with the rule
that a manner may be borrowed and a tune may not.

A spec may also name no style, or say one in its own words: `direction_for` passes words it
does not know through as they were written.
"""

from __future__ import annotations

import random
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from garagem.domain import Feel, Players
from garagem.engines.arranger import SHAPES, Form, chord_named, is_minor
from garagem.engines.guitar import FIGURES
from garagem.setlist.setlist import SetlistError, SongSpec
from garagem.theory import TheoryError

FROZEN = ConfigDict(frozen=True, extra="forbid")
# A style's charts: under `major` or `minor`, per kind of section, the chord rows to choose from.
Charts = dict[str, tuple[tuple[str, ...], ...]]
MODES = ("major", "minor")
# How long a new song is asked to be, until somebody says otherwise.
DEFAULT_SECONDS = 200.0
KEYS = 12


# What a style is called when none of its facets is meant: the song it always wrote.
CLASSIC: Final = "classic"


class Facet(BaseModel):
    """One of the kinds of song a style's band writes (ADR-034).

    A band is not one song. A facet says what kind of song this one is: how fast, on which
    chords, in what form, who plays and with what attitude. It never says which notes: those,
    and the idea they come from, are the songwriter's.

    `direction` stands in place of the style's and is not added to it, because the two would
    disagree: arena is "never cheerful", and its anthem is. Anything else left out is the
    style's own.
    """

    model_config = FROZEN

    name: str = Field(min_length=1, pattern=r"^[a-z][a-z-]*$")
    summary: str = Field(min_length=1)
    direction: str = Field(min_length=1)
    reference: str | None = None
    feels: tuple[Feel, ...] | None = None
    scales: tuple[str, ...] | None = None
    bpm: tuple[float, float] | None = None
    charts: dict[str, Charts] | None = None
    forms: tuple[Form, ...] | None = None
    players: Players | None = None


class Style(BaseModel):
    model_config = FROZEN

    name: str = Field(min_length=1)
    # One line, for a person choosing among styles.
    summary: str = Field(min_length=1)
    reference: str = ""
    # What the songwriter is told. Traits of the writing, in the band's own terms.
    direction: str = Field(min_length=1)
    feels: tuple[Feel, ...] = Field(min_length=1)
    scales: tuple[str, ...] = Field(min_length=1)
    # The slowest and the fastest tempo the style would choose.
    bpm: tuple[float, float]
    # The style's own chords (ADR-032), for a song in a major key and for one in a minor: per
    # kind of section, rows written as `engines.arranger.chord_named` reads them. A kind or a
    # mode left out plays the arranger's diatonic charts.
    charts: dict[str, Charts] = Field(default_factory=dict)
    # The style's own forms (ADR-032): how a song in it opens, what it goes round and how it
    # ends. A new song takes one, chosen by its seed; a style with none is walked by the
    # arranger.
    forms: tuple[Form, ...] = ()
    # How the style's band plays what nobody wrote for it (ADR-032): the hat, the ghost
    # notes, the floor guitarist's figure, and who is not in the band. None, and the band
    # plays as it always did.
    players: Players | None = None
    # The other kinds of song its band writes (ADR-034). The fields above are the first,
    # `CLASSIC`.
    facets: tuple[Facet, ...] = ()

    @model_validator(mode="after")
    def _every_facet_is_a_style(self) -> Self:
        names = [facet.name for facet in self.facets]
        if len({CLASSIC, *names}) != len(names) + 1:
            raise ValueError(f"{self.name}: two facets share a name, or one is called {CLASSIC!r}")
        for name in names:
            self.as_facet(name)
        return self

    @property
    def facet_names(self) -> tuple[str, ...]:
        return (CLASSIC, *(facet.name for facet in self.facets))

    def as_facet(self, name: str) -> Style:
        """The style as this facet of it: its own words where it has them, the style's where not.

        A `Style` like any other, so whoever reads one needs to know nothing about facets.
        """
        if name in ("", CLASSIC):
            return self
        facet = next((facet for facet in self.facets if facet.name == name), None)
        if facet is None:
            raise SetlistError(
                f"{self.name} has no {name!r}; there are {', '.join(self.facet_names)}"
            )
        said = {
            field: value
            for field in Facet.model_fields
            if field != "name" and (value := getattr(facet, field)) is not None
        }
        whole = {field: getattr(self, field) for field in Style.model_fields if field != "facets"}
        # Validated again: a facet's guitar figure and chords are as easy to mistype as a style's.
        return Style.model_validate({**whole, **said})

    @model_validator(mode="after")
    def _the_guitar_figure_exists(self) -> Self:
        if self.players is not None and self.players.guitar not in ("", *FIGURES):
            raise ValueError(
                f"{self.name}: no guitar figure is called {self.players.guitar!r}; "
                f"there are {', '.join(FIGURES)}"
            )
        return self

    @model_validator(mode="after")
    def _charts_can_be_played(self) -> Self:
        for mode, kinds in self.charts.items():
            if mode not in MODES:
                raise ValueError(f"{self.name}: charts are for {' or '.join(MODES)}, not {mode!r}")
            for kind, rows in kinds.items():
                if kind not in SHAPES:
                    raise ValueError(f"{self.name}: no section is called {kind!r}")
                if not rows or not all(rows):
                    raise ValueError(f"{self.name}: {mode} {kind} needs at least one chord")
                try:
                    for row in rows:
                        for name in row:
                            chord_named(0, name)
                except TheoryError as exc:
                    raise ValueError(f"{self.name}: {exc}") from exc
        return self

    def charts_for(self, scale: str) -> Charts:
        """The style's charts for a song in `scale`; none when it wrote none for that mode."""
        return self.charts.get("minor" if is_minor(scale) else "major", {})

    @model_validator(mode="after")
    def _tempo_is_a_range(self) -> Self:
        low, high = self.bpm
        if not 0 < low <= high:
            raise ValueError(f"{self.name}: bpm must run from a tempo up to a faster one")
        return self


def load_styles(folder: Path) -> dict[str, Style]:
    """Every style in `folder`, by name. A folder that is not there holds none."""
    styles: dict[str, Style] = {}
    for path in sorted(folder.glob("*.toml")):
        try:
            raw: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
            style = Style.model_validate({"name": path.stem, **raw})
        except (OSError, tomllib.TOMLDecodeError, ValidationError) as exc:
            raise SetlistError(f"{path}: {exc}") from exc
        styles[style.name] = style
    return styles


# The bands by name, since ADR-034. ADR-030 kept them from the songwriter and gave it traits
# alone; the traits say what the notation can carry, and the name says what they are for.
IN_THE_SPIRIT_OF: Final = (
    "The band to think of: {}. Take their attitude, the way they play together and the kind "
    "of song they would write today. Never a riff, a melody or a song they, or anybody, "
    "already has."
)


# The prompt's keyboard is an organ. Said wherever the style's is not (ADR-034).
ON_THE_SYNTH: Final = (
    "KEY is a warm analogue synthesiser in this song and not an organ: it may hold, pulse or "
    "stab, in whatever rhythm the song wants. voi=shell and voi=drop2 sound a chord's seventh."
)


def direction_for(song: SongSpec, styles: dict[str, Style]) -> str:
    """What the songwriter is told about this song beyond its key and its form.

    Empty when the spec says nothing, so a song asked for before styles existed is asked for
    in exactly the words it was.
    """
    lines: list[str] = []
    style = styles.get(song.style)
    if style is not None:
        style = style.as_facet(song.facet)
        lines.append(f"Style: {' '.join(style.direction.split())}")
        if style.reference:
            lines.append(f"{IN_THE_SPIRIT_OF.format(style.reference)}")
        if style.players is not None and style.players.keys == "synth":
            lines.append(ON_THE_SYNTH)
    elif song.style.strip():
        lines.append(f"Style: {song.style.strip()}")
    if song.notes.strip():
        lines.append(f"Notes from the bandleader: {song.notes.strip()}")
    return "\n".join(lines)


def facet_for(style: Style, used: Mapping[str, int], seed: int) -> str:
    """Which of its facets a new song in `style` is, when nobody says: one of the least used.

    `used` counts the concert's songs in the style by facet, so a band plays every kind of
    song it has before it plays one twice, and the seed settles the ties (P7).
    """
    fewest = min(used.get(name, 0) for name in style.facet_names)
    tied = [name for name in style.facet_names if used.get(name, 0) == fewest]
    return random.Random(seed).choice(tied)


def sketch(style: Style, title: str, seed: int, notes: str = "", facet: str = "") -> SongSpec:
    """A new song in `style`: its key, feel, scale and tempo chosen from the style's palette,
    or from the palette of the `facet` it is asked for.

    Chosen by the seed, so the same seed sketches the same song (P7). Every choice is the
    person's to change afterwards; this only saves them from an empty form.
    """
    style = style.as_facet(facet)
    rng = random.Random(seed)
    low, high = style.bpm
    return SongSpec(
        title=title,
        key=rng.randrange(KEYS),
        scale=rng.choice(style.scales),
        feel=rng.choice(style.feels),
        seconds=DEFAULT_SECONDS,
        seed=seed,
        # An even tempo: nobody counts a band in at 137.
        bpm=float(2 * round(rng.uniform(low, high) / 2)),
        style=style.name,
        # A classic says nothing, as every song written before there were facets.
        facet="" if facet == CLASSIC else facet,
        notes=notes,
    )
