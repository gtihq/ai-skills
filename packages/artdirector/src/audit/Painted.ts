/**
 * Measures what images actually paint. A logo PNG often carries transparent padding, so its box
 * reaches far past the drawing; layout checks must measure the drawing.
 */
export namespace Painted {
    /** Attribute that holds an image's painted box in page pixels: `left,top,width,height`. */
    export const Attribute = "data-ad-painted";

    /**
     * Runs inside the page before the layout checks. Must stay self-contained: Playwright serializes it.
     * Writes each image's opaque-pixel box, turned by the image's own transform, into the attribute.
     *
     * @param attribute Attribute to write
     * @returns Number of images measured
     */
    export async function mark(attribute: string): Promise<number> {
        const root = document.querySelector("[data-artdirector-root], .artboard") ?? document.body;
        let measured = 0;

        for (const img of Array.from(root.querySelectorAll("img"))) {
            const box = img.getBoundingClientRect();

            try {
                await img.decode();
                const canvas = document.createElement("canvas");
                canvas.width = Math.max(1, img.offsetWidth || Math.round(box.width));
                canvas.height = Math.max(1, img.offsetHeight || Math.round(box.height));
                const context = canvas.getContext("2d");

                if (!context) {
                    continue;
                }

                context.drawImage(img, 0, 0, canvas.width, canvas.height);
                const data = context.getImageData(0, 0, canvas.width, canvas.height).data;
                let left = canvas.width;
                let top = canvas.height;
                let right = -1;
                let bottom = -1;

                for (let y = 0; y < canvas.height; y += 1) {
                    for (let x = 0; x < canvas.width; x += 1) {
                        if ((data[(y * canvas.width + x) * 4 + 3] ?? 0) > 24) {
                            left = Math.min(left, x);
                            top = Math.min(top, y);
                            right = Math.max(right, x);
                            bottom = Math.max(bottom, y);
                        }
                    }
                }

                if (right < 0) {
                    continue;
                }

                // Turn the opaque box by the image's transform, around its center.
                const [a = 1, b = 0, c = 0, d = 1] = (/matrix\(([^)]+)\)/.exec(getComputedStyle(img).transform)?.[1] ?? "1,0,0,1").split(",").map(Number);
                const cx = box.left + box.width / 2;
                const cy = box.top + box.height / 2;
                const corners = [[left, top], [right + 1, top], [left, bottom + 1], [right + 1, bottom + 1]].map(([x = 0, y = 0]) => {
                    const lx = x - canvas.width / 2;
                    const ly = y - canvas.height / 2;
                    return [cx + a * lx + c * ly, cy + b * lx + d * ly];
                });
                const xs = corners.map((point) => point[0] ?? 0);
                const ys = corners.map((point) => point[1] ?? 0);
                img.setAttribute(attribute, [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)].map((value) => value.toFixed(1)).join(","));
                measured += 1;
            } catch {
                // A cross-origin image cannot be read; the checks fall back to its box.
            }
        }

        return measured;
    }
}
