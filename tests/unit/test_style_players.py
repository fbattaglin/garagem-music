"""A style reaches the players (ADR-032 stage D): the hat, the ghost notes, the floor
guitarist's figure and who is not in the band, for the floor and for a songwriter's take."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from garagem.agents.songwriter import plan_song
from garagem.domain import Chart, Chord, Feel, Instrument, Players, Quality, Section
from garagem.dsl import parse_text, realise
from garagem.engines import completed, continue_from, play_section
from garagem.engines.guitar import FIGURES
from garagem.setlist import SetlistError, SongSpec, load_styles
from garagem.theory import validate
from garagem.theory.percussion import CLOSED_HAT, OPEN_HAT, RIDE, SNARE, SNARE_GHOST

ROOT = Path(__file__).resolve().parents[2]
STYLES = load_styles(ROOT / "styles")
EM, C = Chord(root=4, quality=Quality.MINOR), Chord(root=0, quality=Quality.MAJOR)


def chorus(players: Players | None = None, feel: Feel = Feel.STRAIGHT8, dyn: int = 4) -> Section:
    return Section(
        name="chorus",
        bars=4,
        key=4,
        scale="minor",
        feel=feel,
        bpm=132,
        dyn=dyn,
        tension=0.7,
        chart=Chart(chords=(EM, C, EM, C)),
        players=players,
    )


def take(section: Section) -> str:
    return "\n".join(
        [
            f"SEC chorus bars=4 key=Em feel={section.feel} bpm=132 dyn={section.dyn} tension=0.7",
            "CHD | Em | C | Em | C |",
            *["DRM K:1,7,11 S:5,13 H:1,3,5,7,9,11,13,15"] * 4,
            *["BAS oct=1 deg:1=1,7=5,11=3"] * 4,
            *["GTR voi=pow rhy:1,5,9,13"] * 4,
            *["KEY voi=sus2 rhy:1 reg=mid"] * 4,
            *["LED oct=4 deg:1=1,9=5 hold=9"] * 4,
        ]
    )


def both(players: Players | None) -> list[tuple[str, dict[Instrument, tuple[int, ...]]]]:
    """The pitches each instrument plays, from the floor and from a songwriter's take."""
    section = chorus(players)
    floor = play_section(section, 7)
    written = completed(realise(parse_text(take(section), section), 7))
    assert validate(floor) == ()
    return [
        (name, {part.instrument: tuple(note.pitch for note in part.notes) for part in score.parts})
        for name, score in (("floor", floor), ("take", written))
    ]


# ------------------------------------------------------------------------- a band unchanged


def test_a_section_with_no_players_is_played_as_one_with_every_default() -> None:
    """`None` is a song composed before stage D; the defaults are the band as it was."""
    for section in (chorus(), chorus(dyn=2), chorus(feel=Feel.SHUFFLE)):
        default = section.model_copy(update={"players": Players()})
        assert play_section(section, 7).parts == play_section(default, 7).parts
        written = realise(parse_text(take(section), section), 7).parts
        assert written == realise(parse_text(take(default), default), 7).parts


# -------------------------------------------------------------------------------- the hat


def test_a_closed_hand_never_opens_the_hat_in_a_chorus() -> None:
    for name, played in both(Players(hat="closed")):
        drums = set(played[Instrument.DRUMS])
        assert CLOSED_HAT in drums, name
        assert not drums & {OPEN_HAT, RIDE}, name
    for name, played in both(None):
        assert OPEN_HAT in played[Instrument.DRUMS], name


def test_a_ride_hand_is_on_the_ride_from_the_chorus_up_and_on_the_hat_below_it() -> None:
    for name, played in both(Players(hat="ride")):
        assert RIDE in played[Instrument.DRUMS], name
        assert OPEN_HAT not in played[Instrument.DRUMS], name
    verse = play_section(chorus(Players(hat="ride"), dyn=2), 7)
    assert RIDE not in {note.pitch for note in verse.part(Instrument.DRUMS).notes}


# ----------------------------------------------------------------------------- the ghosts


def ghosts(section: Section) -> int:
    notes = play_section(section, 7).part(Instrument.DRUMS).notes
    return sum(1 for note in notes if note.pitch == SNARE and note.velocity == SNARE_GHOST)


def test_a_style_may_ask_for_no_ghost_notes_and_nothing_else_moves() -> None:
    with_, without = chorus(), chorus(Players(ghosts=False))
    assert ghosts(with_) > 0
    assert ghosts(without) == 0
    loud = [n for n in play_section(with_, 7).part(Instrument.DRUMS).notes]
    kept = [n for n in loud if not (n.pitch == SNARE and n.velocity == SNARE_GHOST)]
    assert tuple(kept) == play_section(without, 7).part(Instrument.DRUMS).notes


# -------------------------------------------------------------------------- who sits out


def test_who_is_not_in_the_band_plays_nothing_whoever_wrote_them_a_part() -> None:
    out = Players(sits_out=(Instrument.KEYS, Instrument.GUITAR_DOUBLE))
    for name, played in both(out):
        assert played[Instrument.KEYS] == (), name
        assert played[Instrument.GUITAR_DOUBLE] == (), name
        assert played[Instrument.GUITAR], name
    for name, played in both(None):
        assert played[Instrument.KEYS], name
        assert played[Instrument.GUITAR_DOUBLE], name


def test_leaving_somebody_out_moves_nobody_elses_notes() -> None:
    out = Players(sits_out=(Instrument.KEYS,))
    for (_, with_), (_, without) in zip(both(None), both(out), strict=True):
        for instrument in (Instrument.DRUMS, Instrument.BASS, Instrument.GUITAR, Instrument.LEAD):
            assert with_[instrument] == without[instrument]


# --------------------------------------------------------------------- the guitar's figure


@pytest.mark.parametrize("figure", sorted(FIGURES))
@pytest.mark.parametrize("feel", list(Feel))
def test_every_figure_is_playable_in_every_feel(figure: str, feel: Feel) -> None:
    score = play_section(chorus(Players(guitar=figure), feel=feel), 7)
    assert score.part(Instrument.GUITAR).notes
    assert validate(score) == ()


def test_a_clipped_guitar_is_short_strokes_and_a_ringing_one_is_few_and_long() -> None:
    def guitar(figure: str) -> tuple[int, float]:
        notes = play_section(chorus(Players(guitar=figure), dyn=3), 7).part(Instrument.GUITAR).notes
        starts = {round(note.start_beats, 1) for note in notes}
        return len(starts), max(note.duration_beats for note in notes)

    plain, clipped, ringing = guitar(""), guitar("clipped"), guitar("ringing")
    assert clipped[1] < plain[1] < ringing[1]
    assert ringing[0] < clipped[0] < plain[0]


# ------------------------------------------------------------------------------ the files


def test_a_song_carries_its_styles_players_in_every_section_and_after_a_jump() -> None:
    spec = SongSpec(title="t", key=7, scale="minor", seconds=120, seed=3, bpm=120, style="duo")
    form = plan_song(spec, 120.0, STYLES).form
    wanted = Players(ghosts=False, sits_out=(Instrument.KEYS, Instrument.GUITAR_DOUBLE))
    assert {section.players for section in form} == {wanted}
    assert {section.players for section in continue_from(form[2], "chorus", 9, 60.0)} == {wanted}
    for index, section in enumerate(form):
        score = play_section(section, spec.seed + index)
        assert not score.part(Instrument.KEYS).notes
        assert validate(score) == ()


def test_arena_and_a_song_with_no_style_keep_the_band_as_it_was() -> None:
    assert STYLES["arena"].players is None
    for style in ("arena", ""):
        spec = SongSpec(title="t", key=7, scale="minor", seconds=120, seed=3, bpm=140, style=style)
        assert {section.players for section in plan_song(spec, 120.0, STYLES).form} == {None}


def test_every_style_file_plays_clean_on_the_floor() -> None:
    for name, style in STYLES.items():
        spec = SongSpec(
            title="t", key=2, scale=style.scales[0], feel=style.feels[0], seconds=100, seed=4,
            bpm=style.bpm[0], style=name,
        )  # fmt: skip
        for index, section in enumerate(plan_song(spec, 120.0, STYLES).form):
            assert validate(play_section(section, 4 + index)) == (), (name, section.name)


@pytest.mark.parametrize(
    "players",
    [
        'guitar = "funky"',
        'hat = "splash"',
        'sits_out = ["SAX"]',
        "volume = 11",
    ],
)
def test_a_style_file_with_players_nobody_has_says_so_when_loaded(
    tmp_path: Path, players: str
) -> None:
    text = (ROOT / "styles" / "arena.toml").read_text(encoding="utf-8")
    (tmp_path / "odd.toml").write_text(f"{text}\n[players]\n{players}\n", encoding="utf-8")
    with pytest.raises(SetlistError):
        load_styles(tmp_path)


def test_players_are_refused_what_they_cannot_be() -> None:
    with pytest.raises(ValidationError):
        Players.model_validate({"hat": "open-ish"})
