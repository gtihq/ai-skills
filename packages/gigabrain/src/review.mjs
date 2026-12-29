/**
 * The three checks built on the judge. Each one returns a message for the model,
 * or null when there is nothing to say.
 */
import { refusal, REFUSED } from "./core.mjs";

const QUERY = `A model is about to run a web search for a user. List the names of places, shops, brands, companies, products or people in "query" that appear neither in "said" nor in "results", and that narrow the search to something the user did not ask for.
Words for the kind of thing wanted are not names. Translations, abbreviations such as a state code, obvious expansions of what the user wrote and names of the places one searches, such as Google, maps or review sites, are fine.
JSON: {"unsupported": ["..."]}`;

const ANSWER = `A model searched the web and wrote "answer" for a user. List the specific facts in "answer" that neither "said" nor "results" support: prices, dates, times, addresses, phone numbers, versions, quantities, links, and names of businesses or products presented as found.
General knowledge, advice, list numbering, simple arithmetic on supported values, statements that say they are uncertain or not found, and remarks about which searches were made or refused are fine. Quote each unsupported fact briefly.
JSON: {"unsupported": ["..."]}`;

const TERMS = `List the words or expressions in "message" whose meaning or current facts a model should look up on the web before answering: recent internet slang, memes, new releases, new products or options. Ordinary words, well known technology, services and companies, and names inside code are not listed. Usually the list is empty.
JSON: {"terms": ["..."]}`;

/**
 * Keeps the non-empty strings of a list the judge returned.
 *
 * @param {unknown} list Value of the reply
 * @returns {string[]} At most eight strings
 */
function strings(list) {
    return Array.isArray(list) ? list.filter((item) => typeof item === "string" && item.trim()).slice(0, 8) : [];
}

/**
 * Judges a search query: numbers without a model, then names with the judge.
 *
 * @param {string} query Query the model wants to run
 * @param {string[]} said What the user wrote
 * @param {string[]} results What tools returned
 * @param {((instruction: string, data: object) => Promise<any>) | null} judge Second model, if configured
 * @returns {Promise<string | null>} Why the search must not run, otherwise null
 */
export async function reviewQuery(query, said, results, judge) {
    const numbers = refusal(query, [...said, ...results]);
    if (numbers || !judge) return numbers;
    const found = [...said, ...results].join("\n").toLowerCase();
    const names = strings((await judge(QUERY, { query, said, results: results.filter((text) => !text.includes(REFUSED)) })).unsupported)
        .filter((name) => query.toLowerCase().includes(name.toLowerCase()) && !found.includes(name.toLowerCase()));
    if (!names.length) return null;
    return `${REFUSED} ${names.map((name) => `"${name}"`).join(", ")}, which the user never said and no result showed. Search again without it.`;
}

/**
 * Judges a final answer: links without a model, then the other facts with the
 * judge.
 *
 * @param {string} answer Text the model is about to give
 * @param {string[]} said What the user wrote
 * @param {string[]} results What searches and pages returned
 * @param {((instruction: string, data: object) => Promise<any>) | null} judge Second model, if configured
 * @returns {Promise<string | null>} What the model has to fix, otherwise null
 */
export async function reviewAnswer(answer, said, results, judge) {
    if (!judge) return null;
    // A source often shows a site without "https://" or "www.", so those do not count.
    const bare = (text) => text.toLowerCase().replace(/https?:\/\/(www\.)?|www\./g, "");
    const known = bare([...said, ...results].join("\n"));
    const links = (answer.match(/https?:\/\/[^\s)\]>"'`]+/g) ?? []).map((link) => link.replace(/[.,;:]+$/, "")).filter((link) => !known.includes(bare(link).replace(/\/$/, "")));
    const facts = strings((await judge(ANSWER, { answer, said, results })).unsupported);
    const unsupported = [...new Set([...links, ...facts])];
    if (!unsupported.length) return null;
    return `Before this answer reaches the user: nothing the user wrote or a search returned supports ${unsupported.map((item) => `"${item}"`).join(", ")}. Write the whole answer again, in the user's language. Remove each of these, or confirm it with a search, or say plainly that you did not find it. Do not mention this check.`;
}

/**
 * Finds the terms of a message that should be searched before answering.
 *
 * @param {string} message What the user just wrote
 * @param {((instruction: string, data: object) => Promise<any>) | null} judge Second model, if configured
 * @returns {Promise<string | null>} Note to add to the context, otherwise null
 */
export async function reviewTerms(message, judge) {
    // A long message is mostly pasted material, and reading it would slow every paste.
    if (!judge || message.length > 2000) return null;
    const terms = strings((await judge(TERMS, { message })).terms).filter((term) => message.toLowerCase().includes(term.toLowerCase()));
    if (!terms.length) return null;
    return `The message uses ${terms.map((term) => `"${term}"`).join(", ")}. Search the web for what it means or for its current facts before answering, and if you do not find it, say so instead of guessing.`;
}
