# ADR-033 — Whose is it: the songwriter's, or a rule's

Status: **accepted** · Date: 2026-11-21 · Opens Phase 12. Agreed with Fabiano on 2026-11-13
(the rules imposed on a written section stop growing) and explained to him in sound on
2026-11-21: *"Sim, faz sentido."* Depends on ADR-017, ADR-027, ADR-030 and ADR-032.

## Context

Measured on `setlists/show.json` on 2026-11-21, 22 songs and 161 written sections
(`phase-12-findings.md` §1):

- **The songs are the songwriter's.** 93% of their bars come from its takes; only the intro
  and the outro are the floor's. A song with nothing written can no longer be stored
  (`phase-11-findings.md` §7), so "the studio says when a song is all floor" is already done.
- **The ends of the sections are not.** The prompt asks *"Put a fill in the last bar —
  busier snare, hats dropping out"*. The songwriter writes one in 159 sections of 161, and the
  realiser replaces it in 160 with one of the five `FILL_HANDS`, chosen by tension. About 200
  section ends across the setlist are played with five fills.
- **Nor are the crashes.** 129 crashes the songwriter wrote are dropped by `crash_on`.
- **The style does not reach them.** Duo's direction says *"no clever fills"* and the
  songwriter obeys; the band plays tom fills under it, as it would in arena.
- **The notation has no toms.** The songwriter's fill is a snare roll. Fabiano's *"As viradas
  soam mais como um baterista de verdade"* (Phase 10, stage E) was about the rule's tom fills.

So when he likes or dislikes a section's end, nobody can say whether to change the prompt or
the rule, and a critic of the songwriter's work would be judging the rule's.

## Decision

**1. A rule imposed on a take can be lifted, one rule at a time.** `realise(..., as_written=)`
names the rules that give way to what was written (`Imposed`). Empty is the band as it is,
so no take moves and no digest changes.

**2. Lifting a rule moves only what the rule wrote.** The fill is the last bar's snare, its
toms and its silenced hat; lifted, the last bar is the songwriter's kick, snare and hat, the
hat not raised to the section's density. The humaniser draws as it would have, so every other
bar and every other player are note for note the same. The form's endings (`build`, `stop`,
`final`) and the crash are not part of it.

**3. Heard before decided, in a song already composed.** The studio's `listen N written fill`
(now gone: the fill is lifted for good; `listen N held bass` and `listen N short bass` remain)
played a song with the fill lifted; the show's title says `[fills: the songwriter's]`; the log
records the switch in `setlist_loaded` and `song_listened`. Nothing is paid for.

**4. The stages:**

- **A. The fill.** Heard on and off in "Hypnotik Dreams" (duo): 10 of its 15 section ends
  change. If the rule's is preferred, it stays, and the notation is given toms so the
  songwriter can write a fill of its own with them (a paid song). If the songwriter's is,
  where the switch lives for good is decided then: for every style, or by style.
  **Heard on 2026-11-22**, the songwriter's: *"Tem um tom mais bluesy e parecem mais naturais
  de uma rock band."* Lifted for good in every style (`AS_WRITTEN`), for a take that writes a
  line for each bar (`phase-12-findings.md` §2).
- **B. The crash**, the same way, after A's verdict. **Heard on 2026-11-24**, the
  songwriter's: *"eu gostei da agressividade que estes pratos de ataque trazem"*, but loud
  enough to cover the others. Lifted for good in every style, and a ridden crash is struck
  `RIDDEN_CRASH` lighter after the bar's first: the notation says where a drum is hit and never
  how hard, so the force was always the band's (`phase-12-findings.md` §4). Heard again on
  2026-11-25: *"Segue trazendo um peso, mas não é overwhelming ao resto da música."*
- **C. The bass's length.** A bass line says where a note starts, never how long it lasts,
  and every note stops after `BASS_BEATS`. Two arena songs written as three notes a bar were
  *"estranho"* twice, the bass silent for 60% of the song (§5). Lifted
  (`Imposed.STACCATO`, `listen N held bass`), a note rings until the next one or the bar line;
  a line of eighths sounds as it always did. **Heard on 2026-11-25**, held: *"A versão held
  bass parece mais sincronizada e no ritmo."* **Heard on 2026-12-04** in "Fantastic One"
  (desert), where the bass is meant to leave room: as it was, *"agora me parece muito boa"*.
  Two songs, two answers, so **the choice is the song's**: `bass = "held"` in the concert's
  `.toml`, set in the studio with `bass N held` after hearing both sides, read by the show
  (`lifted_for`). Every song starts short, as the band always played it. Not the style's: a
  style's setting reaches only songs composed after it (ADR-032 §3), and one song a style is
  no evidence for a whole style. Not the songwriter's: nothing it reads, so a song stays
  written, and approved, when its bass is held.
- **D. The producer's round.** Agreed on 2026-12-06 (*"aprovado"*), cap and rule written here
  before the first paid call. `critique N` in the studio: **one call** to the composer's model,
  as a producer, reads the whole song as written (the direction, the material, every take,
  the songwriter's own brief as its system block) and returns **at most three notes**, each a
  kind of section and what to change, in the form of the bandleader's own `redo N chorus
  "note"`. The notes are shown before anything else is paid for. On `yes` the songwriter
  writes the sections they name again, with the note in hand, **at most four takes a round**,
  whole kinds only, in the producer's order. The takes replaced are retired, not deleted:
  `listen N before` plays the song as it was, `keep N` or `back N` is the verdict. Nothing runs
  on its own and nothing loops: one round a command, each paid step behind its own `yes`.
  **Cap:** about $0.40 a song expected, **$0.60 at most** (`config/budget.toml` `[critique]`),
  under the studio's $2.00 a sitting; every reservation is the worst case, so the round stops
  before a call that could cross it. **The rule, written before:** three approved songs in
  three styles ("Lost Bass", arena; "Hypnotik Dreams", duo; "Fantastic One", desert), each
  heard before and after. If the round is kept in at least two of the three, `critique` stays
  in the studio; if not, it is switched off and the money was the price of finding out.

**5. A refused bar keeps its place.** On the way: the songwriter invented `ghost=` on nine
drum lines. A refused line was dropped, and every later bar of its instrument moved one bar
early: one verse of "Untitled 2" played four of its eight drum bars, out of order. A refused
bar now plays the bar before it (the first one that came, if it is the first), and the
violation is still counted. No approved song changes; "Untitled 2" and two V1 songs do.

## Rejected alternatives

- **Turning the fill off for good, and listening afterwards.** It reverses an approved sound
  (stage E's tom fills) on a measurement, not on an ear.
- **Lifting the fill and the crash together.** One listen would judge two changes, and a
  preference would not say which one it was for.
- **The songwriter's rhythm played down the toms.** A new rule in the place of an old one,
  which is what this phase stops doing.
- **A field in the style's `[players]`, for the listen.** A composed song never reads its style
  again (ADR-032 §3), so the field could only be heard in a song composed after it: money
  spent, and a new song judged at the same time as the rule.
- **A producer that loops until it is satisfied.** It would spend without a person between
  calls, and the one judge of whether a song got better is an ear.
- **The producer's version taking the song's place by itself.** The notes may be wrong; the
  song before the round stays one word away until he says which.
- **Notes on anything but what the songwriter writes.** Chords, form, key and tempo are the
  arranger's; tone, force and a bass note's length are the band's. A note on them would be
  written again by a songwriter who cannot change them.

## Consequences

- `realise` has a second way to read a take. Its default is the old one, so the golden files,
  the digests and every stored song play as they did.
- The live path (frozen, ADR-025) gets the refused-bar fix too: a later instrument's refused
  line now closes the earlier ones, as a parsed one always did.
