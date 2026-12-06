# Output formats

Use the named size. Do not invent a square layout and paste it into another ratio.

## Story / Reel cover - 1080×1920

The artboard **is** a phone. Viewed full-screen, at arm's length.

Must:

- `width: 1080px; height: 1920px` on `.artboard`.
- Fill the vertical. Flex column, space-between, padding about `220px 64px 260px`.
- Display type **180px or larger**. Supporting 36-48px. Kicker 28-34px.
- One idea, stacked. CTA near the bottom, still above the 250px chrome.
- The field, the texture, and the hero continue to all four edges. The bottom 250px still holds image or texture, only no critical copy.
- The hero is grounded: it stands on a ground line or is cropped by the bottom edge. Cards and date blocks overlap the hero instead of sitting on a separate strip.

Must not:

- A square card floating in a tall navy field.
- A flat strip of a different color across the bottom (or top) that makes the art look unfinished.
- A hero object that stops above that strip.
- Headlines under 140px.
- `align-items: center` plus huge padding that wastes half the height.
- Reusing a 1080×1080 post CSS with only the height token changed.

## Instagram square - 1080×1080

Feed post. One claim. Type can be smaller than a story because the card is already short.

## Instagram portrait - 1080×1350

4:5 feed. Still a post, not a story.

When the user asks for the same piece in several sizes, write **one composition per size**. Do not letterbox. Adapt type scale and stack to the new ratio.

## One rhythm across sizes

The sizes of one piece must read as the same design. Keep the gap between blocks at the same share of the headline size in every size: a square with 22 px gaps under a 96 px headline and a feed with 44 px gaps under a 118 px headline look like two different designers. Set the gaps from the headline (for example `gap: 0.4em` on the stack, with the headline size as the stack's font size), then give a taller size its extra height through bigger type, a bigger hero, or the edge margins, never by cramming the square.

Name the sizes `<id>`, `<id>-feed`, and `<id>-story` (other endings: `-square`, `-portrait`, `-reel`). The audit of each size then compares it with its siblings and warns when one size's gaps drift more than 1.6 times from another's, relative to the headline (audit `format-rhythm`). Audit every size, and fix the one the audit names before handing the set over.