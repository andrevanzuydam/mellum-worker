/** Remedy unit: an edit whose old text misses only because of how an escape was read is matched the way the file
 * has it. Code in a tool call travels as a JSON string, and a model can write `"\t"` (a tab) where the file holds
 * backslash-t, `\\n` (backslash-n) where it holds a newline, or doubled backslashes where it holds single ones. The
 * JSON is valid, so nothing upstream can tell. When the old text is not in the file once as written, this tries
 * each other reading; if exactly one is in the file once, the edit uses it (new text read the same way) and the
 * result says what was changed. It steps back when the new text would leave a quote unpaired. Generic escaping rules: no path, name or text from any suite. */
import { readFileSync } from "node:fs";
import { isAbsolute, resolve } from "node:path";
import type { PiLike, UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "Quotes text with an escape read the wrong way (a tab for `\\t`, `\\n` for a newline), so the edit misses",
	does: "When an edit's old text is not in the file once, tries the other escape readings; uses the one found once and notes it",
	lesson: "H4",
	evidence: "edit probe (2026-12-01): lab Mellum wrote a tab for `\\t` on 17 of 18 edits with thinking on; unmeasured on a suite",
};

type Edit = { oldText: string; newText: string };
type Reading = { name: string; read: (s: string) => string };

const READINGS: Reading[] = [
	{ name: "a tab as backslash-t", read: (s) => s.replace(/\t/g, "\\t") },
	{ name: "backslash-n as a newline", read: (s) => s.replace(/\\n/g, "\n") },
	{ name: "a newline as backslash-n", read: (s) => s.replace(/\n/g, "\\n") },
	{ name: "doubled backslashes as single ones", read: (s) => s.replace(/\\\\/g, "\\") },
	{ name: "single backslashes as doubled ones", read: (s) => s.replace(/\\/g, "\\\\") },
	{ name: "a tab as backslash-t and a newline as backslash-n", read: (s) => s.replace(/\t/g, "\\t").replace(/\n/g, "\\n") },
];

const once = (file: string, text: string) => text.length > 0 && file.split(text).length === 2;
/** Whether the quotes in `a` and `b` pair up alike: an edit that changes the parity of either quote count would
 * leave a string open, so the fallback does not apply it (the edit then fails and the model tries again). */
const sameQuoteParity = (a: string, b: string) =>
	['"', "'"].every((q) => (a.split(q).length - b.split(q).length) % 2 === 0);

/** The edits with each old text that is not in `file` once replaced by the one other escape reading that is. */
export function fixEdits(file: string, edits: Edit[]): { edits: Edit[]; notes: string[] } {
	const notes: string[] = [];
	const out = edits.map((edit) => {
		if (typeof edit?.oldText !== "string" || once(file, edit.oldText)) return edit;
		const hits = new Map<string, Reading>();
		for (const r of READINGS) {
			const text = r.read(edit.oldText);
			if (text !== edit.oldText && once(file, text) && !hits.has(text)) hits.set(text, r);
		}
		if (hits.size !== 1) return edit;
		const [[oldText, r]] = [...hits];
		const newText = typeof edit.newText === "string" ? r.read(edit.newText) : edit.newText;
		if (typeof newText === "string" && !sameQuoteParity(oldText, newText)) return edit;
		notes.push(`the old text was not in the file as written; read with ${r.name} it was found once, so the edit used ` +
			`that. In a JSON string the file's backslash-t is written "\\\\t", and a newline "\\n".`);
		return { ...edit, oldText, newText };
	});
	return { edits: out, notes };
}

export function install(pi: PiLike): void {
	const pending = new Map<string, string[]>();
	pi.on("tool_call", (event: any, ctx?: any) => {
		if (event?.toolName !== "edit" || !event.input) return undefined;
		const input = event.input;
		const path = typeof input.path === "string" ? input.path : "";
		let file: string;
		try {
			file = readFileSync(isAbsolute(path) ? path : resolve(ctx?.cwd ?? process.cwd(), path), "utf8");
		} catch {
			return undefined;
		}
		const single = !Array.isArray(input.edits) && typeof input.oldText === "string";
		const edits: Edit[] = single ? [{ oldText: input.oldText, newText: input.newText }] : input.edits ?? [];
		const fixed = fixEdits(file, edits);
		if (!fixed.notes.length) return undefined;
		if (single) Object.assign(input, fixed.edits[0]);
		else input.edits = fixed.edits;
		pending.set(event.toolCallId, fixed.notes);
		return undefined;
	});
	pi.on("tool_result", (event: any) => {
		const notes = pending.get(event?.toolCallId);
		if (!notes) return undefined;
		pending.delete(event.toolCallId);
		const content: any[] = event.content ?? [];
		const text = content.filter((c) => c.type === "text").map((c) => c.text ?? "").join("");
		const note = notes.map((n) => `\n\n[note: ${n}]`).join("");
		return { content: [{ type: "text", text: text + note }, ...content.filter((c) => c.type !== "text")] };
	});
}

export default (pi: PiLike) => install(pi);
