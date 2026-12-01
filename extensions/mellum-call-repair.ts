/**
 * mellum-call-repair: a tool call the server could not parse, left in the reply text, becomes a tool call again.
 *
 * A Hermes-style model writes each call as JSON between `<tool_call>` tags, and the server's parser turns it into
 * a structured call. When the model writes Python string literals in that JSON (`"oldText": """…"""`, `r"\d+"`,
 * `'ls'`), or a backslash JSON does not allow (`\\d` in a regex), the parser gives up and the whole call comes back as reply text, so Pi sees a turn with no call and the
 * step is lost. The edit probe (learn/finetune/r1d/edit_probe.py, 2026-12-01) saw Mellum do this on 20 of 20
 * docstring edits with thinking off and 5 of 20 with it on. At `message_end` this reads each such block, turns its
 * Python strings into JSON strings, and puts a tool call in its place. A reply whose calls the server parsed has no
 * `<tool_call>` text and is returned unchanged; a block it still cannot read leaves the reply as it was.
 */

type Part = { type: string; text?: string; [key: string]: unknown };
type Message = { role: string; content?: Part[] | string; stopReason?: string; [key: string]: unknown };

const BLOCK = /<tool_call>\s*([\s\S]*?)\s*(?:<\/tool_call>|$)/g;
let repaired = 0;

/** The text a Python string body holds: the usual backslash escapes read, any other backslash kept. A raw
 * string is read the same way, because the model writes them with JSON's doubled backslashes (`r"\\d"`). */
function unescape(body: string): string {
	const map: Record<string, string> = { n: "\n", t: "\t", r: "\r", "\\": "\\", '"': '"', "'": "'" };
	return body.replace(/\\([\s\S])/g, (all, c: string) => map[c] ?? all);
}

/** `src` with every Python string literal outside a JSON string rewritten as a JSON string. */
export function pythonStringsToJson(src: string): string {
	let out = "";
	let i = 0;
	while (i < src.length) {
		const c = src[i];
		const prev = i > 0 ? src[i - 1] : "";
		const raw = (c === "r" || c === "R") && (src[i + 1] === '"' || src[i + 1] === "'") && !/[\w]/.test(prev);
		const start = raw ? i + 1 : i;
		const q = src[start];
		if (q === '"' && !raw && src.slice(start, start + 3) !== '"""') {
			// an ordinary JSON string: copied, with a backslash JSON does not allow (`\\d`) kept as a backslash
			let j = start + 1;
			let body = "";
			while (j < src.length && src[j] !== '"') {
				if (src[j] === "\\") {
					const next = src[j + 1] ?? "";
					const valid = /["\\/bfnrt]/.test(next) || (next === "u" && /^[0-9a-fA-F]{4}$/.test(src.slice(j + 2, j + 6)));
					body += valid ? src.slice(j, j + 2) : "\\\\" + next;
					j += 2;
					continue;
				}
				body += src[j];
				j += 1;
			}
			out += '"' + body + '"';
			i = j + 1;
			continue;
		}
		if (q === '"' || q === "'") {
			const triple = src.slice(start, start + 3) === q.repeat(3);
			const open = triple ? 3 : 1;
			let j = start + open;
			while (j < src.length) {
				if (src[j] === "\\") { j += 2; continue; }
				if (triple ? src.slice(j, j + 3) === q.repeat(3) : src[j] === q) break;
				j += 1;
			}
			if (j >= src.length) return src; // unterminated: leave it for JSON.parse to reject
			out += JSON.stringify(unescape(src.slice(start + open, j)));
			i = j + open;
			// `"""…""""`: a closing run longer than three; the extra quotes are dropped
			if (triple) while (src[i] === q) i += 1;
			continue;
		}
		out += c;
		i += 1;
	}
	return out;
}

/** The call in one `<tool_call>` block, or undefined when it cannot be read as `{name, arguments}`. */
function readCall(json: string): { name: string; arguments: Record<string, unknown> } | undefined {
	for (const text of [json, pythonStringsToJson(json)]) {
		try {
			const value = JSON.parse(text);
			let args = value?.arguments ?? value?.parameters ?? {};
			if (typeof args === "string") args = JSON.parse(args);
			if (typeof value?.name === "string" && args && typeof args === "object" && !Array.isArray(args))
				return { name: value.name, arguments: args };
		} catch {
			// try the next reading
		}
	}
	return undefined;
}

/** The message with each `<tool_call>` block left in its text turned into a tool call. */
export function repairTextToolCalls<M extends Message>(message: M): M {
	if (message.role !== "assistant" || !Array.isArray(message.content)) return message;
	const content: Part[] = [];
	const calls: Part[] = [];
	for (const part of message.content) {
		const text = part.type === "text" ? part.text ?? "" : "";
		if (!text.includes("<tool_call>")) {
			content.push(part);
			continue;
		}
		for (const m of text.matchAll(BLOCK)) {
			const call = readCall(m[1]);
			if (!call) return message; // one block it cannot read: leave the reply as it was
			repaired += 1;
			calls.push({ type: "toolCall", id: `repaired_call_${repaired}`, ...call });
		}
		const rest = text.replace(BLOCK, "").trim();
		if (rest) content.push({ ...part, text: rest });
	}
	if (!calls.length) return message;
	return { ...message, content: [...content, ...calls], stopReason: "toolUse" };
}

export default function (pi: any): void {
	pi.on("message_end", (event: { message: Message }) => {
		const fixed = repairTextToolCalls(event.message);
		return fixed === event.message ? undefined : { message: fixed };
	});
}
