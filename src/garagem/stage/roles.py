"""Where `session.toml`'s roles meet the band's instruments.

`session.toml` names roles; the engines name instruments. This is the one place the two
vocabularies meet, and it is a table rather than a convention so a renamed track cannot
quietly send the bass to the drum machine. It moved here from `scripts/jam.py` when a second
script, the sound check, needed it (ADR-028).
"""

from __future__ import annotations

from typing import Final

from garagem.daw import ClipAddress, DawPort, SessionSpec
from garagem.domain import Instrument
from garagem.setlist import Song

ROLE_TO_INSTRUMENT: Final[dict[str, Instrument]] = {
    "drums": Instrument.DRUMS,
    "bass": Instrument.BASS,
    "guitar": Instrument.GUITAR,
    "keys": Instrument.KEYS,
    "lead": Instrument.LEAD,
    "guitar_double": Instrument.GUITAR_DOUBLE,
}

# Roles a Set may leave out and still be played. The second guitar is new in Phase 8 and
# made from the first (ADR-028): a Set without its track plays one guitar, as it always did.
OPTIONAL_ROLES: Final[frozenset[str]] = frozenset({"guitar_double"})


# The keyboard player's other instrument (ADR-034). Not in the table above, because it is not
# another player: a song's KEY part is sent here or to the organ, never to both.
SYNTH: Final = "synth"


def tracks_of(spec: SessionSpec, *, synth: bool = False) -> dict[Instrument, int]:
    """Which Live track each instrument plays on, from the Set spec. With `synth`, the keys are
    on the synth's track, if the spec has one."""
    tracks = {
        ROLE_TO_INSTRUMENT[track.role]: track.index
        for track in spec.tracks
        if track.role in ROLE_TO_INSTRUMENT
    }
    if synth and (index := _synth_track(spec)) is not None:
        tracks[Instrument.KEYS] = index
    return tracks


def _synth_track(spec: SessionSpec) -> int | None:
    return next((track.index for track in spec.tracks if track.role == SYNTH), None)


def tracks_for(spec: SessionSpec, song: Song, daw: DawPort) -> dict[Instrument, int]:
    """The tracks `song` plays on in the open Set. A song for the synth, in a Set that has no
    such track, plays its keys on the organ."""
    index = _synth_track(spec)
    asked = any(s.players is not None and s.players.keys == SYNTH for s in song.form)
    return tracks_of(spec, synth=asked and index is not None and index < len(daw.track_names()))


def rest_the_other_keys(daw: DawPort, spec: SessionSpec, tracks: dict[Instrument, int]) -> None:
    """Empty the slots of whichever keyboard is not playing, before the transport starts.

    A scene launches every track it has a clip on, and nobody writes to this one: what an
    earlier song left there would play under this one.
    """
    both = {tracks_of(spec).get(Instrument.KEYS), _synth_track(spec)}
    present = len(daw.track_names())
    scenes = min(len(spec.scenes), daw.scene_count())
    for track in both - {tracks.get(Instrument.KEYS)}:
        if track is None or track >= present:
            continue
        for scene in range(scenes):
            at = ClipAddress(track=track, scene=scene)
            if daw.has_clip(at):
                daw.delete_clip(at)


def missing_roles(spec: SessionSpec) -> list[str]:
    """The roles the band cannot play without and the Set does not have."""
    present = {track.role for track in spec.tracks}
    return sorted(set(ROLE_TO_INSTRUMENT) - OPTIONAL_ROLES - present)


def palms_of(spec: SessionSpec) -> dict[Instrument, int]:
    """The velocity each guitar's sampler splits palm mute from sustain at (ADR-028)."""
    return {
        ROLE_TO_INSTRUMENT[track.role]: track.palm_mute_below
        for track in spec.tracks
        if track.role in ROLE_TO_INSTRUMENT and track.palm_mute_below is not None
    }


def pitches_of(spec: SessionSpec) -> dict[Instrument, dict[int, int]]:
    """What each instrument's Live device answers to, from the Set spec (ADR-013)."""
    return {
        ROLE_TO_INSTRUMENT[track.role]: dict(track.pitches)
        for track in spec.tracks
        if track.role in ROLE_TO_INSTRUMENT and track.pitches
    }
