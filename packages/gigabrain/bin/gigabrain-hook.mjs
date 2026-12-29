#!/usr/bin/env node
/**
 * Command hook for Claude Code and Gemini CLI. It remembers what the user wrote
 * and what tools returned, then checks search queries before they run and, with
 * a judge configured, the final answer of a turn that searched and the terms of
 * a new message. It fails open: any internal error lets the agent go on.
 */
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { isSearch, logRefusal } from "../src/core.mjs";
import { loadJudge } from "../src/judge.mjs";
import { reviewAnswer, reviewQuery, reviewTerms } from "../src/review.mjs";

const PROMPT = ["UserPromptSubmit", "BeforeAgent"];
const BEFORE = ["PreToolUse", "BeforeTool"];
const AFTER = ["PostToolUse", "AfterTool"];
const END = ["Stop", "AfterAgent"];

/**
 * Tools whose result comes from the web, the only results the judge reads.
 */
const WEB = /search|fetch|browse|get_page/i;

try {
    const event = JSON.parse(fs.readFileSync(0, "utf8").replace(/^\uFEFF/, ""));
    const dir = path.join(process.env.GTI_HOME ?? path.join(os.homedir(), ".gti"), "gigabrain", "state");
    const file = path.join(dir, `${createHash("sha256").update(String(event.session_id)).digest("hex").slice(0, 32)}.jsonl`);
    const name = event.hook_event_name;

    if (PROMPT.includes(name)) {
        remember(file, "user", event.prompt);
        const note = await reviewTerms(String(event.prompt ?? ""), loadJudge());
        if (note) reply({ hookSpecificOutput: { hookEventName: name, additionalContext: note } });
    } else if (AFTER.includes(name)) {
        remember(file, WEB.test(event.tool_name ?? "") ? "web" : "tool", JSON.stringify(event.tool_response ?? ""));
    } else if (name === "SessionEnd") {
        fs.rmSync(file, { force: true });
    } else if (fs.existsSync(file)) {
        // Without any record of the session there is nothing to compare with.
        const records = fs.readFileSync(file, "utf8").split("\n").filter(Boolean).map((line) => JSON.parse(line));
        const of = (...kinds) => records.filter((record) => kinds.includes(record.kind)).map((record) => record.text);

        if (BEFORE.includes(name) && isSearch(event.tool_name, event.tool_input)) {
            const reason = await reviewQuery(event.tool_input.query, of("user"), of("web", "tool"), loadJudge());
            if (reason) {
                logRefusal(event.tool_input.query, reason);
                reply(name === "BeforeTool"
                    ? { decision: "deny", reason }
                    : { hookSpecificOutput: { hookEventName: name, permissionDecision: "deny", permissionDecisionReason: reason } });
            }
        } else if (END.includes(name) && !event.stop_hook_active) {
            // Only a turn that searched is checked, and only once.
            const turn = records.slice(records.findLastIndex((record) => record.kind === "user") + 1);
            const answer = event.last_assistant_message ?? event.prompt_response;
            if (answer && turn.some((record) => record.kind === "web")) {
                const reason = await reviewAnswer(answer, of("user"), of("web"), loadJudge());
                if (reason) {
                    logRefusal(reason);
                    reply({ decision: name === "Stop" ? "block" : "deny", reason });
                }
            }
        }
    }
} catch (error) {
    console.error("[gigabrain] %O", error);
}

/**
 * Sends a decision to the agent.
 *
 * @param {object} value Hook output
 */
function reply(value) {
    process.stdout.write(JSON.stringify(value));
}

/**
 * Adds a text to the record of a session.
 *
 * @param {string} file Record of the session
 * @param {"user" | "web" | "tool"} kind Where the text came from
 * @param {unknown} text Text the user wrote or a tool returned
 */
function remember(file, kind, text) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.appendFileSync(file, `${JSON.stringify({ kind, text: String(text ?? "") })}\n`);
}
