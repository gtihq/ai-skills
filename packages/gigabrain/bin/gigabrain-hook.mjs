#!/usr/bin/env node
/**
 * Command hook for Claude Code and Gemini CLI. Register it for the prompt, the
 * before-tool, the after-tool and the session-end events: it remembers what the
 * user wrote and what tools returned, and refuses a search with a number that
 * appears in neither. It fails open: any internal error lets the call run.
 */
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { isSearch, logRefusal, refusal } from "../src/core.mjs";

const PROMPT = ["UserPromptSubmit", "BeforeAgent"];
const BEFORE = ["PreToolUse", "BeforeTool"];
const AFTER = ["PostToolUse", "AfterTool"];

try {
    const event = JSON.parse(fs.readFileSync(0, "utf8").replace(/^\uFEFF/, ""));
    const dir = path.join(process.env.GTI_HOME ?? path.join(os.homedir(), ".gti"), "gigabrain", "state");
    const file = path.join(dir, `${createHash("sha256").update(String(event.session_id)).digest("hex").slice(0, 32)}.jsonl`);
    const name = event.hook_event_name;

    if (PROMPT.includes(name)) remember(file, event.prompt);
    else if (AFTER.includes(name)) remember(file, JSON.stringify(event.tool_response ?? ""));
    else if (name === "SessionEnd") fs.rmSync(file, { force: true });
    // Without any record of the session there is nothing to compare with, so the search runs.
    else if (BEFORE.includes(name) && isSearch(event.tool_name, event.tool_input) && fs.existsSync(file)) {
        const known = fs.readFileSync(file, "utf8").split("\n").filter(Boolean).map((line) => JSON.parse(line));
        const reason = refusal(event.tool_input.query, known);
        if (reason) {
            logRefusal(event.tool_input.query);
            process.stdout.write(JSON.stringify(name === "BeforeTool"
                ? { decision: "deny", reason }
                : { hookSpecificOutput: { hookEventName: name, permissionDecision: "deny", permissionDecisionReason: reason } }));
        }
    }
} catch (error) {
    console.error("[gigabrain] %O", error);
}

/**
 * Adds a text to the record of a session.
 *
 * @param {string} file Record of the session
 * @param {unknown} text Text the user wrote or a tool returned
 */
function remember(file, text) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.appendFileSync(file, `${JSON.stringify(text ?? "")}\n`);
}
