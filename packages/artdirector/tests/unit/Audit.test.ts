import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, describe, expect, it } from "vitest";

import { ArtworkAudit } from "../../src/audit";
import { Spacing } from "../../src/audit/Spacing";
import { VariantStatus, VisualDirection } from "../../src/core";
import { UnifiedRenderer } from "../../src/renderer";

const dir = mkdtempSync(join(tmpdir(), "ad-audit-"));
const renderer = new UnifiedRenderer();

afterAll(async () => {
    await renderer.close();
});

/**
 * Writes a 1080x1080 board with the given body and styles, then audits it.
 */
async function audit(name: string, css: string, body: string) {
    const file = join(dir, `${name}.html`);
    writeFileSync(file, `<!DOCTYPE html><html><head><style>
        @font-face { font-family: Test; src: local("Arial"); }
        body { margin: 0; }
        .artboard { position: relative; width: 1080px; height: 1080px; overflow: hidden; font-family: Arial, sans-serif; }
        ${css}
    </style></head><body><div class="artboard" data-artdirector-root data-width="1080" data-height="1080">${body}</div></body></html>`);
    const report = await ArtworkAudit.run(file, { width: 1080, height: 1080 }, renderer);
    return report.findings;
}

describe("audit: default house moves", () => {
    it("warns when a board stacks the moves that make every piece look alike", async () => {
        const findings = await audit("template", `
            .artboard { background: #0e0b0a; }
            .glow { position: absolute; inset: 0; background: radial-gradient(circle at 80% 20%, #6b2a14, transparent 60%); }
            .ghost { position: absolute; right: 60px; top: 0; font-size: 420px; color: transparent; -webkit-text-stroke: 2px rgba(255,255,255,.2); }
            .pill { position: absolute; left: 64px; top: 64px; height: 48px; padding: 0 24px; border-radius: 999px; background: #ff5a2a; line-height: 48px; }
            .kicker { position: absolute; left: 64px; top: 300px; font: 24px "Courier New", monospace; letter-spacing: .4em; color: #f4b; }
            .side { position: absolute; right: 30px; top: 500px; transform: rotate(90deg); font: 18px Arial; color: #888; }
            .meta { position: absolute; left: 64px; bottom: 80px; font-size: 28px; color: #fff; }
            .ticket { position: absolute; left: 64px; top: 640px; width: 380px; height: 180px; background: #f3efe6; box-shadow: 14px 14px 0 #ff5a2a; }
        `, `<div class="glow"></div><div class="ghost">27</div><div class="pill">LIVE DE VENDAS</div>
            <p class="kicker">VEM PRA</p><p class="side">FURZUÊ 2027</p><p class="meta">link fixado no chat · te vejo lá</p><div class="ticket"></div>`);

        const house = findings.find((item) => item.id === "house-style");
        expect(house?.severity).toBe("warn");
        expect(house?.message).toMatch(/letter-spaced monospace labels/);
        expect(house?.message).toMatch(/small vertical text along a side edge/);
        expect(house?.message).toMatch(/giant faded or outlined word/);
        expect(house?.message).toMatch(/hard offset shadow/);
        expect(house?.message).toMatch(/dot-separated/);
        expect(house?.message).toMatch(/near-black field with a radial glow/);
    });

    it("stays quiet on a board built around a hero image and plain type", async () => {
        const findings = await audit("clean", `
            .artboard { background: #ff3d8b; }
            .hero { position: absolute; right: 0; bottom: 0; width: 620px; height: 760px; background: #ffd23f; }
            h1 { position: absolute; left: 64px; top: 80px; margin: 0; font-size: 150px; color: #fff; }
        `, `<div class="hero"></div><h1>TEMOS<br>O HOTEL</h1>`);

        expect(findings.some((item) => item.id === "house-style")).toBe(false);
    });
});

describe("audit: text inside shapes", () => {
    const star = "polygon(50% 0%, 61% 35%, 98% 35%, 68% 57%, 79% 91%, 50% 70%, 21% 91%, 32% 57%, 2% 35%, 39% 35%)";

    it("fails when a clip-path starburst cuts its own text", async () => {
        const findings = await audit("clipped", `
            .burst { position: absolute; left: 700px; top: 700px; width: 280px; height: 280px; background: #ffe14d; clip-path: ${star};
                display: grid; place-items: center; font: 900 64px Arial; }
        `, `<div class="burst">É OFICIAL!</div>`);

        expect(findings.find((item) => item.id === "shape-clip")?.severity).toBe("error");
    });

    it("warns when text runs past an SVG starburst drawn behind it", async () => {
        const findings = await audit("spill", `
            .seal { position: absolute; left: 700px; top: 700px; width: 280px; height: 280px; }
            .seal svg { position: absolute; inset: 0; }
            .seal p { position: absolute; inset: 0; margin: 0; display: grid; place-items: center; font: 900 60px Arial; }
        `, `<div class="seal"><svg viewBox="0 0 100 100" width="280" height="280"><polygon fill="#ffe14d" points="50,0 61,35 98,35 68,57 79,91 50,70 21,91 32,57 2,35 39,35"/></svg><p>OFICIAL!</p></div>`);

        expect(findings.find((item) => item.id === "shape-spill")?.severity).toBe("warn");
    });

    it("accepts text that sits well inside its shape", async () => {
        const findings = await audit("fits", `
            .seal { position: absolute; left: 640px; top: 640px; width: 360px; height: 360px; border-radius: 50%; background: #ffe14d; clip-path: circle(50%);
                display: grid; place-items: center; font: 900 40px Arial; }
        `, `<div class="seal">É OFICIAL!</div>`);

        expect(findings.some((item) => item.id === "shape-clip" || item.id === "shape-spill")).toBe(false);
    });

    it("fails when a centered headline is wider than its box and runs out of the card behind it", async () => {
        const findings = await audit("voucher", `
            .artboard { background: #8a5cff; }
            .card { position: absolute; left: 48px; top: 48px; width: 984px; height: 984px; background: #fff8e6; border-radius: 30px; }
            .top { position: absolute; left: 64px; right: 64px; top: 120px; text-align: center; }
            h1 { margin: 0; font: 900 196px/.9 Arial; color: #ff3d8b; -webkit-text-stroke: 7px #2b1650; paint-order: stroke fill; }
        `, `<div class="card"></div><div class="top"><h1>VOUCHER</h1></div>`);

        expect(findings.find((item) => item.id === "text-overflow")?.message).toMatch(/past its right edge, so it is no longer centered/);
        expect(findings.find((item) => item.id === "panel-spill")?.message).toMatch(/past the right edge of div\.card/);
    });

    it("accepts a headline that fits its card, and does not take a stamp over a label for its card", async () => {
        const findings = await audit("voucher-fits", `
            .artboard { background: #8a5cff; }
            .card { position: absolute; left: 48px; top: 48px; width: 984px; height: 984px; background: #fff8e6; }
            .top { position: absolute; left: 64px; right: 64px; top: 120px; text-align: center; }
            h1 { margin: 0; font: 900 150px/.9 Arial; }
            .label { position: absolute; left: 370px; top: 600px; margin: 0; font: 40px Arial; }
            .stamp { position: absolute; left: 300px; top: 610px; width: 340px; height: 30px; background: #e0306f; }
        `, `<div class="card"></div><div class="top"><h1>VOUCHER</h1></div><p class="label">PATRONO</p><span class="stamp"></span>`);

        expect(findings.some((item) => item.id === "text-overflow" || item.id === "panel-spill")).toBe(false);
    });
});

describe("audit: overlaps and spacing", () => {
    // A 1x1 opaque PNG, stretched: the logo's painted area is its whole box.
    const dot = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";

    it("warns when a stamp covers the end of a vertical label", async () => {
        const findings = await audit("covered", `
            .ticket { position: absolute; left: 80px; top: 230px; width: 920px; height: 540px; background: #e0301f; }
            .stub { position: absolute; right: 0; top: 0; width: 200px; height: 100%; display: flex; align-items: center; justify-content: center; }
            .stub span { writing-mode: vertical-rl; transform: rotate(180deg); font: 700 60px Arial; color: #ffb43c; }
            .stamp { position: absolute; left: 520px; top: 660px; padding: 20px 40px; background: #ffb43c; font: 700 90px Arial; transform: rotate(-9deg); }
        `, `<div class="ticket"><div class="stub"><span>SEU LUGAR</span></div></div><div class="stamp">LIBERADO!</div>`);

        expect(findings.find((item) => item.id === "text-covered")?.message).toMatch(/SEU LUGAR.*div\.stamp/);
    });

    it("warns when a logo rests on a card's edge, and not when it clears it or overlaps it clearly", async () => {
        const card = ".card { position: absolute; left: 80px; top: 230px; width: 920px; height: 540px; background: #e0301f; }";
        const glued = await audit("glued", `${card} .logo { position: absolute; left: 340px; top: 110px; width: 400px; height: 126px; }`,
            `<img class="logo" src="${dot}" alt=""><div class="card"></div>`);
        const apart = await audit("apart", `${card} .logo { position: absolute; left: 340px; top: 60px; width: 400px; height: 126px; }`,
            `<img class="logo" src="${dot}" alt=""><div class="card"></div>`);
        const tucked = await audit("tucked", `${card} .logo { position: absolute; left: 340px; top: 160px; width: 400px; height: 126px; }`,
            `<img class="logo" src="${dot}" alt=""><div class="card"></div>`);

        expect(glued.find((item) => item.id === "near-touch")?.message).toMatch(/overlap by only 6px/);
        expect(apart.some((item) => item.id === "near-touch")).toBe(false);
        expect(tucked.some((item) => item.id === "near-touch")).toBe(false);
    });

    it("ignores the empty line box of a tightly stacked word", async () => {
        const findings = await audit("stacked", `
            .a, .b { position: absolute; left: 100px; margin: 0; font: 900 160px Arial; line-height: 1.4; }
            .a { top: 300px; } .b { top: 470px; }
        `, `<p class="a">HOJE</p><p class="b">LIVE</p>`);

        expect(findings.some((item) => item.id === "text-covered")).toBe(false);
    });

    it("warns when a badge pushes the column down and the last line sits on the bottom edge", async () => {
        const findings = await audit("lopsided", `
            .disc { position: absolute; right: 60px; top: 50px; width: 300px; height: 300px; border-radius: 50%; background: #cde; }
            .stack { position: absolute; left: 0; right: 0; top: 590px; text-align: center; }
            h1 { margin: 0; font: 900 200px Arial; line-height: 1; }
            p { margin: 40px 0 0; font: 700 44px Arial; }
            .pill { display: inline-block; margin-top: 30px; padding: 16px 40px; border: 4px solid #cf0; font: 700 40px Arial; }
        `, `<div class="disc"></div><div class="stack"><h1>LIVE!</h1><p>Ingressos, hotel e novidades!</p><span class="pill">AO VIVO</span></div>`);

        expect(findings.find((item) => item.id === "column-spacing")?.message).toMatch(/free at one end/);
    });

    it("warns when a small sparkle touches a flag, and ignores an icon inside a line of text", async () => {
        const sparkle = '<svg viewBox="0 0 24 24"><path d="M12 0C13 8 16 11 24 12 16 13 13 16 12 24 11 16 8 13 0 12 8 11 11 8 12 0z" fill="#ffd84a"/></svg>';
        const findings = await audit("sparkle", `
            .flag { position: absolute; left: 96px; top: 100px; width: 200px; height: 440px; background: #ff5fa2; }
            .st { position: absolute; left: 70px; top: 170px; width: 34px; height: 34px; }
            p { position: absolute; left: 300px; top: 900px; margin: 0; font: 700 40px Arial; }
            p svg { width: 44px; height: 44px; vertical-align: middle; }
        `, `<div class="flag"></div>${sparkle.replace("<svg", '<svg class="st"')}<p>valeu demais, matilha! ${sparkle}</p>`);

        const touching = findings.filter((item) => item.id === "near-touch").map((item) => item.message);
        expect(touching).toHaveLength(1);
        expect(touching[0]).toMatch(/div\.flag and svg\.st|svg\.st and div\.flag/);
    });

    it("warns when a logo's corner kisses the headline's corner", async () => {
        const findings = await audit("corner", `
            h1 { position: absolute; left: 160px; top: 230px; margin: 0; font: 900 140px Arial; line-height: 1; }
            .logo { position: absolute; left: 950px; top: 60px; width: 120px; height: 170px; }
        `, `<h1>HOJE TEM</h1><img class="logo" src="${dot}" alt="">`);

        expect(findings.find((item) => item.id === "near-touch")?.message).toMatch(/img\.logo.*h1|h1.*img\.logo/);
    });

    it("accepts a balanced column and a band that bleeds off the bottom", async () => {
        const findings = await audit("balanced", `
            .stack { position: absolute; left: 0; right: 0; top: 260px; text-align: center; }
            h1 { margin: 0; font: 900 200px Arial; line-height: 1; }
            p { margin: 40px 0 0; font: 700 44px Arial; }
            .band { position: absolute; left: 0; right: 0; bottom: 0; height: 160px; background: #222; }
        `, `<div class="stack"><h1>LIVE!</h1><p>Ingressos, hotel e novidades!</p></div><div class="band"></div>`);

        expect(findings.some((item) => item.id === "column-spacing")).toBe(false);
    });
});

describe("audit: tilted text and letter spacing", () => {
    const stack = (margin: string, gap: string) => `
        .stack { position: absolute; left: 0; right: 0; top: 560px; display: flex; flex-direction: column; align-items: center; gap: ${gap}; }
        .sub { max-width: 900px; text-align: center; font: 700 52px/1.15 Arial; }
        .note { margin-top: ${margin}; transform: rotate(-3deg); font: 700 42px/1.1 Arial; }
        .go { width: 440px; height: 96px; border-radius: 48px; background: #3c3; }
    `;
    const notes = `<div class="stack"><div class="sub">desconto de Black Friday: ainda tem vaga!<div class="note">válido só até amanhã,<br>06/12, às 23h59</div></div><div class="go"></div></div>`;

    it("warns when a tilted note has much less room above it than below", async () => {
        const findings = await audit("tilted-uneven", stack("0px", "40px"), notes);

        expect(findings.find((item) => item.id === "tilted-gap")?.message).toMatch(/div\.note:válido.* move it \d+px down/);
    });

    it("stays quiet when the tilted note has even room above and below", async () => {
        const findings = await audit("tilted-even", stack("12px", "22px"), notes);

        expect(findings.some((item) => item.id === "tilted-gap")).toBe(false);
    });

    it("leaves a stacked tilted headline to the column checks", async () => {
        const findings = await audit("tilted-headline", `
            .stack { position: absolute; left: 0; right: 0; top: 200px; display: flex; flex-direction: column; align-items: center; }
            .big { font: 900 150px/1 Arial; transform: rotate(-4deg); }
            .small { margin-top: 120px; font: 700 48px Arial; }
        `, `<div class="stack"><div class="big">HOJE</div><div class="big">TEM LIVE!</div><div class="small">às 20h</div></div>`);

        expect(findings.some((item) => item.id === "tilted-gap")).toBe(false);
    });

    it("warns when one pair of letters in a tracked code sits much closer than the rest", async () => {
        const findings = await audit("tracking", `
            .code { position: absolute; left: 80px; top: 400px; font: 700 96px Arial; letter-spacing: .12em; }
            .tight { letter-spacing: -.1em; }
        `, `<div class="code">FURZUL<span class="tight">I</span>VE26</div>`);

        expect(findings.find((item) => item.id === "letter-gap")?.message).toMatch(/"IV" are -?\d+px apart/);
    });

    it("judges letters by the ink at the same height, so diagonal pairs such as AV pass", async () => {
        const findings = await audit("tracking-even", `
            .code { position: absolute; left: 80px; top: 300px; font: 700 96px Arial; letter-spacing: .12em; }
            .word { position: absolute; left: 80px; top: 500px; font: 700 96px Arial; letter-spacing: .12em; }
        `, `<div class="code">FURZULIVE26</div><div class="word">PLAVATAR</div>`);

        expect(findings.some((item) => item.id === "letter-gap")).toBe(false);
    });
});

describe("audit: rhythm across the column and across sizes", () => {
    const blocks = `<div class="stack"><div class="b"></div><div class="b"></div><div class="b"></div><div class="b"></div><h1>CUPOM</h1></div>`;

    it("warns when the column is packed in the middle with wide free margins", async () => {
        const findings = await audit("crowded", `
            .stack { position: absolute; left: 0; right: 0; top: 40px; bottom: 40px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 22px; }
            .b { width: 600px; height: 100px; background: #3c3; }
            h1 { margin: 0; font: 900 96px/1 Arial; }
        `, blocks);

        expect(findings.find((item) => item.id === "column-crowded")?.message).toMatch(/gaps of 22, 22, 22, \d+px between its blocks/);
    });

    it("accepts the same column spread over the height", async () => {
        const findings = await audit("spread", `
            .stack { position: absolute; left: 0; right: 0; top: 90px; bottom: 90px; display: flex; flex-direction: column; align-items: center; justify-content: space-between; }
            .b { width: 600px; height: 100px; background: #3c3; }
            h1 { margin: 0; font: 900 96px/1 Arial; }
        `, blocks);

        expect(findings.some((item) => item.id === "column-crowded")).toBe(false);
    });

    const variant = (id: string, width: number, height: number) => ({
        id,
        title: id,
        direction: VisualDirection.EDITORIAL_TYPOGRAPHIC,
        status: VariantStatus.DRAFT,
        createdAt: "",
        htmlPath: "",
        width,
        height
    });
    const scan = (gaps: number[], headline: number) => ({
        board: null,
        column: {
            top: 100,
            bottom: 100,
            gaps,
            heights: [],
            first: "",
            last: ""
        },
        headline
    });

    it("finds the other sizes of a piece by their id ending", () => {
        const all = [variant("cupom", 1080, 1080), variant("cupom-feed", 1080, 1350), variant("cupom-story", 1080, 1920), variant("cupom-ext", 1080, 1080), variant("cupom-ext-feed", 1080, 1350)];

        expect(ArtworkAudit.sizesOf(all[1]!, all).map((item) => item.id)).toEqual(["cupom", "cupom-story"]);
        expect(ArtworkAudit.sizesOf(all[3]!, all).map((item) => item.id)).toEqual(["cupom-ext-feed"]);
    });

    it("warns when one size is much tighter than the others for its headline", () => {
        const findings = Spacing.acrossFormats([
            { id: "cupom", width: 1080, height: 1080, spacing: scan([22, 22, 22], 96) },
            { id: "cupom-feed", width: 1080, height: 1350, spacing: scan([44, 44, 44], 118) },
            { id: "cupom-story", width: 1080, height: 1920, spacing: scan([60, 60, 60], 150) }
        ]);

        expect(findings[0]?.id).toBe("format-rhythm");
        expect(findings[0]?.message).toMatch(/cupom \(1080x1080\): typical gap 22px under a 96px headline/);
    });

    it("accepts sizes whose gaps grow with their headlines", () => {
        expect(Spacing.acrossFormats([
            { id: "coupon", width: 1080, height: 1080, spacing: scan([34, 34], 96) },
            { id: "coupon-feed", width: 1080, height: 1350, spacing: scan([44, 44], 118) },
            { id: "coupon-story", width: 1080, height: 1920, spacing: scan([60, 60], 122) }
        ])).toEqual([]);
    });
});

describe("audit: vertical balance", () => {
    // The top half of this logo is transparent padding; only the bottom half paints.
    const padded = `data:image/svg+xml;base64,${Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200"><rect y="100" width="400" height="100" fill="#e0301f"/></svg>').toString("base64")}`;

    it("measures a padded logo by what it paints and warns when the whole piece sits low", async () => {
        const findings = await audit("low", `
            .logo { position: absolute; left: 340px; top: 30px; width: 400px; height: 200px; }
            .card { position: absolute; left: 80px; top: 280px; width: 920px; height: 760px; background: #e0301f; }
        `, `<img class="logo" src="${padded}" alt=""><div class="card"></div>`);

        expect(findings.find((item) => item.id === "vertical-balance")?.message).toMatch(/130px free above everything and 40px below/);
    });

    it("stays quiet when the composition is centered", async () => {
        const findings = await audit("centered", `
            .logo { position: absolute; left: 340px; top: -20px; width: 400px; height: 200px; }
            .card { position: absolute; left: 80px; top: 230px; width: 920px; height: 770px; background: #e0301f; }
        `, `<img class="logo" src="${padded}" alt=""><div class="card"></div>`);

        expect(findings.filter((item) => item.id === "vertical-balance").map((item) => item.message)).toEqual([]);
    });
});

describe("audit: content inside frames", () => {
    const ids = (findings: Array<{ id: string }>) => findings.map((item) => item.id).filter((id) => id.startsWith("frame-"));

    it("warns when a column runs into the outline that frames it", async () => {
        const findings = await audit("frame-flush", `
            .artboard { background: #3a1d7a; }
            .panel { position: absolute; box-sizing: border-box; left: 560px; top: 40px; width: 460px; height: 1000px; border: 6px solid rgba(255,255,255,.2); border-radius: 18px; }
            .col { position: absolute; left: 560px; right: 60px; top: 300px; color: #fff; font-size: 40px; }
        `, `<i class="panel"></i><div class="col"><p>Todas as vantagens do Patrono em dobro.</p><p>Vagas limitadas.</p></div>`);

        const frame = findings.find((item) => item.id === "frame-margin");
        expect(frame?.message).toMatch(/crosses the left edge by 6px/);
    });

    it("warns when a card nearly fills the outlined box around it and sits off center", async () => {
        const findings = await audit("frame-double", `
            .artboard { background: #3a1d7a; }
            .panel { position: absolute; box-sizing: border-box; left: 40px; top: 40px; width: 520px; height: 1000px; border: 6px solid rgba(255,255,255,.1); border-radius: 18px; }
            .card { position: absolute; box-sizing: border-box; left: 90px; top: 60px; width: 430px; height: 960px; background: #c6ff3d; border-radius: 44px; text-align: center; padding-top: 300px; font-size: 60px; }
        `, `<i class="panel"></i><div class="card"><p>SEM</p><p>R$ 2.400</p></div>`);

        expect(findings.map((item) => `${item.id}: ${item.message}`).join(" | ")).toContain("frame-in-frame");
        expect(findings.filter((item) => item.id === "frame-margin").map((item) => item.message).join(" | ")).toMatch(/44px free on the left and 34px on the right/);
    });

    it("measures the zones of a tilted drawn tag and warns when a line is crammed against its band's edge", async () => {
        const findings = await audit("frame-tag", `
            .artboard { background: #3a1d7a; }
            .tag { position: absolute; left: 260px; top: 30px; width: 560px; height: 1000px; transform: rotate(-3deg); text-align: center; }
            .tag svg { position: absolute; left: 0; top: 0; }
            .tag p { position: absolute; left: 30px; right: 30px; margin: 0; font: 700 40px/1 Arial; }
            .now { top: 200px; color: #fff; }
            .big { top: 420px; font-size: 120px !important; color: #1e1a5e; }
            .low { top: 640px; color: #1e1a5e; }
        `, `<div class="tag"><svg width="560" height="1000" viewBox="0 0 560 1000">
            <rect width="560" height="1000" rx="30" fill="#fff8ec"/><rect width="560" height="250" fill="#ff3d8b"/><rect y="880" width="560" height="120" fill="#1e1a5e"/>
            </svg><p class="now">AGORA DISPONÍVEL</p><p class="big">SEM</p><p class="low">dorme onde quiser</p></div>`);

        const messages = findings.filter((item) => item.id === "frame-margin").map((item) => item.message);
        expect(messages.some((message) => /rgb\(255, 61, 139\) rect zone/.test(message) && /pushed against the bottom edge/.test(message))).toBe(true);
    });

    it("stays quiet when a centered stack has even room in its frame and a disc sits behind a line", async () => {
        const findings = await audit("frame-even", `
            .artboard { background: #3a1d7a; }
            .panel { position: absolute; box-sizing: border-box; left: 140px; top: 140px; width: 800px; height: 800px; border: 6px solid rgba(255,255,255,.3); border-radius: 18px; }
            .plate { position: absolute; left: 470px; top: 470px; width: 140px; height: 140px; border-radius: 50%; background: #e2b23a; }
            .stack { position: absolute; left: 146px; right: 146px; top: 146px; height: 788px; display: flex; flex-direction: column; justify-content: center; gap: 40px; text-align: center; color: #fff; font: 700 60px/1 Arial; }
            .stack p { margin: 0; }
        `, `<i class="panel"></i><i class="plate"></i><div class="stack"><p>AGORA</p><p>DISPONÍVEL</p><p>furzue.com</p></div>`);

        expect(findings.filter((item) => item.id.startsWith("frame-")).map((item) => item.message)).toEqual([]);
        expect(findings.some((item) => item.id === "panel-spill")).toBe(false);
    });
});
