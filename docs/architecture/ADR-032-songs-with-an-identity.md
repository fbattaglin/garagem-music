# ADR-032 — Songs with an identity

Status: **accepted** · Date: 2026-11-12 · Opens Phase 11. Planned with Fabiano on 2026-11-10 as
the phase after the sound. Depends on ADR-026, ADR-027, ADR-030 and ADR-031.

## Context

Phase 10 gave the band a sound: *"O lead finalmente ganhou uma voz e destaque."* What it plays
is still decided in few places. Read from the code on 2026-11-12:

- **A style reaches the songwriter and nobody else.** `styles/*.toml` is words for the model
  and a palette for a new song. The form, the chords and the players are the same for all six.
- **Every chord is inside the key.** The arranger writes charts as degrees of the song's own
  scale. Fabiano heard the result in two arena songs: *"muito repetitivas e até juvenil. Minha
  expectativa seria algo mais foo fighters"*, and the bake showed a major key on I, vi, IV, V
  (`phase-10-findings.md` §3). The style was then held to minor keys as a stopgap.
- **The form is a weighted walk over six kinds of section.** No pre-chorus, no riff alone at
  the top, no break before the last chorus.
- **The guitar is given chords, never a line.** The notation has no single-note riff, no
  chord pushed ahead of the bar, no stop for the whole band.

## Decision

**1. A style is read by whoever makes a choice the style would make differently.** One file
per style stays the only place a style is written. Each stage below gives it one more reader.

**2. One stage, one listen**, as in ADR-031. A stage that changes what is composed is heard
in a song Fabiano composes anyway; nothing here spends money by itself.

**3. A song already composed never moves.** Its form and chords are stored with it, and a
section asked for again is asked on the stored form (`planned_from`). Only a song composed
from now on reads what a stage adds.

**4. The stages:**

- **A. A style has its own chords.** A style file may carry charts for a major and for a
  minor song, per kind of section, in the words a rock chart uses: a degree of the major
  scale, `b` for flat, `m` for minor (`b6`, `b7`, `1m`). The arranger reads them where the
  style wrote them and keeps its diatonic tables elsewhere. Arena is the first.
- **B. A style has its own form.** Templates in place of the walk: a pre-chorus, the riff
  alone at the top, a break before the last chorus, fewer choruses.
- **C. The guitar can be given a line.** The notation learns a single-note riff, unison with
  the bass, a pushed chord and a stop for the band; the song's theme becomes a guitar riff.
- **D. A style reaches the players:** which guitar figure, which hat, who sits out.

## Rejected alternatives

- **Darker diatonic tables for everybody.** It would move every golden file and every song
  not yet composed in every style, to answer a complaint about one.
- **Charts as degrees of the song's own scale with a "borrowed" mark.** The same chord would
  be written two ways in the two halves of a style file.
- **Asking the songwriter for the chords.** The form is arranged before the model is asked
  anything, and the players that fill the gaps need a chart that is known to be playable.

## Consequences

- A chord from outside the key puts notes outside the scale in every part that plays it. The
  validator already counts chord tones as consonant. The players' own melody does not know
  the chord is borrowed: measured in `phase-11-findings.md` §1.
- A style file can now be wrong in a new way, and says so when it is loaded.
- Stage B's kinds are four bars long. The songwriter is asked for them although a live call
  would have no time, and the show serves a take on disk whatever its length
  (`phase-11-findings.md` §3).
- A jump cue leaves a written form: what follows it is walked.
