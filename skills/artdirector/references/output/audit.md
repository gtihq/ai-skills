# Audit

`artdirector audit --id <id> --json` checks:

- Artboard dimensions vs the variant record
- Unexpected scrollbars / overflow
- Text clipping where measurable
- Text that crosses the artboard edge (`outside`, error) or sits within 40 px of a side (`edge`, warning)
- Story copy inside the top 210 px or bottom 250 px app chrome (`safe-zone`, warning)
- Text under a blur filter (`blur-text`, warning); `fx-motion` and `fx-ghost` are exempt
- Text cut by its shape's clip-path (`shape-clip`, error) or running past the SVG or clipped shape behind it, such as a starburst or badge (`shape-spill`, warning)
- A line wider than its own box, so it runs off one side and a centered headline stops being centered (`text-overflow`, error)
- Text running out of the card, ticket, or coupon drawn behind it, a filled box that sits inside the board with a margin (`panel-spill`, error). A stamp painted over the text is not its card
- Default moves that make pieces look alike (`house-style`): letter-spaced monospace labels, small vertical text on a side edge, dot-separated meta lines, a giant faded or outlined word, label pills, offset-shadow cards, faint scattered icons, a near-black field with a radial glow. One is reported as info; two or more as a warning
- Text partly hidden under another element, such as a stamp over a label (`text-covered`, warning)
- Two elements glued to each other: an overlap or a gap of under 14 px along an edge or at a corner, such as a logo resting on a card, a star touching a letter, or a small sparkle touching a flag (`near-touch`, warning). Icons set inline in a line of text and two ornaments next to each other are left out
- Uneven spacing in the main column through the headline: one end with two and a half times the free space of the other, or an edge margin tighter than the biggest gap inside the column (`column-spacing`, warning)
- The whole composition off center vertically: the free space above everything and below everything differ by 40 px or more and the smaller is under 60 percent of the larger (`vertical-balance`, warning). Images are measured by their painted pixels, so a logo's transparent padding does not count, and a header or footer band that bleeds off the edge becomes that edge
- A tilted secondary line, such as a handwritten note, with much less room on one side than the other: its letters are measured against the neighbor above and below, and the smaller gap is under 75 percent of the larger with a difference of 10 px or more (`tilted-gap`, warning). A tilted headline and words stacked with other tilted words are left to the column checks
- One pair of letters in letter-spaced display text much closer than the rest, such as the I and V of a code in a rounded font: the pair's closest approach at the same height is under half the typical one (`letter-gap`, warning)
- A column packed in the middle: three or more inner gaps, each under a third of the free space above and below it (`column-crowded`, warning)
- Sizes of one piece that do not share a spacing rhythm: variants named `<id>`, `<id>-feed`, `<id>-story` are compared, and one size's typical gap relative to its headline is more than 1.6 times another's (`format-rhythm`, warning)
- Content not centered in the box that frames it: an outlined panel, a filled card, or a zone of a drawn object such as the header band or body of a door hanger drawn in SVG. Content that touches or crosses the frame's inner edge is always reported; a centered stack is reported when the room above and below (or left and right inside an outline or a drawn zone) differs by a clear amount and the smaller side is under 60 percent of the larger; a single card on an outlined box must sit dead center (`frame-margin`, warning). Tilted objects are measured straightened, text by its ink, and a logo by its main body without sparkles. Flush-left columns, title bars, tags placed by hand in a corner, and tape or pins that clearly break the edge are left out
- A card that fills most of an outlined box with only a thin gap, so the art shows two borders around one object (`frame-in-frame`, warning)
- Image load failures
- Missing font import
- Mentions of generative image tools

Elements marked `data-bleed` or `aria-hidden="true"` are decorative and skip the layout checks. Use that for giant background words that cross the edge on purpose.

Run it once per variant in the render check ([render-check.md](render-check.md)) and again before the final export. Fix errors. Do not claim subjective quality was verified.

Export: `artdirector export --id <id> --format png|jpeg|svg|pdf|html --json`. PNG/JPEG prefer ClickClick (`@maurogoncalo/clickclick`) when it loads; PDF, SVG, live preview, and audit use Playwright. Callers never pick the engine.
