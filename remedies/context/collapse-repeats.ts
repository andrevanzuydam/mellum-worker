/** Remedy unit: a failed call repeated in a row is shown to the model once, with how many times it failed. */
import { type PiLike, type UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "Once a failed call is repeated in the context, it keeps repeating it",
	does: "Shows a failed call repeated in a row once, with the number of failures",
	lesson: "H4",
	evidence: "r1d basic check: repeat after a repeat 78%, after a change 23% (thinking off)",
};

const NOTE = (n: number) => `\n\n[This exact call has failed ${n} times in a row with this result. ` +
	"Running it again will fail the same way: change the call, or fix what the result points at.]";

/** The single tool call an assistant message makes, or undefined. */
function soleCall(m: any): any {
	if (m?.role !== "assistant" || !Array.isArray(m.content)) return undefined;
	const calls = m.content.filter((b: any) => b?.type === "toolCall");
	return calls.length === 1 ? calls[0] : undefined;
}

const key = (call: any) => `${call.name}\u0000${JSON.stringify(call.arguments ?? {})}`;
const textOf = (m: any) => (m.content ?? []).filter((c: any) => c.type === "text").map((c: any) => c.text ?? "").join("");

/** Messages with each run of identical failed calls (call and result in a row) collapsed to its latest copy. */
export function collapseRepeats(messages: any[]): any[] {
	const out: any[] = [];
	let changed = false;
	for (let i = 0; i < messages.length; i++) {
		const call = soleCall(messages[i]);
		const result = messages[i + 1];
		const failed = call && result?.role === "toolResult" && result.toolCallId === call.id && result.isError;
		if (!failed) {
			out.push(messages[i]);
			continue;
		}
		let n = 1;
		let last = i;
		for (let j = i + 2; j + 1 < messages.length; j += 2) {
			const next = soleCall(messages[j]);
			const res = messages[j + 1];
			if (!next || key(next) !== key(call) || res?.role !== "toolResult" || res.toolCallId !== next.id || !res.isError) break;
			if (textOf(res) !== textOf(result)) break;
			n += 1;
			last = j;
		}
		if (n === 1) {
			out.push(messages[i], result);
		} else {
			const kept = messages[last + 1];
			out.push(messages[last], { ...kept, content: [{ type: "text", text: textOf(kept) + NOTE(n) }, ...kept.content.filter((c: any) => c.type !== "text")] });
			changed = true;
		}
		i = last + 1;
	}
	return changed ? out : messages;
}

export function install(pi: PiLike): void {
	pi.on("context", (event: any) => {
		const messages = event?.messages;
		if (!Array.isArray(messages)) return undefined;
		const collapsed = collapseRepeats(messages);
		return collapsed === messages ? undefined : { messages: collapsed };
	});
}

export default install;
