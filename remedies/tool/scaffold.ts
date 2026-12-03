/** Remedy unit: a `scaffold` tool that creates a named Python module with a stub per function, and its test file. */
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { basename, dirname, join, relative, resolve } from "node:path";
import { keepingTools, type UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "Never creates the module the task names, or loses it composing a whole file in one call",
	does: "Adds a scaffold tool: one short call creates the module with a stub per function, and its test file",
	lesson: "H4",
	evidence: "r1d basic check, u900-t3 thinking off: the named module missing in 7 of 8 sessions, 1 write call in 8",
};

const SIGNATURE = /^[A-Za-z_]\w*\(.*\)$/s;

/** Create the module (and tests/test_<name>.py) under `cwd`; returns the text the model sees. Never overwrites. */
export function scaffold(cwd: string, params: any): string {
	const raw = String(params?.module ?? "").trim();
	const functions: string[] = (Array.isArray(params?.functions) ? params.functions : []).map((f: any) => String(f).trim());
	const path = raw.endsWith(".py") ? raw : `${raw}.py`;
	const full = resolve(cwd, path);
	const rel = relative(resolve(cwd), full);
	if (!raw || rel.startsWith("..") || rel === "") {
		return `Not created: \`${raw}\` must be a module path inside the project, such as \`stats\` or \`pkg/stats.py\`.`;
	}
	if (!functions.length) return "Not created: give at least one function signature, such as `median(numbers)`.";
	const bad = functions.filter((f) => !SIGNATURE.test(f));
	if (bad.length) {
		return `Not created: ${bad.map((f) => `\`${f}\``).join(", ")} is not a signature. Write each one as ` +
			"`name(arguments)`, such as `chunk(items, size)`.";
	}
	if (existsSync(full)) return `Not created: ${rel} already exists. Read it, then change it with edit.`;
	const names = functions.map((f) => f.slice(0, f.indexOf("(")));
	mkdirSync(dirname(full), { recursive: true });
	writeFileSync(full, functions.map((f, i) => `def ${f}:\n    raise NotImplementedError("${names[i]}")\n`).join("\n\n"));
	const stem = basename(rel, ".py");
	const dotted = rel.slice(0, -3).split(/[\\/]/).join(".");
	const testRel = join("tests", `test_${stem}.py`);
	const testFull = join(cwd, testRel);
	let tests = `${testRel} already exists, so it was left alone`;
	if (!existsSync(testFull)) {
		mkdirSync(dirname(testFull), { recursive: true });
		writeFileSync(testFull, `from ${dotted} import ${names.join(", ")}\n\n\n` + names.map((n) =>
			`def test_${n}():\n    raise NotImplementedError("write the test for ${n}")\n`).join("\n\n"));
		tests = `${testRel} imports them, with one test stub each`;
	}
	return `Created ${rel} with ${names.map((n) => `\`${n}\``).join(", ")}; each body is ` +
		"`raise NotImplementedError(\"<name>\")`. " + `${tests}. Next: edit each \`raise NotImplementedError(...)\` ` +
		"line into the real body, replace the test stubs with real tests, and run the tests.";
}

export function install(pi: any): void {
	keepingTools(pi).registerTool({
		name: "scaffold",
		label: "Scaffold a module",
		description:
			"Create a NEW Python module with one stub per function, and its test file under tests/. Use it instead of " +
			"write or edit when the file does not exist yet. Then fill each stub in with edit. It never overwrites a file.",
		parameters: {
			type: "object",
			properties: {
				module: { type: "string", description: "module path in the project, e.g. 'stats' or 'pkg/stats.py'" },
				functions: { type: "array", items: { type: "string" }, description: "signatures, e.g. ['median(numbers)']" },
			},
			required: ["module", "functions"],
			additionalProperties: false,
		},
		async execute(_id: string, params: any) {
			return { content: [{ type: "text", text: scaffold(process.cwd(), params) }] };
		},
	});
}

export default install;
