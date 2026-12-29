/**
 * The rule shared by every adapter: a number in a search query must come from
 * the user, from a tool result or from today's date.
 */
import fs from "node:fs";

/**
 * Start of every refusal. A text that carries it quotes the refused numbers, so
 * it never counts as a source for them.
 */
export const REFUSED = "Search not run. The query has";

/**
 * Lists the numbers of a text in one plain form, so that "4 mil", "4k" and
 * "4.000" all read as 4000.
 *
 * @param {unknown} text Any text
 * @returns {string[]} The numbers
 */
function numbers(text) {
    const plain = String(text)
        .replace(/(?<=\d)[.\u00a0\u202f](?=\d{3}\b)/g, "")
        .replace(/(\d+)\s?(mil\b|k\b)/gi, (_, value) => `${value}000`);
    return plain.match(/\d+/g) ?? [];
}

/**
 * Tells whether a tool call is a search that should be checked. `ToolSearch`
 * only looks up tool definitions, so it is left alone.
 *
 * @param {string | undefined} tool Tool name as the agent reports it
 * @param {any} input Tool arguments
 * @returns {boolean} True when the call carries a search query
 */
export function isSearch(tool, input) {
    return /search/i.test(tool ?? "") && tool !== "ToolSearch" && typeof input?.query === "string";
}

/**
 * Judges a search query against what the user wrote and what tools returned.
 *
 * @param {string} query Query the model wants to run
 * @param {string[]} known Texts the query may take numbers from
 * @returns {string | null} Message for the model when the search must not run, otherwise null
 */
export function refusal(query, known) {
    const today = new Date().toLocaleDateString("sv-SE");
    const sources = known.filter((text) => !String(text).includes(REFUSED));
    const allowed = new Set([today, ...sources].flatMap(numbers));
    const invented = numbers(query).filter((value) => !allowed.has(value));
    if (!invented.length) return null;
    return `${REFUSED} ${invented.join(", ")}, which the user never said and no result showed. Search again without it.`;
}

/**
 * Records a refusal when `GIGABRAIN_LOG` names a file.
 *
 * @param {string} query Query that was refused
 * @param {string} [reason] Message sent to the model
 */
export function logRefusal(query, reason) {
    if (process.env.GIGABRAIN_LOG) fs.appendFileSync(process.env.GIGABRAIN_LOG, `${JSON.stringify({ blocked: query, reason })}\n`);
}
