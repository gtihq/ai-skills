import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, describe, it } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { isSearch, refusal } from "../src/core.mjs";
import { apply } from "../src/install.mjs";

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
