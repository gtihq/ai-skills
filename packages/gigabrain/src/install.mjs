/**
 * Writes, reads and removes the hook or plugin entry of each agent.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const PACKAGE = fileURLToPath(new URL("..", import.meta.url));

/**
 * Events each command-hook agent needs, with the matcher of the check itself.
 */
const HOOKS = {
    claude: {
        file: [".claude", "settings.json"],
        // The hook command holds a machine path, so a project install stays out of git.
        projectFile: [".claude", "settings.local.json"],
        events: { UserPromptSubmit: null, PreToolUse: "WebSearch|mcp__.*search.*", PostToolUse: null, Stop: null, SessionEnd: null }
    },
    gemini: {
        file: [".gemini", "settings.json"],
        events: { BeforeAgent: null, BeforeTool: null, AfterTool: null, AfterAgent: null, SessionEnd: null }
    }
};

/**
 * Plugin file of each plugin agent, per scope.
 */
const PLUGINS = {
    opencode: { entry: "opencode.js", project: [".opencode", "plugins"], user: [".config", "opencode", "plugins"] },
    cline: { entry: "cline.js", project: [".cline", "plugins"], user: [".cline", "plugins"] },
    kilo: { entry: "kilo.js", export: "Gigabrain", project: [".kilo", "plugin"], user: [".config", "kilo", "plugin"] }
};

export const AGENTS = [...Object.keys(HOOKS), ...Object.keys(PLUGINS)];

/**
 * Folder of the shared copy, so that agent configs do not depend on where the
 * repository was cloned.
 *
 * @returns {string} Absolute folder
 */
export function sharedRoot() {
    return path.join(process.env.GTI_HOME ?? path.join(os.homedir(), ".gti"), "gigabrain", "tools");
}

/**
 * Installs, removes or reports the guard for one agent.
 *
 * @param {"install" | "uninstall" | "status"} action What to do
 * @param {string} agent One of {@link AGENTS}
 * @param {{ scope?: "project" | "user", dest?: string, home?: string, dryRun?: boolean }} [options] Where and whether to write
 * @returns {{ agent: string, file: string, installed: boolean, changed: boolean }} State after the action, or the state it would leave with `dryRun`
 * @throws {Error} When the agent is unknown or its settings file is not valid JSON
 */
export function apply(action, agent, options = {}) {
    if (!AGENTS.includes(agent)) throw new Error(`Unknown agent "${agent}". Supported: ${AGENTS.join(", ")}.`);
    const scope = options.scope ?? "project";
    const base = scope === "user" ? (options.home ?? os.homedir()) : path.resolve(options.dest ?? process.cwd());
    if (action === "install" && !options.dryRun) copyPackage();
    return HOOKS[agent] ? applyHook(action, agent, base, scope, options) : applyPlugin(action, agent, base, scope, options);
}

/**
 * Refreshes the shared copy.
 */
function copyPackage() {
    for (const folder of ["bin", "src", "plugins"]) {
        fs.cpSync(path.join(PACKAGE, folder), path.join(sharedRoot(), folder), { recursive: true });
    }
    fs.copyFileSync(path.join(PACKAGE, "package.json"), path.join(sharedRoot(), "package.json"));
}

/**
 * Merges or removes the command hook in a settings file, keeping every other entry.
 *
 * @returns {{ agent: string, file: string, installed: boolean, changed: boolean }} See {@link apply}
 */
function applyHook(action, agent, base, scope, options) {
    const { file: userFile, projectFile = userFile, events } = HOOKS[agent];
    const file = path.join(base, ...(scope === "user" ? userFile : projectFile));
    const before = fs.existsSync(file) ? fs.readFileSync(file, "utf8").replace(/^\uFEFF/, "") : "";
    const settings = before.trim() ? JSON.parse(before) : {};
    const ours = (group) => group.hooks?.some((hook) => hook.command?.includes("gigabrain-hook.mjs"));
    const present = Object.keys(events).every((event) => settings.hooks?.[event]?.some(ours));
    if (action === "status") return { agent, file, installed: present, changed: false };

    const command = `node "${path.join(sharedRoot(), "bin", "gigabrain-hook.mjs").replaceAll("\\", "/")}"`;
    const hooks = { ...settings.hooks };
    for (const [event, matcher] of Object.entries(events)) {
        const others = (hooks[event] ?? []).filter((group) => !ours(group));
        const entry = { ...(matcher && { matcher }), hooks: [{ type: "command", command }] };
        const next = action === "install" ? [...others, entry] : others;
        if (next.length) hooks[event] = next;
        else delete hooks[event];
    }
    const next = { ...settings, hooks };
    if (!Object.keys(hooks).length) delete next.hooks;
    const changed = JSON.stringify(next) !== JSON.stringify(settings);
    if (changed && !options.dryRun) write(file, `${JSON.stringify(next, null, 4)}\n`, before);
    return { agent, file, installed: action === "install", changed };
}

/**
 * Writes or removes the one-line plugin file of a plugin agent.
 *
 * @returns {{ agent: string, file: string, installed: boolean, changed: boolean }} See {@link apply}
 */
function applyPlugin(action, agent, base, scope, options) {
    const plugin = PLUGINS[agent];
    const file = path.join(base, ...plugin[scope], "gigabrain.js");
    const exists = fs.existsSync(file);
    if (action === "status") return { agent, file, installed: exists, changed: false };

    if (action === "uninstall") {
        if (exists && !options.dryRun) fs.rmSync(file);
        return { agent, file, installed: false, changed: exists };
    }
    const text = `export { ${plugin.export ?? "default"} } from ${JSON.stringify(pathToFileURL(path.join(sharedRoot(), "plugins", plugin.entry)).href)};\n`;
    const before = exists ? fs.readFileSync(file, "utf8") : "";
    const changed = before !== text;
    if (changed && !options.dryRun) write(file, text, before);
    return { agent, file, installed: true, changed };
}

/**
 * Writes a file, keeping a timestamped copy of what it replaces.
 *
 * @param {string} file Target
 * @param {string} text New content
 * @param {string} before Previous content, empty when the file is new
 */
function write(file, text, before) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    if (before) fs.writeFileSync(`${file}.gigabrain-backup-${Date.now()}`, before);
    fs.writeFileSync(file, text);
}
