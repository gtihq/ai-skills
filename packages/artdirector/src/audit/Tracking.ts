import type { AuditFinding } from "./Audit";

/**
 * A pair of letters in tracked display text that sits much closer than the rest.
 */
export interface TightPair {
    label: string;
    pair: string;
    /** Free px between the two letters' ink where they come closest at the same height. */
    gap: number;
    /** Typical free px between letters in the same text. */
    typical: number;
}

/**
 * Checks letter-spaced display text (a code, a tracked headline): every pair of letters should
 * show about the same white space. Some fonts draw a letter with almost no side room, such as an
 * I next to a V, so one pair closes up while the rest stay open.
 */
export namespace Tracking {
    /**
     * Runs inside the page. Must stay self-contained: Playwright serializes it.
     *
     * @returns Letter pairs much tighter than the rest of their text
     */
    export function scan(): TightPair[] {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        const found: TightPair[] = [];
        const cache = new Map<string, Array<[number, number] | null>>();

        // Each glyph's ink, row by row: the left and right edge of its ink at every pixel row, measured
        // from its pen position, with the baseline at a fixed row so two glyphs line up.
        const profile = (char: string, font: string, size: number) => {
            const key = `${font}|${char}`;
            const cached = cache.get(key);

            if (cached) {
                return cached;
            }

            const canvas = document.createElement("canvas");
            canvas.width = Math.ceil(size * 2);
            canvas.height = Math.ceil(size * 1.6);
            const context = canvas.getContext("2d", { willReadFrequently: true });
            const rows: Array<[number, number] | null> = [];

            if (context) {
                context.font = font;
                context.fillText(char, size * 0.5, size * 1.2);
                const data = context.getImageData(0, 0, canvas.width, canvas.height).data;

                for (let y = 0; y < canvas.height; y += 1) {
                    let left = -1;
                    let right = -1;

                    for (let x = 0; x < canvas.width; x += 1) {
                        if ((data[(y * canvas.width + x) * 4 + 3] ?? 0) > 64) {
                            left = left < 0 ? x : left;
                            right = x + 1;
                        }
                    }

                    rows.push(left < 0 ? null : [left - size * 0.5, right - size * 0.5]);
                }
            }

            cache.set(key, rows);
            return rows;
        };

        for (const el of Array.from(root.querySelectorAll("*"))) {
            const style = getComputedStyle(el);
            const size = parseFloat(style.fontSize);
            const tracking = (parseFloat(style.letterSpacing) || 0) / size;
            const ownText = Array.from(el.childNodes).some((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim());

            // Only tracked display text: untracked type is spaced by the font's own kerning. An inline
            // span inside a line belongs to that line, which reads its letters.
            if (!ownText || size < 32 || tracking < 0.03 || style.display === "none" || style.visibility === "hidden"
                || el.closest("[data-bleed], [aria-hidden='true']")
                || (style.display.startsWith("inline") && el.parentElement && Array.from(el.parentElement.childNodes).some((child) => child.nodeType === Node.TEXT_NODE && child.textContent?.trim()))) {
                continue;
            }

            const pairs: Array<{ pair: string; gap: number }> = [];
            const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
            let previous: { char: string; left: number; top: number; rows: Array<[number, number] | null> } | null = null;

            for (let node = walker.nextNode(); node; node = walker.nextNode()) {
                const parent = node.parentElement;

                if (!parent || (parent !== el && !getComputedStyle(parent).display.startsWith("inline"))) {
                    previous = null;
                    continue;
                }

                const font = getComputedStyle(parent).font;
                const text = node.textContent ?? "";

                for (let i = 0; i < text.length; i += 1) {
                    const char = text[i] ?? "";

                    // Letters and digits only; punctuation and spaces have their own spacing.
                    if (!/[\p{L}\p{N}]/u.test(char)) {
                        previous = null;
                        continue;
                    }

                    const range = document.createRange();
                    range.setStart(node, i);
                    range.setEnd(node, i + 1);
                    const box = range.getBoundingClientRect();
                    const rows = profile(char, font, size);

                    // The closest the two glyphs come at the same height; a pair across a line break is not a pair.
                    if (previous && Math.abs(box.top - previous.top) < size * 0.5) {
                        let gap = Infinity;

                        rows.forEach((row, y) => {
                            const before = previous?.rows[y];

                            if (row && before && previous) {
                                gap = Math.min(gap, box.left + row[0] - (previous.left + before[1]));
                            }
                        });

                        if (Number.isFinite(gap)) {
                            pairs.push({
                                pair: previous.char + char,
                                gap
                            });
                        }
                    }

                    previous = {
                        char,
                        left: box.left,
                        top: box.top,
                        rows
                    };
                }
            }

            if (pairs.length < 4) {
                continue;
            }

            const sorted = pairs.map((item) => item.gap).sort((a, b) => a - b);
            const typical = sorted[Math.floor(sorted.length / 2)] ?? 0;

            for (const item of pairs) {
                if (item.gap < typical * 0.5 && typical - item.gap >= Math.max(4, size * 0.05)) {
                    const text = (el.textContent ?? "").trim().slice(0, 24);
                    const name = el.getAttribute("class")?.split(/\s+/)[0];
                    found.push({
                        label: el.tagName.toLowerCase() + (name ? `.${name}` : "") + (text ? `:${text}` : ""),
                        pair: item.pair,
                        gap: Math.round(item.gap),
                        typical: Math.round(typical)
                    });
                }
            }
        }

        return found;
    }

    /**
     * @param pairs Tight letter pairs
     * @returns Findings
     */
    export function findings(pairs: TightPair[]): AuditFinding[] {
        return pairs.slice(0, 8).map((item): AuditFinding => ({
            id: "letter-gap",
            severity: "warn",
            message: `In ${item.label}, the letters "${item.pair}" are ${item.gap}px apart while the other letters are about ${item.typical}px apart, so they look stuck together. Wrap the second letter in a span with margin-left: ${item.typical - item.gap}px, or pick a font whose letters keep even room at this tracking.`
        }));
    }
}
