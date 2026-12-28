# GARAGEM — multi-agent music generation system

A Python ecosystem that generates, arranges and manipulates music in near-real time,
driving Ableton Live through AbletonOSC. Cloud inference (Anthropic / Google).

Full architecture and ADRs: `docs/architecture/`. Read on demand, not at session start.

## Language

**English everywhere — code, comments, docstrings, tests, documentation and commit
messages.** No exceptions. Conversation with the user may be in Portuguese; anything
written to a file is in English.

## Commands

- `uv sync` — install dependencies
- `uv run garagem check` — whether the show can start, in one look (ADR-028): Live, the Set
  against `session.toml`, any track in Solo or switched off, the MiniLab and Live's control
  surfaces, the show's setlist. Every
  failure at once, each with its fix. `--fix` sets what the bootstrap would; nothing otherwise.
- `uv run garagem studio` — the screen that prepares the show (ADR-030): what kind of song
  (`new <style> [facet]`, `facet`, `style`, `key`, `tempo`, `note`), when the songwriter writes
  (`compose`, `redo N chorus "heavier"`, each waiting for `yes`; it writes an idea of the song
  before its notes, and `sheet N` prints it, ADR-034), which songs play (`listen`, `approve`,
  `reject`) and in what order (`move`, `drop`). Its fills and crashes are played as the
  songwriter wrote them (ADR-033); `listen N held bass` holds each bass note until the next one,
  and `bass N held` keeps it so for that song in the show. `critique N` has a producer read
  the whole song and note at most three things; `yes` rewrites what they name (at most four
  takes, $0.60 a song at most), `listen N before` plays it as it was, `keep N` or `back N`.
  Reads and writes the concert's `.toml` and `.json`. `--fake` is the same screen for free: the players write, into `<name>.fake.json`.
  `--concert setlists/<name>.toml` for another concert.
- `uv run garagem commands` — the words that can be typed during the show, from `commands.toml`,
  with the pad that does the same.
- `uv run garagem show --song N` — a song of the show from disk (`--setlist`, default
  `setlists/show.json`), with the screen, typed words and the MiniLab (ADR-028). Starts only
  from a clean check; `quit` ends it. Needs a terminal; the whole setlist is Stage E's.
- `uv run pytest` — tests (unit + property + golden). **Never touches the network.**
- `uv run pytest -m live` — integration tests; requires Ableton Live open with AbletonOSC active
- `uv run ruff check --fix . && uv run ruff format .` — lint and formatting
- `uv run mypy` — strict typing
- `uv run python scripts/bench_latency.py` — measures p50/p95/p99 TTFT per model.
  Estimates and stops unless `--yes`; spends real money and needs API keys.
- `uv run python scripts/bootstrap_set.py` — validates the Live Set against `session.toml`,
  each track's instrument by name included; `--apply` repairs tempo, quantisation, track
  names, track arm and the mix. Never creates a track (ADR-013). `--mix` prints the open Set's
  volume, pan and sends as lines to paste into `session.toml`.
- `uv run python scripts/soundcheck.py` — loops a verse, a bridge and a chorus of the band so
  its sounds can be chosen by ear while presets are swapped in Live (ADR-028). `--only ROLE`,
  `--synth` (the keys on the SYNTH track, ADR-034),
  `--pocket off`. Writes the first three scenes before playing; never changes `session.toml`.
- `uv run python scripts/import_garageband.py` — rebuilds GarageBand's guitars, basses and Drum
  Kit Designer kits as Live 12 Lite presets in the User Library (ADR-029). Reads Apple's files,
  decodes with macOS's `afconvert`; downloads nothing, commits nothing. `--only guitar|bass|drums`,
  `--dry-run` shows the zones; `--palm-mute-below` must match `session.toml`. `--hard-from` is
  where the guitar's hard pick begins (ADR-031); a test holds it where the band writes a chorus.
  The bass and the kit come with a Compressor and a Saturator; each guitar also comes as a
  lead, with no palm mute, the Strat as a clean lead too and the Warm Electric as a fuzz. It
  writes only what changed. A rebuilt preset must be loaded
  onto its track again: click the track's name, double-click the preset. Never drag.
- `uv run python scripts/probe_live.py` — walks every AbletonOSC address the adapter uses
  and reports what came back. Read-only; the cheapest place to find a wrong constant.
- `uv run python scripts/install_abletonosc.py` — installs AbletonOSC into Live's Remote
  Scripts. Enabling the Control Surface and restarting Live stay manual.
- `uv run python scripts/probe_minilab.py` — lists what the MiniLab 3 sends, control by
  control. Read-only: opens inputs, never an output.
- `uv run python scripts/spike_cues.py` — asks the real Set how clip launches, legato and
  track stops behave (ADR-022). Changes the Set and puts it back; refuses if it is playing.
- `uv run python scripts/spike_voice.py` — parked by ADR-025. A stand-in MCP listener, and the
  command that starts a locked-down Claude Code conductor session with Portuguese dictation.
  `--report` reads how long a spoken cue took to arrive. Changes nothing, needs no Live;
  standard library only.
- `uv run python scripts/rehearse_session.py` — plays an 8-minute generated, conducted session
  offline and predicts its cost and the model's share; `--network-lost-at-s` rehearses the
  chaos test. No network, no Live, no money.
- `uv run python scripts/bake_setlist.py setlists/<name>.toml` — bakes a setlist: the model
  writes each song's material once, then every section with it in hand, into `<name>.json`
  (ADR-024, ADR-026). Estimates and stops unless `--yes`; spends real money. `--fake` bakes the
  floor's own DSL through the same two stages, free and offline. `--plain` is the pre-ADR-026
  bake: the live prompt, no theme and no pitches.
- `uv run python scripts/jam.py --setlist setlists/<name>.json --song N` — plays a baked song
  from disk: no network, no key. It reports Phase 5's criteria; `--share N` adds the line for how
  many sections must come from the setlist's takes (ADR-025).
- `uv run python scripts/setlist_report.py --share N` — reads the setlist session the log ends
  with against Phase 5's criteria (ADR-025). Read-only; exits 1 when a criterion is not met.
- `uv run python scripts/curate_setlist.py setlists/<name>.json` — writes the keeps and vetoes
  struck on pads 4 and 7 into the setlist, from `bench/jam.jsonl`. `--dry-run` writes nothing.
- `uv run python scripts/audition_shuffle.py` — the five-minute blind check of the shuffle fix
  (ADR-024). `--table` shows the takes and the five chosen; the run needs Terminal and Live.
  No model call.
- `uv run python scripts/probe_solo.py` — asks the model for **one** solo section and reads what
  the notation did to it (ADR-027 Stage D). Estimates and stops unless `--yes`; a few cents.
  `--fake` runs the floor's own solo through the same report, free, and prints what writing it as
  `deg:` and reading it back costs.
- `uv run python scripts/record_regression.py` — records the musical regression set that
  `tests/regression/` judges in CI. Estimates and stops unless `--yes`; spends real money.
  `--replay` reports on the recording for free.

Run `ruff` and `mypy` before any commit.

## Layout

- `src/garagem/domain/` — pure musical model (Note, Bar, Chart, Section). No I/O.
- `src/garagem/theory/` — scales, voicings, validator, repairer. No I/O.
- `src/garagem/dsl/` — incremental parser, serializer, tool-use schemas
- `src/garagem/engines/` — deterministic generators (the musical floor, no LLM)
- `src/garagem/agents/` — personas, prompts, routing policies, and the songwriter
  (`songwriter.py`): composing a song, or a section of it again, offline (ADR-030), and the
  producer (`critic.py`): notes on a whole song and the round written from them (ADR-033)
- `src/garagem/llm/` — `LLMProvider` port + adapters + governor + circuit breaker
- `src/garagem/daw/` — `DawPort` port + AbletonOSC adapter + fake
- `src/garagem/transport/` — BarClock, ScoreBuffer, CueQueue, clip-ahead scheduler
- `src/garagem/control/` — `ControllerPort` + MiniLab 3 adapter (`mido`) + fake. Infrastructure;
  never imported by `transport/` or the pure layers (ADR-021, ADR-022)
- `src/garagem/setlist/` — online pre-production, offline playback. The format only; never
  imports `llm/`, `daw/` or `transport/` (ADR-024)
- `src/garagem/sounds/` — EXS reader, zone mapping, the kit's pieces and the `.adg` writer
  (ADR-029). Pure: bytes and text in and out; the script does the file I/O and `afconvert`
- `setlists/` — concerts: specs (`.toml`, written by hand or by the studio) and their bakes
  (`.json`). The show plays the spec's order and its approved songs (ADR-030)
- `styles/` — one file per style: the direction the songwriter is given, and a palette, and
  (ADR-032) the style's own chords, in chart words: `b6`, `b7`, `1m`, and its own form:
  `[[forms]]`, which may use `riff`, `prechorus` and `break`, and its players: `[players]`,
  the hat, the ghost notes, the floor guitar's figure, organ or synth, and who sits out; and
  (ADR-034) its `[[facets]]`: the other kinds of song its band writes, each with a direction of
  its own. A facet says what kind of song, never which notes
- `src/garagem/obs/` — JSONL event log, metrics, latency rig, TUI
- `src/garagem/stage/` — the application layer a person runs: roles to tracks, (ADR-028) the
  ready check, the show screen and the show, and (ADR-030) the studio. The only package that wires the others
- `session.toml` — "Set as Code": the Live Set the bootstrap validates against (ADR-013)
- `controller.toml` — "Controller as Code": which pad and knob asks the band for what.
  Every MIDI number in it was heard by `scripts/probe_minilab.py`, none guessed.
- `commands.toml` — the words typed during the show (ADR-028): every pad's cue, and `solo`.
  Matched whole and exactly; nothing typed becomes a cue it did not name.
- `config/models.toml` — the model catalogue: IDs, effort and prices. The only place
  a model ID or a price is written down. `role = "composer"` marks the songwriter's model.
- `config/budget.toml` — what one performance may spend and what it is expected to cost, and
  what one sitting in the studio may.
  The measurement rigs keep their own caps; a bench round is not a session.

## Invariants (non-negotiable)

1. **Two clocks.** The musical clock (< 2 ms jitter) and the cognitive one (seconds)
   are separated by a data structure — the ScoreBuffer — never by a function call.
2. **The system plays without a network.** Every path that uses an LLM has a local
   deterministic counterpart. An API failure degrades the music; it never silences it.
3. **No network, allocation or JSON on the real-time path.**
4. **Never trust model output.** Strict schema + deterministic musical validator.
5. **Never retry on the critical path.** A retry is a planning decision, not an
   execution one.
6. **Timing is Live's problem.** We write clips into the next scene; Live's launch
   quantisation performs the switch. Never rewrite a clip that is playing.
7. **Every generation is deterministic given a seed.** Seeds go into the event log.

## Conventions

- Python 3.12+, strict typing, `pydantic` for domain models and schemas
- Every agent decision, fallback and human veto becomes an event in the JSONL event log
- Network tests use cassettes in `cassettes/`. A test that makes a real call is a bug.
- Ask before adding a new dependency; the project is deliberately lean
- **Nothing is installed beyond what the band already uses** (Fabiano, 2026-11-11): no plugin,
  no amp simulator, no sampler. The sound is made with Live Lite and GarageBand's library
- **A musical change passes on a short listen** (ADR-025). Fabiano hears it in a session he plays
  anyway, and his verdict is quoted in the findings. Pre-registration and thresholds are for
  decisions that cost money or are hard to reverse. A findings section fits on a screen. No
  metric is a target (ADR-019).
- **Live generation is frozen** (ADR-025). `jam.py --generate` stays working and tested; new
  model work goes into the offline bake.
