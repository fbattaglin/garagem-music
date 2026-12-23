"""The session as an event log: what happened, at which beat, from which seed.

P6 says the session *is* an event log. Two decisions make that more than a slogan.

**Time is musical, not wall-clock.** Every event carries `at_beats`. A log stamped with
`time.monotonic()` can tell you a section was late; a log stamped in beats can be
replayed against the music and say *which bar* it was late for. Wall time is the
scheduler's problem and it already has a clock.

**Every event that can name a seed does.** Invariant 7 says a generation is reproducible
from its seed; a log that recorded "fallback" without one records that something went
wrong and throws away the only means of reproducing it.

Split like `obs/latency.py`: the shaping, the validation and the rendering are pure, and
the two functions that touch a disk are the last ten lines. That is what lets the default
suite test the log without writing anywhere except `tmp_path` — and it matters more here,
because `.claude/rules/realtime.md` forbids synchronous disk writes inside the bar loop.
`EventLog` therefore buffers in memory and flushes between sections; the buffering is
here rather than at the call site so the scheduler cannot get it wrong.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_validator

FROZEN = ConfigDict(frozen=True, extra="forbid")

KINDS: Final[tuple[str, ...]] = (
    "section_generated",
    "section_written",
    "scene_fired",
    "fallback",
    "violation_repaired",
    "beat_lost",
    "human_veto",
    # Phase 3. The exit criteria are *rates* — "≥95% schema conformance", "≥80% validator
    # approval" — so the log has to be able to answer "out of how many". A denominator
    # that is not recorded is a rate nobody can compute, which is why `section_requested`
    # exists as its own kind rather than being inferred from what came back.
    #
    # `section_parsed` and `section_generated` are deliberately different kinds and the
    # distinction is load-bearing: the producer *parsed* a section into the buffer, and
    # the scheduler *generated* — or took — the one it then played. They usually differ,
    # and while they shared a name the computed rate ran over 100%.
    "section_requested",
    "section_parsed",
    "deadline_missed",
    "schema_violation",
    # Phase 4. An ending the scheduler would not compose because the result broke a rule
    # (ADR-020). The section still plays, as generated; this says which ending was lost.
    "transition_declined",
    # Phase 4. The coherence metrics of a section as it was written, one per
    # `section_written`. Telemetry, and barred from being a target (ADR-019): three
    # proposed mechanisms failed to predict the ear, so these describe what played and
    # decide nothing about what plays next.
    "section_measured",
    # Phase 4, the MiniLab (ADR-021, ADR-022). A pad strike or a knob position, stamped with
    # the beat it arrived at — the `cue_bar` the next-bar criterion is measured from.
    "cue_received",
    # Phase 4, Stage 3 (ADR-022). A candidate section written before the downbeat, a cue
    # acted on (with the bar it arrived in and the bar it was fired for), a cue that could
    # not be, and the form that replaced the old one after a jump.
    "candidate_written",
    "cue_applied",
    "cue_declined",
    "form_replanned",
    # Phase 4, Stage 4 (ADR-022). A track of a stop or fill variant written ahead, and the
    # way a fired variant went back to the groove: its own legato fire, or a section change.
    "variant_written",
    "variant_returned",
    # Phase 4, Stage 5. The knobs moved the song: the offsets now in force, and the first
    # section they reach.
    "macro_changed",
    # Phase 4, Stage 6. How the performance ended and what it spent, so the exit criteria
    # can be read back from the log alone (`obs/performance.py`).
    "session_ended",
    # Phase 5, Stage 2. A song played from a baked setlist: which one, and that its takes
    # come from disk (ADR-024). What the Wi-Fi-off session is read against.
    "setlist_loaded",
    # Phase 5, Stage 3. A keep or a veto struck on the section playing: who wrote it and its
    # seed. Curation reads the take from the log (ADR-024); nothing sounded different.
    "take_marked",
    # Phase 8 (ADR-028). The show was ended by a person (`quit`), not by a lost beat: nothing
    # failed, and the performance criteria must not read it as a glitch.
    "stopped_by_hand",
    # Phase 9 (ADR-030). What a person decided in the studio, before any of it sounded: a song
    # asked for, changed, written, written again, heard, judged, moved or set aside. They carry
    # no beat (`at_beats` is 0): nothing is playing while a concert is prepared.
    "song_sketched",
    "song_edited",
    "song_composed",
    "sections_redone",
    "song_listened",
    "song_approved",
    "song_rejected",
    "song_moved",
    "song_set_aside",
    "song_brought_back",
    "song_deleted",
    "change_undone",
    # The producer's round (ADR-033 stage D): its reading, the sections written again from
    # it, and the bandleader's verdict after hearing the song before and after.
    "song_critiqued",
    "song_revised",
    "critique_kept",
    "critique_back",
)

# The kinds a rate can be computed over, and what each one divides by. Written down so
# that `obs/sections.py` and any later report agree on the arithmetic rather than each
# deriving it: a conformance rate measured against "sections we liked" is not a rate.
DENOMINATOR: Final = "section_requested"

Detail = dict[str, str | int | float | bool]


class Event(BaseModel):
    """One thing that happened, at one point in the music."""

    model_config = FROZEN

    at_beats: float = Field(ge=0.0)
    kind: str
    detail: Detail = Field(default_factory=dict)

    @field_validator("kind")
    @classmethod
    def _known_kind(cls, kind: str) -> str:
        """An unknown kind is a typo that would silently never be counted."""
        if kind not in KINDS:
            raise ValueError(f"unknown event kind {kind!r}; known are {', '.join(KINDS)}")
        return kind


class MalformedEventError(ValueError):
    """A line in the log that is not an event, with the line number to look at.

    Raised rather than skipped: a log with an unreadable line is a log that cannot be
    trusted to be complete, and quietly dropping it would make "zero glitches" a claim
    about the lines that happened to parse.
    """


class EventLog:
    """Events in memory, written to disk between sections and never during a bar.

    Not thread-safe by design and not needed to be: everything that logs runs on the
    scheduler's thread. The beat listener runs on the receive thread and does no musical
    work at all (ADR-014), which includes not logging.

    **A tap sees every event as it is recorded** (ADR-028): the show screen's way in, so what
    it shows is what the log records. It is called on the recording thread, inside the bar
    loop, so it must only hand the event over — a `deque.append`, and nothing that waits.
    """

    def __init__(
        self, path: Path | None = None, *, tap: Callable[[Event], object] | None = None
    ) -> None:
        self._path = path
        self._tap = tap
        self._buffered: list[Event] = []
        self._written = 0

    def record(self, kind: str, at_beats: float, **detail: str | int | float | bool) -> Event:
        """Buffer one event. No I/O: this is called from inside the bar loop."""
        event = Event(at_beats=at_beats, kind=kind, detail=dict(detail))
        self._buffered.append(event)
        if self._tap is not None:
            self._tap(event)
        return event

    def flush(self) -> int:
        """Write everything buffered. Returns how many lines went out."""
        pending = self._buffered[self._written :]
        if self._path is not None and pending:
            append_events(self._path, pending)
        self._written = len(self._buffered)
        return len(pending)

    @property
    def events(self) -> tuple[Event, ...]:
        """Everything recorded this session, flushed or not."""
        return tuple(self._buffered)

    def of_kind(self, kind: str) -> tuple[Event, ...]:
        return tuple(event for event in self._buffered if event.kind == kind)

    def __len__(self) -> int:
        return len(self._buffered)

    def __iter__(self) -> Iterator[Event]:
        return iter(self._buffered)


def rate_of(events: Iterable[Event], kind: str, *, over: str = DENOMINATOR) -> float | None:
    """How often `kind` happened, per `over`. `None` when nothing was asked.

    `None` rather than 0.0 on an empty denominator, and the difference matters: a run
    that made no calls has no conformance rate, and reporting one as 0% would say the
    model failed when it was never asked.
    """
    counted = list(events)
    total = sum(1 for event in counted if event.kind == over)
    if not total:
        return None
    return sum(1 for event in counted if event.kind == kind) / total


def append_events(path: Path, events: Iterable[Event]) -> None:
    """Append-only, one JSON object per line. Two writers interleave lines, never bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for event in events:
            handle.write(event.model_dump_json() + "\n")


def load_events(path: Path) -> tuple[Event, ...]:
    """Every event in the file, or `MalformedEventError` naming the line that is not one."""
    if not path.exists():
        return ()
    events: list[Event] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            events.append(Event.model_validate(json.loads(line)))
        except ValueError as error:
            raise MalformedEventError(f"{path}:{number}: {error}") from error
    return tuple(events)
