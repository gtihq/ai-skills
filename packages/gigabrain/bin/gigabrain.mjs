#!/usr/bin/env node
/**
 * Command line of the installer: `install`, `uninstall`, `status` and `test`.
 */
import { parseArgs } from "node:util";
import { refusal } from "../src/core.mjs";
import { AGENTS, apply } from "../src/install.mjs";

const USAGE = `Usage:
  gigabrain install|uninstall --agent <${AGENTS.join("|")}|all> [--scope project|user] [--dest <dir>] [--dry-run]
  gigabrain status [--agent <ids>] [--scope project|user] [--dest <dir>]
  gigabrain test "<query>" [--said "<what the user wrote>"]`;

const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
        agent: { type: "string", default: "all" },
        scope: { type: "string", default: "project" },
        dest: { type: "string" },
        said: { type: "string", default: "" },
        "dry-run": { type: "boolean", default: false }
    }
});
const [command, query] = positionals;

if (command === "test" && query) {
    console.log(refusal(query, [values.said]) ?? "allowed");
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
