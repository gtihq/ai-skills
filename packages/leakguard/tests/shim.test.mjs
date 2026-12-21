import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { hookCommand, install, pluginShim } from "../src/install.mjs";
import { resolvePackageRoot } from "../src/resolve.mjs";

const POSIX_ONLY = process.platform === "win32" ? "POSIX shell is not available on Windows" : false;

const PGREP_RULE = {
    rules: [
        {
            id: "pgrep_with_argv",
            severity: "high",
            title: "Lists process command lines with pgrep",
            pattern: "\\bpgrep\\s+(?:-[A-Za-z]*[af]\\b|--(?:full|list-full)\\b)"
        }
    ]
};

function fixture() {
    const root = mkdtempSync(join(tmpdir(), "lg-shim-"));
    const home = join(root, "home");
    const gti = join(root, "gti");
    const project = join(root, "project");
    mkdirSync(home, { recursive: true });
    mkdirSync(gti, { recursive: true });
    mkdirSync(project, { recursive: true });
    return {
        root,
        home,
        gti,
        project,
        options: {
            cwd: project,
            home,
            stateDir: join(gti, "leak-guard"),
            env: { GTI_HOME: gti },
            io: { out: () => {}, err: () => {} }
        }
    };
}

/** Writes a fake package that answers with `marker` from both entry points. */
function fakePackage(dir, marker) {
    mkdirSync(join(dir, "bin"), { recursive: true });
    mkdirSync(join(dir, "plugins", "opencode"), { recursive: true });
    writeFileSync(join(dir, "bin", "leakguard-hook.mjs"), `process.stdout.write(${JSON.stringify(marker)} + "\\n");\n`);
    writeFileSync(
        join(dir, "plugins", "opencode", "leakguard.mjs"),
        `export const LeakGuard = async () => ({ marker: ${JSON.stringify(marker)} });\n` +
        `export default { id: ${JSON.stringify(marker)}, async setup() {}, async server() { return { marker: ${JSON.stringify(marker)} }; } };\n`
    );
}

function cleanEnv(extra = {}) {
    return { PATH: process.env.PATH ?? "/usr/local/bin:/usr/bin:/bin", ...extra };
}

function runCommand(command, { cwd, env, input = "" }) {
    return spawnSync("sh", ["-c", command], {
        cwd,
        input,
        encoding: "utf8",
        env: cleanEnv(env)
    });
}

function runModule(script, { cwd, env }) {
    return spawnSync(process.execPath, ["--input-type=module", "-e", script], {
        cwd,
        encoding: "utf8",
        env: cleanEnv(env)
    });
}

function cursorPayload(command) {
    return JSON.stringify({ hook_event_name: "preToolUse", tool_name: "Shell", tool_input: { command } });
}

test("the hook command prefers LEAKGUARD_HOME", { skip: POSIX_ONLY }, () => {
    const { root, home } = fixture();
    try {
        const fromEnv = join(root, "from-env");
        const shared = join(root, "gti", "leak-guard", "tools");
        fakePackage(fromEnv, "from-env");
        fakePackage(shared, "from-shared");

        const result = runCommand(hookCommand("cursor"), {
            cwd: root,
            env: { HOME: home, LEAKGUARD_HOME: fromEnv, GTI_HOME: join(root, "gti") }
        });
        assert.equal(result.status, 0, result.stderr);
        assert.equal(result.stdout.trim(), "from-env");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the hook command falls back to the shared install under GTI_HOME", { skip: POSIX_ONLY }, () => {
    const { root, home, gti } = fixture();
    try {
        fakePackage(join(gti, "leak-guard", "tools"), "from-shared");

        const result = runCommand(hookCommand("claude"), {
            cwd: root,
            env: { HOME: home, GTI_HOME: gti }
        });
        assert.equal(result.status, 0, result.stderr);
        assert.equal(result.stdout.trim(), "from-shared");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the hook command accepts a repository-shaped shared install", { skip: POSIX_ONLY }, () => {
    const { root, home, gti } = fixture();
    try {
        fakePackage(join(gti, "leak-guard", "tools", "packages", "leakguard"), "from-nested");

        const result = runCommand(hookCommand("kiro"), {
            cwd: root,
            env: { HOME: home, GTI_HOME: gti }
        });
        assert.equal(result.status, 0, result.stderr);
        assert.equal(result.stdout.trim(), "from-nested");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the hook command fails open when nothing is installed", { skip: POSIX_ONLY }, () => {
    const { root, home, gti } = fixture();
    try {
        const result = runCommand(hookCommand("cursor"), {
            cwd: root,
            env: { HOME: home, GTI_HOME: gti }
        });
        assert.equal(result.status, 0, result.stderr);
        assert.equal(result.stdout, "");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the installed hook and shim contain no absolute user path", { skip: POSIX_ONLY }, () => {
    const { root, project, options } = fixture();
    try {
        install("cursor,opencode", options);

        const hooks = JSON.parse(readFileSync(join(project, ".cursor", "hooks.json"), "utf8"));
        const command = hooks.hooks.preToolUse.at(-1).command;
        assert.equal(command.includes(root), false);
        assert.equal(command.includes("/home/"), false);

        for (const suffix of [".mjs", ".js"]) {
            const shim = readFileSync(join(project, ".opencode", "plugins", `leakguard${suffix}`), "utf8");
            assert.equal(shim.includes(root), false, suffix);
            assert.equal(shim.includes("/home/"), false, suffix);
        }

        assert.ok(existsSync(join(options.stateDir, "tools", "bin", "leakguard-hook.mjs")));
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the installed Cursor hook denies pgrep and allows a build through the shared install", { skip: POSIX_ONLY }, () => {
    const { root, home, gti, project, options } = fixture();
    try {
        writeFileSync(join(project, ".leakguard.json"), JSON.stringify(PGREP_RULE));
        install("cursor", options);
        const command = hookCommand("cursor");
        const env = { HOME: home, GTI_HOME: gti };

        const denied = runCommand(command, { cwd: project, env, input: cursorPayload("pgrep -af paseo") });
        assert.equal(denied.status, 0, denied.stderr);
        assert.equal(JSON.parse(denied.stdout).permission, "deny", denied.stdout);

        const allowed = runCommand(command, { cwd: project, env, input: cursorPayload("lm build") });
        assert.equal(allowed.status, 0, allowed.stderr);
        assert.equal(JSON.parse(allowed.stdout).permission, "allow", allowed.stdout);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the installed plugin shim loads the shared install and blocks at runtime", () => {
    const { root, home, gti, project, options } = fixture();
    try {
        writeFileSync(join(project, ".leakguard.json"), JSON.stringify(PGREP_RULE));
        install("opencode", options);
        const shim = pathToFileURL(join(project, ".opencode", "plugins", "leakguard.mjs")).href;

        const script = `
const { LeakGuard } = await import(${JSON.stringify(shim)});
const map = await LeakGuard({ directory: process.cwd() });
const decisions = {};
for (const command of ["pgrep -af paseo", "lm build"]) {
    decisions[command] = "allow";
    try {
        await map["tool.execute.before"]({ tool: "bash" }, { args: { command } });
    } catch {
        decisions[command] = "deny";
    }
}
console.log(JSON.stringify(decisions));
`;
        const result = runModule(script, { cwd: project, env: { HOME: home, GTI_HOME: gti } });
        assert.equal(result.status, 0, result.stderr);
        assert.deepEqual(JSON.parse(result.stdout), { "pgrep -af paseo": "deny", "lm build": "allow" });
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the plugin shim prefers LEAKGUARD_HOME over the shared install", () => {
    const { root, home, gti, project } = fixture();
    try {
        fakePackage(join(root, "from-env"), "from-env");
        fakePackage(join(gti, "leak-guard", "tools"), "from-shared");
        const path = join(project, "leakguard.mjs");
        writeFileSync(path, pluginShim());

        const script = `
const mod = await import(${JSON.stringify(pathToFileURL(path).href)});
const map = await mod.LeakGuard({});
const server = await mod.default.server();
console.log(JSON.stringify({ marker: map.marker, id: mod.default.id, server: server.marker }));
`;
        const result = runModule(script, {
            cwd: project,
            env: { HOME: home, LEAKGUARD_HOME: join(root, "from-env"), GTI_HOME: gti }
        });
        assert.equal(result.status, 0, result.stderr);
        assert.deepEqual(JSON.parse(result.stdout), { marker: "from-env", id: "leakguard", server: "from-env" });
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the plugin shim fails open with an inert guard when nothing is installed", () => {
    const { root, home, gti, project } = fixture();
    try {
        const path = join(project, "leakguard.mjs");
        writeFileSync(path, pluginShim());

        const script = `
const mod = await import(${JSON.stringify(pathToFileURL(path).href)});
const map = await mod.LeakGuard({});
const server = await mod.default.server();
await mod.default.setup({});
console.log(JSON.stringify({ map, server, id: mod.default.id }));
`;
        const result = runModule(script, { cwd: project, env: { HOME: home, GTI_HOME: gti } });
        assert.equal(result.status, 0, result.stderr);
        assert.deepEqual(JSON.parse(result.stdout), { map: {}, server: {}, id: "leakguard" });
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("resolvePackageRoot reads the skill pointer last", { skip: POSIX_ONLY }, () => {
    const { root, home, gti, project } = fixture();
    try {
        const pkg = join(root, "repo", "packages", "leakguard");
        mkdirSync(join(pkg, "bin"), { recursive: true });
        writeFileSync(join(pkg, "bin", "leakguard-hook.mjs"), "process.exit(0);\n");

        const skill = join(project, ".claude", "skills", "leak-guard");
        mkdirSync(join(skill, "scripts"), { recursive: true });
        writeFileSync(join(skill, "scripts", "leakguard.root"), pkg);

        assert.equal(resolvePackageRoot({ cwd: project, home, env: { GTI_HOME: gti } }), pkg);
        assert.equal(resolvePackageRoot({ cwd: root, home, env: { GTI_HOME: gti } }), null);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});
