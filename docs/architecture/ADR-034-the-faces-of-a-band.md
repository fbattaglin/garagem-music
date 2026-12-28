# ADR-034 — The faces of a band

Status: **accepted** · Date: 2026-12-23 · Opens Phase 13. Planned with Fabiano on 2026-12-22,
who asked for each style to sound more like the bands behind it, for those bands' own variety to
be explored, for a style in the manner of Portugal. The Man, Tame Impala and Jungle, and that
*"é importante que mantenha a criatividade do agente"*. Depends on ADR-026, ADR-030 and ADR-032.

## Context

Read from the code and from the 24 songs in `setlists/show.json` that have material of their own
(`phase-13-findings.md` §1):

- **A style is one song.** `riff-stops` knows the fast, nervous Arctic Monkeys and no other.
- **Songs open alike whatever their style.** 19 choruses of 24 begin on degree 8 at slot 1, 16
  answer on degree 10, all 24 riffs begin on the root and 18 strike it again at once. Both
  examples in `SYSTEM_THEME`, and the rules beside them, had that outline.
- **The prompt fixes one band.** Power chords, palm mutes and a held organ, for every style.

## Decision

**1. A style has facets.** `[[facets]]` in a style file: the kinds of song its band writes. A
facet has its own direction, in place of the style's, and may have its own feels, scales, tempo,
chords, form and players; the rest is the style's. The style as it was is its facet `classic`,
unchanged, stored as no facet at all. `Style.as_facet` gives back an ordinary `Style`, so nobody
who reads one knows about facets.

**2. `new <style>` takes one of the facets the concert has least of**, the seed settling ties;
`new <style> <facet>` names it; `facet N <facet>` changes it and draws a tempo again.

**3. A facet says what kind of song, never which notes.** Those are the songwriter's.

**4. The songwriter has the idea first.** The theme call returns `idea`, two or three sentences,
before the material. It is stored (`Song.idea`), shown in the studio, and goes with every section
and to the producer. No idea is not a failure.

**5. The rules that made songs alike are defaults.** New examples that open nowhere alike; the
habit named in the prompt; a style's word on how an instrument plays wins over the prompt's.
What was approved by ear stays: the bass on the root of every bar's first beat.

**6. The songwriter is told what the show already has** in the style, at most six songs: each
one's idea and how its riff and chorus open.

**7. The band is named to the songwriter**, reversing ADR-030, which gave it traits alone. With
the rule beside it: a manner may be borrowed; a riff, a melody or a song may not.

**8. Chart words take a seventh:** `1m7`, `4maj7`, `57`.

**9. A style's keys may be a synth.** `[players]` takes `keys = "synth"`, and the song's KEY part
is sent to a SYNTH track instead of the organ's. The notation has no new instrument: one keyboard
player, two instruments, never both in a song. Before a song starts, the slots of the one not
playing are emptied, or an earlier song would sound under it. The track is `optional` in
`session.toml`: without it the part plays on the organ and `garagem check` warns.

**10. Stages:** A, the songwriter; B and C, the facets and what is in them; D, the style `groove`
and a SYNTH track that the style's keys play on.

## Rejected alternatives

- **The songwriter choosing the facet.** Tempo, chords and form are arranged before it is asked,
  so its choice could reach only the notes.
- **Three ideas for a person to choose from.** One more paid call and one more step a song.
- **A facet's direction added to the style's.** They would disagree: arena is *"never cheerful"*
  and its anthem is.
- **A style per facet.** Twenty-four names to remember, and no answer to "another one like that
  band".
- **The synth as an instrument of the notation.** Prompts, parser, validator and every recording
  would move for a part nobody has asked to hear beside the organ.

## Consequences

- No composed song moves: no facet is what it always had, and `composed_as` compares it.
- A section asked for again in an old song gets the new prompt, on its old material.
- `bake_setlist.py` left a spec's styles out until now; it reads them.
