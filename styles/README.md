# Styles

One file per style: what kind of song, said once (ADR-030).

A style is described by what the band does, never by a song. `reference` names the bands a
person would think of; `direction` is what the songwriter is told, in the notation's own terms;
`feels`, `scales` and `bpm` are the palette a new song in the style starts from.

A style may also carry (ADR-032) its own chords, `[charts.minor]` and `[charts.major]`, in
chart words (`b6`, `b7`, `1m`), and its own form, `[[forms]]`: a `top` and an `end` played
once and `rounds` repeated between them until the song is long enough. A form may use
`riff` (the guitar alone), `prechorus` and `break` (drums and bass) beside the six kinds
every song has, and ends on `outro`. `arena.toml` has both.

`[players]` (ADR-032) is how the style's band plays what nobody wrote for it, in a
songwriter's take as on the floor: `hat` (`"closed"` all song, `"ride"` from the chorus up),
`ghosts` (`false` for a snare with no ghost notes), `sits_out` (who is not in the band:
`"KEY"`, `"GT2"`, ...) and `guitar`, the figure the floor guitarist falls back on
(`"clipped"`, `"ringing"`). A style that says nothing keeps the band as it is.

To add one, copy a file, rename it and rewrite its direction. `garagem studio` lists them
under `styles`.
