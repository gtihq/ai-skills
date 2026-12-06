import type { AuditFinding } from "./Audit";

/**
 * Free space along the main column, from the top edge down to the bottom edge.
 */
export interface ColumnSpacing {
    /** Free px above the first block in the column. */
    top: number;
    /** Free px below the last block in the column. */
    bottom: number;
    /** Gaps between consecutive blocks in the column, top to bottom. */
    gaps: number[];
    /** Heights of the blocks in the column, top to bottom, with blocks that overlap merged into one. */
    heights: number[];
    /** The first and last blocks, for the message. */
    first: string;
    last: string;
}

/**
 * Free space above and below everything on the board, and the column through the headline.
 */
export interface SpacingScan {
    /** Free px above the topmost content and below the lowest content; null when content bleeds off both. */
    board: { top: number; bottom: number } | null;
    column: ColumnSpacing | null;
    /** Font size of the biggest text on the board, in px; 0 when there is no text. */
    headline: number;
}

/**
 * One size of a piece, for comparing the spacing rhythm across sizes.
 */
export interface FormatRhythm {
    id: string;
    width: number;
    height: number;
    spacing: SpacingScan;
}

/**
 * Checks the main column's rhythm: the headline's column should not sit low with a big empty
 * space above it and its last line glued to the bottom edge, or the other way round.
 */
export namespace Spacing {
    /**
     * Runs inside the page. Must stay self-contained: Playwright serializes it.
     *
     * @returns Free space around the whole composition and along the column through the headline
     */
    export function scan(): SpacingScan {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        const board = root.getBoundingClientRect();
        const boardArea = board.width * board.height;

        const alpha = (color: string) => {
            const parts = (/rgba?\(([^)]+)\)/.exec(color)?.[1] ?? "").split(/[\s,/]+/).filter(Boolean).map(Number);
            return parts.length >= 4 ? parts[3] ?? 1 : parts.length === 3 ? 1 : 0;
        };

        const label = (el: Element) => {
            const text = (el.textContent ?? "").trim().slice(0, 24);
            const name = el.getAttribute("class")?.split(/\s+/)[0];
            return el.tagName.toLowerCase() + (name ? `.${name}` : "") + (text ? `:${text}` : "");
        };

        const blocks: Array<{ el: Element; box: DOMRect; size: number }> = [];

        for (const node of Array.from(root.querySelectorAll("*"))) {
            const style = getComputedStyle(node);

            if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) < 0.05 || node.closest("[data-bleed], [aria-hidden='true']")) {
                continue;
            }

            if (node instanceof SVGElement && node.parentElement?.closest("svg")) {
                continue;
            }

            const own = Array.from(node.childNodes).filter((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim());
            const size = parseFloat(style.fontSize);

            if (own.length > 0 && size >= 16) {
                const rects: DOMRect[] = [];

                for (const child of own) {
                    const range = document.createRange();
                    range.selectNodeContents(child);
                    rects.push(...Array.from(range.getClientRects()).filter((rect) => rect.width > 1 && rect.height > 1));
                }

                if (rects.length > 0) {
                    const top = Math.min(...rects.map((rect) => rect.top));
                    const bottom = Math.max(...rects.map((rect) => rect.bottom));
                    // Line boxes carry leading above and below the glyphs; trim part of it.
                    const trim = size * 0.12;
                    blocks.push({
                        el: node,
                        box: new DOMRect(Math.min(...rects.map((rect) => rect.left)), top + trim, Math.max(...rects.map((rect) => rect.right)) - Math.min(...rects.map((rect) => rect.left)), Math.max(1, bottom - top - trim * 2)),
                        size
                    });
                }

                continue;
            }

            // Images count by what they paint (measured by Painted.mark), not by their padded box.
            const painted = (node.getAttribute("data-ad-painted") ?? "").split(",").map(Number);
            const box = node instanceof HTMLImageElement && painted.length === 4 && painted.every(Number.isFinite)
                ? new DOMRect(painted[0], painted[1], painted[2], painted[3])
                : node.getBoundingClientRect();
            const area = box.width * box.height;
            const graphic = node instanceof HTMLImageElement || node instanceof HTMLCanvasElement || (node.tagName === "svg" && Math.min(box.width, box.height) >= 120);
            const filled = alpha(style.backgroundColor) >= 0.3 || style.backgroundImage !== "none" || parseFloat(style.borderTopWidth) >= 2;

            if (area >= 1500 && area <= boardArea * 0.9 && (graphic || filled)) {
                blocks.push({
                    el: node,
                    box,
                    size: 0
                });
            }
        }

        // A box inside another box (a label inside its pill) belongs to the outer one.
        const outer = blocks.filter((block) => !blocks.some((other) => other !== block
            && other.box.left <= block.box.left + 2 && other.box.right >= block.box.right - 2
            && other.box.top <= block.box.top + 2 && other.box.bottom >= block.box.bottom - 2
            && other.box.width * other.box.height > block.box.width * block.box.height));

        // The whole composition: free space above the topmost block and below the lowest one.
        // Blocks that touch or cross the top or bottom edge are backgrounds and bleeds; they do not count.
        // A wide band fixed to the top or bottom edge (a header or footer bar) becomes that edge.
        const touchesTop = (box: DOMRect) => box.top - board.top <= 4;
        const touchesBottom = (box: DOMRect) => board.bottom - box.bottom <= 4;
        const wide = (box: DOMRect) => box.width >= board.width * 0.5;
        const ceiling = Math.max(board.top, ...outer.filter((block) => touchesTop(block.box) && !touchesBottom(block.box) && wide(block.box)).map((block) => block.box.bottom));
        const floor = Math.min(board.bottom, ...outer.filter((block) => touchesBottom(block.box) && !touchesTop(block.box) && wide(block.box)).map((block) => block.box.top));
        const inside = outer.filter((block) => block.box.top - ceiling > 4 && floor - block.box.bottom > 4);
        const whole = inside.length > 0
            ? {
                top: Math.round(Math.min(...inside.map((block) => block.box.top - ceiling))),
                bottom: Math.round(Math.min(...inside.map((block) => floor - block.box.bottom)))
            }
            : null;

        // The column runs through the middle of the biggest text on the board, even when it sits inside a card.
        const headline = blocks.filter((block) => block.size > 0).sort((a, b) => b.size - a.size)[0];

        if (!headline) {
            return {
                board: whole,
                column: null,
                headline: 0
            };
        }

        const cx = headline.box.left + headline.box.width / 2;
        const column = outer
            .filter((block) => block.box.left <= cx && block.box.right >= cx)
            .sort((a, b) => a.box.top - b.box.top);

        // Merge blocks that overlap vertically, then measure the free space between them.
        const runs: Array<{ top: number; bottom: number; first: Element; last: Element }> = [];

        for (const block of column) {
            const run = runs[runs.length - 1];

            if (run && block.box.top <= run.bottom) {
                if (block.box.bottom > run.bottom) {
                    run.bottom = block.box.bottom;
                    run.last = block.el;
                }
            } else {
                runs.push({
                    top: block.box.top,
                    bottom: block.box.bottom,
                    first: block.el,
                    last: block.el
                });
            }
        }

        const first = runs[0];
        const last = runs[runs.length - 1];

        if (!first || !last || runs.length < 2) {
            return {
                board: whole,
                column: null,
                headline: headline.size
            };
        }

        return {
            board: whole,
            column: {
                top: Math.round(first.top - board.top),
                bottom: Math.round(board.bottom - last.bottom),
                gaps: runs.slice(1).map((run, index) => Math.round(run.top - (runs[index]?.bottom ?? run.top))),
                heights: runs.map((run) => Math.round(run.bottom - run.top)),
                first: label(first.first),
                last: label(last.last)
            },
            headline: headline.size
        };
    }

    /**
     * The column is off when one end has two and a half times the free space of the other, or when
     * an end is tighter than three quarters of the biggest gap inside the column.
     *
     * The whole composition is off center when the smaller of its top and bottom margins is under
     * 60 percent of the larger and they differ by 40 px or more.
     *
     * @param scan Free space around the composition and along the column
     * @returns Findings
     */
    export function findings(scan: SpacingScan): AuditFinding[] {
        const found: AuditFinding[] = [];
        const whole = scan.board;

        if (whole) {
            const small = Math.min(whole.top, whole.bottom);
            const large = Math.max(whole.top, whole.bottom);

            if (small < large * 0.6 && large - small >= 40) {
                found.push({
                    id: "vertical-balance",
                    severity: "warn",
                    message: `The composition sits off center vertically: ${whole.top}px free above everything and ${whole.bottom}px below. Move it ${Math.round((large - small) / 2)}px ${whole.top > whole.bottom ? "up" : "down"}, or tighten the gaps inside, so both margins match.`
                });
            }
        }

        return [...found, ...columnFindings(scan.column)];
    }

    /**
     * Compares the sizes of one piece (square, feed, story). Each size has its own layout, but the
     * gap between blocks should stay the same share of the headline size, or the set looks like three
     * different designs. Off when one size's share is more than 1.6 times another's.
     *
     * @param sizes The piece at each size, with its spacing scan
     * @returns Findings
     */
    export function acrossFormats(sizes: FormatRhythm[]): AuditFinding[] {
        const measured = sizes
            .filter((size) => (size.spacing.column?.gaps.length ?? 0) >= 2 && size.spacing.headline > 0)
            .map((size) => {
                const gaps = [...(size.spacing.column?.gaps ?? [])].sort((a, b) => a - b);
                const gap = gaps[Math.floor(gaps.length / 2)] ?? 0;
                return {
                    ...size,
                    gap,
                    share: gap / size.spacing.headline
                };
            })
            .filter((size) => size.gap > 0);

        if (measured.length < 2) {
            return [];
        }

        const tight = measured.reduce((a, b) => (b.share < a.share ? b : a));
        const loose = measured.reduce((a, b) => (b.share > a.share ? b : a));

        if (loose.share < tight.share * 1.6) {
            return [];
        }

        const target = measured.map((size) => size.share).sort((a, b) => a - b)[Math.floor(measured.length / 2)] ?? tight.share;
        const list = measured.map((size) => `${size.id} (${size.width}x${size.height}): typical gap ${size.gap}px under a ${size.spacing.headline}px headline`).join("; ");

        return [{
            id: "format-rhythm",
            severity: "warn",
            message: `The sizes of this piece do not share one spacing rhythm: ${list}. Keep the gap between blocks at about ${Math.round(target * 100)} percent of the headline size in every size, so ${tight.id} breathes like ${loose.id}; give a taller size its extra height through bigger type or a bigger hero, not wider gaps alone.`
        }];
    }

    /**
     * @param column Free space along the column, or null
     * @returns Findings
     */
    function columnFindings(column: ColumnSpacing | null): AuditFinding[] {
        if (!column) {
            return [];
        }

        // Packed in the middle: three or more inner gaps, each far smaller than the free space at both ends.
        const sorted = [...column.gaps].sort((a, b) => a - b);
        const typical = sorted[Math.floor(sorted.length / 2)] ?? 0;
        const edge = Math.min(column.top, column.bottom);

        const found: AuditFinding[] = [];

        if (column.gaps.length >= 3 && edge >= 80 && typical < edge / 3) {
            const even = Math.round((column.top + column.bottom + column.gaps.reduce((sum, gap) => sum + gap, 0)) / (column.gaps.length + 3));
            found.push({
                id: "column-crowded",
                severity: "warn",
                message: `The main column is packed in the middle: gaps of ${column.gaps.join(", ")}px between its blocks while ${column.top}px stays free above and ${column.bottom}px below. Spread the blocks over the height, with gaps of about ${even}px and the rest as the edge margins, or grow the type and the hero to fill it.`
            });
        }

        // An end at 4px or less is a block that bleeds off the edge on purpose; it has no margin to compare.
        const ends = [column.top, column.bottom].filter((end) => end > 4);
        const tight = Math.min(...ends);
        const loose = Math.max(...ends);
        const widest = Math.max(0, ...column.gaps);
        const lopsided = ends.length === 2 && loose / tight >= 2.5 && loose - tight >= 120;
        const cramped = ends.length > 0 && tight < 96 && tight < widest * 0.75;

        if (!lopsided && !cramped) {
            return found;
        }

        const tightEnd = column.top === tight ? `above ${column.first}` : `below ${column.last}`;
        const reasons = [
            lopsided ? `${loose}px free at one end of the main column and ${tight}px at the other` : "",
            cramped ? `${tight}px ${tightEnd}, less than the ${widest}px gap inside the column` : ""
        ].filter(Boolean);

        return [...found, {
            id: "column-spacing",
            severity: "warn",
            message: `Uneven spacing in the main column: ${reasons.join("; ")} (gaps top to bottom: ${[column.top, ...column.gaps, column.bottom].join(", ")}px). Balance the ends, keep the edge margin at least as large as the biggest gap inside, and move what pushes the column (a badge, a disc) beside it or into the flow.`
        }];
    }
}
