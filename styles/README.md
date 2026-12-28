# Styles

One file per style: what kind of song, said once (ADR-030).

A style is described by what the band does, never by a song. `reference` names the band to
think of, for the person and for the songwriter; `direction` is what the songwriter is told, in the notation's own terms;
`feels`, `scales` and `bpm` are the palette a new song in the style starts from.

A style may also carry (ADR-032) its own chords, `[charts.minor]` and `[charts.major]`, in
chart words (`b6`, `b7`, `1m`), and its own form, `[[forms]]`: a `top` and an `end` played
once and `rounds` repeated between them until the song is long enough. A form may use
`riff` (the guitar alone), `prechorus` and `break` (drums and bass) beside the six kinds
every song has, and ends on `outro`. `arena.toml` has both.

`[players]` (ADR-032) is how the style's band plays what nobody wrote for it, in a
songwriter's take as on the floor: `hat` (`"closed"` all song, `"ride"` from the chorus up),
`ghosts` (`false` for a snare with no ghost notes), `sits_out` (who is not in the band:
`"KEY"`, `"GT2"`, ...), `keys` (`"synth"` plays the keyboard part on the SYNTH track,
`"organ"` if unsaid) and `guitar`, the figure the floor guitarist falls back on
(`"clipped"`, `"ringing"`). A style that says nothing keeps the band as it is.

`[[facets]]` (ADR-034) are the other kinds of song the style's band writes: a `name`, a
`summary` and a `direction` of its own, which stands **in place of** the style's, and any of
`reference`, `feels`, `scales`, `bpm`, `charts`, `forms` and `players`. What a facet leaves out
is the style's. The style itself is the facet `classic`. A facet says what kind of song it is
and never which notes: the idea and the notes are the songwriter's.

A chart word may carry a seventh: `1m7`, `4maj7`, `57`.

To add one, copy a file, rename it and rewrite its direction. `garagem studio` lists them
under `styles`.
