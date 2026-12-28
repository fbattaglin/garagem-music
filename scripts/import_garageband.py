"""Rebuilds GarageBand's guitars, basses and drum kits as Live presets, from this Mac (ADR-029).

    uv run python scripts/import_garageband.py --dry-run    # what would be built; writes nothing
    uv run python scripts/import_garageband.py              # every preset
    uv run python scripts/import_garageband.py --only drums --only bass
    uv run python scripts/import_garageband.py --palm-mute-below 80

Live 12 Lite cannot open GarageBand's instruments (EXS is Logic's format, and Lite has no
Sampler), so each becomes an Instrument Rack of Simplers, one per sample, zoned by key and
velocity:

- **Guitars:** the Vintage Strat and the Warm Electric, every string sampled ringing and
  palm-muted. Each note is played on one string, the lowest that reaches it in the first frets,
  and velocities under `palm_mute_below` play the palm mute. The rack sits inside another,
  followed by Lite's Saturator and an EQ Three standing in for a speaker cabinet. Each guitar
  comes twice: a crunch for GTR (the indie verse) and a heavier one for GTR 2 (the arena chorus).
  And once more as a lead (ADR-031): the same strings ringing at every velocity, driven hard
  enough to sing, through a brighter speaker. The Strat also comes as a nearly clean lead and
  the Warm Electric as a fuzz, to choose from by ear.
- **Basses:** Picked Rock and Fingerstyle, in their five velocity layers, an octave below where
  GarageBand maps them, so the band's low E is the string's.
- **Kits:** Drum Kit Designer's SoCal and Heavy, each piece on the note the band writes for it
  (`sounds/kit.py`), so `session.toml`'s `pitches` for the kit is empty.

Their knobs are starting points; the sound is chosen by ear in Live (ADR-028). The split is read
from `session.toml`'s guitar track, or `--palm-mute-below`, and must be the number the track
declares: the band clamps every guitar note to it on the way out.

Nothing is downloaded. Apple's files are only read, and audio is decoded with macOS's own
`afconvert`. The WAVs and the preset go into Live's User Library, never into this repository.
Running it twice writes nothing the second time, so it can run while Live has the Set open.
"""

from __future__ import annotations

import argparse
import gzip
import os
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from garagem.daw import SessionSpecError, load_session
from garagem.sounds.audio import cut
from garagem.sounds.exs import ExsError, ExsInstrument, ExsSample, ExsZone, parse_exs
from garagem.sounds.kit import KitError, kit_parts
from garagem.sounds.live_preset import (
    Chain,
    Effect,
    PresetTemplateError,
    SampleFile,
    Voice,
    instrument_rack,
)
from garagem.sounds.mapping import (
    BASS_OCTAVE_DOWN,
    Part,
    guitar_parts,
    lead_parts,
    multisample_parts,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SESSION = ROOT / "session.toml"

LOGIC_INSTRUMENTS: Final = Path("/Library/Application Support/Logic/Sampler Instruments")
# Where GarageBand keeps the audio its instruments play, consolidated or one file per note.
SAMPLE_ROOTS: Final = (
    Path("/Library/Application Support/Logic/EXS Factory Samples"),
    Path("/Library/Application Support/GarageBand/Instrument Library/Sampler/Sampler Files"),
)
USER_LIBRARY: Final = Path.home() / "Music" / "Ableton" / "User Library"
PRESETS: Final = Path("Presets") / "Instruments" / "Instrument Rack" / "GARAGEM"
SAMPLES: Final = Path("Samples") / "GARAGEM"
# Presets of the installed Live's own: the rack and Simpler every chain is copied from, and the
# two devices after them.
CORE_LIBRARY: Final = Path("Contents/App-Resources/Core Library")
RACK_TEMPLATE: Final = Path("Racks/Instrument Racks/Guitar/Guitar Electric Clean.adg")
SATURATOR_TEMPLATE: Final = Path("Devices/Audio Effects/Saturator/Analog Clip.adv")
EQ_TEMPLATE: Final = Path("Devices/Audio Effects/EQ Three/Hi.adv")
COMPRESSOR_TEMPLATE: Final = Path("Devices/Audio Effects/Compressor/Generic Compressor.adv")

# A muted chug is written at most around 82 and a ringing strum at least around 75; the band
# clamps both to this split (`engines.guitar.articulated`), so it moves a few notes, never many.
DEFAULT_PALM_MUTE_BELOW: Final = 80
# Where the hard-picked ringing note begins (ADR-031). The band writes a ringing strum at
# 87 in a bridge and at 100 in a chorus, ten more on the beat (`engines/guitar.py`), and the
# humaniser moves each by up to 12. Logic's own proportions put the hard pick at 122, which
# only the last chorus's accents reached: every chorus heard in Phase 8 was soft-picked. At 98
# a chorus is mostly hard-picked and a bridge mostly soft, and a strum near the line takes
# either sample, which is also what keeps a run of eighths from being one sample repeated.
DEFAULT_HARD_FROM: Final = 98
# GarageBand's samples peak near 0 dBFS, and a power chord is three of them: 12 dB of room
# keeps the chord out of clipping before the Saturator, which is where the drive belongs. The
# sustain and the velocity's pull on the volume are the template's, which the Strat was
# approved with: a held chord fades over the Simpler's 21-second decay, under the string's own.
GUITAR_VOICE: Final = Voice(
    volume_db=-12.0, release_ms=150.0, voices=12, sustain_db=-70.0, velocity_to_volume=0.35
)
# A held note rings as long as the string does and stops when it is let go; four voices let one
# note ring into the next without a click. As even as the guitar: a rock bass is.
BASS_VOICE: Final = Voice(
    volume_db=-12.0, release_ms=100.0, voices=4, sustain_db=0.0, velocity_to_volume=0.35
)
# Every hit rings out, as in Core Library's own kits: a release of a minute means a note's end
# never cuts a cymbal. Two voices per layer let a hit ring under the next. Drum Kit Designer's
# layers are normalised and its zone levels assume Logic's velocity curve (a soft kick is set
# 8 dB above a hard one), so velocity carries the dynamics in full.
KIT_VOICE: Final = Voice(
    volume_db=-10.0, release_ms=60000.0, voices=2, sustain_db=0.0, velocity_to_volume=1.0
)


# Saturator's curves, as Live 12 numbers them: 0 Analog Clip, 1 Soft Sine, 2 Bass Shaper,
# 3 Medium, 4 Hard, 5 Sinoid Fold, 6 Digital Clip. Until 2026-12-28 this file called 2 "medium"
# and 3 "hard", from a list without the Bass Shaper. Only the names were wrong: every sound
# built with them was approved by ear, so the numbers stay.
SOFT_SINE: Final = "1"
BASS_SHAPER: Final = "2"
MEDIUM_CURVE: Final = "3"
DIGITAL_CLIP: Final = "6"
# EQ Three's gains are amplitudes: 1 is 0 dB.
UNITY: Final = "1"
MINUS_3_DB: Final = "0.708"
MINUS_6_DB: Final = "0.5"
MINUS_9_DB: Final = "0.355"
MINUS_15_DB: Final = "0.178"

# The rhythm guitars' speaker: lows under 120 Hz down 6 dB so the drive does not turn to mud,
# the mids where the guitar lives left alone, highs over 5 kHz down 15 dB, which is roughly
# where a guitar speaker gives up. Every band is set: the template is Core Library's "Hi", which
# silences the lows and the mids, and a band left out keeps its -70 dB (phase-8-findings §4).
CABINET: Final = (
    ("GainLo", MINUS_6_DB),
    ("FreqLo", "120"),
    ("GainMid", UNITY),
    ("GainHi", MINUS_15_DB),
    ("FreqHi", "5000"),
)


@dataclass(frozen=True)
class Drive:
    """What follows the samples: a Saturator, then an EQ Three for a cabinet."""

    suffix: str
    pre_drive_db: float
    curve: str
    post_drive_db: float
    cabinet: tuple[tuple[str, str], ...] = CABINET


# Starting points, to be moved by ear in Live.
CRUNCH: Final = Drive(suffix="", pre_drive_db=15.0, curve=BASS_SHAPER, post_drive_db=-12.0)
HEAVY: Final = Drive(suffix=" Heavy", pre_drive_db=27.0, curve=MEDIUM_CURVE, post_drive_db=-20.0)
# The lead's voice (ADR-031 stage F): the heavy drive's curve, which holds a single note
# up as it dies and so makes it sing, and a brighter speaker than the rhythm guitars', highs
# down 6 dB where theirs are down 15, so the line is heard over two of them. Its samples have
# no palm mute: see `lead_parts`.
LEAD: Final = Drive(
    suffix=" Lead",
    pre_drive_db=24.0,
    curve=MEDIUM_CURVE,
    post_drive_db=-18.0,
    cabinet=(
        ("GainLo", MINUS_6_DB),
        ("FreqLo", "120"),
        ("GainMid", UNITY),
        ("GainHi", MINUS_6_DB),
        ("FreqHi", "5000"),
    ),
)
# Two more to choose from (2026-12-28). Their output levels come from an estimate over the
# samples themselves, so a swap in Live compares the tone and not the volume.
#
# Nearly clean: a soft curve barely touched, and most of the pick's brightness left in.
CLEAN_LEAD: Final = Drive(
    suffix=" Lead Clean",
    pre_drive_db=4.0,
    curve=SOFT_SINE,
    post_drive_db=-3.0,
    cabinet=(
        ("GainLo", MINUS_6_DB),
        ("FreqLo", "120"),
        ("GainMid", UNITY),
        ("GainHi", MINUS_3_DB),
        ("FreqHi", "5000"),
    ),
)
# A fuzz: all the drive the device has, into a flat clip, so a note is a buzzing block that
# hardly fades. More body than the lead, and a darker top, where a flat clip turns to fizz.
FUZZ_LEAD: Final = Drive(
    suffix=" Lead Fuzz",
    pre_drive_db=36.0,
    curve=DIGITAL_CLIP,
    post_drive_db=-23.0,
    cabinet=(
        ("GainLo", MINUS_3_DB),
        ("FreqLo", "120"),
        ("GainMid", UNITY),
        ("GainHi", MINUS_9_DB),
        ("FreqHi", "5000"),
    ),
)


@dataclass(frozen=True)
class Squeeze:
    """A compressor: how loud a note gets before it is held back, and how hard.

    `threshold_db` becomes the amplitude Live stores. `attack_ms` is how long the start of a
    note is let through untouched, which is where a drum's hit and a pick's click are.
    """

    threshold_db: float
    ratio: float
    attack_ms: float
    release_ms: float


@dataclass(frozen=True)
class Grit:
    """A little Saturator: harmonics that let a low note be heard on a small speaker."""

    pre_drive_db: float
    post_drive_db: float


# The bass and the kit were dry through all of Phase 8 (ADR-031). Both are starting points,
# to be moved by ear in Live, as the guitars' drive was.
#
# The bass is evened out first and then given some grit: a picked bass jumps between notes,
# and a rock bass is the one part that must not. The grit comes after, so it is the same on a
# quiet note and a loud one.
BASS_SQUEEZE: Final = Squeeze(threshold_db=-20.0, ratio=4.0, attack_ms=12.0, release_ms=120.0)
BASS_GRIT: Final = Grit(pre_drive_db=8.0, post_drive_db=-6.0)
# The kit is squeezed with a slow attack, which lets each hit through and pulls up what rings
# after it: the room, the shell, the tail of a cymbal. That is most of what makes a sampled
# kit sound played in one place. Then a touch of grit holds the loudest hits together.
KIT_SQUEEZE: Final = Squeeze(threshold_db=-18.0, ratio=3.0, attack_ms=25.0, release_ms=90.0)
KIT_GRIT: Final = Grit(pre_drive_db=4.0, post_drive_db=-3.0)


@dataclass(frozen=True)
class Source:
    name: str
    # Under `LOGIC_INSTRUMENTS`.
    exs: Path
    # The leads a guitar is also built as. A bass and a kit have none.
    leads: tuple[Drive, ...] = ()


GUITARS: Final = (
    Source("GB Vintage Strat", Path("08 Guitars/Vintage Strat.exs"), (LEAD, CLEAN_LEAD)),
    Source("GB Warm Electric", Path("08 Guitars/Warm Electric.exs"), (LEAD, FUZZ_LEAD)),
)
ELECTRIC_BASS: Final = Path("02 Bass/02 Electric Bass")
BASSES: Final = (
    Source("GB Picked Rock Bass", ELECTRIC_BASS / "Picked Rock Bass.exs"),
    Source("GB Fingerstyle Bass", ELECTRIC_BASS / "Fingerstyle Electric Bass.exs"),
)
DRUM_KIT_DESIGNER: Final = Path(
    "03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer/Stereo"
)
KITS: Final = (
    Source("GB SoCal Kit", DRUM_KIT_DESIGNER / "SoCal Kit.exs"),
    Source("GB Heavy Kit", DRUM_KIT_DESIGNER / "Heavy Kit.exs"),
)
FAMILIES: Final = {"guitar": GUITARS, "bass": BASSES, "drums": KITS}
DRIVES: Final = (CRUNCH, HEAVY)


@dataclass(frozen=True)
class Preset:
    name: str
    voice: Voice
    effects: tuple[Effect, ...]
    # Its own zones, when they are not the instrument's: the lead rings where a rhythm guitar
    # mutes. Always zones the instrument's parts also play, so the samples are written once.
    parts: tuple[Part, ...] | None = None


@dataclass(frozen=True)
class Templates:
    rack: str
    saturator: str
    eq: str
    compressor: str


class NotOnThisMacError(RuntimeError):
    """Something the import needs is not where it should be, said in plain words."""


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(argv)
    families = list(dict.fromkeys(args.only or FAMILIES))
    try:
        split = args.palm_mute_below or _split_from(args.session)
        hard = args.hard_from
        templates = None if args.dry_run else _templates(args.live)
        for family in families:
            for source in FAMILIES[family]:
                instrument = _instrument(source)
                parts = _parts(family, instrument, split, hard)
                if args.dry_run:
                    heading = _heading(family, split, hard)
                    sys.stdout.write(_table(source, instrument, parts, heading))
                    continue
                assert templates is not None
                presets = _presets(family, source, templates, instrument, hard)
                built = _build(
                    source, instrument, parts, presets, templates.rack, args.user_library
                )
                sys.stdout.write(built)
    except (NotOnThisMacError, ExsError, KitError, PresetTemplateError, SessionSpecError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    if not args.dry_run:
        sys.stdout.write(_next_steps(families, split))
    return 0


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--dry-run", action="store_true", help="show the zones; write nothing")
    parser.add_argument(
        "--only",
        action="append",
        choices=sorted(FAMILIES),
        help="import only these; repeat for more (default: all)",
    )
    parser.add_argument(
        "--palm-mute-below",
        type=int,
        default=None,
        help=f"the velocity split (default: session.toml's, else {DEFAULT_PALM_MUTE_BELOW})",
    )
    parser.add_argument(
        "--hard-from",
        type=int,
        default=DEFAULT_HARD_FROM,
        help="the velocity the guitar's hard-picked ringing note begins at "
        f"(default: {DEFAULT_HARD_FROM}, where the band writes a chorus)",
    )
    parser.add_argument("--session", type=Path, default=DEFAULT_SESSION)
    parser.add_argument("--user-library", type=Path, default=USER_LIBRARY)
    parser.add_argument(
        "--live", type=Path, default=None, help="Live's .app (default: the one in /Applications)"
    )
    return parser.parse_args(argv)


def _split_from(session: Path) -> int:
    spec = load_session(session)
    for track in spec.tracks:
        if track.role == "guitar" and track.palm_mute_below is not None:
            return track.palm_mute_below
    return DEFAULT_PALM_MUTE_BELOW


def _templates(live: Path | None) -> Templates:
    apps = [live] if live else sorted(Path("/Applications").glob("Ableton Live 12*.app"))
    for app in apps:
        library = app / CORE_LIBRARY
        paths = [
            library / RACK_TEMPLATE,
            library / SATURATOR_TEMPLATE,
            library / EQ_TEMPLATE,
            library / COMPRESSOR_TEMPLATE,
        ]
        if all(path.is_file() for path in paths):
            rack, saturator, eq, compressor = (
                gzip.decompress(p.read_bytes()).decode("utf-8") for p in paths
            )
            return Templates(rack=rack, saturator=saturator, eq=eq, compressor=compressor)
    raise NotOnThisMacError(
        "Could not find Live 12 in /Applications with the Core Library presets this import "
        f"copies its shape from ({RACK_TEMPLATE.name}, {SATURATOR_TEMPLATE.name}, "
        f"{EQ_TEMPLATE.name}, {COMPRESSOR_TEMPLATE.name}). Pass --live with Live's .app."
    )


def _parts(family: str, instrument: ExsInstrument, split: int, hard: int) -> tuple[Part, ...]:
    if family == "guitar":
        return guitar_parts(instrument, split, hard)
    if family == "bass":
        return multisample_parts(instrument, BASS_OCTAVE_DOWN)
    return kit_parts(instrument)


def _presets(
    family: str, source: Source, templates: Templates, instrument: ExsInstrument, hard: int
) -> tuple[Preset, ...]:
    """A guitar once per drive and once per lead; a bass and a kit once, each with its own
    chain (ADR-031)."""
    if family == "guitar":
        rhythm = tuple(
            Preset(source.name + drive.suffix, GUITAR_VOICE, _effects(drive, templates))
            for drive in DRIVES
        )
        ringing = lead_parts(instrument, hard)
        leads = tuple(
            Preset(source.name + drive.suffix, GUITAR_VOICE, _effects(drive, templates), ringing)
            for drive in source.leads
        )
        return (*rhythm, *leads)
    if family == "bass":
        chain = _dynamics(BASS_SQUEEZE, BASS_GRIT, templates)
        return (Preset(source.name, BASS_VOICE, chain),)
    return (Preset(source.name, KIT_VOICE, _dynamics(KIT_SQUEEZE, KIT_GRIT, templates)),)


def _heading(family: str, split: int, hard: int) -> str:
    if family == "guitar":
        return f"palm mute below velocity {split}, hard pick from {hard}"
    if family == "bass":
        return "an octave below GarageBand's keys, the low E on 28"
    return "each piece on the note the band writes"


def _instrument(source: Source) -> ExsInstrument:
    path = LOGIC_INSTRUMENTS / source.exs
    if not path.is_file():
        raise NotOnThisMacError(
            f"GarageBand's {source.exs.stem} is not on this Mac ({path}). Open GarageBand "
            "once: it installs its basic sounds the first time it starts. Then run this again."
        )
    return parse_exs(path.read_bytes())


def _audio_file(sample: ExsSample) -> Path:
    where = Path(sample.folder) / sample.file
    if sample.folder and where.is_file():
        return where
    for root in SAMPLE_ROOTS:
        for found in sorted(root.rglob(sample.file)):
            return found
    raise NotOnThisMacError(
        f"GarageBand's sample {sample.file} is not on this Mac. In GarageBand, open "
        "GarageBand > Sound Library > Download All Available Sounds, then run this again."
    )


def _build(
    source: Source,
    instrument: ExsInstrument,
    parts: Sequence[Part],
    presets: Sequence[Preset],
    rack: str,
    library: Path,
) -> str:
    """The samples once, then each preset playing them."""
    preset_dir = library / PRESETS
    roots = _roots_in_order(parts)
    files = _write_samples(instrument, roots, library / SAMPLES / source.name, preset_dir)

    def chains_of(these: Sequence[Part]) -> list[Chain]:
        return [
            Chain(
                name=part.name,
                key_lo=part.key_lo,
                key_hi=part.key_hi,
                vel_lo=part.vel_lo,
                vel_hi=part.vel_hi,
                root=part.root,
                tune_cents=part.zone.tune_cents,
                gain_db=part.gain_db,
                sample=files[part.zone],
            )
            for part in these
        ]

    chains = chains_of(parts)
    annotation = (
        f"GarageBand's {instrument.name or source.exs.stem}, rebuilt by "
        "garagem's scripts/import_garageband.py (ADR-029)."
    )
    preset_dir.mkdir(parents=True, exist_ok=True)
    for preset in presets:
        own = chains if preset.parts is None else chains_of(preset.parts)
        data = instrument_rack(rack, preset.name, annotation, own, preset.voice, preset.effects)
        _write_if_changed(preset_dir / f"{preset.name}.adg", data)
    megabytes = sum(file.size for file in files.values()) / 1e6
    names = " and ".join(preset.name for preset in presets)
    return f"{names}: {len(chains)} zones over {len(files)} samples, {megabytes:.0f} MB\n"


def _effects(drive: Drive, templates: Templates) -> tuple[Effect, ...]:
    saturator = Effect(
        template=templates.saturator,
        name="Drive" + drive.suffix,
        settings=(
            ("PreDrive", f"{drive.pre_drive_db:g}"),
            ("Type", drive.curve),
            ("PostDrive", f"{drive.post_drive_db:g}"),
            ("PreDcFilter", "true"),
            ("Oversampling", "true"),
        ),
    )
    cabinet = Effect(template=templates.eq, name="Cabinet", settings=drive.cabinet)
    return (saturator, cabinet)


def _dynamics(squeeze: Squeeze, grit: Grit, templates: Templates) -> tuple[Effect, ...]:
    """A compressor and then a little Saturator, every knob of both set.

    Every knob, because a template keeps whatever is not set (phase-8-findings §4): this one's
    own threshold is 21 dB down at 2:1, and its Saturator colours the sound.
    """
    compressor = Effect(
        template=templates.compressor,
        name="Squeeze",
        settings=(
            # Live stores the threshold as an amplitude: 1 is 0 dB.
            ("Threshold", f"{10 ** (squeeze.threshold_db / 20):.6g}"),
            ("Ratio", f"{squeeze.ratio:g}"),
            ("Attack", f"{squeeze.attack_ms:g}"),
            ("Release", f"{squeeze.release_ms:g}"),
            # Makeup gain by the device, so squeezing harder does not also mean quieter.
            ("GainCompensation", "true"),
            ("Gain", "0"),
            ("DryWet", "1"),
        ),
    )
    saturator = Effect(
        template=templates.saturator,
        name="Grit",
        settings=(
            ("PreDrive", f"{grit.pre_drive_db:g}"),
            ("Type", BASS_SHAPER),
            ("PostDrive", f"{grit.post_drive_db:g}"),
            ("PreDcFilter", "true"),
            ("Oversampling", "true"),
        ),
    )
    return (compressor, saturator)


def _roots_in_order(parts: Sequence[Part]) -> dict[ExsZone, int]:
    """Every zone the parts play, once each, in the order the parts first play them, with the
    root that first part plays it at: a sample's file is named by it."""
    roots: dict[ExsZone, int] = {}
    for part in parts:
        roots.setdefault(part.zone, part.root)
    return roots


def _write_samples(
    instrument: ExsInstrument, roots: dict[ExsZone, int], sample_dir: Path, preset_dir: Path
) -> dict[ExsZone, SampleFile]:
    sample_dir.mkdir(parents=True, exist_ok=True)
    zones = list(roots)
    numbers = {zone: number for number, zone in enumerate(zones, start=1)}
    files: dict[ExsZone, SampleFile] = {}
    by_sample: dict[int, list[ExsZone]] = {}
    for zone in zones:
        by_sample.setdefault(zone.sample, []).append(zone)
    with tempfile.TemporaryDirectory() as scratch:
        for index, these in sorted(by_sample.items()):
            sample = instrument.samples[index]
            wav = _decoded(_audio_file(sample), sample.bits, Path(scratch))
            cuts = cut(wav, [(zone.start, zone.end) for zone in these])
            for zone, piece in zip(these, cuts, strict=True):
                path = sample_dir / f"{numbers[zone]:03d} {roots[zone]}.wav"
                _write_if_changed(path, piece.data)
                files[zone] = SampleFile(
                    path=str(path),
                    relative=os.path.relpath(path, preset_dir),
                    frames=piece.frames,
                    rate=piece.rate,
                    size=len(piece.data),
                )
    _drop_stale(sample_dir, {Path(file.path).name for file in files.values()})
    return files


def _write_if_changed(path: Path, data: bytes) -> None:
    """Live plays these files while its Set is open, so one that is already right is left be."""
    if path.is_file() and path.read_bytes() == data:
        return
    path.write_bytes(data)
    _analysis_of(path).unlink(missing_ok=True)


def _analysis_of(sample: Path) -> Path:
    """Where Live keeps what it worked out about a sample, beside it."""
    return sample.with_name(sample.name + ".asd")


def _drop_stale(sample_dir: Path, wanted: set[str]) -> None:
    """Samples an earlier mapping left in this instrument's own folder, and Live's notes on them."""
    for path in sorted(sample_dir.glob("*.wav")):
        if path.name not in wanted:
            path.unlink()
            _analysis_of(path).unlink(missing_ok=True)


def _decoded(source: Path, bits: int, scratch: Path) -> bytes:
    """`source` as a little-endian PCM WAV, through macOS's own `afconvert`."""
    target = scratch / f"{source.stem}.wav"
    depth = "LEI16" if bits <= 16 else "LEI24"
    completed = subprocess.run(
        ["/usr/bin/afconvert", "-f", "WAVE", "-d", depth, str(source), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise NotOnThisMacError(f"afconvert could not decode {source}: {completed.stderr.strip()}")
    return target.read_bytes()


def _table(source: Source, instrument: ExsInstrument, parts: Sequence[Part], heading: str) -> str:
    lines = [
        f"{source.name} — from {instrument.name or source.exs.name}, {heading}:",
        f"  {'zone':<24} {'keys':>7} {'velocity':>9} {'root':>5} {'seconds':>8}",
    ]
    for part in parts:
        rate = instrument.samples[part.zone.sample].rate or 1
        seconds = (part.zone.end - part.zone.start) / rate
        lines.append(
            f"  {part.name:<24} {part.key_lo:>3}-{part.key_hi:<3} "
            f"{part.vel_lo:>4}-{part.vel_hi:<4} {part.root:>5} {seconds:>8.1f}"
        )
    lines.append(f"  {len(parts)} zones\n\n")
    return "\n".join(lines)


def _next_steps(families: Sequence[str], split: int) -> str:
    steps = [
        "In the browser on the left, open User Library > Presets > Instruments >\n"
        "     Instrument Rack > GARAGEM.",
    ]
    roles: list[str] = []
    if "guitar" in families:
        steps += [
            "Click the GTR track's name once, then double-click GB Vintage Strat. Live swaps\n"
            "     its instrument. Dragging can drop a preset inside the old one.",
            "If there is no GTR 2 yet: click GTR's name, press Cmd-D to duplicate it, and\n"
            "     rename the copy GTR 2 (Cmd-R). It must sit right under GTR.",
            "Click GTR 2's name, then double-click GB Warm Electric Heavy.",
        ]
        roles += ["guitar", "guitar_double"]
    if "bass" in families:
        steps.append("Click the BASS track's name, then double-click GB Picked Rock Bass.")
        roles.append("bass")
    if "drums" in families:
        steps.append("Click the DRUMS track's name, then double-click GB SoCal Kit.")
        roles.append("drums")
    if "guitar" in families:
        steps.append(
            "Click the LEAD track's name, then double-click GB Vintage Strat Lead Clean. Or\n"
            "     another, by ear: Vintage Strat Lead, Warm Electric Lead, Warm Electric Lead Fuzz."
        )
        roles.append("lead")
    steps.append("Save the Set (Cmd-S).")
    lines = ["", "In Live, with the Set open:"]
    lines += [f"  {number}. {step}" for number, step in enumerate(steps, start=1)]
    if "guitar" in families:
        lines.append(f"session.toml's GTR and GTR 2 must say palm_mute_below = {split}.")
    only = "".join(f" --only {role}" for role in roles) if len(families) < len(FAMILIES) else ""
    lines += ["Then listen:", f"  uv run python scripts/soundcheck.py{only}", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
