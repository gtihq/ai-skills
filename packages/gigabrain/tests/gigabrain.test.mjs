import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, it } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { isSearch, refusal } from "../src/core.mjs";
import { apply } from "../src/install.mjs";
import { reviewAnswer, reviewQuery, reviewTerms } from "../src/review.mjs";

const root = fs.mkdtempSync(path.join(os.tmpdir(), "gigabrain-test-"));
process.env.GTI_HOME = path.join(root, "gti");
after(() => fs.rmSync(root, { recursive: true, force: true }));

describe("refusal", () => {
    it("refuses a number nobody gave", () => {
        assert.match(refusal("dentist up to 150", ["find me a cheap dentist"]), /150/);
    });

    it("accepts the user's numbers in any form, and today's year", () => {
        assert.equal(refusal(`bike 4000 ${new Date().getFullYear()}`, ["uma moto de até 4 mil"]), null);
    });

    it("does not take a refused number from the refusal itself", () => {
        const first = refusal("postgres 17", ["latest postgres"]);
        assert.ok(refusal("postgres 17", ["latest postgres", JSON.stringify({ error: first })]));
    });

    it("leaves other tools alone", () => {
        assert.equal(isSearch("ToolSearch", { query: "x" }), false);
        assert.equal(isSearch("WebSearch", { query: "x" }), true);
    });
});

describe("review", () => {
    const judge = (reply) => async () => reply;

    it("refuses a name nobody gave, and ignores one the judge made up", async () => {
        assert.match(await reviewQuery("gym Smart Fit", ["cheap gym"], [], judge({ unsupported: ["Smart Fit"] })), /Smart Fit/);
        assert.equal(await reviewQuery("cheap gym", ["cheap gym"], [], judge({ unsupported: ["Bluefit"] })), null);
    });

    it("sends back a link and a fact with no source", async () => {
        const reason = await reviewAnswer("Open at 9h, see https://x.example.", ["hours?"], ["no hours listed"], judge({ unsupported: ["9h"] }));
        assert.match(reason, /9h/);
        assert.match(reason, /x\.example/);
        assert.equal(await reviewAnswer("See https://www.shop.com.br/.", ["shop?"], ["site: shop.com.br"], judge({ unsupported: [] })), null);
        assert.equal(await reviewAnswer("It costs 180.", ["price?"], ["price 180"], judge({ unsupported: [] })), null);
    });

    it("asks for a search only for terms the message holds, and stays quiet without a judge", async () => {
        assert.match(await reviewTerms("what is a larper?", judge({ terms: ["larper"] })), /larper/);
        assert.equal(await reviewTerms("hello", judge({ terms: ["larper"] })), null);
        assert.equal(await reviewTerms("larper", null), null);
    });
});

describe("hook", () => {
    const hook = fileURLToPath(new URL("../bin/gigabrain-hook.mjs", import.meta.url));
    const call = (event) => spawnSync(process.execPath, [hook], { input: JSON.stringify(event), encoding: "utf8", env: process.env }).stdout;
    const search = { session_id: "s", hook_event_name: "PreToolUse", tool_name: "WebSearch", tool_input: { query: "consulta 180" } };

    it("lets a search run when it never saw the session", () => {
        assert.equal(call(search), "");
    });

    it("denies until a result shows the number", () => {
        call({ session_id: "s", hook_event_name: "UserPromptSubmit", prompt: "consulta barata" });
        assert.match(call(search), /"permissionDecision":"deny"/);
        call({ session_id: "s", hook_event_name: "PostToolUse", tool_response: "price 180" });
        assert.equal(call(search), "");
    });
});

describe("install", () => {
    const dest = path.join(root, "project");
    const file = path.join(dest, ".claude", "settings.local.json");

    it("merges into existing settings and removes only its own entries", () => {
        const other = { matcher: "Bash", hooks: [{ type: "command", command: "other" }] };
        fs.mkdirSync(path.dirname(file), { recursive: true });
        fs.writeFileSync(file, JSON.stringify({ model: "x", hooks: { PreToolUse: [other] } }));

        apply("install", "claude", { dest });
        assert.equal(apply("status", "claude", { dest }).installed, true);
        assert.equal(apply("install", "claude", { dest }).changed, false);

        apply("uninstall", "claude", { dest });
        assert.deepEqual(JSON.parse(fs.readFileSync(file, "utf8")), { model: "x", hooks: { PreToolUse: [other] } });
    });

    it("writes nothing on a dry run", () => {
        const empty = path.join(root, "empty");
        assert.equal(apply("install", "opencode", { dest: empty, dryRun: true }).changed, true);
        assert.equal(fs.existsSync(empty), false);
    });

    it("writes a Kilo plugin that loads", async () => {
        const { file: plugin } = apply("install", "kilo", { dest });
        const loaded = await import(pathToFileURL(plugin).href);
        assert.equal(typeof loaded.Gigabrain, "function");
    });

    it("rejects an unknown agent", () => {
        assert.throws(() => apply("install", "nope"), /Unknown agent/);
    });
});
