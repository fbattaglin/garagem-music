# ADR-031 — The sound, with what is already on the machine

Status: **accepted** · Date: 2026-11-11 · Opens Phase 10. Planned with Fabiano on 2026-11-10 as
the phase after the studio. Depends on ADR-013, ADR-028 and ADR-029.

## Context

V2 taught that the songs got better faster than the band did. The songwriter writes for six
kinds of band, and the players play all of them through one sound that was never finished.
Read from the code and from the saved Set on 2026-11-11:

- **The guitar was never hard-picked.** GarageBand's Strat has two ringing layers, soft and
  hard. The import kept Logic's proportions, which put the hard one at velocities 122 to 127.
  The band writes a chorus strum at 100 and 110. Over 40 arranged songs, 6.7% of a chorus's
  ringing notes reached the hard pick and none of a bridge's.
- **The bass and the kit are dry.** No device follows their samples.
- **There is no mix.** Every fader is where Live left it, no track sends to the reverb or the
  delay that sit on the two returns, and nothing is on the main track.
- **The second guitar is the first one again**, with its timing mirrored.
- **The kit is written plainly:** no ride, no ghost notes, toms only on the fill pad.

One constraint decides how all of it is done. Asked on 2026-11-11 whether a free amplifier
simulator could be tried, Fabiano answered: *"não gostaria de ter que instalar nenhum outro
software além do que já estamos usando."*

## Decision

**1. Nothing is installed.** The sound is made with Live Lite's own devices and GarageBand's
library, both on the machine already. Where a preset is rebuilt, the import rebuilds it.

**2. One change at a time, each heard before the next.** A sound is judged by ear (ADR-019),
and two changes heard together cannot be told apart. Each stage below ends on a short listen
and one sentence from Fabiano.

**3. The stages, cheapest and surest first:**

- **A. The hard pick, where a chorus is.** The import takes a line, `--hard-from`, default 98:
  the soft pick runs up to it and the hard pick from it. A test holds that line between the
  velocity the band writes a bridge at and the one it writes a chorus at.
- **B. The bass and the kit get a chain.** In their presets, a Compressor and then a little
  Saturator. The bass is evened out and given harmonics a small speaker can carry. The kit is
  squeezed with a slow attack, so each hit passes and what rings after it comes up.
- **C. A mix, as code.** Faders and sends in `session.toml`, applied by `garagem check --fix`:
  some of the room's reverb on the kit and the guitars. A compressor and a limiter on the main
  track, placed once by hand and then checked by name.
- **D. A second guitar that is a second guitar.** GarageBand's other electric on the double.
- **E. A kit that is played.** A ride in the chorus, ghost notes on the snare, fills on the
  toms.
- **F. A lead with a voice.** The lead is one clean sample.

**4. A line that two layers share is held by a test.** The band's velocities live in
`engines/` and the samples' in the import, and neither may import the other. They disagreed
for a whole phase without anything failing.

## Rejected alternatives

- **An amplifier simulator, free or paid.** Ruled out by Fabiano. Also Live's own Amp and
  Cabinet, which this edition does not run (ADR-028).
- **Moving the band's velocities up instead of the line down.** Every golden file would move,
  and so would the palm mute's split and every take already baked. The samples' line is one
  number in one script.
- **All the stages in one listen.** Faster to build and impossible to judge.
- **Changing a device's knobs from the code while a song plays.** Nothing in Live changes
  mid-song today (ADR-028 §1). It stays so until a stage shows it is missed.

## Consequences

- **A rebuilt preset has to be dragged onto its track again**, and the Set saved. The Set
  keeps its own copy of a preset; rebuilding the file does not change what the Set plays.
- **Every knob here is a starting point**, as the guitars' drive was in Phase 8.
- **After each rebuild, Live's log and the saved Set are read before Fabiano is asked to
  listen** (`phase-8-findings.md` §4): a preset Live refuses is silent about it.
- **The Compressor is assumed to run in Lite.** ADR-028 lists Glue Compressor as unavailable
  and says nothing of the plain one. The first load of stage B is the check.
