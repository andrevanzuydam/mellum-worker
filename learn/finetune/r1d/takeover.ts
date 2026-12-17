/**
 * Take-over for collecting corrections: the student runs until its first mistake, then the teacher takes the
 * rest of the run in the same session, from exactly the state the student's mistake left.
 *
 * A training tool, not a remedy: it changes which model answers, so a run that loads it measures nothing about
 * the student. The steps after the switch are the teacher's answers to the student's own situations; the builder
 * keeps them only when the run then passes its hidden grader.
 *
 * Mistake points (first one wins, then the extension goes quiet):
 *   - missing-file: a read of a file that does not exist (the student hunts instead of writing it);
 *   - shell-syntax: bash reports a syntax error (Python sent to the shell, and the like);
 *   - repeated-failure: the same call failing a second time;
 *   - change-failed: an edit or write that fails (text that matches nothing, a change that changes nothing, a bad
 *     path, a call cut off at the output limit), so the teacher shows the recovery from the student's own miss;
 *   - no-change-yet: `looksBeforeChange` look calls in a row with no file written or edited yet;
 *   - broken-file: a tool result shows a Python file that does not parse (SyntaxError, IndentationError, ruff's
 *     invalid-syntax), usually a string broken in transit through a write or edit call, so the teacher shows the repair.
 * A failing test run is normal work and is not a mistake. `points` (TAKEOVER_POINTS, comma-separated) narrows the
 * mistake points to the ones being collected; the rest pass as normal work.
 *
 * Once the teacher has taken over, the same call a third time (TAKEOVER_REPEAT_CAP) with no write or edit between is
 * blocked and the session ends: the b2 teacher ran one command up to 586 times until the deadline, and such a run
 * only burns the slot and, if it passes, teaches the loop.
 *
 *   TAKEOVER_TEACHER=lab/mellum TAKEOVER_LOG=<run>/takeover.jsonl pi ... -e learn/finetune/r1d/takeover.ts
 */
import { appendFileSync } from "node:fs";

type Seen = { toolName: string; input: any; isError: boolean; text: string };

const CHANGE_TOOLS = new Set(["write", "edit"]);
const WRITES_A_FILE = /(^|[;&|]\s*|\s)(cat|tee|printf|echo)\b[^\n]*(>|\btee\b)|\bcat\s*>|>\s*\S+\.\w+/;

const BROKEN_FILE = /^(?:E\s+)?(?:SyntaxError|IndentationError|TabError):|:\d+:\d+: invalid-syntax:/m;

export function createMistakeDetector({ looksBeforeChange = 8, points }: { looksBeforeChange?: number;
	points?: string[] } = {}) {
	const wanted = (reason: string | null) => (reason && (!points || points.includes(reason)) ? reason : null);
	const inner = rawDetector(looksBeforeChange);
	return { see: (r: Seen) => wanted(inner.see(r)) };
}

function rawDetector(looksBeforeChange: number) {
	let changed = false;
	let looks = 0;
	const failed = new Set<string>();
	return {
		see(r: Seen): string | null {
			if (BROKEN_FILE.test(r.text)) return "broken-file";
			const key = `${r.toolName} ${JSON.stringify(r.input ?? {})}`;
			if (r.isError && failed.has(key)) return "repeated-failure";
			if (r.isError) failed.add(key);
			if (r.toolName === "read" && r.isError && /ENOENT|no such file/i.test(r.text)) return "missing-file";
			if (r.toolName === "bash" && /syntax error near unexpected token|syntax error: unexpected/i.test(r.text)) {
				return "shell-syntax";
			}
			if (CHANGE_TOOLS.has(r.toolName) && r.isError) return "change-failed";
			const command = String(r.input?.command ?? "");
			if (CHANGE_TOOLS.has(r.toolName) || (r.toolName === "bash" && WRITES_A_FILE.test(command))) {
				changed = true;
				failed.clear(); // a change makes the next identical call a fresh attempt
				return null;
			}
			if (changed) return null;
			looks += 1;
			return looks >= looksBeforeChange ? "no-change-yet" : null;
		},
	};
}

const textOf = (content: any) =>
	(Array.isArray(content) ? content : []).filter((c) => c?.type === "text").map((c) => c.text ?? "").join("");

export default function install(pi: any) {
	const teacher = process.env.TAKEOVER_TEACHER ?? "lab/mellum";
	const log = process.env.TAKEOVER_LOG;
	const looks = Number(process.env.TAKEOVER_LOOKS ?? 8);
	const points = process.env.TAKEOVER_POINTS?.split(",").map((p) => p.trim()).filter(Boolean);
	const detector = createMistakeDetector({ looksBeforeChange: looks, points });
	let results = 0;
	let done = false;
	pi.on("tool_result", async (event: any, ctx: any) => {
		results += 1;
		if (done) return undefined;
		const reason = detector.see({ toolName: event.toolName, input: event.input, isError: !!event.isError,
			text: textOf(event.content) });
		if (!reason) return undefined;
		done = true;
		const [provider, ...rest] = teacher.split("/");
		const model = ctx?.modelRegistry?.find(provider, rest.join("/"));
		const switched = model ? await pi.setModel(model) : false;
		if (log) {
			appendFileSync(log, JSON.stringify({ reason, afterToolResults: results, toolName: event.toolName,
				input: event.input, teacher, switched, at: new Date().toISOString() }) + "\n");
		}
		return undefined;
	});
	const cap = Number(process.env.TAKEOVER_REPEAT_CAP ?? 3);
	const repeats = new Map<string, number>();
	pi.on("tool_call", (event: any, ctx: any) => {
		if (!done) return undefined;
		if (CHANGE_TOOLS.has(event.toolName)) {
			repeats.clear();
			return undefined;
		}
		const key = `${event.toolName} ${JSON.stringify(event.input ?? {})}`;
		const n = (repeats.get(key) ?? 0) + 1;
		repeats.set(key, n);
		if (n < cap) return undefined;
		if (log) {
			appendFileSync(log, JSON.stringify({ reason: "repeat-cap", afterToolResults: results, toolName: event.toolName,
				input: event.input, teacher, repeats: n, at: new Date().toISOString() }) + "\n");
		}
		ctx?.abort?.();
		ctx?.shutdown?.();
		return { block: true, reason: `The same call ${n} times with no change between: the session ends here.` };
	});
	// TAKEOVER_THINKING=off: the teacher answers with thinking off whatever the session's mode, once it has taken over.
	const thinking = process.env.TAKEOVER_THINKING;
	pi.on("before_provider_request", (event: any) => {
		const payload = event?.payload;
		if (!done || thinking !== "off" || !payload) return undefined;
		return { ...payload, chat_template_kwargs: { ...(payload.chat_template_kwargs ?? {}), enable_thinking: false } };
	});
}
