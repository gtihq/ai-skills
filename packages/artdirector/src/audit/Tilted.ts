import type { AuditFinding } from "./Audit";

/**
 * A tilted line of text and the free space between its letters and its neighbors above and below.
 */
export interface TiltedGap {
    label: string;
    /** Typical free px between the neighbor above and the tilted text, measured letter by letter. */
    above: number;
    /** Typical free px between the tilted text and the neighbor below. */
    below: number;
    aboveName: string;
    belowName: string;
}

/**
 * Checks tilted text (a handwritten note, a sticker line) placed between two other elements. A tilted
 * line reads as a separate sticker, so it needs the same room above and below; spacing set on its
 * untilted box, or a margin that differs from the column gap, leaves it glued to one side.
 */
export namespace Tilted {
    /**
     * Runs inside the page after Painted.mark. Must stay self-contained: Playwright serializes it.
     *
     * @returns Tilted text whose gaps above and below were measured
     */
    export function scan(): TiltedGap[] {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        const board = root.getBoundingClientRect();
        const boardArea = board.width * board.height;
        const canvas = document.createElement("canvas").getContext("2d");
        const found: TiltedGap[] = [];

        const label = (el: Element) => {
            const text = (el.textContent ?? "").trim().slice(0, 24);
            const name = el.getAttribute("class")?.split(/\s+/)[0];
            return el.tagName.toLowerCase() + (name ? `.${name}` : "") + (text ? `:${text}` : "");
        };

        const alpha = (color: string) => {
            const parts = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "").split(/[\s,/]+/).filter(Boolean).map(Number);
            return parts.length >= 4 ? parts[3] ?? 1 : parts.length === 3 ? 1 : 0;
        };

        const shown = (el: Element) => {
            const style = getComputedStyle(el);
            return style.display !== "none" && style.visibility !== "hidden" && Number(style.opacity) > 0.05 && !el.closest("[data-bleed], [aria-hidden='true']");
        };

        // The ink of each letter: its box, trimmed by the empty space the font keeps above and below that glyph.
        // Letters are grouped into lines in reading order: a line ends where the next letter jumps back left.
        const letters = (nodes: Text[]) => {
            const lines: DOMRect[][] = [];
            let line: DOMRect[] = [];

            for (const node of nodes) {
                const parent = node.parentElement;

                if (!parent || !canvas) {
                    continue;
                }

                canvas.font = getComputedStyle(parent).font;
                const text = node.textContent ?? "";

                for (let i = 0; i < text.length; i += 1) {
                    const char = text[i] ?? "";

                    if (!char.trim()) {
                        continue;
                    }

                    const range = document.createRange();
                    range.setStart(node, i);
                    range.setEnd(node, i + 1);
                    const box = range.getBoundingClientRect();
                    const metrics = canvas.measureText(char);
                    const top = Math.max(0, metrics.fontBoundingBoxAscent - metrics.actualBoundingBoxAscent);
                    const bottom = Math.max(0, metrics.fontBoundingBoxDescent - metrics.actualBoundingBoxDescent);

                    if (box.width > 0 && box.height > top + bottom) {
                        const previous = line[line.length - 1];

                        if (previous && box.left < previous.left - previous.width) {
                            lines.push(line);
                            line = [];
                        }

                        line.push(new DOMRect(box.left, box.top + top, box.width, box.height - top - bottom));
                    }
                }
            }

            if (line.length > 0) {
                lines.push(line);
            }

            return lines;
        };

        const ownText = (el: Element) => Array.from(el.childNodes).filter((child): child is Text => child.nodeType === Node.TEXT_NODE && Boolean(child.textContent?.trim()));

        const allText = (el: Element) => {
            const nodes: Text[] = [];
            const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);

            for (let node = walker.nextNode(); node; node = walker.nextNode()) {
                if (node.textContent?.trim() && node.parentElement && shown(node.parentElement)) {
                    nodes.push(node as Text);
                }
            }

            return nodes;
        };

        const angle = (el: Element) => {
            const [a = 1, b = 0] = (/matrix\(([^)]+)\)/.exec(getComputedStyle(el).transform)?.[1] ?? "1,0").split(",").map(Number);
            return Math.abs(Math.atan2(b, a) * 180 / Math.PI);
        };

        // Tilted text: a box turned by 1 to 30 degrees, with no fill of its own, holding text.
        const tilted = Array.from(root.querySelectorAll("*")).filter((el) => {
            const style = getComputedStyle(el);
            const turn = angle(el);
            const filled = alpha(style.backgroundColor) >= 0.3 || style.backgroundImage !== "none" || parseFloat(style.borderTopWidth) >= 2;
            return shown(el) && turn >= 1 && turn <= 30 && !filled && !el.parentElement?.closest("svg") && allText(el).length > 0;
        }).filter((el, _, list) => !list.some((other) => other !== el && other.contains(el)));

        // The headline's size: a tilted headline word is spaced as part of its stack, not as a sticker.
        const sizeOf = (nodes: Text[]) => Math.max(0, ...nodes.map((node) => parseFloat(getComputedStyle(node.parentElement ?? root).fontSize)));
        const biggest = sizeOf(allText(root));
        const inTilted = (el: Element) => tilted.some((item) => item.contains(el));

        for (const note of tilted) {
            const inks = letters(allText(note));

            if (inks.length === 0 || sizeOf(allText(note)) >= biggest * 0.9) {
                continue;
            }

            // Neighbors: other text, measured letter by letter, and solid boxes, images, and graphics.
            const neighbors: Array<{ el: Element; inks: DOMRect[][] }> = [];

            for (const el of Array.from(root.querySelectorAll("*"))) {
                if (note.contains(el) || !shown(el) || el.parentElement?.closest("svg")) {
                    continue;
                }

                const own = ownText(el);

                if (own.length > 0) {
                    neighbors.push({
                        el,
                        inks: letters(own)
                    });
                    continue;
                }

                if (el.contains(note)) {
                    continue;
                }

                const style = getComputedStyle(el);
                const painted = (el.getAttribute("data-ad-painted") ?? "").split(",").map(Number);
                const box = el instanceof HTMLImageElement && painted.length === 4 && painted.every(Number.isFinite)
                    ? new DOMRect(painted[0], painted[1], painted[2], painted[3])
                    : el.getBoundingClientRect();
                const area = box.width * box.height;
                const graphic = el instanceof HTMLImageElement || el instanceof HTMLCanvasElement || el.tagName === "svg";
                const filled = alpha(style.backgroundColor) >= 0.3 || style.backgroundImage !== "none" || parseFloat(style.borderTopWidth) >= 2;

                if (area >= 1500 && area <= boardArea * 0.6 && (graphic || filled)) {
                    neighbors.push({
                        el,
                        inks: [[box]]
                    });
                }
            }

            // Free space between the upper one's last line and the lower one's first line, at each x where
            // both have ink; the median keeps one descender from deciding it.
            const middle = (row: DOMRect[]) => row.reduce((sum, ink) => sum + ink.top + ink.height / 2, 0) / row.length;
            const gap = (uppers: DOMRect[][], lowers: DOMRect[][]) => {
                const upper = [...uppers].sort((a, b) => middle(b) - middle(a))[0] ?? [];
                const lower = [...lowers].sort((a, b) => middle(a) - middle(b))[0] ?? [];

                if (upper.length === 0 || lower.length === 0) {
                    return null;
                }

                const left = Math.max(Math.min(...upper.map((ink) => ink.left)), Math.min(...lower.map((ink) => ink.left)));
                const right = Math.min(Math.max(...upper.map((ink) => ink.right)), Math.max(...lower.map((ink) => ink.right)));
                const gaps: number[] = [];

                for (let x = left; x <= right; x += 3) {
                    const ups = upper.filter((ink) => ink.left <= x && ink.right >= x);
                    const downs = lower.filter((ink) => ink.left <= x && ink.right >= x);

                    if (ups.length > 0 && downs.length > 0) {
                        gaps.push(Math.min(...downs.map((ink) => ink.top)) - Math.max(...ups.map((ink) => ink.bottom)));
                    }
                }

                gaps.sort((a, b) => a - b);
                return gaps.length >= 5 ? gaps[Math.floor(gaps.length / 2)] ?? null : null;
            };

            const nearest = (side: "above" | "below") => neighbors
                .filter((item) => item.inks.length > 0)
                .map((item) => ({
                    el: item.el,
                    space: side === "above" ? gap(item.inks, inks) : gap(inks, item.inks)
                }))
                .filter((item): item is { el: Element; space: number } => item.space !== null && item.space > -4)
                .sort((a, b) => a.space - b.space)[0];

            const above = nearest("above");
            const below = nearest("below");

            // Two tilted words stacked together (HOJE over TEM LIVE) are one group; its rhythm is the column's job.
            if (above && below && !inTilted(above.el) && !inTilted(below.el)) {
                found.push({
                    label: label(note),
                    above: Math.round(above.space),
                    below: Math.round(below.space),
                    aboveName: label(above.el),
                    belowName: label(below.el)
                });
            }
        }

        return found;
    }

    /**
     * Tilted text is off when the smaller of its two gaps is under 75 percent of the larger and they
     * differ by 10 px or more. Gaps over 200 px are open space, not a sandwich, and are left out.
     *
     * @param gaps Measured tilted text
     * @returns Findings
     */
    export function findings(gaps: TiltedGap[]): AuditFinding[] {
        return gaps
            .filter((item) => {
                const small = Math.min(item.above, item.below);
                const large = Math.max(item.above, item.below);
                return large <= 200 && large - small >= 10 && small < large * 0.75;
            })
            .slice(0, 8)
            .map((item): AuditFinding => ({
                id: "tilted-gap",
                severity: "warn",
                message: `The tilted text ${item.label} has ${item.above}px of room above it (under ${item.aboveName}) and ${item.below}px below it (over ${item.belowName}). A tilted line reads as a sticker and needs even room on both sides: move it ${Math.round(Math.abs(item.below - item.above) / 2)}px ${item.above < item.below ? "down" : "up"}, or give it the same margin above as below.`
            }));
    }
}
