import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

/**
 * Skill folders that may hold an installed `leak-guard` skill, relative to the project and to the
 * user home. They follow the agent registry in the repository. The skill install writes the
 * package path into `scripts/leakguard.root`, which is the last resolution step.
 */
export const SKILL_DIRS = {
    project: [
        ".claude/skills",
        ".cursor/skills",
        ".opencode/skills",
        ".agents/skills",
        ".cline/skills",
        ".kilocode/skills",
        ".kiro/skills",
        ".github/skills",
        ".copilot/skills"
    ],
    home: [
        ".claude/skills",
        ".cursor/skills",
        ".config/opencode/skills",
        ".gemini/antigravity/skills",
        ".cline/skills",
        ".kilocode/skills",
        ".kiro/skills",
        ".agents/skills",
        ".copilot/skills"
    ]
};

/**
 * Skill folders the POSIX hook command checks. The hook command is a single line in a JSON config,
 * so it carries the common locations only; the module resolver above checks every agent folder.
 */
const SHELL_SKILLS = [
    "${CLAUDE_PROJECT_DIR:-$PWD}/.claude/skills/leak-guard",
    "$PWD/.cursor/skills/leak-guard",
    "$PWD/.opencode/skills/leak-guard",
    "$HOME/.claude/skills/leak-guard",
    "$HOME/.cursor/skills/leak-guard",
    "$HOME/.config/opencode/skills/leak-guard"
];

/** True when `dir` is a Leak Guard package root. */
export function isPackageRoot(dir) {
    try {
        return existsSync(join(dir, "bin", "leakguard-hook.mjs"));
    } catch {
        return false;
    }
}

/**
 * Resolves a directory that either is the package root or contains the package at
 * `packages/leakguard`, which is how a copy of the repository is laid out.
 *
 * @param {string|null} dir Candidate directory
 * @returns {string|null} Absolute package root or null
 */
export function packageRootIn(dir) {
    if (!dir) {
        return null;
    }

    const direct = resolve(dir);
    if (isPackageRoot(direct)) {
        return direct;
    }

    const nested = join(direct, "packages", "leakguard");
    return isPackageRoot(nested) ? nested : null;
}

/**
 * Reads the package path that the skill install wrote into `scripts/leakguard.root`.
 *
 * @param {string} dir Installed skill folder
 * @returns {string|null} Absolute package root or null
 */
export function pointerRootIn(dir) {
    try {
        const file = join(dir, "scripts", "leakguard.root");
        if (!existsSync(file)) {
            return null;
        }
        const root = readFileSync(file, "utf8").trim();
        return root && isPackageRoot(root) ? resolve(root) : null;
    } catch {
        return null;
    }
}

/**
 * Shared install folder used by every machine, following the "Shared installs" rule of the
 * repository: `<GTI_HOME or ~/.gti>/leak-guard/tools`.
 *
 * @param {{ env?: NodeJS.ProcessEnv, home?: string }} [options] Environment overrides
 * @returns {string} Absolute path
 */
export function sharedToolsDir(options = {}) {
    const env = options.env ?? process.env;
    const home = options.home ?? env.LEAKGUARD_HOME_OVERRIDE ?? homedir();
    const gti = env.GTI_HOME || join(home, ".gti");
    return join(gti, "leak-guard", "tools");
}

/**
 * Resolves the Leak Guard package at runtime. Order:
 *
 * 1. `LEAKGUARD_HOME`, when it is set and holds the package (directly or at `packages/leakguard`).
 * 2. The shared install at `<GTI_HOME or ~/.gti>/leak-guard/tools`.
 * 3. An installed `leak-guard` skill, through its `scripts/leakguard.root` pointer.
 *
 * A missing install returns null and callers fail open; it never throws.
 *
 * @param {{ env?: NodeJS.ProcessEnv, home?: string, cwd?: string }} [options] Overrides
 * @returns {string|null} Absolute package root or null
 */
export function resolvePackageRoot(options = {}) {
    const env = options.env ?? process.env;
    const home = options.home ?? env.LEAKGUARD_HOME_OVERRIDE ?? homedir();
    const cwd = options.cwd ?? process.cwd();

    const fromEnv = packageRootIn(env.LEAKGUARD_HOME);
    if (fromEnv) {
        return fromEnv;
    }

    const shared = packageRootIn(sharedToolsDir({ env, home }));
    if (shared) {
        return shared;
    }

    for (const rel of SKILL_DIRS.project) {
        const root = pointerRootIn(join(cwd, rel, "leak-guard"));
        if (root) {
            return root;
        }
    }

    for (const rel of SKILL_DIRS.home) {
        const root = pointerRootIn(join(home, rel, "leak-guard"));
        if (root) {
            return root;
        }
    }

    return null;
}

/**
 * Builds the portable command written into an agent's hook config. The command resolves the
 * package at runtime, so the same command is correct on every machine and contains no absolute
 * user path. It fails open with exit code 0 when no install is found.
 *
 * @param {string} agentId Agent id
 * @returns {string} POSIX shell command
 */
export function hookCommand(agentId) {
    const run = (root) => `exec node "${root}/bin/leakguard-hook.mjs" --agent ${agentId}`;
    const skillList = SHELL_SKILLS.map((dir) => `"${dir}"`).join(" ");

    return [
        `for d in "\${LEAKGUARD_HOME:-}" "\${GTI_HOME:-$HOME/.gti}/leak-guard/tools"; do`,
        `[ -n "$d" ] || continue;`,
        `if [ -f "$d/bin/leakguard-hook.mjs" ]; then ${run("$d")}; fi;`,
        `if [ -f "$d/packages/leakguard/bin/leakguard-hook.mjs" ]; then ${run("$d/packages/leakguard")}; fi;`,
        `done;`,
        `for s in ${skillList}; do`,
        `if [ -f "$s/scripts/leakguard.root" ]; then d=$(cat "$s/scripts/leakguard.root"); if [ -f "$d/bin/leakguard-hook.mjs" ]; then ${run("$d")}; fi; fi;`,
        `done;`,
        `exit 0`
    ].join(" ");
}

/**
 * Builds the shim installed into OpenCode or Kilo plugin folders. The shim resolves the package
 * at runtime and re-exports the real plugin, so the installed file is identical on every machine.
 * When no install is found it exports a no-op guard and never breaks the agent.
 *
 * @returns {string} Module source
 */
export function pluginShim() {
    return `// leakguard
// Installed by packages/leakguard. Do not edit this file.
// Resolves the Leak Guard package at runtime so this file is identical on every machine.
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const SKILLS = ${JSON.stringify(SKILL_DIRS)};

function packageIn(dir) {
    if (!dir) {
        return null;
    }
    const direct = resolve(dir);
    if (existsSync(join(direct, "bin", "leakguard-hook.mjs"))) {
        return direct;
    }
    const nested = join(direct, "packages", "leakguard");
    return existsSync(join(nested, "bin", "leakguard-hook.mjs")) ? nested : null;
}

function pointerIn(dir) {
    try {
        const file = join(dir, "scripts", "leakguard.root");
        if (!existsSync(file)) {
            return null;
        }
        const root = readFileSync(file, "utf8").trim();
        return root && existsSync(join(root, "bin", "leakguard-hook.mjs")) ? root : null;
    } catch {
        return null;
    }
}

function roots() {
    const env = process.env;
    const home = env.LEAKGUARD_HOME_OVERRIDE || homedir();
    const gti = env.GTI_HOME || join(home, ".gti");
    const dirs = [env.LEAKGUARD_HOME, join(gti, "leak-guard", "tools")];
    for (const rel of SKILLS.project) {
        dirs.push(join(process.cwd(), rel, "leak-guard"));
    }
    for (const rel of SKILLS.home) {
        dirs.push(join(home, rel, "leak-guard"));
    }
    return dirs;
}

let loaded;

async function load() {
    if (loaded !== undefined) {
        return loaded;
    }
    for (const dir of roots()) {
        const root = packageIn(dir) ?? pointerIn(dir);
        if (!root) {
            continue;
        }
        try {
            loaded = await import(pathToFileURL(join(root, "plugins", "opencode", "leakguard.mjs")).href);
            return loaded;
        } catch {
            // A broken install must not break the agent; try the next candidate.
        }
    }
    loaded = null;
    return loaded;
}

export const LeakGuard = async (context = {}) => {
    const mod = await load();
    return typeof mod?.LeakGuard === "function" ? mod.LeakGuard(context) : {};
};

export default {
    id: "leakguard",
    async setup(ctx) {
        const mod = await load();
        if (typeof mod?.default?.setup === "function") {
            return mod.default.setup(ctx);
        }
        return undefined;
    },
    async server() {
        const mod = await load();
        if (typeof mod?.default?.server === "function") {
            return mod.default.server();
        }
        return {};
    }
};
`;
}
