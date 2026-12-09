import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { COMMAND_AGENTS, MARKER, PACKAGE_ROOT, PLUGIN_INSTALL_AGENTS, hookCommand, install, status, uninstall } from "../src/install.mjs";

function fixture() {
    const root = mkdtempSync(join(tmpdir(), "lg-install-"));
    const project = join(root, "project");
    const home = join(root, "home");
    const stateDir = join(root, "state");
    mkdirSync(project, { recursive: true });
    mkdirSync(home, { recursive: true });

    return {
        root,
        project,
        home,
        options: { cwd: project, home, stateDir, env: {}, io: { out: () => {}, err: () => {} } }
    };
}

function configPath(agent, scope, project, home) {
    return agent[scope](scope === "project" ? project : home);
}

test("install writes a hook command for every command agent", () => {
    const { root, project, home, options } = fixture();
    try {
        const { actions } = install("all", options);
        const installed = actions.filter((action) => action.action === "install");
        assert.equal(installed.length, COMMAND_AGENTS.length + PLUGIN_INSTALL_AGENTS.length * 2);

        for (const agent of COMMAND_AGENTS) {
            const path = configPath(agent, "project", project, home);
            assert.equal(existsSync(path), true, path);
            assert.ok(readFileSync(path, "utf8").includes(MARKER), path);
        }

        for (const agent of PLUGIN_INSTALL_AGENTS) {
            for (const suffix of [".mjs", ".js"]) {
                const path = configPath(agent, "project", project, home).replace(/\.mjs$/, suffix);
                assert.equal(existsSync(path), true, path);
                assert.ok(readFileSync(path, "utf8").includes("// leakguard"), path);
            }
        }
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("install is idempotent and does not add a second entry or backup", () => {
    const { root, project, home, options } = fixture();
    try {
        install("all", options);
        const before = readdirSync(join(project, ".cursor"));
        const second = install("all", options);
        const skips = second.actions.filter((action) => action.action === "skip" && action.path);
        assert.equal(skips.length, COMMAND_AGENTS.length + PLUGIN_INSTALL_AGENTS.length * 2);
        assert.deepEqual(readdirSync(join(project, ".cursor")), before);

        const config = JSON.parse(readFileSync(join(project, ".cursor", "hooks.json"), "utf8"));
        assert.equal(config.hooks.preToolUse.length, 1);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("install preserves unrelated keys and backs up an existing file", () => {
    const { root, project, home, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({ otherKey: 42 }));

        const { actions } = install("cursor", options);
        const action = actions.find((entry) => entry.agent === "cursor");
        assert.equal(action.action, "install");
        assert.ok(existsSync(action.backup));
        assert.ok(action.backup.includes(".leakguard-backup-"));

        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.otherKey, 42);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("uninstall removes only leakguard entries", () => {
    const { root, project, home, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({
            otherKey: 7,
            preToolUse: [{ type: "command", command: "node /other/tool.mjs" }]
        }));

        install("cursor", options);
        uninstall("cursor", options);

        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.otherKey, 7);
        assert.equal(config.preToolUse.length, 1);
        assert.equal(config.preToolUse[0].command.includes(MARKER), false);

        const second = uninstall("cursor", options);
        assert.equal(second.actions[0].action, "skip");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("dry run writes nothing", () => {
    const { root, project, home, options } = fixture();
    try {
        const { actions } = install("all", { ...options, dryRun: true });
        assert.ok(actions.every((action) => action.action === "would-install" || action.action === "skip" || action.action === "would-copy" || action.action === "up-to-date"));
        assert.equal(existsSync(join(project, ".claude", "settings.json")), false);
        assert.equal(existsSync(join(project, ".cursor", "hooks.json")), false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("status reports installed state for both scopes", () => {
    const { root, project, home, options } = fixture();
    try {
        install("claude", options);
        const rows = status("claude", options);
        const projectRow = rows.find((row) => row.scope === "project");
        const userRow = rows.find((row) => row.scope === "user");
        assert.equal(projectRow.installed, true);
        assert.equal(userRow.installed, false);
        assert.equal(existsSync(userRow.path), false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("user scope installs under the overridden home", () => {
    const { root, home, options } = fixture();
    try {
        install("claude", { ...options, scope: "user" });
        assert.equal(existsSync(join(home, ".claude", "settings.json")), true);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("the hook command resolves the package at runtime and carries no absolute path", () => {
    const command = hookCommand("claude");
    assert.ok(command.includes("LEAKGUARD_HOME"));
    assert.ok(command.includes("GTI_HOME"));
    assert.ok(command.includes("/leak-guard/tools"));
    assert.ok(command.includes("leakguard-hook.mjs"));
    assert.ok(command.includes("--agent claude"));
    assert.ok(command.includes("exit 0"));
    assert.equal(command.includes(PACKAGE_ROOT), false);
    assert.equal(command.includes("/home/"), false);
    assert.equal(command.includes("/Users/"), false);
});

test("plugin shims re-export the package plugin through the runtime resolver", () => {
    const { root, project, home, options } = fixture();
    try {
        install("opencode,kilo", options);
        install("opencode,kilo", { ...options, scope: "user" });

        for (const agent of PLUGIN_INSTALL_AGENTS) {
            for (const scope of ["project", "user"]) {
                for (const suffix of [".mjs", ".js"]) {
                    const path = configPath(agent, scope, project, home).replace(/\.mjs$/, suffix);
                    const source = readFileSync(path, "utf8");
                    assert.ok(source.includes("// leakguard"), path);
                    assert.ok(source.includes("LEAKGUARD_HOME"), path);
                    assert.ok(source.includes("leak-guard\", \"tools\""), path);
                    assert.ok(source.includes("plugins\", \"opencode\", \"leakguard.mjs\""), path);
                    assert.equal(source.includes("file:///"), false, path);
                    assert.equal(source.includes(PACKAGE_ROOT), false, path);
                    assert.equal(source.includes("/home/"), false, path);
                }
            }
        }

        assert.equal(existsSync(join(project, ".opencode", "plugins", "leakguard.mjs")), true);
        assert.equal(existsSync(join(project, ".kilo", "plugin", "leakguard.mjs")), true);
        assert.equal(existsSync(join(home, ".config", "opencode", "plugins", "leakguard.mjs")), true);
        assert.equal(existsSync(join(home, ".config", "kilo", "plugin", "leakguard.mjs")), true);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("plugin shim install backs up an existing file and uninstall removes only marked shims", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".opencode", "plugins", "leakguard.mjs");
        mkdirSync(join(project, ".opencode", "plugins"), { recursive: true });
        writeFileSync(path, "// unrelated plugin\n");

        const result = install("opencode", options);
        const action = result.actions.find((entry) => entry.agent === "opencode");
        assert.ok(existsSync(action.backup));

        const rows = status("opencode", options);
        assert.equal(rows.find((row) => row.scope === "project").installed, true);

        uninstall("opencode", options);
        assert.equal(existsSync(path), false);
        assert.equal(existsSync(action.backup), true);

        const after = uninstall("opencode", options);
        assert.equal(after.actions[0].action, "skip");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("cursor writes the hook under hooks.preToolUse with version 1", () => {
    const { root, project, options } = fixture();
    try {
        const { actions } = install("cursor", options);
        assert.equal(actions.find((action) => action.agent === "cursor").action, "install");

        const path = join(project, ".cursor", "hooks.json");
        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.version, 1);
        assert.equal(config.preToolUse, undefined, "no legacy flat entry");
        assert.equal(config.hooks.preToolUse.length, 1);
        assert.ok(config.hooks.preToolUse[0].command.includes(MARKER));

        assert.equal(status("cursor", options).find((row) => row.scope === "project").installed, true);

        const second = install("cursor", options);
        assert.equal(second.actions[0].action, "skip");
        assert.equal(JSON.parse(readFileSync(path, "utf8")).hooks.preToolUse.length, 1);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("cursor migrates a legacy flat preToolUse entry into hooks.preToolUse", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({
            version: 1,
            otherKey: 5,
            preToolUse: [
                { command: "node /other/tool.mjs" },
                { type: "command", command: `node "/opt/leakguard/bin/${MARKER}" --agent cursor` }
            ]
        }));

        const { actions } = install("cursor", options);
        const action = actions.find((entry) => entry.agent === "cursor");
        assert.equal(action.action, "install");
        assert.ok(existsSync(action.backup));

        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.otherKey, 5);
        assert.equal(config.preToolUse.length, 1, "keeps unrelated flat entries");
        assert.equal(config.preToolUse[0].command, "node /other/tool.mjs");
        assert.equal(config.hooks.preToolUse.length, 1);
        assert.ok(config.hooks.preToolUse[0].command.includes(MARKER));

        const second = install("cursor", options);
        assert.equal(second.actions[0].action, "skip");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("cursor drops the legacy flat array when only the leakguard entry is there", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({
            preToolUse: [{ command: `node "/opt/leakguard/bin/${MARKER}" --agent cursor` }]
        }));

        install("cursor", options);
        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.preToolUse, undefined);
        assert.equal(config.version, 1);
        assert.equal(config.hooks.preToolUse.length, 1);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("cursor status is not installed when the entry only sits in the legacy flat place", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({
            preToolUse: [{ command: `node "/opt/leakguard/bin/${MARKER}" --agent cursor` }]
        }));

        assert.equal(status("cursor", options).find((row) => row.scope === "project").installed, false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("cursor uninstall removes the nested entry and leaves the other events", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({
            version: 1,
            hooks: { preToolUse: [{ command: "node /other/tool.mjs" }], stop: [{ command: "node /other/stop.mjs" }] }
        }));

        install("cursor", options);
        assert.equal(JSON.parse(readFileSync(path, "utf8")).hooks.preToolUse.length, 2);

        uninstall("cursor", options);
        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.hooks.preToolUse.length, 1);
        assert.equal(config.hooks.preToolUse[0].command, "node /other/tool.mjs");
        assert.equal(config.hooks.stop.length, 1);
        assert.equal(status("cursor", options).find((row) => row.scope === "project").installed, false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("copilot uses a dedicated versioned hook file", () => {
    const { root, project, home, options } = fixture();
    try {
        install("copilot", options);
        install("copilot", { ...options, scope: "user" });

        for (const path of [
            join(project, ".github", "hooks", "leakguard.json"),
            join(home, ".copilot", "hooks", "leakguard.json")
        ]) {
            const config = JSON.parse(readFileSync(path, "utf8"));
            assert.equal(config.version, 1);
            assert.equal(config.hooks.preToolUse.length, 1);
            assert.ok(config.hooks.preToolUse[0].command.includes(MARKER));
        }

        assert.equal(existsSync(join(project, ".github", "copilot", "settings.json")), false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("install rewrites an absolute path left in an existing hook entry", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, JSON.stringify({
            version: 1,
            hooks: {
                preToolUse: [
                    { command: "node /other/tool.mjs" },
                    { command: `node "/home/someone/gti-skills/packages/leakguard/bin/${MARKER}" --agent cursor` }
                ]
            }
        }));

        const result = install("cursor", options);
        assert.equal(result.actions.find((entry) => entry.agent === "cursor").action, "install");

        const config = JSON.parse(readFileSync(path, "utf8"));
        assert.equal(config.hooks.preToolUse.length, 2);
        assert.equal(config.hooks.preToolUse[0].command, "node /other/tool.mjs");
        assert.equal(config.hooks.preToolUse[1].command, hookCommand("cursor"));
        assert.equal(readFileSync(path, "utf8").includes("/home/someone"), false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("install rewrites an old plugin shim instead of skipping it", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".opencode", "plugins", "leakguard.mjs");
        mkdirSync(join(project, ".opencode", "plugins"), { recursive: true });
        writeFileSync(path, `// leakguard\nexport { LeakGuard, default } from "file:///home/someone/gti-skills/packages/leakguard/plugins/opencode/leakguard.mjs";\n`);

        const result = install("opencode", options);
        const action = result.actions.find((entry) => entry.agent === "opencode" && entry.path === path);
        assert.equal(action.action, "install");
        assert.ok(existsSync(action.backup));

        const source = readFileSync(path, "utf8");
        assert.equal(source.includes("/home/someone"), false);
        assert.ok(source.includes("LEAKGUARD_HOME"));

        const second = install("opencode", options);
        assert.equal(second.actions.find((entry) => entry.agent === "opencode" && entry.path === path).action, "skip");
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("install fills the shared tools folder and a second run leaves it untouched", () => {
    const { root, options } = fixture();
    try {
        const first = install("claude", options);
        const shared = first.actions.find((entry) => entry.agent === "shared");
        assert.equal(shared.action, "copy");
        assert.equal(shared.path, join(options.stateDir, "tools"));
        assert.ok(existsSync(join(shared.path, "bin", "leakguard-hook.mjs")));
        assert.ok(existsSync(join(shared.path, "plugins", "opencode", "leakguard.mjs")));
        assert.ok(existsSync(join(shared.path, "src", "engine.mjs")));

        const second = install("claude", options);
        assert.equal(second.actions.find((entry) => entry.agent === "shared").action, "up-to-date");

        const row = status("claude", options).find((entry) => entry.agent === "shared");
        assert.equal(row.installed, true);
        assert.equal(row.path, join(options.stateDir, "tools"));
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});

test("install keeps the indentation already used by a config file", () => {
    const { root, project, options } = fixture();
    try {
        const path = join(project, ".cursor", "hooks.json");
        mkdirSync(join(project, ".cursor"), { recursive: true });
        writeFileSync(path, `${JSON.stringify({ version: 1, hooks: { preToolUse: [] } }, null, 4)}\n`);

        install("cursor", options);

        const raw = readFileSync(path, "utf8");
        const indented = raw.split("\n").filter((line) => line.startsWith("    ") && !line.startsWith("     "));
        assert.ok(indented.length > 0, raw);
        assert.equal(raw.includes("\n  \"version\""), false);
    } finally {
        rmSync(root, { recursive: true, force: true });
    }
});
