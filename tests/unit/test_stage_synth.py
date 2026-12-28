"""The SYNTH track (ADR-034): one keyboard part, two places it can be played."""

from __future__ import annotations

from pathlib import Path

import pytest

from garagem.daw import (
    ClipAddress,
    FakeDawAdapter,
    SessionSpecError,
    diff_session,
    ensure_clip,
    in_the_way,
    load_session,
    observe,
)
from garagem.domain import Instrument, Players
from garagem.setlist import Song, direction_for, load_setlist, load_styles, sketch
from garagem.stage import rest_the_other_keys, tracks_for, tracks_of

ROOT = Path(__file__).resolve().parents[2]
SPEC = load_session(ROOT / "session.toml")
BY_ROLE = {track.role: track.index for track in SPEC.tracks}
ORGAN, SYNTH = BY_ROLE["keys"], BY_ROLE["synth"]
STYLES = load_styles(ROOT / "styles")


def a_set(tracks: int = len(SPEC.tracks)) -> FakeDawAdapter:
    return FakeDawAdapter(
        track_names=[track.name for track in SPEC.tracks[:tracks]],
        device_names=[(track.instrument or "Drift",) for track in SPEC.tracks[:tracks]],
        scenes=len(SPEC.scenes),
        tempo_bpm=SPEC.tempo_bpm,
    )


def a_song(players: Players | None) -> Song:
    song = load_setlist(ROOT / "setlists" / "arrangement.json").songs[0]
    form = tuple(section.model_copy(update={"players": players}) for section in song.form)
    return song.model_copy(update={"form": form})


ON_SYNTH = a_song(Players(keys="synth"))


def test_a_songs_keys_go_where_its_style_says_and_nobody_else_moves() -> None:
    organ = tracks_for(SPEC, a_song(Players()), a_set())
    synth = tracks_for(SPEC, ON_SYNTH, a_set())
    assert organ == tracks_for(SPEC, a_song(None), a_set()) == tracks_of(SPEC)
    assert (organ.pop(Instrument.KEYS), synth.pop(Instrument.KEYS)) == (ORGAN, SYNTH)
    assert organ == synth


def test_without_the_track_the_song_plays_on_the_organ() -> None:
    daw = a_set(SYNTH)
    tracks = tracks_for(SPEC, ON_SYNTH, daw)
    assert tracks[Instrument.KEYS] == ORGAN
    rest_the_other_keys(daw, SPEC, tracks)
    missing = diff_session(SPEC, observe(daw))
    assert [d.kind for d in missing] == ["missing_optional_track"]
    assert in_the_way(missing) == ()


@pytest.mark.parametrize(("song", "idle"), [(ON_SYNTH, ORGAN), (a_song(None), SYNTH)])
def test_what_an_earlier_song_left_on_the_other_keyboard_is_gone(song: Song, idle: int) -> None:
    daw = a_set()
    every = [
        ClipAddress(track=track, scene=scene)
        for track in range(len(SPEC.tracks))
        for scene in range(len(SPEC.scenes))
    ]
    for at in every:
        ensure_clip(daw, at, 16.0)
    rest_the_other_keys(daw, SPEC, tracks_for(SPEC, song, daw))
    assert {at.track for at in every if not daw.has_clip(at)} == {idle}
    assert sum(not daw.has_clip(at) for at in every) == len(SPEC.scenes)
    # Again, on slots already empty.
    rest_the_other_keys(daw, SPEC, tracks_for(SPEC, song, daw))


def test_an_optional_track_before_the_bands_is_refused(tmp_path: Path) -> None:
    text = (ROOT / "session.toml").read_text(encoding="utf-8")
    path = tmp_path / "session.toml"
    path.write_text(text.replace('role = "bass"', 'role = "bass"\noptional = true'), "utf-8")
    with pytest.raises(SessionSpecError, match="after every other"):
        load_session(path)


def test_the_songwriter_is_told_when_its_keyboard_is_a_synth() -> None:
    assert "synthesiser" in direction_for(sketch(STYLES["groove"], "x", 1), STYLES)
    assert "synthesiser" not in direction_for(sketch(STYLES["arena"], "x", 1), STYLES)


def test_every_facet_of_groove_is_on_the_synth_without_a_second_guitar() -> None:
    groove = STYLES["groove"]
    assert groove.facet_names == ("classic", "psych", "dance", "pop-soul")
    for name in groove.facet_names:
        players = groove.as_facet(name).players
        assert players is not None and players.keys == "synth"
        assert players.sits_out == (Instrument.GUITAR_DOUBLE,)
