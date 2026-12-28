import { isSearch, logRefusal, refusal } from "../src/core.mjs";

/**
 * Plugin for Kilo, and for other forks of the first OpenCode plugin API: refuses
 * a web search that carries a number the user never said and no tool returned.
 *
 * @returns The hooks
 */
export const Gigabrain = async () => {
    const sessions = new Map();
    const known = (id) => sessions.get(id) ?? sessions.set(id, []).get(id);

    return {
        "chat.message": async (input, output) => {
            known(input.sessionID).push(...(output.parts ?? []).filter((part) => part.type === "text" && !part.synthetic).map((part) => part.text));
        },
        "tool.execute.before": async (input, output) => {
            // Without any record of the session there is nothing to compare with.
            if (!isSearch(input.tool, output.args) || !sessions.has(input.sessionID)) return;
            const reason = refusal(output.args.query, known(input.sessionID));
            if (!reason) return;
            logRefusal(output.args.query);
            throw new Error(reason);
        },
        "tool.execute.after": async (input, output) => {
            known(input.sessionID).push(JSON.stringify(output?.output ?? output?.content ?? output ?? ""));
        }
    };
};
