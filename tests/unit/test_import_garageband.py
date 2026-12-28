"""The import script, run against a stand-in GarageBand library and a stand-in Live.

`afconvert` is macOS's and CI runs on Linux, so decoding is replaced by a WAV made here. What
is tested is what the script decides on its own: where it reads and writes, what it says when
something is missing, and that a second run changes nothing.
"""

from __future__ import annotations

import gzip
import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType

import pytest
from exs_bytes import Sample, Zone, exs
from live_templates import COMPRESSOR, EQ_THREE, RACK, SATURATOR
from test_sounds_audio import ramp
from test_sounds_kit import kit_exs
from test_sounds_mapping import bass_exs

ROOT = Path(__file__).resolve().parents[2]
SESSION = ROOT / "session.toml"


def _load() -> ModuleType:
    path = ROOT / "scripts" / "import_garageband.py"
    spec = importlib.util.spec_from_file_location("import_garageband", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["import_garageband"] = module
    spec.loader.exec_module(module)
    return module


importer = _load()


def a_guitar(folder: Path) -> bytes:
    """Two strings, ringing and muted: enough for every part of the script to have work."""
    zones = [
        Zone(root=40, key_lo=36, key_hi=44, vel_lo=0, vel_hi=113, start=0, end=100, group=0),
        Zone(root=40, key_lo=36, key_hi=44, vel_lo=114, vel_hi=127, start=100, end=200, group=0),
        Zone(root=40, key_lo=36, key_hi=44, start=200, end=260, group=1),
        Zone(root=45, key_lo=45, key_hi=49, start=300, end=400, group=2),
        Zone(root=45, key_lo=45, key_hi=49, start=400, end=450, group=3),
    ]
    groups = [("6 E_Main", 0), ("6 E_Mute", 0), ("5 A_Main", 0), ("5 A_Mute", 0)]
    return exs(zones, groups, [Sample("guitar.caf", frames=1000, folder=str(folder))])


@pytest.fixture
def garageband(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    instruments = tmp_path / "Sampler Instruments"
    samples = tmp_path / "EXS Factory Samples"
    for family, sources in importer.FAMILIES.items():
        for source in sources:
            exs_file = instruments / source.exs
            exs_file.parent.mkdir(parents=True, exist_ok=True)
            built = {
                "guitar": lambda: a_guitar(samples),
                "bass": lambda: bass_exs(str(samples)),
                "drums": lambda: kit_exs(str(samples)),
            }[family]()
            exs_file.write_bytes(built)
    samples.mkdir()
    for stand_in in ("guitar.caf", "bass.aif", "kit.caf"):
        (samples / stand_in).write_bytes(b"stand-in")
    monkeypatch.setattr(importer, "LOGIC_INSTRUMENTS", instruments)
    monkeypatch.setattr(importer, "SAMPLE_ROOTS", (samples,))
    monkeypatch.setattr(importer, "_decoded", lambda source, bits, scratch: ramp(1000))
    monkeypatch.setattr(
        importer,
        "_templates",
        lambda live: importer.Templates(
            rack=RACK, saturator=SATURATOR, eq=EQ_THREE, compressor=COMPRESSOR
        ),
    )
    return tmp_path / "User Library"


def files_under(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
    }


def test_a_dry_run_shows_the_zones_and_writes_nothing(
    garageband: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert importer.main(["--dry-run", "--user-library", str(garageband)]) == 0

    out = capsys.readouterr().out
    assert "GB Vintage Strat — from Test Guitar, palm mute below velocity 80" in out
    assert "E2 E mute" in out and "A2 A main" in out
    assert "GB Picked Rock Bass — from Test Bass, an octave below GarageBand's keys" in out
    assert "E1 96-115" in out
    assert "GB SoCal Kit — from Test Kit, each piece on the note the band writes" in out
    assert "low tom 1" in out
    assert not garageband.exists()


def test_each_guitar_becomes_a_crunch_and_a_heavy_preset_and_each_bass_and_kit_one(
    garageband: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert importer.main(["--user-library", str(garageband)]) == 0

    presets = garageband / "Presets/Instruments/Instrument Rack/GARAGEM"
    assert sorted(p.name for p in presets.iterdir()) == [
        "GB Fingerstyle Bass.adg",
        "GB Heavy Kit.adg",
        "GB Picked Rock Bass.adg",
        "GB SoCal Kit.adg",
        "GB Vintage Strat Heavy.adg",
        "GB Vintage Strat Lead Clean.adg",
        "GB Vintage Strat Lead.adg",
        "GB Vintage Strat.adg",
        "GB Warm Electric Heavy.adg",
        "GB Warm Electric Lead Fuzz.adg",
        "GB Warm Electric Lead.adg",
        "GB Warm Electric.adg",
    ]
    strat = sorted(p.name for p in (garageband / "Samples/GARAGEM/GB Vintage Strat").iterdir())
    assert strat == ["001 40.wav", "002 40.wav", "003 40.wav", "004 45.wav", "005 45.wav"]
    out = capsys.readouterr().out
    assert "double-click GB Vintage Strat." in out
    assert "double-click GB Warm Electric Heavy." in out
    assert "double-click GB Vintage Strat Lead Clean." in out
    assert "double-click GB Picked Rock Bass." in out
    assert "double-click GB SoCal Kit." in out
    assert "palm_mute_below = 80" in out
    assert out.rstrip().endswith("uv run python scripts/soundcheck.py")


def test_a_bass_sample_is_named_by_the_note_it_sounds(garageband: Path) -> None:
    importer.main(["--only", "bass", "--user-library", str(garageband)])

    bass = sorted(p.name for p in (garageband / "Samples/GARAGEM/GB Picked Rock Bass").iterdir())
    assert bass[0] == "001 26.wav"
    assert any(name.endswith(" 28.wav") for name in bass)


def test_only_what_is_asked_for_is_imported_and_listened_to(
    garageband: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert importer.main(["--only", "drums", "--user-library", str(garageband)]) == 0

    presets = garageband / "Presets/Instruments/Instrument Rack/GARAGEM"
    assert sorted(p.name for p in presets.iterdir()) == ["GB Heavy Kit.adg", "GB SoCal Kit.adg"]
    out = capsys.readouterr().out
    assert "GTR" not in out
    assert "uv run python scripts/soundcheck.py --only drums" in out


def test_the_cabinet_sets_every_band_so_none_of_the_templates_cuts_survive(
    garageband: Path,
) -> None:
    """Core Library's "Hi" silences the lows and the mids. A band the cabinet left out kept its
    -70 dB, and the first guitar heard in Live was quiet and muffled."""
    importer.main(["--user-library", str(garageband)])
    preset = garageband / "Presets/Instruments/Instrument Rack/GARAGEM/GB Vintage Strat.adg"
    cabinet = ET.fromstring(gzip.decompress(preset.read_bytes())).find(".//FilterEQ3")
    assert cabinet is not None

    def gain(band: str) -> float:
        manual = cabinet.find(f"{band}/Manual")
        assert manual is not None
        return float(manual.get("Value", "nan"))

    assert gain("GainMid") == 1.0
    assert all(gain(band) >= 0.1 for band in ("GainLo", "GainMid", "GainHi"))


def test_a_second_run_writes_the_same_bytes_and_leaves_nothing_stale(garageband: Path) -> None:
    importer.main(["--user-library", str(garageband)])
    first = files_under(garageband)
    stale = garageband / "Samples/GARAGEM/GB Vintage Strat/999 old.wav"
    stale.write_bytes(b"from an earlier mapping")

    importer.main(["--user-library", str(garageband)])

    assert files_under(garageband) == first


def test_a_second_run_touches_no_file_live_may_have_open(garageband: Path) -> None:
    importer.main(["--user-library", str(garageband)])
    sample = garageband / "Samples/GARAGEM/GB Vintage Strat/001 40.wav"
    analysis = sample.with_name(sample.name + ".asd")
    analysis.write_bytes(b"Live's own")
    before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in garageband.rglob("*")}

    importer.main(["--user-library", str(garageband)])

    assert {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in garageband.rglob("*")} == before


def test_a_sample_that_changed_loses_the_analysis_live_made_of_the_old_one(
    garageband: Path,
) -> None:
    importer.main(["--user-library", str(garageband)])
    sample = garageband / "Samples/GARAGEM/GB Vintage Strat/001 40.wav"
    right = sample.read_bytes()
    analysis = sample.with_name(sample.name + ".asd")
    sample.write_bytes(b"an older cut")
    analysis.write_bytes(b"of the older cut")

    importer.main(["--user-library", str(garageband)])

    assert sample.read_bytes() == right
    assert not analysis.exists()


@pytest.mark.parametrize(
    ("name", "curve"),
    [("GB Vintage Strat Lead Clean", "1"), ("GB Warm Electric Lead Fuzz", "6")],
)
def test_every_lead_rings_at_a_verses_velocity(garageband: Path, name: str, curve: str) -> None:
    """A lead sings a verse at 66, where a rhythm preset plays a palm mute."""
    importer.main(["--only", "guitar", "--user-library", str(garageband)])
    folder = garageband / "Presets/Instruments/Instrument Rack/GARAGEM"
    preset = ET.fromstring(gzip.decompress((folder / f"{name}.adg").read_bytes()))

    lows = [
        int(low.get("Value", "-1"))
        for low in preset.findall(".//MultiSamplePart/VelocityRange/Min")
    ]
    drive = preset.find(".//Saturator/Type/Manual")
    assert min(lows) == 1
    assert not any("mute" in str(each.get("Value")) for each in preset.iter("Name"))
    assert drive is not None and drive.get("Value") == curve


def test_the_split_moves_the_palm_mute(
    garageband: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    importer.main(["--dry-run", "--palm-mute-below", "64", "--user-library", str(garageband)])
    out = capsys.readouterr().out
    assert "palm mute below velocity 64" in out
    assert "1-63" in out and "64-" in out


def test_a_missing_instrument_says_what_to_do_in_garageband(
    garageband: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(importer, "LOGIC_INSTRUMENTS", garageband / "nowhere")

    assert importer.main(["--dry-run"]) == 1

    assert "Open GarageBand once" in capsys.readouterr().err


def test_a_missing_sample_says_how_to_download_garagebands_sounds(
    garageband: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(importer, "SAMPLE_ROOTS", (garageband / "nowhere",))
    for source in importer.GUITARS:
        (importer.LOGIC_INSTRUMENTS / source.exs).write_bytes(a_guitar(garageband / "gone"))

    assert importer.main(["--user-library", str(garageband)]) == 1

    assert "Download All Available Sounds" in capsys.readouterr().err


def test_the_split_is_read_from_the_guitar_track(tmp_path: Path) -> None:
    text = SESSION.read_text(encoding="utf-8")
    declared = text.replace("palm_mute_below = 80", "palm_mute_below = 72", 1)
    assert declared != text
    session = tmp_path / "session.toml"
    session.write_text(declared, encoding="utf-8")

    assert importer._split_from(session) == 72


def test_without_a_declared_split_the_default_is_used(tmp_path: Path) -> None:
    text = SESSION.read_text(encoding="utf-8")
    session = tmp_path / "session.toml"
    session.write_text(text.replace("palm_mute_below", "# palm_mute_below"), encoding="utf-8")

    assert importer._split_from(session) == importer.DEFAULT_PALM_MUTE_BELOW


def test_a_kit_rings_out_and_takes_its_dynamics_from_velocity(garageband: Path) -> None:
    """Drum Kit Designer's layers are normalised: a kit that ignored velocity, or cut a crash
    when its note ends, would play every hit the same and short."""
    importer.main(["--only", "drums", "--user-library", str(garageband)])
    preset = garageband / "Presets/Instruments/Instrument Rack/GARAGEM/GB SoCal Kit.adg"
    rack = ET.fromstring(gzip.decompress(preset.read_bytes()))

    def manual(simpler: ET.Element, path: str) -> float:
        found = simpler.find(f"VolumeAndPan/{path}/Manual")
        assert found is not None
        return float(found.get("Value", "nan"))

    simplers = list(rack.iter("OriginalSimpler"))
    assert simplers
    for simpler in simplers:
        assert manual(simpler, "VolumeVelScale") == 1.0
        assert manual(simpler, "Envelope/SustainLevel") == 1.0
        assert manual(simpler, "Envelope/ReleaseTime") == 60000.0


def knob(device: ET.Element, name: str) -> str:
    found = device.find(f"{name}/Manual")
    assert found is not None, name
    return found.get("Value", "")


@pytest.mark.parametrize(
    ("family", "preset", "threshold_db", "ratio", "attack_ms", "drive_db"),
    [
        ("bass", "GB Picked Rock Bass", -20.0, "4", "12", "8"),
        ("drums", "GB SoCal Kit", -18.0, "3", "25", "4"),
    ],
)
def test_the_bass_and_the_kit_are_squeezed_and_given_grit_in_that_order(
    garageband: Path,
    family: str,
    preset: str,
    threshold_db: float,
    ratio: str,
    attack_ms: str,
    drive_db: str,
) -> None:
    """ADR-031: neither is dry any more, and every knob that matters is set, not inherited."""
    importer.main(["--only", family, "--user-library", str(garageband)])
    path = garageband / f"Presets/Instruments/Instrument Rack/GARAGEM/{preset}.adg"
    rack = ET.fromstring(gzip.decompress(path.read_bytes()))
    order = [e.tag for e in rack.iter() if e.tag in ("Compressor2", "Saturator", "FilterEQ3")]
    assert order == ["Compressor2", "Saturator"]
    squeeze = next(rack.iter("Compressor2"))
    assert float(knob(squeeze, "Threshold")) == pytest.approx(10 ** (threshold_db / 20), rel=1e-4)
    assert (knob(squeeze, "Ratio"), knob(squeeze, "Attack")) == (ratio, attack_ms)
    assert knob(squeeze, "GainCompensation") == "true"
    grit = next(rack.iter("Saturator"))
    assert knob(grit, "PreDrive") == drive_db
    assert knob(grit, "PreDcFilter") == "true"


def test_the_guitars_chain_is_still_a_drive_and_a_cabinet(garageband: Path) -> None:
    importer.main(["--only", "guitar", "--user-library", str(garageband)])
    path = garageband / "Presets/Instruments/Instrument Rack/GARAGEM/GB Vintage Strat.adg"
    rack = ET.fromstring(gzip.decompress(path.read_bytes()))
    order = [e.tag for e in rack.iter() if e.tag in ("Compressor2", "Saturator", "FilterEQ3")]
    assert order == ["Saturator", "FilterEQ3"]
