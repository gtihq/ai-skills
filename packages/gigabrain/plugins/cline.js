import { isSearch, logRefusal, refusal } from "../src/core.mjs";

/**
 * Cline plugin: skips a web search that carries a number the user never said and
 * no tool returned.
 */
export default {
    name: "gigabrain",
    manifest: {
        capabilities: ["hooks"]
    },
    hooks: {
        beforeTool({ tool, toolCall, input, snapshot }) {
            const name = tool?.name ?? toolCall?.toolName;
            if (!isSearch(name, input)) return undefined;
            const reason = refusal(input.query, knownTexts(snapshot?.messages));
            if (!reason) return undefined;
            logRefusal(input.query);
            return { skip: true, reason };
        }
    }
};

/**
 * Collects what the user wrote and what tools returned, never what the model wrote.
 *
 * @param messages Messages of the run snapshot
 * @returns The texts
 */
function knownTexts(messages) {
    return (messages ?? []).flatMap((message) => {
        const parts = Array.isArray(message.content) ? message.content : [{ type: "text", text: message.content }];
        return parts.flatMap((part) => {
            if (part.type === "tool-result") return [JSON.stringify(part.output ?? "")];
            return message.role === "user" && part.type === "text" ? [part.text ?? ""] : [];
        });
    });
}
