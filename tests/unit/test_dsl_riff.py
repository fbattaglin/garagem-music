"""The guitar given a line (ADR-032 stage C): a riff a note at a time, a pushed chord, and a
stop for the whole band, from the text to the notes."""

from __future__ import annotations

from pathlib import Path

import pytest

from garagem.agents.songwriter import floor_theme, plan_song
from garagem.domain import Chart, Chord, Feel, Instrument, Quality, Section, SectionScore
from garagem.dsl import LineError, parse_bar_line, parse_text, realise, songwriter_brief
from garagem.dsl.lines import ChordLine, DrumLine, RiffLine
from garagem.dsl.schema import SYSTEM_SONGWRITER, SYSTEM_THEME
from garagem.engines import completed
from garagem.setlist import SongSpec, load_styles
from garagem.theory import repair, validate

ROOT = Path(__file__).resolve().parents[2]
EM, C, D = (
    Chord(root=root, quality=quality)
    for root, quality in ((4, Quality.MINOR), (0, Quality.MAJOR), (2, Quality.MAJOR))
)
BARS = 4
BAR = 4.0
PLAIN = {
    "DRM": "DRM K:1,7,11 S:5,13 H:1,3,5,7,9,11,13,15",
    "BAS": "BAS oct=1 deg:1=1,7=5,11=3",
    "GTR": "GTR voi=pow rhy:1,5,9,13",
    "KEY": "KEY voi=sus2 rhy:1 reg=mid",
    "LED": "LED oct=4 deg:1=1,9=5 hold=9",
}


def section(feel: Feel = Feel.STRAIGHT8) -> Section:
    return Section(
        name="verse",
        bars=BARS,
        key=4,
        scale="minor",
        feel=feel,
        bpm=132,
        dyn=3,
        tension=0.4,
        chart=Chart(chords=(EM, C, D, EM)),
    )


def played(feel: Feel = Feel.STRAIGHT8, **bars: dict[int, str]) -> SectionScore:
    """A four-bar verse, plain but for the bars named: `GTR={0: "GTR oct=2 deg:1=1"}`."""
    asked = section(feel)
    lines = [
        f"SEC verse bars={BARS} key=Em feel={feel} bpm=132 dyn=3 tension=0.4",
        "CHD | Em | C | D | Em |",
    ]
    for tag, plain in PLAIN.items():
        lines += [bars.get(tag, {}).get(bar, plain) for bar in range(BARS)]
    parsed = parse_text("\n".join(lines), asked)
    assert not parsed.violations
    return completed(realise(parsed, 3))


def in_bar(score: SectionScore, instrument: Instrument, bar: int) -> list[tuple[int, float]]:
    return [
        (note.pitch, note.start_beats)
        for note in score.part(instrument).notes
        if bar * BAR - 0.05 <= note.start_beats < (bar + 1) * BAR - 0.05
    ]


# ------------------------------------------------------------------------------- the riff


def test_a_guitar_bar_with_a_degree_map_is_a_riff() -> None:
    line = parse_bar_line("GTR oct=2 deg:1=1,4=1,7=5,11=3,14=1 palm=on acc=1")
    assert isinstance(line, RiffLine)
    assert line.degrees == ((0, 1), (3, 1), (6, 5), (10, 3), (13, 1))
    assert (line.palm_muted, line.accents) == (True, (0,))


def test_a_guitar_bar_without_one_is_the_chords_it_always_was() -> None:
    line = parse_bar_line("GTR voi=pow rhy:1,5,9,13 palm=on")
    assert isinstance(line, ChordLine)
    assert line.pushes == ()


@pytest.mark.parametrize(
    "line",
    [
        "GTR oct=2 deg:1=1 voi=pow",
        "GTR oct=2 deg:1=1 rhy:1,5",
        "GTR deg:1=1",
        "GTR oct=2 deg:1=1 palm=half",
        "GTR oct=2 deg:17=1",
        "KEY oct=2 deg:1=1",
    ],
)
def test_a_bar_that_is_neither_a_riff_nor_chords_is_refused(line: str) -> None:
    with pytest.raises(LineError):
        parse_bar_line(line)


def test_a_riff_is_one_note_at_a_time_on_the_degrees_of_its_bars_chord() -> None:
    riff = "GTR oct=2 deg:1=1,7=5,11=3"
    score = played(GTR={0: riff, 1: riff})
    # E, B and G over E minor; C, G and E over C.
    assert [pitch % 12 for pitch, _ in in_bar(score, Instrument.GUITAR, 0)] == [4, 11, 7]
    assert [pitch % 12 for pitch, _ in in_bar(score, Instrument.GUITAR, 1)] == [0, 7, 4]
    assert validate(score) == ()


def test_the_riff_and_the_bass_on_one_map_are_in_unison_an_octave_apart() -> None:
    score = played(GTR={0: "GTR oct=2 deg:1=1,7=5,11=3"}, BAS={0: "BAS oct=1 deg:1=1,7=5,11=3"})
    guitar = [pitch for pitch, _ in in_bar(score, Instrument.GUITAR, 0)]
    bass = [pitch for pitch, _ in in_bar(score, Instrument.BASS, 0)]
    assert [high - low for high, low in zip(guitar, bass, strict=True)] == [12, 12, 12]


def test_a_riff_note_rings_until_the_next_and_a_muted_one_does_not() -> None:
    open_ = played(GTR={0: "GTR oct=2 deg:1=1,5=5"}).part(Instrument.GUITAR).notes[0]
    muted = played(GTR={0: "GTR oct=2 deg:1=1,5=5 palm=on"}).part(Instrument.GUITAR).notes[0]
    assert open_.duration_beats > 0.8
    assert muted.duration_beats < 0.2


# ------------------------------------------------------------------------------- the push


def test_a_pushed_note_is_the_next_bars_chord_held_over_the_bar_line() -> None:
    score = played(
        GTR={0: "GTR voi=pow rhy:1,7,11,15 push=15", 1: "GTR voi=pow rhy:5,9,13"},
        BAS={0: "BAS oct=1 deg:1=1,7=1,15=1 push=15", 1: "BAS oct=1 deg:5=1,9=5"},
    )
    for instrument in (Instrument.GUITAR, Instrument.BASS):
        early = [
            note
            for note in score.part(instrument).notes
            if BAR - 0.6 < note.start_beats < BAR - 0.4
        ]
        assert early
        # C, the chord of the bar it reaches for, not E minor's.
        assert min(early, key=lambda note: note.pitch).pitch % 12 == 0
        assert all(note.start_beats + note.duration_beats > BAR + 0.2 for note in early)


def test_a_pushed_bass_root_is_the_root_under_the_change_and_nothing_is_added() -> None:
    score = played(BAS={0: "BAS oct=1 deg:1=1,7=1,15=1 push=15", 1: "BAS oct=1 deg:5=1,9=5"})
    assert validate(score) == ()
    assert repair(score)[0] == score


def test_an_unpushed_bar_with_no_root_on_its_change_is_still_repaired() -> None:
    score = played(BAS={0: "BAS oct=1 deg:1=1,7=1,15=1", 1: "BAS oct=1 deg:5=1,9=5"})
    assert [violation.rule for violation in validate(score)] == ["bass_root_on_chord_change"]


def test_a_push_in_the_last_bar_stays_on_its_own_chord() -> None:
    score = played(GTR={3: "GTR oct=2 deg:1=1,15=1 push=15"})
    assert [pitch % 12 for pitch, _ in in_bar(score, Instrument.GUITAR, 3)] == [4, 4]


# ------------------------------------------------------------------------------- the stop


def test_a_stop_is_read_off_the_drum_line() -> None:
    line = parse_bar_line("DRM K:1 S:1 C:1 stop=3")
    assert isinstance(line, DrumLine)
    assert line.stop == 2
    with pytest.raises(LineError):
        parse_bar_line("DRM K:1 stop=3 stop=5")
    with pytest.raises(LineError):
        parse_bar_line("DRM K:1 stop=17")


@pytest.mark.parametrize("bar", [1, 3])
def test_from_a_stop_to_the_bar_line_nobody_plays(bar: int) -> None:
    """In the last bar too, where the arrangement would otherwise put its fill."""
    score = played(DRM={bar: "DRM K:1,7,11 S:5,13 H:1,3,5,7,9,11,13,15 stop=5"})
    stop, end = bar * BAR + 1.0, (bar + 1) * BAR
    for part in score.parts:
        for note in part.notes:
            assert not stop - 0.03 <= note.start_beats < end - 0.03, part.instrument
            if note.start_beats < stop:
                assert note.start_beats + note.duration_beats <= stop + 1e-9, part.instrument
    assert in_bar(score, Instrument.DRUMS, bar)
    assert validate(score) == ()


def test_a_section_with_no_stop_is_played_as_it_always_was() -> None:
    assert played() == played(DRM={})
    assert len(in_bar(played(), Instrument.DRUMS, 1)) > 8


def test_under_a_shuffle_a_push_and_a_stop_move_onto_the_eighths_with_their_notes() -> None:
    score = played(
        Feel.SHUFFLE,
        GTR={0: "GTR oct=2 deg:1=1,16=1 push=16"},
        DRM={1: "DRM K:1,7 S:5,13 H:1,3,5,7,9,11,13,15 stop=6"},
    )
    pushed = in_bar(score, Instrument.GUITAR, 0)[-1]
    assert pushed[0] % 12 == 0
    assert all(start < BAR + 1.0 - 0.03 for _, start in in_bar(score, Instrument.DRUMS, 1))


# ---------------------------------------------------------------- what the songwriter is told


def test_the_songwriter_is_taught_the_three_and_the_material_asks_for_a_guitar_riff() -> None:
    for word in ("GTR oct=2 deg:", "push=15", "stop=3"):
        assert word in SYSTEM_SONGWRITER
    # Heard as a bass "solando o tempo todo" when it was told to double the riff.
    assert "strikes slot 1 of every bar on the root" in SYSTEM_SONGWRITER
    assert "two GTR lines   the riff" in SYSTEM_THEME
    assert "BAS" not in SYSTEM_THEME


def test_every_line_the_prompts_show_is_one_the_parser_reads() -> None:
    for prompt in (SYSTEM_SONGWRITER, SYSTEM_THEME):
        shown = [
            line.strip()
            for line in prompt.splitlines()
            if line.startswith("    ") and line.split()[:1] and line.split()[0] in PLAIN
        ]
        assert shown
        for line in shown:
            parse_bar_line(line)


def test_the_floors_material_is_a_guitar_riff_and_two_melodies() -> None:
    spec = SongSpec(title="t", key=3, scale="minor", seconds=120, seed=5, bpm=140, style="arena")
    theme = floor_theme(plan_song(spec, 132.0, load_styles(ROOT / "styles")))
    lines = theme.splitlines()
    assert [line.split()[0] for line in lines] == ["GTR", "GTR", "LED", "LED", "LED", "LED"]
    assert all(isinstance(parse_bar_line(line), RiffLine) for line in lines[:2])


@pytest.mark.parametrize("tag", ["GTR oct=2", "BAS oct=1"])
def test_material_is_named_whether_its_riff_is_the_guitars_or_an_older_songs_bass(tag: str) -> None:
    theme = "\n".join([f"{tag} deg:1=1", f"{tag} deg:1=1", *["LED oct=4 deg:1=1"] * 4])
    brief = songwriter_brief(section(), theme)
    assert "riff:" in brief and "verse melody:" in brief and "chorus melody:" in brief
