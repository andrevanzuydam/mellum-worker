/** Remedy unit: a read of a file the model has already seen whole, and that has not changed since, gets a short note
 * in place of the same text again. */
import { existsSync, readFileSync, statSync } from "node:fs";
import { resolve } from "node:path";
import { type PiLike, type UnitMeta } from "../install.ts";
import { LIMIT } from "../context/trim-tool-output.ts";

export const meta: UnitMeta = {
	pathology: "Reads the same unchanged files again and again instead of making the edit",
	does: "Answers a read of an unchanged file it has already read whole with a note saying so, not the text again",
	lesson: "H4",
	evidence: "r1d basic check, u900-t5 thinking off: 6 of 20 failures scaffolded then re-read unchanged files (one 119 times), stub never filled",
};

/** A read with no offset or limit shows the whole file. */
const whole = (input: any) => input?.offset === undefined && input?.limit === undefined;

/** A tracker for one session under `cwd`: given a read's input, the note to show instead, or undefined. */
export function tracker(cwd: string): (input: any, text?: string) => string | undefined {
	const seen = new Map<string, { content: string; reads: number }>();
	return (input: any) => {
		const raw = String(input?.path ?? "");
		if (!raw) return undefined;
		const full = resolve(cwd, raw);
		if (!existsSync(full) || !statSync(full).isFile()) return undefined;
		const content = readFileSync(full, "utf8");
		const rec = seen.get(full);
		if (rec && rec.content === content) {
			const n = rec.reads++;
			return `[${raw} has not changed since you read it, and you have read it ${n} time${n === 1 ? "" : "s"} ` +
				"already; its text is in your earlier read. Reading it again shows the same text. Use what you have: " +
				"change the file with `edit`, or run the tests with `bash`.]";
		}
		if (whole(input) && content.length <= LIMIT) seen.set(full, { content, reads: 1 });
		else seen.delete(full);
		return undefined;
	};
}

export function install(pi: PiLike): void {
	const seen = tracker(process.cwd());
	pi.on("tool_result", (event: any) => {
		if (event?.toolName !== "read" || event.isError) return undefined;
		const note = seen(event.input);
		if (note === undefined) return undefined;
		const content: any[] = event.content ?? [];
		return { content: [{ type: "text", text: note }, ...content.filter((c) => c.type !== "text")] };
	});
}

export default install;
