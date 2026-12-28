# Phase 13 findings — the faces of a band

## 1. How alike the songs were

The 24 songs of `setlists/show.json` with six lines of material, on 2026-12-22, in six styles or
none and four feels:

| | Songs |
|---|---|
| The chorus opens on degree 8, slot 1 | 19 of 24 |
| Its second bar opens on degree 10, slot 1 | 16 of 24 |
| The riff opens on the root | 24 of 24 |
| and strikes it again on slot 3 or 4 | 18 of 24 |

None of the material is a copy of the prompt's examples; it is their outline. Both examples'
choruses began on slot 1 and answered on `1=10`, and the rules asked for the downbeat and for a
chord tone there. The cure is in ADR-034 §4 to §6. A description, not a target (ADR-019).

## 2. Stage A: the songwriter

**Built, 2026-12-23.** The idea, the new examples, the show's memory, the band by name.

**Asked for the material of six songs** (`setlists/openings.toml`, `--themes-only`), one a style,
all classics: 6 of 6 came back readable and with an idea, none asked twice, $0.2299 against an
estimate of $0.23. Beside the 24 of §1:

| | Before | Now |
|---|---|---|
| The chorus opens on degree 8, slot 1 | 19 of 24 | 0 of 6 |
| Its second bar opens on degree 10, slot 1 | 16 of 24 | 2 of 6 |
| The riff opens on the root, slot 1 | 24 of 24 | 3 of 6 |
| and strikes it again on slot 3 or 4 | 18 of 24 | 0 of 6 |

None copies the new examples. The notes do what the ideas say: a chorus sung in the slots the
guitar leaves empty (interlock), a verse only in the riff's silence (duo), a cell that comes back
slowed down (southern).

5 of the 6 choruses begin off the downbeat, which could be the next habit. Six songs are few,
and the show's memory was not exercised: each was the first of its style in the file.

**Heard, 2026-12-23,** in the two songs of §3: *"Os chorus estao suficientemente catchy."*

## 3. Stages B and C: the facets

**Built, 2026-12-23.** 18 facets beside the six classics. Each is arranged and
played by the floor on six seeds with nothing left for the repairer (`test_style_facets.py`).
Every facet has a form of its own; the classics other than arena are walked as they were.

**Heard, 2026-12-23**, `riff-stops` velvet ("Untitled 6") and crooner ("Untitled 7"): do they
sound like two different songs by one band? *"As musicas tem uma mesma personalidade mas tem
estilos diferentes, assim como deve ser. Gostei bastante de ambas músicas também."*

## 4. Stage D: `groove` and the SYNTH track

**Built, 2026-12-23.** Seventh chords, a leading bass, no second guitar and no
section for the guitar alone. `interlock` neon moved to the synth; `riff-stops` crooner stays on
the organ it was approved with, and `desert` dusk stays there too until the synth has been heard.

**The synth's sound, 2026-12-23**, by ear in the sound check: Drift's "Gentle Sixty" over "80s
Tape" (*"foi o que soa melhor, porem nao está perfeito ainda"*), then with a Phaser-Flanger after
it: *"Vamos manter o Gentle Sixty com o Phaser Flanger."*

**Heard, 2026-12-23**, "Untitled 6" (psych) and "Untitled 7" (dance, $0.72 against an estimate of
$0.66; he named it "Momma said No" and approved it for the show): *"Achei tudo bom por enquanto."*
He was asked whether they recall Tame Impala and Jungle or are rock with a keyboard, and whether
the synth covers the melody. He answered neither, so both stay open for a song he plays anyway.

**Known limits.** The guitar is still the driven Strat (the lead was too, until §6), and KEY
writes chords and not single notes, so a synth line or an arpeggio cannot be written.

## 5. After the close: a bass on the octave ended the studio

2026-12-24, composing a `groove`/classic song. A bass bar opened on degree 8. The map has
allowed 8 to 14 since Phase 6, but `BassLine.degree`, which repeats the bar's first note, still
stopped at 7, and pydantic's error is not the `LineError` the songwriter catches. The studio
fell over in the middle of a paid song; nothing of it was kept. Now a bar may
open on 8, and any number out of range refuses its line, not the session. `deg=` for a whole
bar still stops at 7: that is the live notation, frozen. The same song was asked for again and
written whole, 9 sections of 9: it is "Strawberry Dreams".

## 6. Two more leads to choose from

2026-12-28. He asked for other guitars to try on the lead. GarageBand has two full electric
guitars, so the choice is in the drive: **GB Vintage Strat Lead Clean** (4 dB into the soft
sine, a bright speaker) and **GB Warm Electric Lead Fuzz** (36 dB into the digital clip). Their
output levels are an estimate from the samples, not a measurement in Live. The other presets
and all 106 guitar samples came out byte for byte the same.

- **The curves had the wrong names.** Live 12 has a Bass Shaper at 2, so the script's "medium"
  was the Bass Shaper and its "hard" the Medium. ADR-031 and the Phase 8 and 10 findings use the
  old names. The numbers stay: those sounds were approved by ear.
- **The import rewrote every sample on each run**, under a Live that may have them open. It now
  writes only what changed.

**Heard in the soundcheck, 2026-12-28:** *"fico com a Strat Lead Clean. Vamos deixar ela como
padrao"*. `session.toml` names GB Vintage Strat Lead Clean, for every style, at the fader the
driven Strat had (0.78). The check now refuses any other lead, the driven Strat included.

## 7. Seventeen songs later

Read off `setlists/show.json` on 2026-12-28: the songs composed since stage A, which are the ones
that carry an idea. Seven styles, 15 of the 21 facets, and `groove`'s classic once.

- **143 of 143 sections delivered**, and every song's material. The sections kept cost $12.28,
  $0.48 to $0.96 a song; each song's material is one more call, not in that figure. Six of the songs are approved;
  the other eleven have no verdict, which is not a no.
- **The old opening is gone, and a new one may be forming.** Beside the 24 songs of §1:

| | Before | Since |
|---|---|---|
| The chorus opens on degree 8, slot 1 | 19 of 24 | 0 of 17 |
| Its second bar opens on degree 10, slot 1 | 16 of 24 | 0 of 17 |
| The riff opens on the root, slot 1 | 24 of 24 | 1 of 17 |
| The chorus opens off the downbeat | 0 of 24 | 13 of 17 |

§2 suspected the last line from six songs. The seventeen open in 14 different places, so it is a
lean and not a formula, but it is what to listen for next. A description, not a target (ADR-019).

The titles in §3 and §4 have moved on: velvet is now "Ego", and crooner "I'm nothing without
you". Not to be confused with today's "Untitled 7", a `desert` swagger.
