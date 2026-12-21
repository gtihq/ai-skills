import { copyFileSync, cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

import { makeContext } from "./log.mjs";
import { hookCommand, pluginShim } from "./resolve.mjs";

export { hookCommand, pluginShim } from "./resolve.mjs";

/** Absolute path of this package, used to fill the shared install. */
export const PACKAGE_ROOT = fileURLToPath(new URL("..", import.meta.url));

/** Marker used to detect an already installed entry and to remove only our own entries. */
export const MARKER = "leakguard-hook.mjs";

/** Entries copied into the shared install. Runtime code only; tests and docs stay in the repo. */
export const SHARED_ENTRIES = ["bin", "src", "plugins", "package.json"];

/**
 * Agents that expose a command hook with a config file we can merge.
 * Project and user functions return the config file path for that scope.
 */
export const COMMAND_AGENTS = [
    {
        id: "claude",
        shape: "nested",
        event: "PreToolUse",
        project: (root) => join(root, ".claude", "settings.json"),
        user: (home) => join(home, ".claude", "settings.json")
    },
    {
        id: "codex",
        shape: "nested",
        event: "PreToolUse",
        project: (root) => join(root, ".codex", "hooks.json"),
        user: (home) => join(home, ".codex", "hooks.json")
    },
    {
        id: "cursor",
        shape: "cursor",
        event: "preToolUse",
        project: (root) => join(root, ".cursor", "hooks.json"),
        user: (home) => join(home, ".cursor", "hooks.json")
    },
    {
        id: "antigravity",
        shape: "flat",
        event: "PreToolUse",
        project: (root) => join(root, ".agents", "hooks.json"),
        user: (home) => join(home, ".gemini", "config", "hooks.json")
    },
    {
        id: "copilot",
        shape: "copilot",
        event: "preToolUse",
        project: (root) => join(root, ".github", "hooks", "leakguard.json"),
        user: (home) => join(home, ".copilot", "hooks", "leakguard.json")
    },
    {
        id: "kiro",
        shape: "kiro",
        event: "preToolUse",
        project: (root) => join(root, ".kiro", "hooks", "leakguard.json"),
        user: (home) => join(home, ".kiro", "hooks", "leakguard.json")
    }
];

/** Agents whose plugin is installed as a small shim that re-exports the package plugin. */
export const PLUGIN_INSTALL_AGENTS = [
    {
        id: "opencode",
        project: (root) => join(root, ".opencode", "plugins", "leakguard.mjs"),
        user: (home) => join(home, ".config", "opencode", "plugins", "leakguard.mjs")
    },
    {
        id: "kilo",
        project: (root) => join(root, ".kilo", "plugin", "leakguard.mjs"),
        user: (home) => join(home, ".config", "kilo", "plugin", "leakguard.mjs")
    }
];

/** Agents with no documented file based hook, reported as printed instructions. */
export const INSTRUCTION_AGENTS = [
    { id: "cline", note: "no command hook; register plugins/cline/leakguard.mjs in the session config" },
    { id: "muse", note: "no documented pre-tool hook; unsupported" }
];

export const ALL_AGENTS = [
    ...COMMAND_AGENTS.map((agent) => agent.id),
    ...PLUGIN_INSTALL_AGENTS.map((agent) => agent.id),
    ...INSTRUCTION_AGENTS.map((agent) => agent.id)
];

/**
 * Resolves a comma separated agent selection or "all".
 *
 * @param {string} selection Agent ids or "all"
 * @returns {{ command: object[], plugin: object[], instruction: object[], unknown: string[] }} Selected agents
 */
export function selectAgents(selection) {
    const ids = selection === "all" ? ALL_AGENTS : String(selection ?? "").split(",").map((id) => id.trim()).filter(Boolean);
    const unknown = ids.filter((id) => !ALL_AGENTS.includes(id));
    return {
        command: COMMAND_AGENTS.filter((agent) => ids.includes(agent.id)),
        plugin: PLUGIN_INSTALL_AGENTS.filter((agent) => ids.includes(agent.id)),
        instruction: INSTRUCTION_AGENTS.filter((agent) => ids.includes(agent.id)),
        unknown
    };
}

/**
 * Compares one file or directory tree against its installed copy.
 *
 * @param {string} source Source path
 * @param {string} target Installed path
 * @returns {boolean} Whether the installed copy is identical
 */
function sameEntry(source, target) {
    let stat;
    try {
        stat = statSync(source);
    } catch {
        return false;
    }

    if (stat.isDirectory()) {
        let entries;
        try {
            entries = readdirSync(source, { withFileTypes: true });
        } catch {
            return false;
        }
        return entries.every((entry) => sameEntry(join(source, entry.name), join(target, entry.name)));
    }

    try {
        return readFileSync(source).equals(readFileSync(target));
    } catch {
        return false;
    }
}

/**
 * Checks whether the shared install already matches this package.
 *
 * @param {string} source Package root
 * @param {string} target Shared install folder
 * @returns {boolean} Whether every shared entry is identical
 */
function sameShared(source, target) {
    return SHARED_ENTRIES.every((entry) => sameEntry(join(source, entry), join(target, entry)));
}

/**
 * Copies the runtime entries of this package into the shared install, so a versioned hook or shim
 * works on any machine without an absolute path. Existing files are overwritten; stale files are
 * left in place because removing the folder briefly would break hooks that are still running.
 *
 * @param {{ stateDir: string }} ctx Context
 * @param {{ dryRun?: boolean }} [options] Options
 * @returns {{ path: string, action: string }} Result
 */
export function installShared(ctx, options = {}) {
    const target = join(ctx.stateDir, "tools");
    const source = resolve(PACKAGE_ROOT);

    if (resolve(target) === source) {
        return { path: target, action: "up-to-date" };
    }
    if (target.startsWith(`${source}${sep}`)) {
        return { path: target, action: "up-to-date" };
    }
    if (sameShared(source, target)) {
        return { path: target, action: "up-to-date" };
    }
    if (options.dryRun === true) {
        return { path: target, action: "would-copy" };
    }

    for (const entry of SHARED_ENTRIES) {
        mkdirSync(target, { recursive: true });
        cpSync(join(source, entry), join(target, entry), { recursive: true, force: true });
    }

    return { path: target, action: "copy" };
}

function isOurShim(path) {
    try {
        return existsSync(path) && readFileSync(path, "utf8").includes("// leakguard");
    } catch {
        return false;
    }
}

/**
 * OpenCode 2.x discovers `.js` and `.ts` plugin files but not `.mjs`, while Kilo documents both
 * forms. Both extensions are written so the requested path exists and the plugin actually loads.
 *
 * @param {object} agent Plugin install agent spec
 * @param {string} scope Scope
 * @param {string} base Root path for the scope
 * @returns {string[]} Shim paths
 */
export function pluginFilePaths(agent, scope, base) {
    const primary = agent[scope](base);
    return [primary, primary.replace(/\.mjs$/, ".js")];
}

function isMarked(value) {
    return typeof value === "string" && value.includes(MARKER);
}

function commandEntries(config, shape, event) {
    if (shape === "nested") {
        return config.hooks?.[event]?.flatMap((group) => group.hooks ?? []) ?? [];
    }
    if (shape === "copilot" || shape === "cursor") {
        return config.hooks?.[event] ?? [];
    }
    if (shape === "flat") {
        return config[event] ?? [];
    }
    return config.then ?? [];
}

/**
 * Rewrites the command of entries this package owns when it differs from the current portable
 * command. This is how an install left with an absolute path is repaired in place, without adding
 * a second entry.
 *
 * @param {object[]} entries Entries to inspect
 * @param {string} command Current hook command
 * @returns {{ entries: object[], marked: boolean, changed: boolean }} Result
 */
function retarget(entries, command) {
    let marked = false;
    let changed = false;
    const next = (entries ?? []).map((entry) => {
        if (!isMarked(entry?.command)) {
            return entry;
        }
        marked = true;
        if (entry.command === command) {
            return entry;
        }
        changed = true;
        return { ...entry, command };
    });
    return { entries: next, marked, changed };
}

/**
 * Inserts one hook entry into a config object. Unrelated keys are left untouched. An entry this
 * package already owns has its command updated in place, so a hook written by an older version is
 * migrated instead of duplicated.
 *
 * @param {object} config Config object
 * @param {object} agent Agent spec
 * @param {string} command Hook command
 * @returns {{ value: object, changed: boolean }} Updated config
 */
export function insertEntry(config, agent, command) {
    const value = config ?? {};

    if (agent.shape === "kiro") {
        const then = Array.isArray(value.then) ? value.then : [];
        const updated = retarget(then, command);
        if (updated.marked) {
            return updated.changed ? { value: { ...value, then: updated.entries }, changed: true } : { value, changed: false };
        }
        return {
            value: {
                ...value,
                name: value.name ?? "Leakguard pre-tool guard",
                description: value.description ?? "Blocks secret exfiltration before a tool runs.",
                when: value.when ?? { type: "preToolUse" },
                then: [...then, { type: "executeCommand", command }]
            },
            changed: true
        };
    }

    if (agent.shape === "nested") {
        const hooks = value.hooks ?? {};
        const groups = Array.isArray(hooks[agent.event]) ? hooks[agent.event] : [];
        let marked = false;
        const nextGroups = groups.map((group) => {
            const updated = retarget(group.hooks, command);
            marked = marked || updated.marked;
            return updated.changed ? { ...group, hooks: updated.entries } : group;
        });
        if (marked) {
            return nextGroups.some((group, index) => group !== groups[index])
                ? { value: { ...value, hooks: { ...hooks, [agent.event]: nextGroups } }, changed: true }
                : { value, changed: false };
        }
        return {
            value: {
                ...value,
                hooks: {
                    ...hooks,
                    [agent.event]: [...groups, { matcher: "*", hooks: [{ type: "command", command }] }]
                }
            },
            changed: true
        };
    }

    if (agent.shape === "cursor") {
        // Cursor 2.x (Agents Window) reads `<root>.hooks.<event>` inside `.cursor/hooks.json`.
        // The old flat `<root>.<event>` shape is not read, so a marked entry left there is migrated.
        const hooks = value.hooks ?? {};
        const entries = Array.isArray(hooks[agent.event]) ? hooks[agent.event] : [];
        const flat = Array.isArray(value[agent.event]) ? value[agent.event] : [];
        const flatMarked = flat.some((entry) => isMarked(entry?.command));
        let next = value;
        let changed = false;

        if (flatMarked) {
            const remaining = flat.filter((entry) => !isMarked(entry?.command));
            next = { ...next };
            if (remaining.length > 0) {
                next[agent.event] = remaining;
            } else {
                delete next[agent.event];
            }
            changed = true;
        }

        const updated = retarget(entries, command);
        if (updated.marked) {
            if (updated.changed) {
                next = {
                    ...next,
                    version: next.version ?? 1,
                    hooks: { ...hooks, [agent.event]: updated.entries }
                };
                changed = true;
            }
        } else {
            next = {
                ...next,
                version: next.version ?? 1,
                hooks: { ...hooks, [agent.event]: [...entries, { command }] }
            };
            changed = true;
        }

        return { value: next, changed };
    }

    if (agent.shape === "copilot") {
        const hooks = value.hooks ?? {};
        const entries = Array.isArray(hooks[agent.event]) ? hooks[agent.event] : [];
        const updated = retarget(entries, command);
        if (updated.marked) {
            return updated.changed
                ? { value: { ...value, hooks: { ...hooks, [agent.event]: updated.entries } }, changed: true }
                : { value, changed: false };
        }
        return {
            value: {
                ...value,
                version: value.version ?? 1,
                hooks: { ...hooks, [agent.event]: [...entries, { type: "command", command }] }
            },
            changed: true
        };
    }

    const entries = Array.isArray(value[agent.event]) ? value[agent.event] : [];
    const updated = retarget(entries, command);
    if (updated.marked) {
        return updated.changed ? { value: { ...value, [agent.event]: updated.entries }, changed: true } : { value, changed: false };
    }

    return {
        value: { ...value, [agent.event]: [...entries, { type: "command", command }] },
        changed: true
    };
}

/**
 * Removes only entries whose command contains the leakguard marker.
 *
 * @param {object} config Config object
 * @param {object} agent Agent spec
 * @returns {{ value: object, changed: boolean, empty: boolean }} Updated config
 */
export function removeEntry(config, agent) {
    const value = config ?? {};
    const withoutMarked = (entries) => (entries ?? []).filter((entry) => !isMarked(entry?.command));

    if (agent.shape === "kiro") {
        const then = withoutMarked(value.then);
        return {
            value: { ...value, then },
            changed: then.length !== (value.then ?? []).length,
            empty: then.length === 0
        };
    }

    if (agent.shape === "cursor") {
        const hooks = value.hooks ?? {};
        const updated = { ...hooks };
        const entries = Array.isArray(updated[agent.event]) ? updated[agent.event] : [];
        const next = withoutMarked(entries);
        let changed = next.length !== entries.length;
        let result = value;

        if (changed) {
            updated[agent.event] = next;
            result = { ...result, hooks: updated };
        }

        const flat = Array.isArray(value[agent.event]) ? value[agent.event] : [];
        const flatNext = withoutMarked(flat);
        if (flatNext.length !== flat.length) {
            changed = true;
            result = { ...result };
            if (flatNext.length > 0) {
                result[agent.event] = flatNext;
            } else {
                delete result[agent.event];
            }
        }

        const empty = Object.values(updated).every((event) => Array.isArray(event) && event.length === 0);
        return { value: result, changed, empty };
    }

    if (agent.shape === "nested" || agent.shape === "copilot") {
        const hooks = value.hooks ?? {};
        const updated = { ...hooks };
        let changed = false;

        for (const event of Object.keys(updated)) {
            if (agent.shape === "nested") {
                const groups = updated[event];
                if (!Array.isArray(groups)) {
                    continue;
                }
                const next = groups
                    .map((group) => ({ ...group, hooks: withoutMarked(group.hooks) }))
                    .filter((group) => group.hooks.length > 0);
                if (next.length !== groups.length || groups.some((group) => withoutMarked(group.hooks).length !== (group.hooks ?? []).length)) {
                    changed = true;
                    updated[event] = next;
                }
            } else {
                const entries = updated[event];
                if (!Array.isArray(entries)) {
                    continue;
                }
                const next = withoutMarked(entries);
                if (next.length !== entries.length) {
                    changed = true;
                    updated[event] = next;
                }
            }
        }

        const empty = Object.values(updated).every((entries) => Array.isArray(entries) && entries.length === 0);
        return { value: { ...value, hooks: updated }, changed, empty };
    }

    const entries = withoutMarked(value[agent.event]);
    const changed = entries.length !== (value[agent.event] ?? []).length;
    return { value: { ...value, [agent.event]: entries }, changed, empty: entries.length === 0 };
}

function readConfig(path) {
    try {
        const raw = readFileSync(path, "utf8");
        const value = JSON.parse(raw);
        if (!value || typeof value !== "object" || Array.isArray(value)) {
            return { value: null, error: "expected a JSON object" };
        }
        return { value, error: null };
    } catch (error) {
        return { value: null, error: error.message };
    }
}

function backupName(path) {
    const stamp = new Date().toISOString().replace(/[:.]/g, "-");
    return `${path}.leakguard-backup-${stamp}`;
}

/** Indentation already used by a config file, so a merge does not reformat every line. */
function indentation(path) {
    try {
        const match = readFileSync(path, "utf8").match(/\n([ \t]+)\S/);
        if (!match) {
            return 2;
        }
        return match[1].includes("\t") ? "\t" : match[1].length;
    } catch {
        return 2;
    }
}

function writeConfig(path, value) {
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, `${JSON.stringify(value, null, indentation(path))}\n`, "utf8");
}

function baseFor(scope, ctx, dest) {
    return scope === "project" ? resolve(ctx.cwd, dest ?? ".") : ctx.home;
}

function scopeValue(flags) {
    return flags?.scope === "user" ? "user" : "project";
}

/**
 * Installs the guard hook into the selected agents. Writes a timestamped backup before each
 * change. A second run detects the marker and writes nothing.
 *
 * @param {string} selection Agent ids or "all"
 * @param {{ scope?: string, dest?: string, dryRun?: boolean, cwd?: string, home?: string, stateDir?: string, env?: object, io?: object }} [options] Options
 * @returns {{ actions: object[], selected: object }} Actions
 */
export function install(selection, options = {}) {
    const ctx = makeContext(options);
    const io = options.io ?? { out: () => {}, err: () => {} };
    const scope = scopeValue(options);
    const dryRun = options.dryRun === true;
    const base = baseFor(scope, ctx, options.dest);
    const selected = selectAgents(selection);
    const actions = [];

    let sharedAction = null;
    try {
        const shared = installShared(ctx, { dryRun });
        const label = shared.action === "copy" ? "install  " : shared.action === "would-copy" ? "would    " : "skip     ";
        io.out(`${label}shared  : ${shared.path}`);
        sharedAction = { agent: "shared", kind: "tools", path: shared.path, action: shared.action };
    } catch (error) {
        io.err(`warn     shared: could not update the shared install: ${error.message}`);
        sharedAction = { agent: "shared", kind: "tools", action: "warn", reason: error.message };
    }

    for (const agent of selected.command) {
        const path = agent[scope](base);
        const existing = existsSync(path) ? readConfig(path) : { value: {}, error: null };

        if (existing.error) {
            io.err(`warn     ${agent.id}: could not parse ${path}: ${existing.error}`);
            actions.push({ agent: agent.id, path, action: "warn", reason: existing.error });
            continue;
        }

        const command = hookCommand(agent.id);
        const inserted = insertEntry(existing.value ?? {}, agent, command);

        if (!inserted.changed) {
            io.out(`skip     ${agent.id}: already installed in ${path}`);
            actions.push({ agent: agent.id, path, action: "skip" });
            continue;
        }

        let backup = null;
        if (existsSync(path) && !dryRun) {
            backup = backupName(path);
            copyFileSync(path, backup);
        } else if (existsSync(path) && dryRun) {
            backup = backupName(path);
        }

        io.out(`${dryRun ? "would    " : "install  "}${agent.id}: ${path}${backup ? ` (backup ${backup})` : ""}`);

        if (!dryRun) {
            writeConfig(path, inserted.value);
        }

        actions.push({ agent: agent.id, path, action: dryRun ? "would-install" : "install", backup, command });
    }

    for (const agent of selected.plugin) {
        const shim = pluginShim();

        for (const path of pluginFilePaths(agent, scope, base)) {
            if (isOurShim(path) && readFileSync(path, "utf8") === shim) {
                io.out(`skip     ${agent.id}: plugin shim already installed at ${path}`);
                actions.push({ agent: agent.id, path, action: "skip", kind: "plugin" });
                continue;
            }

            let backup = null;
            if (existsSync(path)) {
                backup = backupName(path);
                if (!dryRun) {
                    copyFileSync(path, backup);
                }
            }

            io.out(`${dryRun ? "would    " : "install  "}${agent.id}: ${path}${backup ? ` (backup ${backup})` : ""}`);

            if (!dryRun) {
                mkdirSync(dirname(path), { recursive: true });
                writeFileSync(path, shim, "utf8");
            }

            actions.push({ agent: agent.id, path, action: dryRun ? "would-install" : "install", kind: "plugin", backup });
        }
    }

    for (const agent of selected.instruction) {
        io.out(`skip     ${agent.id}: ${agent.note}`);
        actions.push({ agent: agent.id, action: "skip", reason: agent.note });
    }

    for (const id of selected.unknown) {
        io.err(`warn     unknown agent: ${id}`);
        actions.push({ agent: id, action: "unknown" });
    }

    // The shared copy is reported last so callers that index agent actions keep working.
    if (sharedAction) {
        actions.push(sharedAction);
    }

    return { actions, selected };
}

/**
 * Removes leakguard entries from the selected agents.
 *
 * @param {string} selection Agent ids or "all"
 * @param {object} [options] Options, same shape as install
 * @returns {{ actions: object[], selected: object }} Actions
 */
export function uninstall(selection, options = {}) {
    const ctx = makeContext(options);
    const io = options.io ?? { out: () => {}, err: () => {} };
    const scope = scopeValue(options);
    const dryRun = options.dryRun === true;
    const base = baseFor(scope, ctx, options.dest);
    const selected = selectAgents(selection);
    const actions = [];

    for (const agent of selected.command) {
        const path = agent[scope](base);

        if (!existsSync(path)) {
            io.out(`skip     ${agent.id}: no config at ${path}`);
            actions.push({ agent: agent.id, path, action: "skip" });
            continue;
        }

        const existing = readConfig(path);
        if (existing.error) {
            io.err(`warn     ${agent.id}: could not parse ${path}: ${existing.error}`);
            actions.push({ agent: agent.id, path, action: "warn", reason: existing.error });
            continue;
        }

        const removed = removeEntry(existing.value, agent);
        if (!removed.changed) {
            io.out(`skip     ${agent.id}: no leakguard entry in ${path}`);
            actions.push({ agent: agent.id, path, action: "skip" });
            continue;
        }

        const backup = backupName(path);
        io.out(`${dryRun ? "would    " : "remove  "}${agent.id}: ${path}${backup ? ` (backup ${backup})` : ""}`);

        if (!dryRun) {
            copyFileSync(path, backup);
            mkdirSync(dirname(path), { recursive: true });
            writeFileSync(path, `${JSON.stringify(removed.value, null, 2)}\n`, "utf8");
        }

        actions.push({ agent: agent.id, path, action: dryRun ? "would-remove" : "remove", backup });
    }

    for (const agent of selected.plugin) {
        for (const path of pluginFilePaths(agent, scope, base)) {
            if (!isOurShim(path)) {
                io.out(`skip     ${agent.id}: no plugin shim at ${path}`);
                actions.push({ agent: agent.id, path, action: "skip", kind: "plugin" });
                continue;
            }

            const backup = backupName(path);
            io.out(`${dryRun ? "would    " : "remove  "}${agent.id}: ${path} (backup ${backup})`);

            if (!dryRun) {
                copyFileSync(path, backup);
                rmSync(path);
            }

            actions.push({ agent: agent.id, path, action: dryRun ? "would-remove" : "remove", kind: "plugin", backup });
        }
    }

    for (const agent of selected.instruction) {
        io.out(`skip     ${agent.id}: no config entry to remove`);
        actions.push({ agent: agent.id, action: "skip" });
    }

    return { actions, selected };
}

/**
 * Reports installation state for both scopes.
 *
 * @param {string} selection Agent ids or "all"
 * @param {object} [options] Options, same shape as install
 * @returns {object[]} Status rows
 */
export function status(selection, options = {}) {
    const ctx = makeContext(options);
    const selected = selectAgents(selection);
    const rows = [];

    for (const agent of selected.command) {
        for (const scope of ["project", "user"]) {
            const base = baseFor(scope, ctx, options.dest);
            const path = agent[scope](base);
            let installed = false;

            if (existsSync(path) && statSync(path).isFile()) {
                const parsed = readConfig(path);
                if (parsed.value) {
                    installed = commandEntries(parsed.value, agent.shape, agent.event).some((entry) => isMarked(entry?.command));
                }
            }

            rows.push({ agent: agent.id, scope, path, installed });
        }
    }

    for (const agent of selected.plugin) {
        for (const scope of ["project", "user"]) {
            const base = baseFor(scope, ctx, options.dest);
            const paths = pluginFilePaths(agent, scope, base);
            rows.push({ agent: agent.id, scope, path: paths[0], installed: paths.some(isOurShim) });
        }
    }

    for (const agent of selected.instruction) {
        rows.push({ agent: agent.id, scope: "plugin", path: "", installed: false, note: agent.note });
    }

    const shared = join(ctx.stateDir, "tools");
    rows.push({
        agent: "shared",
        scope: "machine",
        path: shared,
        installed: isPackageRootOnDisk(shared)
    });

    return rows;
}

/** True when the shared install folder contains the hook entry point. */
function isPackageRootOnDisk(dir) {
    try {
        return statSync(join(dir, "bin", "leakguard-hook.mjs")).isFile();
    } catch {
        return false;
    }
}
