/** Remedy unit: each failed call is shown to the model once, at its latest place, with how many times it failed. */
import { type PiLike, type UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "With repeats collapsed, the model swaps between a few failed calls instead",
	does: "Shows each failed call once, at its latest copy, with the number of identical failures",
	lesson: "H4",
	evidence: "r1d basic check, collapse-repeats screen: esc1 @50 failed calls 521 -> 1,517, 86% of calls after a failure were one of the last six",
};

const NOTE = (n: number) => `\n\n[This exact call has failed ${n} times in this session with this result. ` +
	"Running it again will fail the same way: change the call, or fix what the result points at.]";

/** The single tool call an assistant message makes, or undefined. */
function soleCall(m: any): any {
	if (m?.role !== "assistant" || !Array.isArray(m.content)) return undefined;
	const calls = m.content.filter((b: any) => b?.type === "toolCall");
	return calls.length === 1 ? calls[0] : undefined;
}

const textOf = (m: any) => (m.content ?? []).filter((c: any) => c.type === "text").map((c: any) => c.text ?? "").join("");

/** The key of a failed call and its result at index i (call) and i + 1 (result), or undefined. */
function failedKey(messages: any[], i: number): string | undefined {
	const call = soleCall(messages[i]);
	const result = messages[i + 1];
	if (!call || result?.role !== "toolResult" || result.toolCallId !== call.id || !result.isError) return undefined;
	return `${call.name}\u0000${JSON.stringify(call.arguments ?? {})}\u0000${textOf(result)}`;
}

/** Messages with every failed call (same call, same result) kept only at its latest copy, noting the count. */
export function collapseCycles(messages: any[]): any[] {
	const count = new Map<string, number>();
	const last = new Map<string, number>();
	for (let i = 0; i < messages.length; i++) {
		const k = failedKey(messages, i);
		if (k === undefined) continue;
		count.set(k, (count.get(k) ?? 0) + 1);
		last.set(k, i);
		i += 1;
	}
	if (![...count.values()].some((n) => n > 1)) return messages;
	const out: any[] = [];
	for (let i = 0; i < messages.length; i++) {
		const k = failedKey(messages, i);
		if (k === undefined || count.get(k) === 1) {
			out.push(messages[i]);
			continue;
		}
		if (last.get(k) === i) {
			const kept = messages[i + 1];
			out.push(messages[i], { ...kept, content: [{ type: "text", text: textOf(kept) + NOTE(count.get(k)!) },
				...kept.content.filter((c: any) => c.type !== "text")] });
		}
		i += 1;
	}
	return out;
}

export function install(pi: PiLike): void {
	pi.on("context", (event: any) => {
		const messages = event?.messages;
		if (!Array.isArray(messages)) return undefined;
		const collapsed = collapseCycles(messages);
		return collapsed === messages ? undefined : { messages: collapsed };
	});
}

export default install;
