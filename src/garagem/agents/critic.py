"""The producer (ADR-033 stage D): reads a whole song as the songwriter wrote it and says what
it would change, in the form the bandleader's own `redo N chorus "note"` takes.

One call reads the song; its notes are shown before anything else is paid for; the sections
they name are then written again by the songwriter with the note in hand (`songwriter.redo`).
The takes they replace are retired, never deleted, so the round can be heard against what it
replaced (`setlist.before_round`) and taken back. Nothing here decides whether a round made
the song better: the bandleader does, by ear.

Offline, like the rest of the bake: nothing is playing, so the one retry `asked_twice` allows
is allowed here too, and the deadline is a ceiling on a hung stream rather than musical time.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from garagem.agents.section import BAKE_DEADLINE_S, BAKE_MAX_TOKENS
from garagem.agents.songwriter import Planned, place_of, redo
from garagem.dsl.schema import SYSTEM_SONGWRITER
from garagem.llm import (
    BudgetError,
    CircuitOpenError,
    LLMProvider,
    Message,
    ModelSpec,
    ProviderError,
    Request,
    Role,
    ToolSchema,
    Usage,
)
from garagem.setlist import Critique, CritiqueNote, Song
from garagem.theory import render_key

# What a round may do, agreed on 2026-12-06 with its cap (`config/budget.toml` [critique]).
NOTES: Final = 3
SECTIONS: Final = 4
# A note is a sentence or two for the songwriter, and the bandleader reads it on a terminal.
CHANGE_CHARS: Final = 400

# **Estimated, not measured.** A whole song as written is 2.7k to 4k tokens of notation over
# the 18 songs composed with `claude-opus-5-5` in `setlists/show.json` (2026-12-06); the
# brief below is about 2.5k more, cached after the first call; three notes and the thinking
# before them are put at the songwriter's own 3k out. Replace with the first rounds' usage.
CRITIC_USAGE: Final = Usage(input_tokens=6500, output_tokens=3000)
# The bound: a long song and the brief, uncached, and every token of `BAKE_MAX_TOKENS` out.
CRITIC_INPUT_CEILING: Final = 9000

TOOL_CRITIC: Final = ToolSchema(
    name="write_notes",
    description="The producer's notes on a song: at most three, the most important first.",
    input_schema={
        "type": "object",
        "properties": {
            "notes": {
                "type": "array",
                "description": "Empty when the song works as it is.",
                "items": {
                    "type": "object",
                    "properties": {
                        "section": {
                            "type": "string",
                            "description": "One kind of section, as the song names it.",
                        },
                        "change": {
                            "type": "string",
                            "description": "What to change and what it will sound like.",
                        },
                    },
                    "required": ["section", "change"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["notes"],
        "additionalProperties": False,
    },
)

# The stable block, and so the cache prefix: nothing about a song goes in here. The
# songwriter's own brief is pasted whole, so the producer reads the notation, and knows what
# each part may do, exactly as the writer was told.
SYSTEM_CRITIC: Final = (
    """You are the producer of GARAGEM, a rock band whose songwriter is a model. You read a \
demo of one whole song as the songwriter wrote it, in the band's notation, and you say what \
you would change before the band plays it.

Answer only through the write_notes tool.

What you listen for:
- Whether each section does its job in the form: a verse that leaves room, a chorus that \
lifts, a bridge that goes somewhere else, a solo with a line to follow.
- Whether the song comes back to its own material: the riff and the two melodies.
- Whether the parts fit together: the bass with the kick, the guitar against the organ, the \
lead with room around it.
- Whether the direction at the top of the song is followed.
- What a listener would hear as a mistake: a note that clashes with the chord or with another \
part, a figure repeated bar after bar with nothing moving, a part that plays the same thing in \
every section.

How you write a note:
- At most three notes, the most important first. Fewer is better than padding: when the song \
works, send none.
- Each note names one kind of section exactly as the song calls it, and says in one or two \
sentences what to change and what that will sound like. It reaches the songwriter as the \
bandleader's note when that section is written again, with the song's material and the \
section's place in hand.
- Say it so a musician who reads no notation knows what will sound different.
- Only what the songwriter writes can change: which notes and rhythms each part plays, where \
it plays and where it rests, the stops and the pushes. The chords, the form, the key, the \
tempo and the feel are given and stay. The sound is not the songwriter's either: how loud or \
how hard anything is played, tone and mix, how long a bass note rings, and any drum beyond \
kick, snare, hi-hat and crash.
- One round rewrites at most four takes, and a kind of section written as several takes \
counts as several. Choose so that what matters most fits.

The brief the songwriter wrote under:

<songwriter_brief>
"""
    + SYSTEM_SONGWRITER
    + "\n</songwriter_brief>"
)


class _Answer(BaseModel):
    """The tool's input as it arrives. Validated again by hand: `strict` is not trusted alone."""

    model_config = ConfigDict(extra="forbid")

    notes: list[CritiqueNote]


def writable(song: Song) -> dict[str, list[int]]:
    """Each kind of section the songwriter wrote in this song, and the sections of its takes."""
    kinds: dict[str, list[int]] = {}
    for take in sorted(song.takes, key=lambda take: take.section):
        kinds.setdefault(take.briefing.name, []).append(take.section)
    return kinds


def critic_message(song: Song, planned: Planned) -> str:
    """The whole song as the producer reads it: direction, form, material, every take."""
    form = [section.name for section in song.form]
    kinds = writable(song)
    takes = sorted(song.takes, key=lambda take: take.section)
    lines = [planned.direction, ""] if planned.direction else []
    lines += [
        f'The song: "{song.title}", {render_key(song.key, song.scale)}, {song.feel}, '
        f"{song.bpm:g} BPM, {len(form)} sections: {' '.join(form)}.",
        "Sections not shown below are the band's own and are not yours to note.",
        "",
    ]
    if song.idea:
        lines += [f"The song's idea, in the songwriter's words: {song.idea}", ""]
    if song.theme:
        lines += [
            "The song's material: the riff first, then two bars of the verse melody and two "
            "of the chorus melody.",
            song.theme.strip(),
            "",
        ]
    lines.append("What the songwriter wrote, one take for each briefing:")
    for take in takes:
        lines += ["", f"--- {take.briefing.name}. {place_of(planned, take.section)}"]
        lines.append(take.dsl.strip())
    lines += [
        "",
        "The kinds you can note, and how many takes each is: "
        + ", ".join(f"{kind} ({len(at)})" for kind, at in kinds.items())
        + f". One round rewrites at most {SECTIONS} takes.",
        "Use the write_notes tool.",
    ]
    return "\n".join(lines)


def critic_request_for(model: ModelSpec, message: str) -> Request:
    return Request(
        model=model.id,
        messages=(Message(role=Role.USER, content=message),),
        system=SYSTEM_CRITIC,
        tool=TOOL_CRITIC,
        max_tokens=BAKE_MAX_TOKENS,
        deadline_s=BAKE_DEADLINE_S,
        effort=model.effort,
        force_tool=model.forced_tool,
        cache_system=True,
    )


def critique_estimate(model: ModelSpec) -> tuple[Decimal, Decimal]:
    """(expected, at most) for the producer's one call."""
    expected = model.price.cost_of(CRITIC_USAGE)
    bound = model.price.cost_of(
        Usage(input_tokens=CRITIC_INPUT_CEILING, output_tokens=BAKE_MAX_TOKENS)
    )
    return expected, bound


def kept_notes(
    notes: Sequence[CritiqueNote], kinds: Sequence[str]
) -> tuple[tuple[CritiqueNote, ...], list[str]]:
    """The notes a round can act on, and why each other one was left out.

    Never trust model output (P4): a section the song does not have, a second note on a kind
    already noted, an empty change and a fourth note are left out and said, never guessed at.
    """
    kept: list[CritiqueNote] = []
    left: list[str] = []
    for note in notes:
        kind, change = note.section.strip().lower(), " ".join(note.change.split())
        if kind not in kinds:
            left.append(f"{note.section!r} is not a section the songwriter wrote here")
        elif any(other.section == kind for other in kept):
            left.append(f"a second note on the {kind}")
        elif not change:
            left.append(f"an empty note on the {kind}")
        elif len(kept) == NOTES:
            left.append(f"a note past the {NOTES} a round takes")
        else:
            kept.append(CritiqueNote(section=kind, change=change[:CHANGE_CHARS]))
    return tuple(kept), left


async def critique(
    provider: LLMProvider, model: ModelSpec, song: Song, planned: Planned
) -> tuple[Critique | None, list[str]]:
    """The producer's one call. `(critique, what was left out)`, never raises.

    `None` when nothing came back to pay for: a refusal, a budget, a timeout. A call that was
    answered is recorded with its cost even when its notes could not be read, because the
    money was spent and the record is the evidence.
    """
    request = critic_request_for(model, critic_message(song, planned))
    fragments: list[str] = []
    usage = Usage()
    called = False

    async def drain() -> None:
        nonlocal usage, called
        async for event in provider.stream(request):
            if event.type == "tool_use_start":
                called = event.name == TOOL_CRITIC.name
            elif event.type == "tool_input_delta" and called:
                fragments.append(event.fragment)
            elif event.type == "done":
                usage = event.usage

    try:
        await asyncio.wait_for(drain(), timeout=request.deadline_s)
    except TimeoutError:
        return None, [f"the producer did not answer in {request.deadline_s:.0f}s"]
    except (ProviderError, CircuitOpenError, BudgetError) as error:
        return None, [f"{type(error).__name__}: {str(error)[:200]}"]

    left: list[str] = []
    notes: tuple[CritiqueNote, ...] = ()
    if not called:
        left.append("the producer answered without its notes")
    else:
        try:
            answer = _Answer.model_validate(json.loads("".join(fragments)))
        except (ValueError, ValidationError) as error:
            left.append(f"the notes could not be read: {str(error)[:200]}")
        else:
            notes, left = kept_notes(answer.notes, list(writable(song)))
    return (
        Critique(
            model=model.id,
            notes=notes,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=model.price.cost_of(usage),
        ),
        left,
    )


def floor_critique(song: Song) -> Critique:
    """The producer `--fake` has: one note, on the kind with the most takes, for free.

    Not a judgement of anything. It exists so the round runs end to end offline, through the
    same plan, rewrite and before-and-after a paid one takes (invariant 2).
    """
    kinds = writable(song)
    kind = max(kinds, key=lambda name: len(kinds[name]))
    return Critique(
        model="floor",
        notes=(
            CritiqueNote(
                section=kind,
                change=f"Set the {kind} further apart from what comes before it: a different "
                "drum pattern, the bass moving with the kick, and a lead phrase that comes back.",
            ),
        ),
    )


def plan_round(
    notes: Sequence[CritiqueNote], song: Song
) -> tuple[list[tuple[CritiqueNote, list[int]]], list[CritiqueNote]]:
    """Which notes this round rewrites, with their sections, and which do not fit in it.

    In the producer's order, while the sections fit in `SECTIONS`: a note is rewritten whole
    or not at all, since half a song's choruses rewritten would be heard as a mistake.
    """
    kinds = writable(song)
    planned: list[tuple[CritiqueNote, list[int]]] = []
    over: list[CritiqueNote] = []
    used = 0
    for note in notes:
        sections = kinds.get(note.section, [])
        if sections and used + len(sections) <= SECTIONS:
            planned.append((note, sections))
            used += len(sections)
        else:
            over.append(note)
    return planned, over


async def revise(
    provider: LLMProvider,
    model: ModelSpec,
    song: Song,
    planned: Planned,
    round_: Sequence[tuple[CritiqueNote, list[int]]],
    emit: Callable[[str], object] = sys.stderr.write,
) -> Song:
    """Every note of the round written in, one kind at a time, and the round recorded.

    The song's last critique is the one being acted on: it gains the sections that were
    written again and the digest of each new take, which is what lets the round be heard
    against what it replaced and taken back. A section that missed keeps its take.
    """
    # By identity, not by digest: `redo` keeps the very object of every take it did not
    # replace, and a delivered take is new even when it happens to play the same notes.
    before = {take.section: take for take in song.takes}
    for note, sections in round_:
        song, _ = await redo(provider, model, song, planned, sections, note.change, emit)
    now = {take.section: take for take in song.takes}
    revised = tuple(
        at for _, sections in round_ for at in sections if now.get(at) is not before.get(at)
    )
    last = song.critiques[-1].model_copy(
        update={"revised": revised, "written": tuple(now[at].digest for at in revised)}
    )
    return song.model_copy(update={"critiques": (*song.critiques[:-1], last)})
