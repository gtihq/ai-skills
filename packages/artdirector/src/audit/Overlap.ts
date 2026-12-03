import type { AuditFinding } from "./Audit";

/**
 * Text partly hidden under another element.
 */
export interface CoveredText {
    label: string;
    /** Share of the sampled glyph points that something else covers, 0 to 1. */
    share: number;
    by: string;
}

/**
 * Two elements that almost touch: a sliver of overlap or a hairline gap, neither clearly apart nor clearly overlapping.
 */
export interface NearTouch {
    a: string;
    b: string;
    /** Positive: overlap in px. Negative: gap in px. */
    depth: number;
}

/**
 * Result of the overlap scan.
 */
export interface OverlapScan {
    covered: CoveredText[];
    touching: NearTouch[];
}

/**
 * Finds two layout accidents: text that another element covers (a stamp over a label), and
 * elements that sit glued to each other's edge (a logo resting on a card's border).
 */
export namespace Overlap {
    /** Overlap or gap, in px, that reads as an accident rather than a decision. */
    export const TouchBand = 14;

    /**
     * Runs inside the page. Must stay self-contained: Playwright serializes it.
     *
     * @param band Overlap or gap in px that counts as touching
     * @returns Covered text and near-touching pairs
     */
    export function scan(band: number): OverlapScan {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        const board = root.getBoundingClientRect();
        const boardArea = board.width * board.height;
        const covered: CoveredText[] = [];
        const touching: NearTouch[] = [];

        const force = document.createElement("style");
        force.textContent = "* { pointer-events: auto !important; }";
        document.head.appendChild(force);

        const label = (el: Element) => {
            const text = (el.textContent ?? "").trim().slice(0, 24);
            const name = el.getAttribute("class")?.split(/\s+/)[0];
            return el.tagName.toLowerCase() + (name ? `.${name}` : "") + (text ? `:${text}` : "");
        };

        const decorative = (el: Element) => Boolean(el.closest("[data-bleed], [aria-hidden='true']"));

        const alpha = (color: string) => {
            const parts = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "").split(/[\s,/]+/).filter(Boolean).map(Number);
            return parts.length >= 4 ? parts[3] ?? 1 : parts.length === 3 ? 1 : 0;
        };

        const visible = (el: Element) => {
            const style = getComputedStyle(el);
            return style.display !== "none" && style.visibility !== "hidden" && Number(style.opacity) > 0.05;
        };

        const ownText = (el: Element) => Array.from(el.childNodes).filter((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim());

        const glyphBox = (el: Element) => {
            const rects: DOMRect[] = [];

            for (const child of ownText(el)) {
                const range = document.createRange();
                range.selectNodeContents(child);
                rects.push(...Array.from(range.getClientRects()).filter((rect) => rect.width > 1 && rect.height > 1));
            }

            return rects;
        };

        // Something paints over a point when it is not the text's own box or one of its ancestors,
        // and it is solid there: a fill, an image, an SVG, or text of its own.
        const paints = (el: Element) => {
            if (el === root || el.contains(root)) {
                return false;
            }

            const box = el.getBoundingClientRect();

            if (box.width * box.height >= boardArea * 0.9) {
                return false;
            }

            const style = getComputedStyle(el);
            let opacity = 1;

            for (let up: Element | null = el; up && up !== root; up = up.parentElement) {
                opacity *= Number(getComputedStyle(up).opacity);
            }

            if (opacity < 0.5) {
                return false;
            }

            return el instanceof HTMLImageElement || el instanceof SVGElement || el instanceof HTMLCanvasElement
                || alpha(style.backgroundColor) >= 0.5 || style.backgroundImage !== "none" || ownText(el).length > 0;
        };

        // The first element above the text at a point that actually paints there. A box with no
        // fill paints only where its own letters are, so its empty line box covers nothing.
        const coverAt = (text: Element, x: number, y: number) => {
            for (const hit of document.elementsFromPoint(x, y)) {
                if (hit === text || text.contains(hit) || hit.contains(text)) {
                    return null;
                }

                if (!paints(hit)) {
                    continue;
                }

                const style = getComputedStyle(hit);
                const solid = hit instanceof HTMLImageElement || hit instanceof SVGElement || hit instanceof HTMLCanvasElement
                    || alpha(style.backgroundColor) >= 0.5 || style.backgroundImage !== "none";

                if (solid || glyphBox(hit).some((line) => x >= line.left && x <= line.right
                    && y >= line.top + line.height * 0.25 && y <= line.bottom - line.height * 0.25)) {
                    return hit;
                }
            }

            return null;
        };

        // #region Text covered by another element

        for (const node of Array.from(root.querySelectorAll("*"))) {
            if (!visible(node) || decorative(node) || ownText(node).length === 0) {
                continue;
            }

            const lines = glyphBox(node);
            let total = 0;
            let hidden = 0;
            let by: Element | null = null;

            for (const line of lines) {
                // Nine samples along the line's long side (vertical text runs top to bottom), three across it.
                // The short side is inset, since line boxes carry leading around the glyphs.
                const across = (n: number, i: number) => 0.2 + 0.6 * (i + 0.5) / n;
                const along = (n: number, i: number) => (i + 0.5) / n;
                const horizontal = line.width >= line.height;
                const columns = horizontal ? 9 : 3;
                const rows = horizontal ? 3 : 9;

                for (let i = 0; i < columns; i += 1) {
                    for (let k = 0; k < rows; k += 1) {
                        const x = line.left + line.width * (horizontal ? along(columns, i) : across(columns, i));
                        const y = line.top + line.height * (horizontal ? across(rows, k) : along(rows, k));

                        if (x < board.left || x > board.right || y < board.top || y > board.bottom) {
                            continue;
                        }

                        // A turned label's line box is wider than its letters; skip corners outside the text's own box.
                        const stack = document.elementsFromPoint(x, y);

                        if (!stack.some((hit) => hit === node || node.contains(hit))) {
                            continue;
                        }

                        total += 1;
                        const cover = coverAt(node, x, y);

                        if (cover) {
                            hidden += 1;
                            by = cover;
                        }
                    }
                }
            }

            // Two or more covered samples, so one stray point does not count.
            if (hidden >= 2 && hidden / total >= 0.05 && by) {
                covered.push({
                    label: label(node),
                    share: hidden / total,
                    by: label(by)
                });
            }
        }

        // #endregion

        // #region Elements glued to each other's edge

        // The painted box of an image, measured by Painted.mark before this scan; its box otherwise.
        const imageBox = (img: HTMLImageElement) => {
            const parts = (img.getAttribute("data-ad-painted") ?? "").split(",").map(Number);
            return parts.length === 4 && parts.every(Number.isFinite)
                ? new DOMRect(parts[0], parts[1], parts[2], parts[3])
                : img.getBoundingClientRect();
        };

        const objects: Array<{ el: Element; box: DOMRect; text: boolean; small: boolean }> = [];

        for (const node of Array.from(root.querySelectorAll("*"))) {
            if (!visible(node) || decorative(node) || (node instanceof SVGElement && node.parentElement?.closest("svg"))) {
                continue;
            }

            const style = getComputedStyle(node);
            const size = parseFloat(style.fontSize);
            const lines = ownText(node).length > 0 && size >= 36 ? glyphBox(node) : [];

            if (lines.length > 0) {
                const left = Math.min(...lines.map((rect) => rect.left));
                const top = Math.min(...lines.map((rect) => rect.top));
                const right = Math.max(...lines.map((rect) => rect.right));
                const bottom = Math.max(...lines.map((rect) => rect.bottom));
                // Line boxes include leading; trim it so the box hugs the glyphs. A text stroke paints
                // half its width outside the glyphs, so it adds back.
                const stroke = parseFloat(style.getPropertyValue("-webkit-text-stroke-width")) || 0;
                const trim = size * 0.1 - stroke / 2;
                objects.push({
                    el: node,
                    box: new DOMRect(left - Math.max(0, -trim), top + trim, right - left + Math.max(0, -trim) * 2, Math.max(1, bottom - top - trim * 2)),
                    text: true,
                    small: false
                });
                continue;
            }

            const box = node.getBoundingClientRect();
            const area = box.width * box.height;
            const graphic = node instanceof HTMLImageElement || node instanceof HTMLCanvasElement || node.tagName === "svg";
            const filled = alpha(style.backgroundColor) >= 0.3 || style.backgroundImage !== "none" || parseFloat(style.borderTopWidth) >= 2;

            // An icon set inline in a line of text (a heart after "valeu") belongs to that line.
            if (graphic && style.display.startsWith("inline") && node.parentElement && ownText(node.parentElement).length > 0) {
                continue;
            }

            // Small graphics (a sparkle, a star, an icon) count too: an ornament touching a flag or a letter looks glued.
            const small = graphic && area < 1500 && Math.min(box.width, box.height) >= 12;

            if ((area < 1500 && !small) || area > boardArea * 0.6 || (!graphic && !filled)) {
                continue;
            }

            objects.push({
                el: node,
                box: node instanceof HTMLImageElement ? imageBox(node) : box,
                text: false,
                small
            });
        }

        for (let i = 0; i < objects.length; i += 1) {
            for (let j = i + 1; j < objects.length; j += 1) {
                const a = objects[i];
                const b = objects[j];

                // Two ornaments near each other are a cluster, not an accident.
                if (!a || !b || (a.text && b.text) || (a.small && b.small) || a.el.contains(b.el) || b.el.contains(a.el)) {
                    continue;
                }

                const ox = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
                const oy = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
                const shareX = ox / Math.min(a.box.width, b.box.width);
                const shareY = oy / Math.min(a.box.height, b.box.height);
                let depth: number | null = null;

                // One sits on the other's top or bottom edge, or against its side.
                if (shareX >= 0.25 && oy > -band && oy < band) {
                    depth = oy;
                } else if (shareY >= 0.25 && ox > -band && ox < band) {
                    depth = ox;
                } else if (ox > -band && oy > -band && ox < band * 2.5 && oy < band * 2.5) {
                    // Corner to corner: a logo whose corner kisses the headline's corner.
                    depth = Math.min(ox, oy);
                }

                if (depth !== null) {
                    touching.push({
                        a: label(a.el),
                        b: label(b.el),
                        depth: Math.round(depth)
                    });
                }
            }
        }

        // #endregion

        force.remove();
        return {
            covered,
            touching
        };
    }

    /**
     * @param result Scan result
     * @returns Findings
     */
    export function findings(result: OverlapScan): AuditFinding[] {
        const covered = result.covered.slice(0, 8).map((item): AuditFinding => ({
            id: "text-covered",
            severity: "warn",
            message: `${Math.round(item.share * 100)} percent of ${item.label} is hidden under ${item.by}. Move one of them so every letter shows, or mark the text aria-hidden if covering it is the point.`
        }));
        const touching = result.touching.slice(0, 8).map((item): AuditFinding => ({
            id: "near-touch",
            severity: "warn",
            message: `${item.a} and ${item.b} ${item.depth >= 0 ? `overlap by only ${item.depth}px` : `are only ${-item.depth}px apart`}, so one looks glued to the other. Overlap them clearly (a fifth of the smaller one or more) or keep 24px or more between them.`
        }));

        return [...covered, ...touching];
    }
}
