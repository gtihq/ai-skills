#!/usr/bin/env node
/**
 * Command line of the installer: `install`, `uninstall`, `status` and `test`.
 */
import { parseArgs } from "node:util";
import fs from "node:fs";
import path from "node:path";
import { refusal } from "../src/core.mjs";
import { AGENTS, apply } from "../src/install.mjs";
import { configFile, loadJudge } from "../src/judge.mjs";

const USAGE = `Usage:
  gigabrain install|uninstall --agent <${AGENTS.join("|")}|all> [--scope project|user] [--dest <dir>] [--dry-run]
  gigabrain status [--agent <ids>] [--scope project|user] [--dest <dir>]
  gigabrain test "<query>" [--said "<what the user wrote>"]
  gigabrain judge --model <id>[,<fallback id>] (--opencode <provider> | --url <baseURL> --key-env <name>)
  gigabrain judge [--off]`;

const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
        agent: { type: "string", default: "all" },
        scope: { type: "string", default: "project" },
        dest: { type: "string" },
        said: { type: "string", default: "" },
        model: { type: "string" },
        opencode: { type: "string" },
        url: { type: "string" },
        "key-env": { type: "string" },
        off: { type: "boolean", default: false },
        "dry-run": { type: "boolean", default: false }
    }
});
const [command, query] = positionals;

if (command === "test" && query) {
    console.log(refusal(query, [values.said]) ?? "allowed");
} else if (command === "judge") {
    const file = configFile();
    if (values.off) fs.rmSync(file, { force: true });
    else if (values.model) {
        const model = values.model.split(",");
        const judge = values.opencode
            ? { opencodeProvider: values.opencode, model }
            : { baseURL: values.url, apiKeyEnv: values["key-env"], model };
        fs.mkdirSync(path.dirname(file), { recursive: true });
        fs.writeFileSync(file, `${JSON.stringify({ judge }, null, 4)}\n`);
    }
    console.log(loadJudge() ? `judge on  ${file}` : "judge off");
} else if (["install", "uninstall", "status"].includes(command) && ["project", "user"].includes(values.scope)) {
    for (const agent of values.agent === "all" ? AGENTS : values.agent.split(",")) {
        const result = apply(command, agent, { scope: values.scope, dest: values.dest, dryRun: values["dry-run"] });
        const state = result.installed ? "installed" : "not installed";
        console.log(`${result.agent.padEnd(9)} ${values["dry-run"] && result.changed ? "would change" : state}  ${result.file}`);
    }
} else {
    console.error(USAGE);
    process.exitCode = 1;
}
