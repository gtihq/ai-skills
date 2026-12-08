import type { AuditFinding } from "./Audit";

/**
 * A framed box (an outlined panel, a filled card) and the free space between its inner edge and
 * the content placed on it.
 */
export interface FrameFit {
    label: string;
    /** Free px from the frame's inner edge to its content, per side; negative when the content crosses it. */
    left: number;
    right: number;
    top: number;
    bottom: number;
    /** Inner size of the frame. */
    width: number;
    height: number;
    /** The content is one filled card, which is expected to sit dead center. */
    card: string | null;
    /** Share of the frame's inner area the card covers, 0 when there is no single card. */
    cardShare: number;
    /** The frame is only an outline (border, no fill of its own). */
    outlined: boolean;
    /** The content shares a left or right edge (a flush column), so its sides are not meant to match. */
    aligned: boolean;
    /** A big zone (a photo, a colored top) shares the frame with content outside it, like a print with its caption. */
    zoned: boolean;
    /** The frame is a drawn zone (an SVG rect) rather than an HTML box. */
    drawn: boolean;
}

/**
 * Checks the boxes that frame other elements: a panel around a column, a mat around a card. Content
 * pushed against one side of its frame, or a card that almost fills an outlined box, reads as a
 * layout mistake even when every element is fine on its own.
 */
export namespace Frames {
    /**
     * Runs inside the page after Painted.mark. Must stay self-contained: Playwright serializes it.
     *
     * @returns Every frame that holds content, with its four inner margins
     */
    export function scan(): FrameFit[] {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        const board = root.getBoundingClientRect();
        const boardArea = board.width * board.height;
        const found: FrameFit[] = [];
        const pen = document.createElement("canvas").getContext("2d");

        // Hit tests must see every layer, including decorations with pointer-events: none.
        const force = document.createElement("style");
        force.textContent = "* { pointer-events: auto !important; }";
        document.head.appendChild(force);

        // Margins are measured on the straight object: a tilted card is turned back for the scan, keeping its
        // scale and position, so its edges and its content line up with the page axes.
        const turned: Array<[HTMLElement | SVGElement, string]> = [];

        for (const el of Array.from(root.querySelectorAll<HTMLElement | SVGElement>("*"))) {
            const [a = 1, b = 0, , , e = 0, f = 0] = (/matrix\(([^)]+)\)/.exec(getComputedStyle(el).transform)?.[1] ?? "1,0,0,1,0,0").split(",").map(Number);

            if (Math.abs(b) > 0.001) {
                turned.push([el, el.style.getPropertyValue("transform")]);
                el.style.setProperty("transform", `matrix(${Math.hypot(a, b)},0,0,${Math.hypot(a, b)},${e},${f})`, "important");
            }
        }

        const alpha = (color: string) => {
            const parts = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "").split(/[\s,/]+/).filter(Boolean).map(Number);
            return parts.length >= 4 ? parts[3] ?? 1 : parts.length === 3 ? 1 : 0;
        };

        const shown = (el: Element) => {
            const style = getComputedStyle(el);
            return style.display !== "none" && style.visibility !== "hidden" && Number(style.opacity) > 0.05 && !el.closest("[data-bleed], [aria-hidden='true']");
        };

        const label = (el: Element) => {
            if (el instanceof SVGElement && el.tagName !== "svg") {
                return `the ${getComputedStyle(el).fill} ${el.tagName} zone`;
            }

            const text = (el.textContent ?? "").trim().slice(0, 24);
            const name = el.getAttribute("class")?.split(/\s+/)[0];
            return el.tagName.toLowerCase() + (name ? `.${name}` : "") + (text ? `:${text}` : "");
        };

        // Gradient text paints its background through the letters only: that is type, not a box.
        const filled = (style: CSSStyleDeclaration) => style.backgroundClip !== "text" && style.getPropertyValue("-webkit-background-clip") !== "text"
            && (alpha(style.backgroundColor) >= 0.3 || style.backgroundImage !== "none");
        const bordered = (style: CSSStyleDeclaration) => parseFloat(style.borderTopWidth) >= 2 && parseFloat(style.borderLeftWidth) >= 2 && alpha(style.borderTopColor) > 0;

        // A round disc (a plate, a knob, a dot) is an ornament, not a frame or a card.
        const round = (style: CSSStyleDeclaration, box: DOMRect) => {
            const radius = style.borderTopLeftRadius.split(" ")[0] ?? "0";
            const px = radius.endsWith("%") ? parseFloat(radius) / 100 * Math.min(box.width, box.height) : parseFloat(radius) || 0;
            return px >= Math.min(box.width, box.height) * 0.45;
        };

        const elements = Array.from(root.querySelectorAll("*")).filter((el) => !(el.parentElement?.closest("svg")) && shown(el));
        const sized = (box: DOMRect) => box.width * box.height >= boardArea * 0.04 && box.width * box.height <= boardArea * 0.85;

        const frames: Array<{ el: Element; inner: DOMRect; filled: boolean; outlined: boolean }> = [];

        for (const el of elements) {
            const style = getComputedStyle(el);
            const box = el.getBoundingClientRect();

            // A gradient that fades to clear is a scrim over a photo, not a box with edges.
            const scrim = /gradient/.test(style.backgroundImage) && /transparent|rgba\([^)]*,\s*0\)/.test(style.backgroundImage) && !bordered(style);

            if (sized(box) && !round(style, box) && !scrim && (filled(style) || bordered(style))) {
                frames.push({
                    el,
                    inner: new DOMRect(
                        box.left + parseFloat(style.borderLeftWidth),
                        box.top + parseFloat(style.borderTopWidth),
                        box.width - parseFloat(style.borderLeftWidth) - parseFloat(style.borderRightWidth),
                        box.height - parseFloat(style.borderTopWidth) - parseFloat(style.borderBottomWidth)
                    ),
                    filled: filled(style),
                    outlined: !filled(style) && bordered(style)
                });
            }
        }

        // Filled SVG rects are the zones of a drawn object (the header band of a tag, its body). Bands painted
        // later over the top or bottom of a rect hide that part, so its visible zone starts below them.
        const rects = Array.from(root.querySelectorAll("svg rect")).filter((rect) => shown(rect) && getComputedStyle(rect).fill !== "none" && Number(getComputedStyle(rect).fillOpacity) > 0.3);

        for (const rect of rects) {
            const box = rect.getBoundingClientRect();
            let top = box.top;
            let bottom = box.bottom;
            const later = rects.filter((other) => other !== rect && other.parentNode === rect.parentNode && (rect.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0);

            for (let moved = true; moved;) {
                moved = false;

                for (const other of later) {
                    const band = other.getBoundingClientRect();
                    const across = band.left <= box.left + box.width * 0.05 && band.right >= box.right - box.width * 0.05;

                    if (across && band.top <= top + 1 && band.bottom > top + 1 && band.bottom < bottom) {
                        top = band.bottom;
                        moved = true;
                    } else if (across && band.bottom >= bottom - 1 && band.top < bottom - 1 && band.top > top) {
                        bottom = band.top;
                        moved = true;
                    }
                }
            }

            const inner = new DOMRect(box.left, top, box.width, bottom - top);

            if (sized(inner)) {
                frames.push({
                    el: rect,
                    inner,
                    filled: true,
                    outlined: false
                });
            }
        }

        // Content: lines of text, pictures by their painted box, filled cards, and round ornaments.
        const items: Array<{ el: Element; box: DOMRect; card: boolean }> = [];

        for (const el of elements) {
            const style = getComputedStyle(el);

            for (const child of Array.from(el.childNodes)) {
                if (child.nodeType !== Node.TEXT_NODE || !child.textContent?.trim()) {
                    continue;
                }

                const range = document.createRange();
                range.selectNodeContents(child);

                // The ink of the line: its box minus the empty room the font keeps above the tallest glyph and
                // below the deepest one, so a script font's deep descent area does not count as text.
                let above = parseFloat(style.fontSize) * 0.1;
                let below = above;

                if (pen) {
                    pen.font = style.font;
                    const metrics = pen.measureText(child.textContent.trim());
                    above = Math.max(0, metrics.fontBoundingBoxAscent - metrics.actualBoundingBoxAscent);
                    below = Math.max(0, metrics.fontBoundingBoxDescent - metrics.actualBoundingBoxDescent);
                }

                for (const rect of Array.from(range.getClientRects())) {
                    if (rect.width > 0 && rect.height > above + below) {
                        items.push({
                            el,
                            box: new DOMRect(rect.left, rect.top + above, rect.width, rect.height - above - below),
                            card: false
                        });
                    }
                }
            }

            // A picture by its main body, placed on its straightened box (the painted box was taken before).
            const own = el.getBoundingClientRect();
            const [bl = 0, bt = 0, br = 1, bb = 1] = (el.getAttribute("data-ad-body") ?? "0,0,1,1").split(",").map(Number);
            const box = el instanceof HTMLImageElement
                ? new DOMRect(own.left + bl * own.width, own.top + bt * own.height, (br - bl) * own.width, (bb - bt) * own.height)
                : own;

            if (el instanceof HTMLImageElement || el instanceof HTMLCanvasElement || el.tagName === "svg") {
                items.push({
                    el,
                    box,
                    card: false
                });
            } else if (filled(style) && box.width * box.height >= 1500) {
                items.push({
                    el,
                    box,
                    card: !round(style, box)
                });
            }
        }

        // In a story the top 210 px and bottom 250 px sit under the app's chrome, so a band that runs into them
        // is measured on the part people can read.
        const story = Math.round(board.width) === 1080 && Math.round(board.height) === 1920;

        for (const { el: frame, inner: full, outlined } of frames) {
            const safeTop = story ? Math.max(full.top, board.top + 210) : full.top;
            const safeBottom = story ? Math.min(full.bottom, board.bottom - 250) : full.bottom;
            const inner = safeBottom - safeTop > full.height * 0.5 ? new DOMRect(full.left, safeTop, full.width, safeBottom - safeTop) : full;

            // On the frame: centered inside it, and either inside it in the tree or painted above it.
            const content = items.filter((item) => {
                if (item.el === frame || item.el.contains(frame)) {
                    return false;
                }

                const cx = item.box.left + item.box.width / 2;
                const cy = item.box.top + item.box.height / 2;

                if (cx <= inner.left || cx >= inner.right || cy <= inner.top || cy >= inner.bottom) {
                    return false;
                }

                // Tape, a pin, or a sticker that crosses the edge by a clear amount breaks the frame on purpose.
                const across = Math.max(inner.left - item.box.left, item.box.right - inner.right);
                const down = Math.max(inner.top - item.box.top, item.box.bottom - inner.bottom);

                if (across > Math.max(10, item.box.width * 0.08) || down > Math.max(10, item.box.height * 0.08)) {
                    return false;
                }

                if (frame.contains(item.el)) {
                    return true;
                }

                const stack = document.elementsFromPoint(cx, cy);
                const self = stack.findIndex((hit) => hit === item.el || item.el.contains(hit));
                return self >= 0 && stack.indexOf(frame) > self;
            });

            // A tag pinned by hand into a corner of a card (a number, a ribbon) is not part of its centered content.
            const placed = (item: { el: Element; box: DOMRect }) => {
                if (item.box.width * item.box.height > inner.width * inner.height * 0.1) {
                    return false;
                }

                for (let up: Element | null = item.el; up && up !== frame; up = up.parentElement) {
                    if (getComputedStyle(up).position === "absolute") {
                        return true;
                    }
                }

                return false;
            };

            // With tags placed by hand the frame is a composed screen, not a stack: its height is not checked.
            const tagged = content.some((item) => frame.contains(item.el) && placed(item)) && content.some((item) => frame.contains(item.el) && !placed(item));

            if (tagged) {
                content.splice(0, content.length, ...content.filter((item) => !frame.contains(item.el) || !placed(item)));
            }

            if (content.length === 0) {
                continue;
            }

            const left = Math.min(...content.map((item) => item.box.left));
            const right = Math.max(...content.map((item) => item.box.right));
            const top = Math.min(...content.map((item) => item.box.top));
            const bottom = Math.max(...content.map((item) => item.box.bottom));

            // One card that holds everything else on the frame.
            const cards = content.filter((item) => item.card && !content.some((other) => other !== item && other.card && other.el.contains(item.el)));
            const card = cards.length === 1 ? cards[0] : undefined;
            const holds = card && content.every((item) => item === card
                || (item.box.left >= card.box.left - 2 && item.box.right <= card.box.right + 2 && item.box.top >= card.box.top - 2 && item.box.bottom <= card.box.bottom + 2));
            const share = card && holds ? card.box.width * card.box.height / (inner.width * inner.height) : 0;
            const edge = (pick: (box: DOMRect) => number) => {
                const values = content.map((item) => pick(item.box));
                const first = Math.min(...values);
                return values.filter((value) => value - first <= 3).length;
            };
            const lefts = edge((box) => box.left);
            const rights = edge((box) => -box.right);
            // Text set flush left or right leaves ragged room on one side on purpose; only centered text and
            // pictures are expected to sit in the middle.
            const flush = content.some((item) => {
                const align = getComputedStyle(item.el).textAlign;
                return !item.card && (item.el.textContent ?? "").trim() !== "" && !(item.el instanceof HTMLImageElement) && align !== "center" && align !== "-webkit-center";
            });
            const aligned = flush || (content.length >= 2 && (lefts >= 2 || rights >= 2) && Math.min(lefts, rights) < content.length);
            // A title bar or header band flush with the top or bottom splits the frame into zones, as does a big
            // picture beside its caption; the room around each zone is set by the layout, not by centering.
            const bar = content.some((item) => item.card && item.box.width >= inner.width * 0.9
                && (Math.abs(item.box.top - inner.top) <= 4 || Math.abs(item.box.bottom - inner.bottom) <= 4));
            const zoned = bar || tagged || (!holds && content.some((item) => item.card && item.box.width * item.box.height >= inner.width * inner.height * 0.5));

            found.push({
                label: label(frame),
                left: Math.round(left - inner.left),
                right: Math.round(inner.right - right),
                top: Math.round(top - inner.top),
                bottom: Math.round(inner.bottom - bottom),
                width: Math.round(inner.width),
                height: Math.round(inner.height),
                card: card && holds && share >= 0.5 ? label(card.el) : null,
                cardShare: Math.round(share * 100) / 100,
                outlined,
                aligned,
                zoned,
                drawn: frame instanceof SVGElement
            });
        }

        for (const [el, transform] of turned) {
            el.style.setProperty("transform", transform);
        }

        force.remove();
        return found;
    }

    /**
     * Content crossing or touching the frame's inner edge is always off. Otherwise each axis is
     * lopsided when the two opposite margins differ by a clear amount: a single card must sit dead
     * center, while loose content gets more slack for ragged text.
     *
     * @param frames Measured frames
     * @returns Findings
     */
    export function findings(frames: FrameFit[]): AuditFinding[] {
        const out: AuditFinding[] = [];

        for (const frame of frames) {
            const sides: Array<[string, number]> = [
                ["left", frame.left],
                ["right", frame.right],
                ["top", frame.top],
                ["bottom", frame.bottom]
            ];
            const [side, least] = [...sides].sort((a, b) => a[1] - b[1])[0] ?? ["left", 0];
            const what = frame.card ? `the card ${frame.card}` : "its content";

            if (least < 4) {
                out.push({
                    id: "frame-margin",
                    severity: "warn",
                    message: `In ${frame.label}, ${what} ${least < 0 ? `crosses the ${side} edge by ${-least}px` : `touches the ${side} edge`} (free space: left ${frame.left}, right ${frame.right}, top ${frame.top}, bottom ${frame.bottom}px). Give the content the frame's own padding on every side, the same on opposite sides, or drop the frame.`
                });
                continue;
            }

            // Ragged lines make the free space beside left-aligned text uneven by nature, so loose content gets
            // more slack across than down.
            const axes: Array<[string, string, number, number, number, number]> = [
                ["left", "right", frame.left, frame.right, frame.width, Math.max(16, frame.width * 0.04)],
                ["top", "bottom", frame.top, frame.bottom, frame.height, Math.max(8, frame.height * 0.015)]
            ];

            // Loose content is held to the middle only where the frame is plainly a centered stack: an outline or a
            // drawn zone across, and down only when the stack is centered across. A filled HTML box is often a
            // ticket or a window with zones of its own, so it is checked for touching edges only.
            const centered = !frame.aligned && Math.abs(frame.left - frame.right) <= Math.max(8, frame.width * 0.03);

            for (const [a, b, first, second, size, slack] of axes) {
                const loose = a === "left"
                    ? !frame.aligned && (frame.outlined || frame.drawn)
                    : !frame.zoned && centered;

                if (!frame.card && !loose) {
                    continue;
                }

                const small = Math.min(first, second);
                const large = Math.max(first, second);
                const off = frame.card
                    ? large - small >= Math.max(6, size * 0.01) && small < large * 0.85
                    : large - small >= slack && small < large * 0.6;

                if (off) {
                    out.push({
                        id: "frame-margin",
                        severity: "warn",
                        message: `In ${frame.label}, ${what} is not centered: ${first}px free on the ${a} and ${second}px on the ${b}, so it looks pushed against the ${first < second ? a : b} edge. Even them out to about ${Math.round((large + small) / 2)}px each: move or spread the content, or resize the frame.`
                    });
                }
            }

            // An outline hugging a card draws a second border around one object.
            if (frame.card && frame.outlined && frame.cardShare >= 0.6 && least < Math.min(frame.width, frame.height) * 0.06) {
                out.push({
                    id: "frame-in-frame",
                    severity: "warn",
                    message: `The card ${frame.card} fills ${Math.round(frame.cardShare * 100)} percent of the outlined box ${frame.label}, with only ${least}px between them, so the art shows two borders around one object. Drop the outer box, or make it a deliberate mat with at least ${Math.round(Math.min(frame.width, frame.height) * 0.08)}px of even room on every side.`
                });
            }
        }

        return out.slice(0, 8);
    }
}
