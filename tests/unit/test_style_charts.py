"""A style's own chords (ADR-032): chart words, the arranger that reads them, the files."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from garagem.agents.songwriter import plan_song
from garagem.domain import Chord, Feel, Quality
from garagem.engines import SongBrief, arrange, play_section
from garagem.engines.arranger import CHORUS, RIFF, VERSE, chord_named
from garagem.setlist import SongSpec
from garagem.setlist.style import Style, load_styles
from garagem.theory import TheoryError, validate

ROOT = Path(__file__).resolve().parents[2]
STYLES = load_styles(ROOT / "styles")
E = 4


def brief(**changes: object) -> SongBrief:
    fields: dict[str, object] = {
        "key": E,
        "scale": "minor",
        "bpm": 136.0,
        "feel": Feel.STRAIGHT8,
        "minimum_seconds": 200.0,
    }
    return SongBrief.model_validate({**fields, **changes})


def style(**changes: object) -> Style:
    fields: dict[str, object] = {
        "name": "test",
        "summary": "a test",
        "direction": "play",
        "feels": ["straight8"],
        "scales": ["minor"],
        "bpm": [120, 130],
    }
    return Style.model_validate({**fields, **changes})


@pytest.mark.parametrize(
    ("name", "chord"),
    [
        ("1", Chord(root=4, quality=Quality.MAJOR)),
        ("1m", Chord(root=4, quality=Quality.MINOR)),
        ("b7", Chord(root=2, quality=Quality.MAJOR)),
        ("b6", Chord(root=0, quality=Quality.MAJOR)),
        ("b3", Chord(root=7, quality=Quality.MAJOR)),
        ("6m", Chord(root=1, quality=Quality.MINOR)),
        ("4", Chord(root=9, quality=Quality.MAJOR)),
        ("1m7", Chord(root=4, quality=Quality.MIN7)),
        ("4maj7", Chord(root=9, quality=Quality.MAJ7)),
        ("57", Chord(root=11, quality=Quality.DOM7)),
        ("b77", Chord(root=2, quality=Quality.DOM7)),
    ],
)
def test_a_chart_word_is_the_same_chord_whatever_the_songs_scale(name: str, chord: Chord) -> None:
    assert chord_named(E, name) == chord


@pytest.mark.parametrize("name", ["", "8", "0", "#4", "bb7", "7b", "IV", "4M", "17m", "1m9"])
def test_a_word_that_names_no_chord_says_how_one_is_written(name: str) -> None:
    with pytest.raises(TheoryError, match="b7 or 6m"):
        chord_named(E, name)


def test_a_kind_the_style_wrote_takes_its_chords_and_the_rest_stay_diatonic() -> None:
    plain = arrange(brief(), 7)
    styled = arrange(brief(charts={VERSE: (("1m", "b3", "b7", "4"),)}), 7)

    assert [s.name for s in styled] == [s.name for s in plain]
    wanted = tuple(chord_named(E, name) for name in ("1m", "b3", "b7", "4"))
    for ours, theirs in zip(styled, plain, strict=True):
        if ours.name == VERSE:
            assert ours.chart.chords == wanted
        else:
            assert ours == theirs


def test_a_song_with_no_style_is_arranged_as_it_always_was() -> None:
    assert arrange(brief(charts={}), 7) == arrange(brief(), 7)


def test_a_style_is_refused_for_a_mode_a_section_or_a_chord_nobody_has() -> None:
    with pytest.raises(ValidationError, match="major or minor"):
        style(charts={"dorian": {VERSE: [["1m"]]}})
    with pytest.raises(ValidationError, match="no section is called"):
        style(charts={"minor": {"refrain": [["1m"]]}})
    with pytest.raises(ValidationError, match="b7 or 6m"):
        style(charts={"minor": {VERSE: [["Em"]]}})
    with pytest.raises(ValidationError, match="at least one chord"):
        style(charts={"minor": {VERSE: []}})


def test_a_style_hands_a_song_the_charts_of_its_own_mode() -> None:
    both = style(charts={"minor": {VERSE: [["1m"]]}, "major": {CHORUS: [["1"]]}})
    assert both.charts_for("minor") == {VERSE: (("1m",),)}
    assert both.charts_for("major") == {CHORUS: (("1",),)}
    assert style().charts_for("minor") == {}


def spec(scale: str, seed: int, name: str = "arena") -> SongSpec:
    return SongSpec(
        title="t", key=seed % 12, scale=scale, feel=Feel.STRAIGHT8, seconds=200.0, seed=seed,
        bpm=136.0, style=name,
    )  # fmt: skip


@pytest.mark.parametrize("scale", ["minor", "major"])
def test_an_arena_song_is_planned_on_the_styles_chords(scale: str) -> None:
    arena = STYLES["arena"]
    for seed in range(12):
        song = spec(scale, seed)
        for section in plan_song(song, 136.0, STYLES).form:
            rows = arena.charts_for(scale).get(section.name)
            if rows is None:
                continue
            allowed = {tuple(chord_named(song.key, name) for name in row) for row in rows}
            assert section.chart.chords in allowed


def test_arena_leaves_the_chorus_of_a_major_song_off_one_four_five() -> None:
    """What "juvenil" was read as (phase-10-findings §3): I, IV and V and nothing else."""
    for row in STYLES["arena"].charts["major"][CHORUS]:
        assert any(name.startswith("b") for name in row)


def test_a_style_without_charts_plans_what_no_style_plans() -> None:
    assert "desert" in STYLES and not STYLES["desert"].charts
    styled = plan_song(spec("minor", 3, "desert"), 136.0, STYLES).form
    plain = plan_song(spec("minor", 3, ""), 136.0, STYLES).form
    # The same form and chords; what desert adds is how its players play them (stage D).
    assert tuple(s.model_copy(update={"players": None}) for s in styled) == plain


@pytest.mark.parametrize("scale", ["minor", "major"])
def test_the_players_break_no_rule_on_chords_from_outside_the_key(scale: str) -> None:
    for seed in range(6):
        form = plan_song(spec(scale, seed), 136.0, STYLES).form
        assert form[0].name == RIFF
        for index, section in enumerate(form):
            assert validate(play_section(section, seed + index)) == ()
