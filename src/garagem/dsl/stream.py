"""Fragments in, parts out as soon as they are whole. ADR-011 in code.

**Progressive parsing, atomic publication.** This module reports an instrument the
moment its lines are complete, so the producer can start realising drums while keys is
still arriving. It does not touch a `ScoreBuffer` and does not know one exists: a score
that grows after publication is a score the scheduler can read half-written, which is
exactly what invariant 1's data structure is there to prevent.

**The mandated order is what makes completeness decidable.** `SEC → CHD → DRM → BAS →
GTR → KEY` is rhythmic priority, and because it is fixed, a `BAS` line is proof that the
drums are finished. Without it there is no moment at which anything is known to be
complete except the end of the stream — which is the same as not parsing incrementally
at all.

**Violations accumulate; they do not raise.** A malformed line costs that line and
nothing else: the section still has most of its notes, and the exit criterion is a *rate*
that needs a count rather than a first failure. Only a broken *envelope* raises — a
wrong field, an impossible escape — because there is no partial section to salvage from
a tool input that is not the object the schema promised.

A stream that stops early is a `truncated` result, not an error. `engines.band` supplies
the rest, which is P2 and was already the scheduler's behaviour for a section that never
arrived at all.
"""

from __future__ import annotations

import json
from typing import Final

from pydantic import BaseModel, ConfigDict

from garagem.domain import Chart, Instrument, Section
from garagem.dsl.errors import LineError, StreamProtocolError
from garagem.dsl.fragments import StringField
from garagem.dsl.lines import (
    WIRE_INSTRUMENTS,
    BarLine,
    BassLine,
    DrumLine,
    LeadLine,
    RiffLine,
    check_chd,
    check_sec,
    parse_bar_line,
    parse_chd,
    parse_sec,
    tag_of,
)
from garagem.dsl.schema import TOOL
from garagem.llm import StopReason, StreamDone, StreamEvent, ToolInputDelta, ToolUseStart
from garagem.theory import Violation

FROZEN = ConfigDict(frozen=True, extra="forbid")

# Rhythmic priority. A line for a later instrument closes every earlier one.
#
# `LEAD` is last and arrives only in a bake (ADR-026): the live prompt never asks for a
# `LED` line, so on the live path this tuple behaves exactly as it did with four in it.
ORDER: Final[tuple[Instrument, ...]] = (
    Instrument.DRUMS,
    Instrument.BASS,
    Instrument.GUITAR,
    Instrument.KEYS,
    Instrument.LEAD,
)
# The tags a bar line can carry, which is where a refused one keeps its bar.
BAR_TAGS: Final[frozenset[str]] = frozenset(str(instrument) for instrument in ORDER)

# The rule name a line that would not parse is counted under. It is the name the exit
# criterion is stated in — "≥95% schema conformance on the first pass".
SCHEMA_RULE: Final = "schema"


class ParsedSection(BaseModel):
    """What arrived, per instrument, plus everything wrong with it.

    The `Section` is the briefing and is ours (ADR-011): the model's `SEC` line is an
    echo, checked and counted, never obeyed.
    """

    model_config = FROZEN

    section: Section
    chart: Chart | None = None
    lines: dict[Instrument, tuple[BarLine, ...]] = {}
    violations: tuple[Violation, ...] = ()
    truncated: bool = False

    def instruments(self) -> frozenset[Instrument]:
        return frozenset(instrument for instrument, lines in self.lines.items() if lines)


class SectionStream:
    """One section's worth of stream, assembled as it arrives."""

    def __init__(self, asked: Section) -> None:
        self._asked = asked
        self._decoder = StringField()
        self._buffer = ""
        # `None` is a bar whose line was refused: it keeps its place, so the bars after it are
        # still the bars they were written for (ADR-033), and `result` fills it in.
        self._lines: dict[Instrument, list[BarLine | None]] = {
            instrument: [] for instrument in ORDER
        }
        self._chart: Chart | None = None
        self._violations: list[Violation] = []
        self._ready: set[Instrument] = set()
        self._latest = -1
        self._done = False
        self._saw_tool = False

    @property
    def text(self) -> str:
        """The DSL exactly as the model wrote it, decoded, before any line is interpreted.

        Whole only once the stream is done. Kept because a parsed section is an
        interpretation: a line that failed to parse is gone from it, and a take nobody can
        read back cannot be replayed, measured or curated (`phase-5-findings.md` §1).
        """
        return self._decoder.value()

    # ---------------------------------------------------------------------------- feeding

    def feed(self, event: StreamEvent) -> tuple[Instrument, ...]:
        """Consume one stream event. Returns the instruments that just became complete.

        Usually empty. On the event that carries the first `BAS` line it returns
        `(DRUMS,)`, which is the moment §4.3's halved latency becomes available.
        """
        if event.type == "tool_use_start":
            if event.name != TOOL.name:
                raise StreamProtocolError(
                    f"the model called {event.name!r}; the only tool is {TOOL.name!r}"
                )
            self._saw_tool = True
            return ()
        if event.type == "tool_input_delta":
            return self._text(self._decoder.feed(event.fragment))
        if event.type == "done":
            return self._finish()
        # A `text_delta` is the model talking outside the tool. ADR-009 says the answer
        # comes through the schema, so there is nothing here to parse — and nothing worth
        # failing over either, because the tool input may still be perfect.
        return ()

    def _text(self, decoded: str) -> tuple[Instrument, ...]:
        if not decoded:
            return ()
        self._buffer += decoded
        completed: list[Instrument] = []
        while "\n" in self._buffer:
            line, _, self._buffer = self._buffer.partition("\n")
            completed.extend(self._line(line))
        return tuple(completed)

    def _finish(self) -> tuple[Instrument, ...]:
        """End of stream: the last line may have no newline, and everything closes."""
        completed: list[Instrument] = []
        if self._buffer.strip():
            completed.extend(self._line(self._buffer))
        self._buffer = ""
        self._done = True
        for instrument in ORDER:
            if self._arrived(instrument) and instrument not in self._ready:
                self._ready.add(instrument)
                completed.append(instrument)
        return tuple(completed)

    # ----------------------------------------------------------------------- one line

    def _line(self, text: str) -> list[Instrument]:
        tag = tag_of(text)
        if not tag:
            return []
        try:
            if tag == "SEC":
                self._violations.extend(check_sec(parse_sec(text), self._asked))
                return []
            if tag == "CHD":
                self._chart = parse_chd(text)
                self._violations.extend(check_chd(self._chart, self._asked))
                return []
            return self._bar_line(text, tag)
        except LineError as error:
            self._violations.append(self._schema_violation(tag, str(error)))
            return self._refused(tag)

    def _bar_line(self, text: str, tag: str) -> list[Instrument]:
        parsed = parse_bar_line(text)
        return self._place(_instrument_of(parsed), parsed, tag)

    def _refused(self, tag: str) -> list[Instrument]:
        """A bar line that would not parse still holds its bar (ADR-033).

        Dropped, it moved every later bar of its instrument one bar early and the last bar
        round to the first: the songwriter invented `ghost=` on nine drum lines, and one
        verse of "Untitled 2" played four of its eight bars, out of order.
        """
        if tag not in BAR_TAGS:
            return []
        return self._place(Instrument(tag), None, tag)

    def _place(self, instrument: Instrument, parsed: BarLine | None, tag: str) -> list[Instrument]:
        position = ORDER.index(instrument)

        # A line for a later instrument is proof that every earlier one is finished.
        closed = self._close_before(position)
        self._latest = max(self._latest, position)

        if len(self._lines[instrument]) >= self._asked.bars:
            self._violations.append(
                self._schema_violation(
                    tag,
                    f"more than {self._asked.bars} lines for {instrument}; "
                    "a bar-level line is one bar, or one line covers them all",
                )
            )
            return closed

        self._lines[instrument].append(parsed)
        if len(self._lines[instrument]) == self._asked.bars and self._arrived(instrument):
            self._ready.add(instrument)
            closed.append(instrument)
        return closed

    def _arrived(self, instrument: Instrument) -> bool:
        return any(line is not None for line in self._lines[instrument])

    def _close_before(self, position: int) -> list[Instrument]:
        closed = []
        for earlier in ORDER[:position]:
            if self._arrived(earlier) and earlier not in self._ready:
                self._ready.add(earlier)
                closed.append(earlier)
        return closed

    def _schema_violation(self, tag: str, detail: str) -> Violation:
        return Violation(
            rule=SCHEMA_RULE,
            instrument=_instrument_for_tag(tag),
            detail=detail,
            repairable=False,
        )

    # ---------------------------------------------------------------------------- reading

    @property
    def ready(self) -> frozenset[Instrument]:
        """Instruments whose lines are complete and can be realised now."""
        return frozenset(self._ready)

    def violations(self) -> tuple[Violation, ...]:
        return tuple(self._violations)

    def result(self) -> ParsedSection:
        """Everything that arrived. `truncated` when the stream ended mid-section.

        **Measured against the four voices the notation asks for, not the five the band
        has.** `LED` is bake-only and optional in the bake too (ADR-026): a section whose
        lead rests has no `LED` line to write, and reading that as a cut-off stream would
        make every live take truncated overnight and every leadless bake a fallback.
        """
        expected = len(WIRE_INSTRUMENTS)
        arrived = sum(1 for instrument in WIRE_INSTRUMENTS if self._arrived(instrument))
        return ParsedSection(
            section=self._asked,
            chart=self._chart,
            lines={
                instrument: _filled(lines)
                for instrument, lines in self._lines.items()
                if self._arrived(instrument)
            },
            violations=tuple(self._violations),
            truncated=not self._saw_tool or arrived < expected,
        )


def _filled(lines: list[BarLine | None]) -> tuple[BarLine, ...]:
    """Each refused bar played as the bar before it; a refused first bar as the first that came.

    The bar before is what a player who lost their place would play. It is never a rule's
    invention: every line in the result is one the songwriter wrote for this section.
    """
    first = next(line for line in lines if line is not None)
    filled: list[BarLine] = []
    for line in lines:
        filled.append(line if line is not None else filled[-1] if filled else first)
    return tuple(filled)


def _instrument_of(line: BarLine) -> Instrument:
    if isinstance(line, DrumLine):
        return Instrument.DRUMS
    if isinstance(line, BassLine):
        return Instrument.BASS
    if isinstance(line, LeadLine):
        return Instrument.LEAD
    if isinstance(line, RiffLine):
        return Instrument.GUITAR
    return line.instrument


def _instrument_for_tag(tag: str) -> Instrument:
    """Which instrument a violation belongs to. `SEC` and `CHD` belong to nobody."""
    try:
        return Instrument(tag)
    except ValueError:
        return Instrument.DRUMS


def parse_section(events: list[StreamEvent], asked: Section) -> ParsedSection:
    """Whole stream to whole result. Convenience for tests and for a non-streaming path."""
    stream = SectionStream(asked)
    for event in events:
        stream.feed(event)
    return stream.result()


def parse_text(dsl: str, asked: Section) -> ParsedSection:
    """DSL already in hand, such as a baked take, through exactly the path a stream takes.

    Wrapped as the one-fragment tool call a stream would have been, so a take read from disk
    is parsed, counted and refused by the same code as a take read off the wire.
    """
    events: list[StreamEvent] = [
        ToolUseStart(id="text", name=TOOL.name),
        ToolInputDelta(fragment=json.dumps({"dsl": dsl})),
        StreamDone(stop=StopReason.TOOL_USE),
    ]
    return parse_section(events, asked)
