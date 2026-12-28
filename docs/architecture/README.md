# Architecture

- `ADR-000-baseline.md` — the Iteration 1 (v2.0) design document. Source of truth for
  principles, decisions and roadmap.
- `STATUS.md` — current phase and exit criteria. Updated when a phase gate is passed.
- Subsequent ADRs: one file per decision, `ADR-NNN-title.md`.
  - `ADR-001-clip-ahead-and-quantised-launch.md` — how generation becomes sound on time.
  - `ADR-011-incremental-stream-parsing.md` — progressive parsing, atomic publication.
  - `ADR-013-set-as-code-in-toml.md` — `session.toml`, validate-don't-create, Drift.
  - `ADR-014-osc-receive-loop.md` — one receive thread; supersedes `osc.py`'s "no thread".
  - `ADR-015-barclock-is-not-an-audio-clock.md` — what `realtime.md`'s "< 2 ms" means.
  - `ADR-016-the-producer-thread.md` — why `transport/` may not import `llm/`.
  - `ADR-017-composition-over-generation.md` — the model writes the groove, the engines
    write the form.
  - `ADR-018-the-ab-waiver.md` — the Phase 3 blind A/B, waived with its threshold intact.
  - `ADR-019-the-ear-is-the-instrument.md` — no metric is a target until one passes a
    pre-registered preference gate; arrangement work is judged by ear.
  - `ADR-020-endings-are-composed-over-the-score.md` — builds, stops and the final chord,
    composed over a finished section by the scheduler, whoever wrote the groove.
  - `ADR-021-the-minilab-joins-phase-4.md` — the MiniLab becomes Phase 4's tactical input;
    Setlist Mode and voice stay in Phase 5.
  - `ADR-022-a-cue-costs-a-fire-never-a-write.md` — how a cue lands on the next bar:
    pre-written candidates and legato variants, fired, never written at cue time.
  - `ADR-023-the-second-ab-waiver.md` — the Phase 4 blind A/B, waived at parity with its
    threshold intact; when the model is worth calling opens Phase 5.
  - `ADR-024-the-model-writes-fabiano-chooses.md` — the floor plays live; the model's takes
    reach the stage through setlists curated with KEEP/VETO.
  - `ADR-025-the-model-composes-offline.md` — the model composes offline and live generation is
    frozen; real instruments before more listening; voice out of Phase 5; Phase 6 is the
    songwriter.
  - `ADR-026-the-songwriter.md` — Phase 6: a fifth voice, a notation with pitched material for
    the bake only, and a theme written per song before its sections.
  - `ADR-027-the-arrangement.md` — Phase 7: a solo section, a relief rule in the form, and a
    fill that is announced. Where things go in time, after Phase 6 decided what they are.
  - `ADR-028-the-mvp-stage.md` — Phase 8, the MVP's last: rock parts and a sound chosen by ear,
    a melody through the song, and a stage — one command, a ready check, a screen, typed
    commands and the whole setlist in one run.
  - `ADR-029-the-band-borrows-garagebands-library.md` — Stage B re-planned: GarageBand's own
    instruments rebuilt as Lite presets by code, with nothing downloaded; guitar first.
  - `ADR-030-the-studio.md` — Phase 9: a second screen, where the show is prepared. What kind
    of song, when the songwriter writes, which songs play and in what order; styles as files;
    the songwriter's model as configuration.
  - `ADR-031-the-sound.md` — Phase 10: the sound, with nothing installed. One change at a
    time, each heard before the next: the hard pick, a chain for the bass and the kit, a mix.
  - `ADR-032-songs-with-an-identity.md` — Phase 11: a style reaches more than the songwriter.
    Its own chords in chart words, its own forms, a guitar that can be given a line, and the
    players: the hat, the ghost notes, the floor guitarist's figure and who sits out.
  - `ADR-033-whose-is-it.md` — Phase 12: what is heard is the songwriter's or a rule's. A rule
    imposed on a take can be lifted and heard off in a song already composed, one at a time:
    the last bar's fill, then the crash, then the bass's length (a song's choice), then a critique cycle.
  - `ADR-034-the-faces-of-a-band.md` — Phase 13: a style has facets, the several kinds of song
    its band writes. The songwriter has an idea before the notes, is told what the show already
    has and is given the band's name; seventh chords, the style `groove` and a SYNTH track.
- `phase-0-findings.md` … `phase-13-findings.md` — what the measurements and the
  integrations actually met, as opposed to what ADR-000 assumed.

ADR format: context, decision, rejected alternatives, consequences.
A reversed decision is not deleted — it is replaced by a new ADR that supersedes it.
