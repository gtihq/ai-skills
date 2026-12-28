import { isSearch, logRefusal, refusal } from "../src/core.mjs";

/**
 * OpenCode 2 plugin: refuses a web search that carries a number the user never
 * said and no tool returned.
 */
export default {
    id: "gigabrain",
    async setup(ctx) {
        await ctx.tool.hook("execute.before", async (event) => {
            if (!isSearch(event.tool, event.input)) return;
            const messages = await ctx.session.context({ sessionID: event.sessionID });
            const reason = refusal(event.input.query, knownTexts(messages));
            if (!reason) return;
            logRefusal(event.input.query);
            throw new Error(reason);
        });
    }
};

/**
 * Collects what the user wrote and what tools returned, never what the model wrote.
 *
 * @param {any} messages Session messages as `ctx.session.context` returns them
 * @returns {string[]} The texts
 */
function knownTexts(messages) {
    const list = Array.isArray(messages) ? messages : (messages?.data ?? []);
    return list.flatMap((message) => {
        if (message.type === "user") return [message.text ?? ""];
        return (message.content ?? []).filter((part) => part.type === "tool").map((part) => JSON.stringify(part.state?.content ?? part.state?.result ?? ""));
    });
}
