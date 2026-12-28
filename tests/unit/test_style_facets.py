"""The facets of a style (ADR-034): the kinds of song one band writes, and who reads them."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from garagem.agents.songwriter import plan_song
from garagem.domain import Feel
from garagem.engines import completed, play_section
from garagem.setlist import (
    CLASSIC,
    SetlistError,
    SongSpec,
    Style,
    composed_as,
    direction_for,
    facet_for,
    load_setlist,
    load_spec,
    load_styles,
    render_spec,
    sketch,
)
from garagem.setlist.setlist import SetlistSpec
from garagem.theory import repair

ROOT = Path(__file__).resolve().parents[2]
STYLES = load_styles(ROOT / "styles")
BPM = 132.0
EVERY = [(style, facet) for style, each in STYLES.items() for facet in each.facet_names]


def style(*facets: dict[str, object], **changes: object) -> Style:
    fields: dict[str, object] = {
        "name": "test",
        "summary": "fast",
        "reference": "A Band",
        "direction": "Play fast.",
        "feels": ["straight8"],
        "scales": ["minor"],
        "bpm": [150, 160],
        "charts": {"minor": {"verse": [["1m", "b7"]]}},
        "players": {"hat": "closed"},
        "facets": facets,
    }
    return Style.model_validate({**fields, **changes})


SLOW: dict[str, object] = {"name": "slow", "summary": "slow", "direction": "Play slowly."}


# ----------------------------------------------------------------- one facet of one style


def test_a_facet_says_what_it_changes_and_the_rest_is_the_styles() -> None:
    slow = style({**SLOW, "bpm": [70, 80]}).as_facet("slow")
    assert (slow.name, slow.direction, slow.bpm) == ("test", "Play slowly.", (70, 80))
    assert slow.reference == "A Band" and slow.feels == (Feel.STRAIGHT8,)
    assert slow.charts == style().charts and slow.players == style().players


def test_the_classic_is_the_style_itself_by_either_name() -> None:
    whole = style(SLOW)
    assert whole.as_facet("") is whole and whole.as_facet(CLASSIC) is whole


def test_a_facet_nobody_wrote_is_refused_with_the_ones_there_are() -> None:
    with pytest.raises(SetlistError, match="no 'loud'; there are classic, slow"):
        style(SLOW).as_facet("loud")


@pytest.mark.parametrize(
    "facets",
    [
        ({**SLOW, "name": "classic"},),
        (SLOW, SLOW),
        ({**SLOW, "charts": {"minor": {"verse": [["9m"]]}}},),
        ({**SLOW, "players": {"guitar": "twangy"}},),
        ({**SLOW, "bpm": [90, 70]},),
    ],
)
def test_a_facet_that_could_not_be_played_is_refused_when_the_style_loads(
    facets: tuple[dict[str, object], ...],
) -> None:
    with pytest.raises(ValidationError):
        style(*facets)


# --------------------------------------------------------------------- which one it will be


def test_a_band_plays_every_kind_of_song_it_has_before_it_plays_one_twice() -> None:
    band = STYLES["arena"]
    used: Counter[str] = Counter()
    for seed in range(len(band.facet_names)):
        used[facet_for(band, used, seed)] += 1
    assert set(used) == set(band.facet_names) and set(used.values()) == {1}


def test_the_seed_settles_the_ties_and_the_same_seed_settles_them_the_same_way() -> None:
    band = STYLES["arena"]
    drawn = [facet_for(band, {}, seed) for seed in range(60)]
    assert drawn == [facet_for(band, {}, seed) for seed in range(60)]
    assert set(drawn) == set(band.facet_names)


# ------------------------------------------------------------------- what a song in one is


def test_a_song_in_a_facet_is_told_the_facets_words_and_not_the_styles() -> None:
    song = sketch(STYLES["riff-stops"], "x", 5, facet="velvet")
    told = direction_for(song, STYLES)
    assert "heads nod" in told and "Fast, sharp indie rock" not in told
    assert "The band to think of: Arctic Monkeys." in told
    assert song.bpm is not None and song.bpm <= 97


def test_a_classic_song_is_the_song_the_style_always_sketched() -> None:
    song = sketch(STYLES["arena"], "x", 5, facet=CLASSIC)
    assert song == sketch(STYLES["arena"], "x", 5) and song.facet == ""


def test_a_songs_facet_is_kept_in_the_concerts_file_and_left_out_when_it_has_none(
    tmp_path: Path,
) -> None:
    songs = (
        sketch(STYLES["arena"], "a", 5, facet="anthem"),
        sketch(STYLES["arena"], "b", 6),
    )
    text = render_spec(SetlistSpec(name="t", songs=songs))
    assert text.count("facet") == 1
    (tmp_path / "t.toml").write_text(text, encoding="utf-8")
    assert load_spec(tmp_path / "t.toml").songs == songs


@pytest.mark.parametrize(("name", "facet"), EVERY)
def test_every_facet_is_arranged_and_played_with_nothing_left_to_repair(
    name: str, facet: str
) -> None:
    whole = STYLES[name].as_facet(facet)
    for seed in range(6):
        song = sketch(STYLES[name], "x", seed, facet=facet)
        planned = plan_song(song, BPM, STYLES)
        assert planned.asked
        assert {"verse", "chorus"} <= {section.name for section in planned.form}
        assert all(section.players == whole.players for section in planned.form)
        assert sum(section.total_seconds() for section in planned.form) < 330
        for index, section in enumerate(planned.form):
            _, left = repair(completed(play_section(section, seed + index)))
            assert not left, (section.name, [violation.rule for violation in left])


def test_no_facet_names_its_band_inside_its_direction() -> None:
    for name, facet in EVERY:
        whole = STYLES[name].as_facet(facet)
        assert whole.reference not in whole.direction


# --------------------------------------------------------------------- nothing composed moves


def test_the_show_that_was_written_before_facets_is_still_the_show_that_was_asked_for() -> None:
    spec = load_spec(ROOT / "setlists" / "show.toml")
    bakes = {song.title: song for song in load_setlist(ROOT / "setlists" / "show.json").songs}
    old = [song for song in spec.songs if not song.facet and song.title in bakes]
    assert old
    for asked in old:
        assert composed_as(asked, bakes[asked.title], BPM), asked.title


def test_a_song_whose_facet_changed_is_no_longer_what_was_written() -> None:
    baked = load_setlist(ROOT / "setlists" / "show.json").songs[-1]
    asked = SongSpec(
        **{field: getattr(baked, field) for field in ("title", "key", "scale", "feel", "seconds")},
        seed=baked.seed,
        bpm=baked.bpm,
        style=baked.style,
        facet=baked.facet,
        notes=baked.notes,
    )
    assert composed_as(asked, baked, BPM)
    assert not composed_as(asked.model_copy(update={"facet": "another"}), baked, BPM)
