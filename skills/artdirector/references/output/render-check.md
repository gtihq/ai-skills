# Render check

Every variant is rendered and looked at once before the user sees it. The check catches construction defects, the kind no designer would hand over. It is not a taste review.

## Run it

For each variant id:

```bash
"<skill-dir>/scripts/artdirector" audit --id <id> --json
"<skill-dir>/scripts/artdirector" export --id <id> --format png --json
```

Open the PNG at the `path` from the export answer and look at the whole board. Then zoom into every small object (barcodes, badges, icons, interface buttons) and every edge: that is where construction defects hide. On Windows use `scripts\artdirector.cmd` with the same arguments. If your agent cannot view images, fix what the audit reports and tell the user the visual check was not done.

## Defects to fix

Fix these, and only these:

| Defect | What it looks like | Fix |
|--------|--------------------|-----|
| Near miss at the edge | A headline 0 to 40 px from the side, almost cut (audit `edge`, `outside`) | Fit the line inside the padding (`data-fit`, smaller size, or a line break), or bleed it clearly and mark it `data-bleed` |
| Story chrome | Copy in the top 210 px or bottom 250 px of a story (audit `safe-zone`) | Move the copy inward; keep image and texture there |
| Empty or dead band | A flat strip of color under or over the composition, as if the art ended early | Extend the field and the hero to the edge, or move the card so it overlaps the hero |
| Floating hero | The object stops above a band or hangs in the middle with nothing under it | Ground it or crop it at the frame edge (see [../style/illustration.md](../style/illustration.md)) |
| Crooked construction | Window rows not straight, uneven gaps, parts rotated by different amounts, barcode bars of uneven width or angle | Rebuild the repeated parts on one grid; build a barcode as one upright SVG with integer bars, or drop it |
| Text not fitting its shape | Letters cut by a starburst's points or running past a badge or bubble (audit `shape-clip`, `shape-spill`) | Shrink the text to 70 percent of the shape's inner size, or grow the shape |
| Headline leaking off its card | A big centered word wider than its box: it starts at the left padding, runs past the card's right edge, and no longer sits on the center line (audit `text-overflow`, `panel-spill`) | Lower the font size until the word fits the card with a margin of 4 percent or more on each side; never let the stroke or shadow reach the card's edge |
| Tilted note off center | A rotated note or sticker line sits close to the line above and far from the button below, because its margin differs from the column gap (audit `tilted-gap`) | Give it the same room above as below: set its top margin to the column gap, or move it by the amount the audit gives |
| Letters stuck together | In a tracked code or headline, one pair (often I next to V or A) touches while the rest are open (audit `letter-gap`) | Wrap the second letter in a span with the margin the audit gives, or use a font whose letters keep even room |
| Crowded column | Blocks squeezed together in the middle with wide empty bands above and below (audit `column-crowded`) | Spread the blocks over the height, or grow the type and the hero until the column fills it |
| Sizes out of step | The square, feed, and story of one piece have visibly different spacing, one tight and another airy (audit `format-rhythm`) | Set every size's gaps to the same share of its headline size, then refill each format with type and hero |
| Off center in its frame | A line crammed against the bottom of a header band, a column flush against the outline around it, a card nearer one side of its mat, or more room above the logo than below the last line of a tag (audit `frame-margin`) | Give the content the same room on opposite sides: move it, spread its blocks, or resize the zone by the amount the audit gives |
| Box around a box | A card that almost fills a faint rounded outline, so the piece shows two borders around one thing (audit `frame-in-frame`) | Drop the outer outline; keep a mat only when it has wide, even room on every side |
| Stray marks | Strokes, sparkles, or "motion lines" floating near the edge, attached to nothing | Attach them to the object they describe, or delete them |
| Covered text | A sticker, stamp, or badge hides part of a label (audit `text-covered`) | Move one of them so every letter shows |
| Glued elements | A logo resting on a card's edge, a corner kissing a headline, a star touching a letter, a sparkle touching a flag or a card (audit `near-touch`) | Overlap them clearly (a fifth of the smaller one or more) or keep 24 px or more between them |
| Uneven spacing | The column starts low because a badge or disc pushes it, and its last line sits on the bottom edge (audit `column-spacing`) | Balance the free space above and below; move the badge beside the column or into its flow |
| Off-center composition | Lots of room above everything and the last line near the bottom edge, or the reverse (audit `vertical-balance`) | Move the whole group by the amount the audit gives, or tighten the gaps inside |
| Default moves | Audit `house-style` lists two or more | Delete all but the one that carries meaning; do not replace them with other filler |
| Collisions | An ornament touching a letter, text over a busy area without contrast | Move the ornament or add a scrim |
| Blurred type | Text under `filter: blur()` (audit `blur-text`) | Hide it with tape, a sticker, or "?" letters |
| Missing glyphs | Fallback font on accented letters (á, ã, ç) | Use a family that covers the language |
| Failed assets | Broken image, empty box (audit `asset`) | Fix the path |

Mark decorative type that crosses the edge on purpose (giant background words, outlined echoes) with `data-bleed` so the audit skips it.

## Limits

- **One fix pass per variant.** Fix the defects above, export once more if you changed the layout, then hand over. Do not start a second round.
- **No taste edits.** Do not change the direction, palette, type pairing, or copy during the check. Those belong to the user.
- **Report what remains.** If a defect cannot be fixed in one pass, name it in one sentence when you hand over.
