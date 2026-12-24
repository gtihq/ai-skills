/**
 * Turns auto-accept on for Paseo agents and checks that it stayed on.
 *
 * `paseo run` has no option for it, so this uses the client that the Paseo CLI ships with. It runs on
 * the agents' host: node --input-type=module - <agent id>... < auto-accept.mjs
 */
import { execSync } from "node:child_process";
import { existsSync, realpathSync } from "node:fs";
import { dirname, join } from "node:path";
import { pathToFileURL } from "node:url";

let root = realpathSync(execSync("command -v paseo").toString().trim());

while (!existsSync(join(root, "dist/utils/client.js"))) {
    // Reaching the top means that this is not a Paseo CLI installation
    if (root === dirname(root)) {
        throw new Error("Paseo CLI not found");
    }

    root = dirname(root);
}

/**
 * Imports one of the Paseo CLI's own modules.
 *
 * @param {string} name File name inside the CLI's utils folder.
 * @returns {Promise<object>} The module.
 */
const load = (name) => import(pathToFileURL(join(root, "dist/utils", name)).href);
const { connectToDaemon } = await load("client.js");
const { selectDaemonTarget } = await load("daemon-target.js");
const client = await connectToDaemon({ target: selectDaemonTarget({}) });
let failed = false;

for (const id of process.argv.slice(2)) {
    try {
        await client.setAgentFeature(id, "auto_accept", true);

        const found = await client.fetchAgent({ agentId: id });
        const feature = (found?.agent ?? found)?.features?.find((item) => item.id === "auto_accept");

        // The daemon can answer without an error and still not apply the value
        if (feature?.value !== true) {
            throw new Error(`auto_accept is ${JSON.stringify(feature?.value)}`);
        }

        console.log(`AUTO_ACCEPT ${id}`);
    } catch (error) {
        console.error(`auto-accept failed for ${id}: ${error?.message ?? error}`);
        failed = true;
    }
}

await client.close?.();
process.exit(failed ? 1 : 0);
