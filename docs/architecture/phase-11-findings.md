# Phase 11 findings — songs with an identity

## 1. Stage A: a style has its own chords

**Built:** `chord_named` reads a chart word (`b7` in E is D major); `SongBrief.charts` and
`Style.charts` carry a style's rows to the arranger; `plan_song` hands a song the charts of
its own mode. `styles/arena.toml` has both: in a minor song the major four under the verse,
in a major song the flat six and flat seven where the tables had I, IV and V.

**Nothing composed moved.** Read against `setlists/show.json`: the two arena songs in it
would be arranged differently today, and both keep the form they were composed on.

**The players on the new chords**, 20 arranged songs a row, every part but the drums. A long
clash is a note of a beat or more a semitone from a tone of the chord under it:

| | Long clashes | Validator |
|---|---|---|
| minor, no style | 0.91% | clean |
| minor, arena | 1.10% | clean |
| major, no style | 1.07% | clean |
| major, arena | 1.74% | clean |

The rise in major is the players' own lead (613 notes to 1265): it draws from the major scale
over a flat-six chord. In a composed song the songwriter writes the melody with the chords in
front of it, so this is the cost only where the players fill in. **Arena's palette stays
minor**; its major charts are reached by a person setting the key.

**Heard, 2026-11-12.** Fabiano composed "Long Run" (arena, D sharp minor, seed 51) after the
charts were in: its verse is D#m, F#, C#, G#, the last the major four from outside the key.
He listened to it among the others and said: *"Achei tudo ótimo."* Stage A is closed on that.

## 2. A song that stayed on one section

Read in `bench/jam.jsonl` from the same sessions, not reported by ear. "Red, Black, and
Suits" logged `beat_lost` 38 times on its section 4: two snare hits 0.008 beats apart, and
Live cut the first to less than the shortest note `separate` may leave, so the write never
confirmed and the scheduler repeated the section before it (`repeated_too_long`).

**Fixed:** two attacks of one pitch too close to shorten between are now one stroke, the
louder (`engines/humanise.py`). No golden file moved. The song was composed again since, so
the case itself is pinned as a test and not replayed.

## 3. Stage B: a style has its own form

**Built.** A style file may carry `[[forms]]`: `top`, `rounds`, `end`. The rounds repeat in
order until the song is as long as it was asked to be. Three kinds only a written form
reaches, four bars each:

| Kind | What it is | Who plays on the floor |
|---|---|---|
| `riff` | the riff alone at the top | the guitar |
| `prechorus` | the climb into a chorus, ending on a build | everybody |
| `break` | the drop before the last chorus, ending on the stop | drums and bass |

The songwriter is told what each is in its message; the system block is unchanged.

**Arena is the first:** riff, verse, pre-chorus, chorus; rounds of verse, pre-chorus, chorus
with a solo or a bridge between them; break, chorus, outro. At 144 BPM and 200 seconds that
is 19 sections with 5 choruses, where the walk gave "Long Run" 17 with 8.

**Two things the form needed that were not about form:**

- A four-bar section was never asked of the songwriter, and in the show never served from
  disk: both inherited the live rule that a short section has no time for a call. The three
  kinds are now asked (11 takes for the song above, where the walk had 8, three of them
  half the length), and a take on disk is served whatever its length. Intros and outros
  are unchanged: they have no takes.
- A bass that rests for a whole section was unwritable (`deg=0`) and was given a root by
  the repairer. No stored take has one (0 of 88 in `setlists/show.json`).

**Nothing composed moved:** a stored song keeps its form, and no style but arena has one.

**After a jump cue** the tail is walked, not laid out: the form's remaining rounds are lost.

**Heard, 2026-11-12.** Fabiano composed "Surfing Odissey" (arena, D minor, seed 54): riff,
verse, pre-chorus, chorus through to break, chorus, outro, 18 sections, 10 takes, none
missed. In the session he played, all 17 sections before the outro came from the
songwriter's takes, the four-bar ones included, and no beat was lost. Asked whether any of
the three new parts bothered him: *"Nenhuma delas me incomodou. Até achei a música de teste
a mais elaborada composta até agora."* He approved the song. Stage B is closed on that.

## 4. Stage C: the guitar can be given a line

**Built.** Three things the bake's notation can now say, each read only where it is written,
so no stored take moves (the suite's golden files and the 88 takes in `setlists/show.json`
use none of them):

| Written | What is heard |
|---|---|
| `GTR oct=2 deg:1=1,4=1,7=5 palm=on` | the guitar one note at a time: a riff, not chords |
| `push=15` on `BAS` and `GTR` | that hit is the next bar's chord, early, held over the bar line |
| `stop=3` on the `DRM` line | from that slot to the bar line the whole band is silent |

Unison needed no notation: the bass writes the riff's own map an octave down, and the
songwriter is told to.

**The song's material is now a guitar riff.** The theme call asks for two `GTR` lines where
it asked for two `BAS` lines. A song composed before keeps its material and is still read.

**Two things found by running a section through the whole path:**

- The repairer wrote a bass root on the downbeat a push had just reached for, which kills
  the push. A root struck early and still sounding a sixteenth into the bar now counts.
- A stop has to be applied last: the arrangement's fill, the lifted hat and the ghost notes
  each filled the silence when it was applied first.

**Not known until a song is paid for:** whether the songwriter uses the three, and how
often a line of the new kind is refused. A refused section is asked for once more and then
played by the floor, as always; the studio prints how many were missed.

**The show's own endings can cover a stop.** A stop the songwriter wrote in a section's last
bar is under the fill, build or stop the scheduler writes there.

**Heard, 2026-11-12,** in an arena song composed with it (C sharp minor, seed 55, 10 takes,
none missed). The songwriter used the riff line in every section and a push in most; it
wrote no stop. Fabiano: *"a guitarra soa como riff próprio. Estranhamente eu achei o baixo
bem pickado, quase como se estivesse solando o tempo todo."*

**The bass was told to do that.** The prompt said the bass plays the riff's own map under
it, and the riff is now written for a guitar. Against the two arena songs before it:

| | Notes a bar | Off the root | Bars with a note on beat 1 |
|---|---|---|---|
| "Long Run" | 5.8 | 54% | 100% |
| "Surfing Odissey" | 5.0 | 51% | 94% |
| this song | 5.6 | 65% | 41% |

It is not busier; it left the downbeat and the root, in every section, the break included.

**Changed:** the songwriter is now told the riff is not the bass's: slot 1 of every bar on
the root, fewer notes than the guitar, unison as an emphasis. The notation is unchanged.

**Heard, 2026-11-12.** He composed the same song again ("Lost Bass") and a new one in
another style ("Hurricane", interlock, approved), 18 takes, none missed:

| | Notes a bar | Off the root | Bars with a note on beat 1 | Unison bars |
|---|---|---|---|---|
| "Lost Bass", composed again | 5.0 | 47% | 81% | 8 of 68 |
| "Hurricane" | 6.2 | 53% | 95% | 8 of 64 |

*"Fiz um teste e achei excelente."* Stage C is closed on that.

**Still open:** the songwriter has written no stop in 28 takes with the instruction in hand.
It is in the notation and tested; nobody has heard one.

## 5. Stage D: a style reaches the players

**Where the players are heard.** In a composed song the floor plays little: the intro and the
outro, a section the songwriter missed, whatever follows a jump cue. What is in every bar
is what the system does to a take without being asked: which cymbal a written hat lands on,
the snare's ghost notes, the second guitar, and filling in a part. So a style's players
are read in both places.

**Built.** `[players]` in a style file, carried by every section of a song composed from
now on:

| Field | What it decides | Who reads it |
|---|---|---|
| `hat` | `closed` all song, or the `ride` from the chorus up | the floor and every take |
| `ghosts` | whether the snare ghosts between the backbeats | the floor and every take |
| `sits_out` | who is not in the band, whoever wrote them a part | the floor and every take |
| `guitar` | the figure the guitarist falls back on: `clipped`, `ringing` | the floor only |

**What five styles now say.** Arena says nothing: it is the band Fabiano approved.

| Style | Hat | Ghosts | Guitar | Sits out |
|---|---|---|---|---|
| duo | | none | | organ, second guitar |
| interlock | closed | none | clipped | |
| riff-stops | closed | | clipped | |
| southern | ride | | ringing | |
| desert | closed | none | | |

**Nothing composed moved:** all 16 songs in `setlists/show.json` load with no players, and a
section with none is played note for note as one with every default (tested for the floor
and for a take). The file will gain `"players": null` in each section the next time the
studio saves it.

**Heard, 2026-11-21.** Fabiano composed a duo song (G minor, halftime, 108 BPM, 7 of 7
sections written) and listened to it with the two fixes of §7 in: *"Tudo funcionou
perfeitamente. O estilo duo também me parece como deve ser."* Stage D is closed on that.
"Midnight Drive" was composed again in the same sitting, 7 of 7.

## 6. A fast song was composed with nothing in it

Fabiano asked why "Midnight Drive" (riff-stops, 162 BPM) showed `0/0` written. The
songwriter was asked for its material and for no section: which sections to ask about was
still the live rule, whether a call fits in 40% of the section, at least 5 seconds. An
eight-bar section stops qualifying at 154 BPM. He listened to it and approved it; every
note was the floor's, with riff-stops' players.

It is the first song composed above 153: riff-stops reaches 172 and interlock 164.

**Fixed:** the songwriter is asked by length, eight bars or more and the kinds of a written
form, at any tempo. From 77 to 153 BPM that is exactly what was asked before, so no other
stored song changes what it would be asked. "Midnight Drive" now reads `0/8` and has to be
composed again; the first time cost one call for its material.

## 7. Two things found on the way to the duo listen

**A song with nothing written showed as composed.** The first duo song was asked for with
$0.12 left of the sitting's $2.00, against about $0.52. The studio still waited for `yes`; the
cap refused every call, and the song was stored as `composed 0/7`: every note the floor's.
Fabiano heard it at once: *"Aparentemente nao teve participacao do modelo."*

- **The studio refuses before `yes`** when the estimate is more than the sitting has left, and
  says to start a new sitting.
- **A song with no section written is not stored**: it stays an idea, and the studio says
  "nothing written". The `song_composed` event still records it, with `takes=0`.

**The outro played on behind the end card.** `garagem show` stopped Live only when Enter
closed the end card. The last clip loops back into the outro once its one-bar tail has rung
(`phase-5-findings.md` §10), so the outro repeated for as long as the card was open: about
seven minutes in the duo song's log, a minute in "Midnight Drive". Live now stops as the
band's thread ends, before the card waits; teardown stops it again and reports a failure.
The same path is the show's, not only the studio's.

A test each; the suite at **3632 passed, 27 skipped**. Heard with both in: *"Tudo funcionou
perfeitamente."*
