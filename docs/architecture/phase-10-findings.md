# Phase 10 findings

## 1. The hard pick, where a chorus is (stage A)

**Found by reading the import's own table.** `import_garageband.py --dry-run` printed the
Strat's ringing layers as soft 80–121 and hard 122–127. `engines/guitar.py` writes a ringing
strum at 48 + 13 × `dyn`: 87 in a bridge, 100 in a chorus, ten more on the beat. Every chorus
heard in Phase 8, and every song written in the studio, was soft-picked.

**Built:** `--hard-from`, default 98. Soft 80–97, hard 98–127.

**Measured**, over 40 arranged songs, as the share of ringing guitar notes that reach the hard
pick:

| Section | Ringing notes | Before | After |
|---|---|---|---|
| chorus | 47 424 | 6.7% | 83.2% |
| bridge | 23 424 | 0.0% | 27.6% |
| solo | 5 952 | 0.0% | 27.5% |

A strum near the line now takes either sample, as the humaniser moves it, so a run of eighths
is no longer one sample repeated.

**Checked before the listen:** the Set saved at 20:03 holds both presets with the new layers
(18 muted zones at 1–79, 20 soft at 80–97, 20 hard at 98–127), and Live's log has no refused
preset.

**Heard, 2026-11-11**, in "Smoking and Driving", a song Fabiano had heard twice that day with
the soft pick: *"Melhorou. Achei o som bem bom."*

**The verdict is on two changes, and only one was meant.** The check above counted the Set's
velocity layers and did not read its device tree. Read an hour later, the Set saved at 20:03
has GTR's new preset dropped *inside* the old rack instead of in its place:

```
GTR   rack › rack › samples, Drive, Cabinet › Drive, Cabinet     (the chain, twice)
GTR 2 rack › samples, Drive Heavy, Cabinet                       (as built)
```

So the first guitar was heard through 15 dB of drive twice and the cabinet's cut twice (lows
12 dB down, highs 30 dB down), on top of the hard pick. Whether he liked the hard pick, the
second drive or both is not known. Stage A is heard again with the preset in its place; if
that sounds weaker, a second drive stage is something the import can build on purpose.

**What the check now does:** it prints the device tree of every track that was changed, and
compares its shape with the preset file's, before a listen is asked for.

## 2. The bass and the kit get a chain (stage B)

**Built:** in each preset, a Compressor and then a Saturator, every knob that matters set
rather than inherited from the template.

| | Threshold | Ratio | Attack | Release | Then |
|---|---|---|---|---|---|
| Bass | −20 dB | 4:1 | 12 ms | 120 ms | Saturator, 8 dB in, 6 dB out |
| Kit | −18 dB | 3:1 | 25 ms | 90 ms | Saturator, 4 dB in, 3 dB out |

The presets are rebuilt in the User Library and their settings were read back from the files.
They are not in the Set yet: each has to be dragged onto its track.

**A listen that heard nothing new, 2026-11-11.** Fabiano listened and said *"Soou melhor."*
The Set saved at 21:28, a minute before, still holds the bass and the kit as single racks of
85 Simplers with no device after them: the dry presets. Nothing had changed between that
listen and the one before it, so the sentence is not a verdict on this stage. The instruction
was the fault: "drag onto the track's name" had already put one preset in the wrong place.

**Lite runs the Compressor.** The Set saved at 21:45 has, on BASS and on DRUMS, one rack
holding the samples, then `Compressor2` "Squeeze" and `Saturator` "Grit", both on. GTR is one
rack again: samples, Drive, Cabinet, once. Live's log names no preset.

**Heard, 2026-11-12**, in "Smoking and Driving", with stages A and B both in their place:
*"Track 5 soa muito bem."* He was asked two questions, the guitar against the doubled drive
and the rhythm section against the dry one, and answered neither apart. So: the sound as
built is approved, the doubled drive is not missed, and what each stage adds alone is not
known. A and B close on that.

## 3. "Repetitivas e até juvenil": the arena style, as it was worded

In the same message: *"as duas composicoes que fiz do estilo 'arena' soam muito repetitivas e
até juvenil. Minha expectativa seria algo mais foo fighters."* This is the songwriter's
direction, not the sound, and it reads off the bake. Next to the desert song he approved:

| | arena ("Untitled 1") | desert ("Smoking and Driving") |
|---|---|---|
| Key, chords | C# major: I–vi–IV–V, IV–V–I–I | F# minor: i–i–VI–VII |
| Bass | the root on every eighth, in verse, chorus and solo | a syncopated riff with the flat seventh |
| Guitar, chorus | every eighth, all eight bars | the riff's rhythm |

`styles/arena.toml` had asked for exactly this: "the bass holds the root", "simple chords",
"a melody a crowd could sing back after hearing it once". And a major key takes the floor's
major charts, of which I–vi–IV–V is one.

**Changed:** the direction asks for a two-bar riff that moves and pushes, a chorus on the
riff's rhythm, halves of a section that differ, a melody that is urgent rather than
singable; the palette is minor only. Songs already baked are not touched.

**Heard, 2026-11-12.** He composed his second arena song again ("Bubble Bath", sketched before
the change and so still in G# major, I–vi–IV–V) and said: *"Gostei dos improvements."* What the
songwriter wrote this time: a two-bar bass riff on the root, the seventh, the fifth and the
third with pushes on slots 4, 7 and 12, the guitar on that rhythm in verse and chorus, accents
off the beat, and bars 5–8 adding to bars 1–4. The words did it; the minor palette was not
part of what he heard.

**Not fixed here:** the floor's charts are diatonic, so the borrowed chords that style lives
on in a major key (flat VI, flat VII) cannot be asked for. That is Phase 11's.

## 4. A mix, as code (stage C)

**Found:** the plumbing was already there (`volume`, `pan`, `sends` in `session.toml`, applied
by `garagem check --fix`, ADR-028). What was missing was a mix. And Live ships the devices as
its own presets, so nothing is built: Reverb › Room › "Drums Room" (1.2 s, where return A had
Live's default 2.5 s), Compressor › "Mix Gel" (1.2:1, 4 dB of gain) and Limiter › "Lookahead"
(ceiling −0.3 dB) for the main track.

**Written, as a place for the ear to start:**

| Track | Fader | Room (A) | Delay (B) |
|---|---|---|---|
| DRUMS | 0.80 | 0.65 | 0 |
| BASS | 0.78 | 0 | 0 |
| GTR, GTR 2 | 0.74 | 0.60 | 0 |
| KEYS | 0.62 | 0.62 | 0 |
| LEAD | 0.78 | 0.70 | 0.35 |

**Heard, 2026-11-12**, in "Smoking and Driving", after the Set was read (main track:
Compressor then Limiter; return A: the 1.2 s room): *"A banda soa estar tocando em um studio.
Som bem limpo um pouco mais raw nao seria problema, mas está bom. As KEYS desaparecem um
pouco."* The mix stays. KEYS go from 0.62 to 0.70, not heard yet. "More raw" is an invitation,
not a complaint: it is taken up with the second guitar (stage D) rather than by dirtying a mix
he called good.

**Not known:** what a send's 0.65 is in decibels. **Not built:**
the check of the main track's devices by name. AbletonOSC reaches neither the main track nor
a return, so that check has to read the saved Set file.

## 5. A second guitar that is a second guitar (stage D)

**Found:** nothing had to be built. The import has made "GB Warm Electric Heavy" since
ADR-029, with the same three layers as the Strat (48 zones, hard pick from 98), and the double
already plays the first guitar's timing mirrored (`engines/double.py`). What made the two
guitars one was the sample: the same Strat on both sides, one with more drive.

**Changed:** `session.toml` asks GTR 2 for "GB Warm Electric Heavy". This is also where
*"um pouco mais raw nao seria problema"* (§4) is answered first. The import's closing
instructions say click and double-click, since a drag is what doubled a chain in §1.

**Beside it:** `garagem check` with the studio still open printed a traceback, because the
reply port is bound when the adapter is built and only `warm()` was guarded. It is a finding
now, with its fix.

**Heard, 2026-11-12**, in "Smoking and Driving", after the Set was read (GTR 2: one rack,
Warm Electric Heavy, Drive Heavy, Cabinet; KEYS at the new fader). Asked whether the chorus
guitars were wider and dirtier and whether the organ could be heard: *"Guitarra mais suja e
orgao mais alto."* Both changes are audible and neither is objected to. It is a description,
not praise; he approved the song in the studio in the same sitting.

## 6. A kit that is played (stage E), one piece at a time

**Found:** every fill a section ended on was all snare. The kit's four toms were sampled,
mapped and only ever struck by the fill pad.

**Built:** `groove.FILL_HANDS` writes each fill as what the hands hit, and the grid is read off
it. The two quiet fills stay on the snare. From tension 0.4 up a fill ends by coming down the
toms: a bridge closes snare, snare, high tom, low tom; a chorus and a solo add the floor tom;
the last chorus starts on the snare and crosses all four. `fill_drum` is shared with
`dsl/realise.py`, as `hat_for` is, so the songwriter's takes end on the same hands and no
song is baked again. Same slots, same velocities, same seeds: 31 golden and regression files
moved, each by the pitch of two to six notes in a last bar.

**Heard, 2026-11-12:** *"As viradas soam mais como um baterista de verdade. Apesar de que
ser fosse um pouco mais pesada e quebrada seriam mais cool."* The toms stay.

**Then, for the second half of that sentence:** the two loud fills are broken up, gaps inside
them instead of a run of sixteenths, and both end on the floor tom twice (`s.sh.lff` and
`s.sh.hm.mlff`); a tom in a fill is struck 10 harder than the groove around it. Not heard.

**The ride, built while he composed, not heard.** Every chorus was the same open hat, so the
climax, the one section a song lifts above its choruses, had only volume to add. At `dyn` 5
the right hand now plays the ride (`groove.RIDE_DYN`, in `hat_for`, so the songwriter's takes
get it too). Each of the ten songs in the show has exactly one such section. The sixteenth-hat
feel keeps its closed hat. `TIMEKEEPERS`, the hat or the ride, is what a fill lifts the hand
off and what the notation's `H` writes; `HATS` stays the pedal's conflict rule.

**Ghost notes, built on his "Seguimos em frente", not heard.** Between the backbeats the left
hand drops a snare stroke at velocity 40 (`SNARE_GHOST`; the quietest full stroke is 47):
slots 8 and 10 of sixteen in the straight feels, the swung eighths in a shuffle, where the
backbeat would have been in halftime (`groove.GHOSTS`). Only from `dyn` 2, only in a bar that
has a backbeat, never in the fill's bar, never where the hands or the kick already are.
`drums.ghosted` adds them after the humaniser and draws nothing from the seed, so no other
note of any song moved; `dsl/realise.py` calls it too, and the serialiser never writes a ghost
as an `S`.

As the show's ten songs now play, counted from the bake:

| | Ghost notes | Ride | Toms |
|---|---|---|---|
| Smoking and Driving | 98 of 900 drum notes | 62 | 21 |
| the ten songs | 10 to 112 | 0 (the two sixteenth-hat songs) to 112 | 13 to 25 |

"Paper Crowns", the shuffle, gets 10: its kick is on most of the swung eighths already.

**Three things in this stage are unheard at once** (broken fills, the ride, ghost notes). They
are in different places, the end of a chorus, the last chorus and every verse, so one listen
can still answer them apart.

## 7. Stage F: the lead gets a voice

**Found:** the lead was Core Library's "Guitar Electric Clean", one clean sample, against two
driven guitars. None of the band's own guitar presets could replace it: the lead sings a verse
at velocity 66, and under 80 those presets play a palm-muted string.

**Built:** the import now makes each guitar a third time, as a lead. `lead_parts` keeps the
ringing strings only, the soft pick from velocity 1 up to the hard pick's line (98, the same
line as the rhythm guitars, which a lead reaches from `dyn` 4). The drive is 24 dB into the
hard curve, which holds a single note up as it dies; the speaker's highs are down 6 dB where
the rhythm guitars' are down 15. `session.toml` names "GB Vintage Strat Lead"; "GB Warm
Electric Lead" is the darker alternative. No note of any song moved.

**Checked in the file, not by ear:** 41 chains, none muted, velocities 1 to 97 and 98 to 127,
`PreDrive` 24, `PostDrive` -18.

**Heard on 2026-11-12**, after he loaded it onto the LEAD track; the saved Set shows "GB
Vintage Strat Lead" alone on the track, and `garagem check` is clean. His verdict, on more
than one song: *"Escutei mais de uma música achei muito bom. O lead finalmente ganhou uma voz e destaque."* That closes stage F and the phase. It is also the only verdict on stage
E's broken fills, ride and ghost notes: they were in everything he heard and he named none of
them, so they pass together and none is known alone. Left out of this stage: the lead's repeated notes ("machine gun"), which is a matter
of what it is given to play and belongs with Phase 11's notation.
