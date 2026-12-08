import type { AuditFinding } from "./Audit";

/**
 * Text that does not fit the shape it sits in.
 */
export interface ShapeMiss {
    /**
     * `clipped`: a clip-path cuts the glyphs. `spills`: the text runs past the shape behind it.
     * `overflows`: a line is wider than the text's own box. `panel`: the text runs past the card behind it.
     */
    kind: "clipped" | "spills" | "overflows" | "panel";
    label: string;
    /** Measurements for the message, for `overflows` and `panel`. */
    detail?: string;
}

/**
 * Checks text placed in a shape: a starburst, badge, bubble, seal, or card. The text must sit inside
 * the shape's outline, not be cut by it or run past it, and every line must fit its own box.
 */
export namespace ShapeFit {
    /**
     * Runs inside the page. Must stay self-contained: Playwright serializes it.
     *
     * @returns Text that is cut by or spills out of its shape
     */
    export function scan(): ShapeMiss[] {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        const board = root.getBoundingClientRect();
        const boardArea = board.width * board.height;
        const misses: ShapeMiss[] = [];

        // Hit testing follows clip-path, so it tells whether a point is inside a clipped shape.
        // Decorative layers often turn pointer events off; turn them back on while checking.
        const force = document.createElement("style");
        force.textContent = "* { pointer-events: auto !important; }";
        document.head.appendChild(force);

        // Shapes: filled SVG outlines, and HTML boxes cut to a shape with clip-path. Large ones are backgrounds.
        const shapes = Array.from(root.querySelectorAll("*"))
            .filter((node) => {
                const box = node.getBoundingClientRect();

                if (box.width * box.height === 0 || box.width * box.height > boardArea * 0.6) {
                    return false;
                }

                if (node instanceof SVGGeometryElement) {
                    if (!["polygon", "path", "circle", "ellipse"].includes(node.tagName)) {
                        return false;
                    }

                    const style = getComputedStyle(node);
                    return style.fill !== "none" && Number(style.fillOpacity) > 0;
                }

                return !(node instanceof SVGElement) && getComputedStyle(node).clipPath !== "none";
            });

        const alpha = (color: string) => {
            const parts = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "").split(/[\s,/]+/).filter(Boolean).map(Number);
            return parts.length >= 4 ? parts[3] ?? 1 : parts.length === 3 ? 1 : 0;
        };

        // Panels: filled boxes that sit inside the board with a margin (a ticket, a card, a coupon).
        // A fill that covers the whole board is the background, not a panel, and a round disc (a plate, a
        // knob) is an ornament and a gradient that fades to clear is a scrim over a photo: text that crosses
        // either is not leaving a card.
        const disc = (style: CSSStyleDeclaration, box: DOMRect) => {
            const radius = style.borderTopLeftRadius.split(" ")[0] ?? "0";
            const px = radius.endsWith("%") ? parseFloat(radius) / 100 * Math.min(box.width, box.height) : parseFloat(radius) || 0;
            return px >= Math.min(box.width, box.height) * 0.45;
        };
        const panels = Array.from(root.querySelectorAll("*"))
            .filter((node) => {
                if (node instanceof SVGElement) {
                    return false;
                }

                const style = getComputedStyle(node);
                const box = node.getBoundingClientRect();
                const margin = Math.max(box.left - board.left, box.top - board.top, board.right - box.right, board.bottom - box.bottom);
                const scrim = /gradient/.test(style.backgroundImage) && /transparent|rgba\([^)]*,\s*0\)/.test(style.backgroundImage) && alpha(style.backgroundColor) < 0.5;
                return box.width * box.height > 0 && margin >= 8 && !disc(style, box) && !scrim && (alpha(style.backgroundColor) >= 0.5 || style.backgroundImage !== "none");
            });

        const inside = (shape: Element, x: number, y: number) => {
            if (shape instanceof SVGGeometryElement) {
                const ctm = shape.getScreenCTM();

                if (!ctm) {
                    return true;
                }

                const local = new DOMPoint(x, y).matrixTransform(ctm.inverse());
                return shape.isPointInFill(local);
            }

            return document.elementsFromPoint(x, y).includes(shape);
        };

        for (const node of Array.from(root.querySelectorAll("*"))) {
            const el = node as HTMLElement;
            const own = Array.from(el.childNodes).filter((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim());

            if (own.length === 0 || el.closest("[data-bleed], [aria-hidden='true']")) {
                continue;
            }

            const style = getComputedStyle(el);

            if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) === 0) {
                continue;
            }

            // Points well inside each line box, away from the line-height padding.
            const points: Array<[number, number]> = [];
            let left = Infinity;
            let top = Infinity;
            let right = -Infinity;
            let bottom = -Infinity;

            for (const child of own) {
                const range = document.createRange();
                range.selectNodeContents(child);

                for (const line of Array.from(range.getClientRects())) {
                    if (line.width < 2 || line.height < 2) {
                        continue;
                    }

                    const inset = Math.min(line.height * 0.2, line.width * 0.1);
                    const midY = line.top + line.height / 2;
                    points.push([line.left + inset, midY], [line.right - inset, midY], [line.left + line.width / 2, line.top + line.height * 0.3], [line.left + line.width / 2, line.bottom - line.height * 0.3]);
                    left = Math.min(left, line.left);
                    top = Math.min(top, line.top);
                    right = Math.max(right, line.right);
                    bottom = Math.max(bottom, line.bottom);
                }
            }

            if (points.length === 0) {
                continue;
            }

            const label = el.tagName.toLowerCase() + `:${(el.textContent ?? "").trim().slice(0, 24)}`;

            // A line wider than its own box runs off one side: centered text stops being centered.
            if (!style.display.startsWith("inline")) {
                const own = el.getBoundingClientRect();
                const boxLeft = own.left + parseFloat(style.paddingLeft) + parseFloat(style.borderLeftWidth);
                const boxRight = own.right - parseFloat(style.paddingRight) - parseFloat(style.borderRightWidth);
                const pastLeft = boxLeft - left;
                const pastRight = right - boxRight;

                // Side bearings and tight letter-spacing push the line a few px out; that is not an overflow.
                if (Math.max(pastLeft, pastRight) > Math.max(6, parseFloat(style.fontSize) * 0.04)) {
                    misses.push({
                        kind: "overflows",
                        label,
                        detail: `the line is ${Math.round(right - left)}px wide in a ${Math.round(boxRight - boxLeft)}px box and runs ${Math.round(Math.max(pastLeft, pastRight))}px past its ${pastRight >= pastLeft ? "right" : "left"} edge${style.textAlign === "center" ? ", so it is no longer centered" : ""}`
                    });
                }
            }

            const clipper = shapes.find((shape) => !(shape instanceof SVGElement) && shape.contains(el));

            if (clipper && points.some(([x, y]) => !document.elementsFromPoint(x, y).includes(el))) {
                misses.push({
                    kind: "clipped",
                    label
                });
                continue;
            }

            // The shape behind: the smallest one under the middle of the text that is about the text's size or larger.
            const cx = (left + right) / 2;
            const cy = (top + bottom) / 2;
            const area = (right - left) * (bottom - top);
            const behind = shapes
                .filter((shape) => !shape.contains(el) && !el.contains(shape))
                .filter((shape) => {
                    const box = shape.getBoundingClientRect();
                    return box.width * box.height >= area * 0.8 && cx > box.left && cx < box.right && cy > box.top && cy < box.bottom && inside(shape, cx, cy);
                })
                .sort((a, b) => {
                    const boxA = a.getBoundingClientRect();
                    const boxB = b.getBoundingClientRect();
                    return boxA.width * boxA.height - boxB.width * boxB.height;
                })[0];

            if (behind && points.some(([x, y]) => !inside(behind, x, y))) {
                misses.push({
                    kind: "spills",
                    label
                });
                continue;
            }

            // The card behind: the smallest panel under the middle of the text, an ancestor or a layer below.
            // A stamp painted over the text is not its card.
            // The ink reaches half the stroke past the glyphs; line boxes carry leading above and below.
            const size = parseFloat(style.fontSize);
            const stroke = (parseFloat(style.getPropertyValue("-webkit-text-stroke-width")) || 0) / 2;
            const ink = {
                left: left - stroke,
                right: right + stroke,
                top: top + size * 0.1 - stroke,
                bottom: bottom - size * 0.1 + stroke
            };
            const stack = document.elementsFromPoint(cx, cy);
            const self = stack.findIndex((hit) => hit === el || el.contains(hit));
            const panel = panels
                .filter((item) => !el.contains(item) && (item.contains(el) || (self >= 0 && stack.indexOf(item) > self)))
                .filter((item) => {
                    const box = item.getBoundingClientRect();
                    return box.width * box.height >= area && cx > box.left && cx < box.right && cy > box.top && cy < box.bottom;
                })
                .sort((a, b) => {
                    const boxA = a.getBoundingClientRect();
                    const boxB = b.getBoundingClientRect();
                    return boxA.width * boxA.height - boxB.width * boxB.height;
                })[0];

            if (panel) {
                const box = panel.getBoundingClientRect();
                const sides: Array<[string, number]> = [
                    ["left", box.left - ink.left],
                    ["right", ink.right - box.right],
                    ["top", box.top - ink.top],
                    ["bottom", ink.bottom - box.bottom]
                ];
                const [side, past] = sides.sort((a, b) => b[1] - a[1])[0] ?? ["right", 0];

                if (past > 4) {
                    const name = panel.getAttribute("class")?.split(/\s+/)[0];
                    misses.push({
                        kind: "panel",
                        label,
                        detail: `${Math.round(past)}px past the ${side} edge of ${panel.tagName.toLowerCase()}${name ? `.${name}` : ""}`
                    });
                }
            }
        }

        force.remove();
        return misses;
    }

    /**
     * @param misses Text that does not fit its shape
     * @returns Findings
     */
    export function findings(misses: ShapeMiss[]): AuditFinding[] {
        return misses.slice(0, 8).map((miss): AuditFinding => {
            switch (miss.kind) {
                case "clipped":
                    return {
                        id: "shape-clip",
                        severity: "error",
                        message: `The shape cuts the text on ${miss.label}. Shrink the text or grow the shape so every letter sits inside its outline with room to spare.`
                    };
                case "spills":
                    return {
                        id: "shape-spill",
                        severity: "warn",
                        message: `Text runs past the edge of the shape behind it on ${miss.label}. Keep text inside a starburst, badge, or bubble by 15 percent of its size; mark it data-bleed if the overlap is on purpose.`
                    };
                case "overflows":
                    return {
                        id: "text-overflow",
                        severity: "error",
                        message: `Text is wider than its box on ${miss.label}: ${miss.detail}. Lower the font size until the longest line fits the box with room to spare, or widen the box.`
                    };
                default:
                    return {
                        id: "panel-spill",
                        severity: "error",
                        message: `Text runs out of the card behind it on ${miss.label}: ${miss.detail}. Fit it inside the card with a margin of at least 4 percent of the card's width on each side; mark it data-bleed only if breaking out of the card is the idea.`
                    };
            }
        });
    }
}
