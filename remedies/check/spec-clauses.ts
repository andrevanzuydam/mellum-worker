/** Remedy unit (check): splits the task's spec into its clauses and, when the model tries to finish, names every
 * clause its own tests under `tests/` do not touch yet, and sends it back to test and fix them. Agnostic: the
 * clauses and the names it looks for come from the user's prompt at run time; the unit holds no requirement, name
 * or value of its own. */
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import type { PiLike, UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "Builds the spec's first clause and drops a later one, and its own tests never name the dropped one",
	does: "At finish, lists each spec clause whose backticked names no test uses yet, and sends it back to test them",
	lesson: "H4",
	evidence: "r1d basic check, u900-t6dw: failing modules missed a later clause (`key=`, no-mutate, a format); unmeasured",
};

/** How many times the unit sends the model back before it lets the run finish anyway. */
export const MAX_SENDS = 3;

export interface Clause {
	text: string;
	/** What a test must contain to count as testing this clause; empty for a clause with no backticked names. */
	needs: string[];
}

const FILE = /^[\w./-]*(\/|\.[a-z]{1,5})$/;

/** What a backticked name asks a test to contain, or undefined for a file or folder path. */
function need(span: string): string | undefined {
	const s = span.trim();
	if (!s || FILE.test(s)) return undefined;
	const call = /^([A-Za-z_]\w*)\(.*\)$/s.exec(s);
	if (call) return `${call[1]}(`;
	const quoted = /^(["'])(.*)\1$/s.exec(s);
	if (quoted) return quoted[2];
	return s;
}

/** The spec's clauses: sentences, and the parts of a sentence a semicolon separates. A clause that names only files
 * or folders (where to put the code, where the tests go) is not a requirement and is left out. */
export function clauses(spec: string): Clause[] {
	// A signature's parameter names say nothing a test must spell out: a test calls `f(5, 1)`, not `f(low=5)`.
	const params = new Set<string>();
	for (const m of spec.matchAll(/`[A-Za-z_]\w*\(([^`)]*)\)`/g)) {
		for (const p of m[1].split(",")) {
			const name = p.trim().split(/[=:\s]/)[0].replace(/^\*+/, "");
			if (name) params.add(name);
		}
	}
	const spans: string[] = [];
	const masked = spec.replace(/`[^`\n]*`/g, (m) => `\u0000${spans.push(m) - 1}\u0000`);
	const out: Clause[] = [];
	for (const para of masked.split(/\n\s*\n/)) {
		for (const piece of para.replace(/\s*\n\s*/g, " ").split(/(?<=[.!?;])\s+/)) {
			const text = piece.trim().replace(/\u0000(\d+)\u0000/g, (_, i) => spans[Number(i)]);
			if (!text) continue;
			const names = [...text.matchAll(/`([^`\n]*)`/g)].map((m) => m[1]);
			const kept = names.map(need).filter((n): n is string => n !== undefined);
			if (names.length > 0 && kept.length === 0) continue; // names only files or folders
			const needs = kept.filter((n) => n !== "" && !params.has(n));
			out.push({ text, needs: [...new Set(needs)] });
		}
	}
	return out;
}

/** The text of every Python file under `dir`. */
function testsText(dir: string): string {
	if (!existsSync(dir)) return "";
	let all = "";
	for (const name of readdirSync(dir)) {
		const p = join(dir, name);
		const st = statSync(p);
		if (st.isDirectory()) all += testsText(p);
		else if (name.endsWith(".py")) all += readFileSync(p, "utf8") + "\n";
	}
	return all;
}

/** The message that sends the model back, or undefined to let it finish. `first` lists the clauses with no names. */
export function message(cs: Clause[], tests: string, first: boolean): string | undefined {
	const open = cs.filter((c) => c.needs.length > 0 && c.needs.some((n) => !tests.includes(n)));
	const unnamed = first ? cs.filter((c) => c.needs.length === 0) : [];
	if (open.length === 0 && unnamed.length === 0) return undefined;
	const lines = ["Before you finish, check the spec clause by clause."];
	if (open.length > 0) {
		lines.push("No test under tests/ uses what these clauses name yet:");
		for (const c of open) lines.push(`- ${c.text} (no test uses ${c.needs.filter((n) => !tests.includes(n)).map((n) => `\`${n}\``).join(", ")})`);
	}
	if (unnamed.length > 0) {
		lines.push("Check these clauses too:");
		for (const c of unnamed) lines.push(`- ${c.text}`);
	}
	lines.push("Add a test under tests/ for each clause, run the tests, and fix the code until they pass. Then finish.");
	return lines.join("\n");
}

export function install(pi: PiLike): void {
	let spec: Clause[] = [];
	let sent = 0;
	pi.on("before_agent_start", (event: any) => {
		const text = typeof event?.prompt === "string" ? event.prompt : "";
		if (text && spec.length === 0) spec = clauses(text);
		return undefined;
	});
	pi.on("agent_before_settle", (event: any, ctx: any) => {
		if (spec.length === 0 || sent >= MAX_SENDS) return undefined;
		const cwd = ctx && typeof ctx.cwd === "string" ? ctx.cwd : process.cwd();
		let msg: string | undefined;
		try {
			msg = message(spec, testsText(join(cwd, "tests")), sent === 0);
		} catch {
			return undefined; // never block a finish on the unit's own error
		}
		if (msg === undefined) return undefined;
		sent += 1;
		return {
			entries: [...(event?.entries ?? []), { type: "custom_message", customType: "spec-clauses", content: msg, display: true }],
			continue: true,
		};
	});
}

export default install;
