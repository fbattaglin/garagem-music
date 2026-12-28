# Phase 12 findings — whose is it

## 1. What is the songwriter's, read off the bake

`setlists/show.json` on 2026-11-21: 22 songs, 161 written sections, every take read back
through the parser and the realiser.

| | |
|---|---|
| Bars from a take | 2408 of 2588 (93%); the rest are intros and outros |
| Sections with one drum line a bar | 161 of 161 |
| Sections whose last bar the songwriter wrote as its own | 159 of 161 |
| Sections whose last bar the fill replaces | 160 of 161 |
| Crashes written and kept / written and dropped / added by the rule | 215 / 129 / 6 |

The songwriter's fills are snare rolls, most of them on the prompt's example
(`S:9,11,12,13,14,15,16` and its neighbours): the notation has no toms. The rule's are the
five `FILL_HANDS`, three of them down the toms. In a duo song, whose direction says *"no
clever fills"*, the songwriter writes `K:1,4 S:9,11,13,14,15,16 C:1` at the end of a chorus
and the band plays `........s.sh.lff`.

## 2. Stage A: the fill, liftable

**Built.** `realise(..., as_written={Imposed.FILL})` plays the last bar as the songwriter
wrote it: its kick, its snare, its hat where it put it, not lifted to the section's density
(lifted, `H:1,5` in a chorus would be 1, 3, 5 and 11). The crash and the form's endings stay.
The arranged drums are still drawn for, so the humaniser gives every other note the same
draw: tested on a section, and read on all of "Hypnotik Dreams".

**Typed** in the studio as `listen N written fill`; the show's title then carries
`[fills: the songwriter's]`, and `setlist_loaded` and `song_listened` record `as_written`.

**What changes in "Hypnotik Dreams"** (duo, song 16 of the concert), once the form's endings
are composed over it: 10 of its 15 section ends. Six choruses and the last bridge end on the
songwriter's roll instead of the toms; the three solos keep the build's roll and lose the
toms under it. The two verses (a build) and the first bridge (a stop) are the same either way;
so are the intro and the outro, which are the floor's.

**Nothing else moves.** With the switch on all 161 takes, none becomes irreparable and none is
repaired that was not already. With it off, every digest is what it was.

**Heard, 2026-11-22:** *"as viradas do listen 16 written fill estão melhores. Tem um tom mais
bluesy e parecem mais naturais de uma rock band."* The songwriter's fill.

**Lifted for good, for every style** (`AS_WRITTEN`, the default of `realise`, the producer and
the show). His reason is a rock band's, not a duo's, and the songwriter's fills already follow
the style where the rule's five did not: desert's commonest ends on the last beat alone
(`........s...ssss`, 10 of 22), duo's starts on beat 3 (`........s.s.ssss`), arena's runs from
beat 2 (`....s.s.ssssssss`, 17 of 53), with 13 different fills in arena. A style of its own would
need the setting frozen into every song (ADR-032 §3), for no ear that asked for it. What plays
by default is exactly what he heard. Every take in the show changes its section ends (154 of
154); the floor's intros, outros and stand-ins keep the rule's fill, toms included.

**One line for every bar keeps the band's fill.** Regenerating the regression set showed it: the
live prompt's takes write one line for the whole section, so lifted, their last bar had no fill
at all. A take's rules are lifted only when it writes a line for each bar, as all 154 do; the
live path and its 29 regression files play as they did.

## 3. A refused bar moved every bar after it

The songwriter wrote `ghost=` on nine drum lines of two arena songs, a field the notation
does not have. The line was refused, which is right, and dropped, which was not: the bars
after it played one bar early and the last one wrapped round to the first. A verse of
"Untitled 2" kept 4 of its 8 drum lines. The V1 songs had the same with the organ: Sonnet 5
wrote a rest as `rhy:.` or as dots with spaces.

**Fixed** in `SectionStream`: a refused bar keeps its place and plays the bar before it, or
the first bar that came when it is the first. Every take was realised before and after: six
change, all in "Untitled 2" (not approved), "Night Bus" and "Last Light" (V1, not in the
show). "Lost Bass" has a refused line and plays the same either way.

## 4. Stage B: the crash, liftable

**Built.** `as_written` takes `Imposed.CRASH`: each bar crashes where its line does, instead of
`crash_on`'s first bar and, in a loud section, every fourth. The riff keeps none, a form's rule
(ADR-032), not the crash's. The other players are note for note the same; the drums' other
notes keep their place, and after a crash that moved, the humaniser gives them the next draws.
Typed as `listen N written crash`; the title carries `[crashes: the songwriter's]`.

**Where it is heard.** In 18 of the 21 songs, 0 to 10 crashes move. In the three duo songs,
59 to 82: duo's direction asks for *"a crash where a hi-hat would be in the chorus"*, the
songwriter writes `C:1,5,9,13` and no hat, and the rule keeps the first beat of each phrase. A
duo chorus is kick and snare between two crashes. In "Hypnotik Dreams", lifted, each of the six
choruses rides the crash, 2 to 9 strokes a bar; each bridge gains one crash; the verses and the
solos are the same.

**Heard, 2026-11-24:** *"eu gostei da agressividade que estes pratos de ataque trazem"*, with
three notes: the crashes are loud enough to cover the others, the songwriter overdoes them in
some moments of the chorus, and what would they be in the other styles. Read off the bake:

- **Every stroke is struck as hard as a phrase's first.** The notation says where a drum is hit,
  never how hard, so each crash gets the section's loudness and the quarter-note accent: 88 to
  127 in "Hypnotik Dreams", where the rule's one crash a phrase was an accent and nothing more.
- **17 of its bars have four strokes or more**, up to eight: the crash on every eighth.
- **Outside duo the switch does next to nothing.** No song in the other five styles writes more
  than one crash a bar (arena's direction asks for *"crash on the first bar and halfway"*);
  lifted, a song gains −2 to +10 crashes. Duo's choruses ride the crash because its direction
  asks for it; another style would have to ask too, and only a song composed after would hear it.

**Lifted for good, and ridden lighter** (`AS_WRITTEN`, `RIDDEN_CRASH`), on his yes to *"o crash
mais leve"*. Each bar's first crash is struck as it was; every later one in the bar is 30
lighter, a softer layer of Drum Kit Designer's crash and not only a quieter one. Only a written
crash is ever ridden, since the rule's lands once a bar at most. In "Hypnotik Dreams", after his
own `redo 16 chorus "crash só nos tempos"`: 30 bars open on a crash struck at 110 on average,
and their other 63 strokes are ridden at 84. No take of the show becomes irreparable.

**Heard again, 2026-11-25:** *"Achei que o crash está bem melhor. Segue trazendo um peso, mas
não é overwhelming ao resto da música e dos instrumentos."* Stage B is closed.

## 5. The bass that stops short

He composed two arena songs on 2026-11-24, both "Untitled 1" (G minor, half time, 136 BPM),
and found the bass *"meio estranho"* in the first and again in the second: *"Ele não parece
acompanhar o Lead. Até mesmo no bridge achei ele com uma batida estranha."*

**Read off the bake.** A bass line says where each note starts and never how long it lasts,
and the band stops every note after `BASS_BEATS`, 0.45 of a beat. Written as eighths that is
a line; written as the arena songwriter now writes it, three or four notes a bar on the
kick's syncopations, it is a pluck and a silence:

| | the bass sounds | notes a bar |
|---|---|---|
| "Untitled 1" (the second) | 40% of the song | 3.5 |
| "Surfing Odissey", "Lost Bass", "Untitled 2" | 49 to 55% | 4.3 to 5.0 |
| "Long Run", "Bubble Bath", "Upside down Ice Cream" | 62 to 72% | 5.8 to 6.8 |

In the bridge the guitar and the lead are out for four bars, and the bass plays the riff's
rhythm alone with the kick: beat 1, the sixteenth before beat 2, the sixteenth before the
snare, the "and" of 3, then nothing for a beat and a half. Under the lead's held notes it has
long since let go. The notes themselves are no worse than in the approved songs: 6.6% of the
second song's are out of the key (5.6 to 8.4% elsewhere), sour against the lead 6.3% of the
time (5.7 to 13.9%). The first song had 12% out of the key: a degree 7 on a major chord is its
major seventh, E over F in G minor, a reading of the notation to look at after this one.

**Built** (`Imposed.STACCATO`, `listen N held bass`): a note rings until the next one
starts, 0.05 of a beat early, or until its bar ends. An eighth away that is 0.45, so a line of
eighths plays as it did; a pushed note and a ghost keep their lengths; a bar the songwriter
began off the downbeat starts with its silence. The humaniser draws as before, so every other
player is note for note the same and the bass starts where it did. Held, the bass sounds 88% of
"Untitled 1" and 88 to 96% of every song in the show; no take becomes irreparable.

**Heard, 2026-11-25,** on "Untitled 1" against the bass as it was: *"A versão held bass parece
mais sincronizada e no ritmo."* He asked what it does to the other styles. Where the bass runs
in eighths, next to nothing: 3 to 6% of the notes ring longer in "Smoking and Driving", "She
likes to drink Aperol", "Our Love is a Rat Race" and "Upside down Ice Cream Cone". Where it
leaves room, the most: "Fantastic One" (desert, approved) 56%, "Untitled 1" 51%, "Hypnotik
Dreams" (duo, approved) 40%, the other approved songs 20 to 26%. The 11 stops written in the
show stay silent, since a held note is cut at a stop like any other, and a bar the bass leaves
empty stays empty. What it can take away is room a style asks for and does not write as a
stop: desert's *"leave space"*, the gaps inside a riff-stops riff.

**Heard, 2026-12-04,** on "Fantastic One" (desert), both ways, then the bass as it was four
times more: *"Na verdade a versão 'listen 21' agora me parece muito boa. Não sei dizer
necessariamente o que mudou."* The bass as it was. Across its written sections the bass sounds
42% of the time as it is and 95% held. What changed in `listen 21` since it was approved is
stages A and B: the songwriter's fill ends 14 of its 14 written sections, and its crashes are
where it wrote them, 23 where the rule had 20. So the held bass is preferred where the bass was
*"estranho"* (arena, "Untitled 1") and not where the style asks for room (desert): **not lifted
for every style.**

**A song's choice, by ear** (2026-12-05, on his *"sim"*). `SongSpec.bass = "held"` in the
concert's `.toml`, set in the studio with `bass N held` (and back with `bass N short`) after
`listen N` against `listen N held bass` or `short bass`. `listen N` and the show play the song
as chosen, and the show's title says `[bass: held to the next note]` when it is held. It is
not a change to what the songwriter wrote: an approved song stays approved and nothing is
composed again. Not a style's setting either, which would reach only songs composed after it
(ADR-032 §3). "Untitled 1" was set held, then deleted from the concert on 2026-12-05 before
it was played so; no song in the show holds its bass yet.

## 6. Stage D: the producer's round

**Built, 2026-12-06, not yet paid for.** `agents/critic.py`: the producer's one call
(`critique`), its notes kept only when a round can act on them (`kept_notes`: a section the
song has, one note a kind, at most three), the round planned whole kinds at a time up to four
takes (`plan_round`), and written through the songwriter's own `redo` (`revise`). A song keeps
every reading in `Song.critiques`, with its cost, the sections it rewrote and the digest of
each new take; `before_round` gives the song back on the takes the round retired, for as long
as nothing else has moved them. `--fake` runs the round whole and free, with a producer of
its own (`floor_critique`).

**What a reading will cost is estimated, not measured:** a song as written is 2.7k to 4k
tokens of notation over the 18 composed with `claude-opus-5-5`; with the brief, about 6.5k in
and 3k out, $0.086 a reading, $0.20 at most. The first rounds replace the figure.

**The credit ran out first.** On 2026-12-05 the last song composed, a riff-stops "Untitled 1",
got 2 of its 8 sections; the other six came back *"Your credit balance is too low to access
the Anthropic API"*. He deleted the song. Songs were
composed again from 2026-12-23, so the balance is back; the producer's trial is still to be run.

**A listen cut short left the Set behind.** On 2026-12-05 at 12:36 a listen set Live to
136 BPM and stopped at 12:38 with none of its ending: no transport stop, no tempo back, nothing
in either log, as when the studio's process is killed. Since then the Set has also been down to
4 scenes (the saved Set has 8), so every listen was refused by the ready check, and the studio
still asked for `approve` and logged a listen. A song the stage did not play to its end or stop
by hand is no longer either (`Heard`).

**A deleted song came back from `new`.** `new` took the concert's highest seed plus one and the
first free "Untitled N". A song deleted from the concert stays in the bake for `undo`, so the
next `new` drew its seed again: the same key, feel and tempo in the same style, the same key in
another, and the deleted song's writing found under the title. Both now count the bake's songs
too (2026-12-18, on his *"sim"*).

Suite at **3692 passed, 27 skipped**; `ruff` and `mypy` clean.
