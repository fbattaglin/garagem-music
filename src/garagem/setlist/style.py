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

**A style is described by its traits, never by a song.** `reference` names the bands a
person would think of, so the studio can say what a word means. The direction itself is
written in what the band does, because that is the only thing the notation can carry.

A spec may also name no style, or say one in its own words: `direction_for` passes words it
does not know through as they were written.
"""

from __future__ import annotations

import random
import tomllib
from pathlib import Path
from typing import Any, Self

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


def direction_for(song: SongSpec, styles: dict[str, Style]) -> str:
    """What the songwriter is told about this song beyond its key and its form.

    Empty when the spec says nothing, so a song asked for before styles existed is asked for
    in exactly the words it was.
    """
    lines: list[str] = []
    style = styles.get(song.style)
    if style is not None:
        lines.append(f"Style: {' '.join(style.direction.split())}")
    elif song.style.strip():
        lines.append(f"Style: {song.style.strip()}")
    if song.notes.strip():
        lines.append(f"Notes from the bandleader: {song.notes.strip()}")
    return "\n".join(lines)


def sketch(style: Style, title: str, seed: int, notes: str = "") -> SongSpec:
    """A new song in `style`: its key, feel, scale and tempo chosen from the style's palette.

    Chosen by the seed, so the same seed sketches the same song (P7). Every choice is the
    person's to change afterwards; this only saves them from an empty form.
    """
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
        notes=notes,
    )
