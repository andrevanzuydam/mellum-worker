import assert from "node:assert/strict";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import install, { createMistakeDetector } from "../learn/finetune/r1d/takeover.ts";

const result = (toolName, input, { isError = false, text = "" } = {}) => ({ toolName, input, isError, text });

test("a read of a missing file is a mistake point", () => {
	const d = createMistakeDetector();
	assert.equal(d.see(result("read", { path: "specs/roadmap.md" }, { text: "# roadmap" })), null);
	const hit = d.see(result("read", { path: "app.py" }, { isError: true, text: "ENOENT: no such file or directory, access '/w/app.py'" }));
	assert.equal(hit, "missing-file");
});

test("a read error that is not a missing file is not one", () => {
	const d = createMistakeDetector();
	assert.equal(d.see(result("read", { path: "specs" }, { isError: true, text: "EISDIR: illegal operation on a directory" })), null);
});

test("a shell syntax error is a mistake point", () => {
	const d = createMistakeDetector();
	const text = "/bin/bash: -c: line 0: syntax error near unexpected token `sys.path'\nCommand exited with code 2";
	assert.equal(d.see(result("bash", { command: "import sys; print(sys.path)" }, { isError: true, text })), "shell-syntax");
});

test("a failing test run is normal work, not a mistake", () => {
	const d = createMistakeDetector();
	assert.equal(d.see(result("bash", { command: "uv run python -m pytest tests" }, { isError: true, text: "1 failed\nCommand exited with code 1" })), null);
});

test("the same failing call twice is a mistake point", () => {
	const d = createMistakeDetector();
	const fail = () => result("bash", { command: "uv run --version" }, { isError: true, text: "Command exited with code 1" });
	assert.equal(d.see(fail()), null);
	assert.equal(d.see(fail()), "repeated-failure");
});

test("the same failing test run after an edit is work, not a repeat", () => {
	const d = createMistakeDetector();
	const tests = () => result("bash", { command: "uv run python -m pytest tests" }, { isError: true, text: "1 failed" });
	assert.equal(d.see(tests()), null);
	assert.equal(d.see(result("edit", { path: "app.py", oldText: "a", newText: "b" })), null);
	assert.equal(d.see(tests()), null);
});

test("too many looks before the first change is a mistake point; a write resets nothing after", () => {
	const d = createMistakeDetector({ looksBeforeChange: 3 });
	assert.equal(d.see(result("bash", { command: "ls -la" })), null);
	assert.equal(d.see(result("read", { path: "a.md" })), null);
	assert.equal(d.see(result("bash", { command: "cat b.md" })), "no-change-yet");
	const later = createMistakeDetector({ looksBeforeChange: 3 });
	later.see(result("write", { path: "x.py", content: "" }));
	for (let i = 0; i < 5; i++) assert.equal(later.see(result("read", { path: "x.py" })), null);
});

test("a bash command that writes a file counts as a change", () => {
	const d = createMistakeDetector({ looksBeforeChange: 2 });
	assert.equal(d.see(result("bash", { command: "ls" })), null);
	assert.equal(d.see(result("bash", { command: "cat > app.py <<'EOF'\nx = 1\nEOF" })), null);
	assert.equal(d.see(result("read", { path: "app.py" })), null);
});

test("a change that fails is a mistake point the first time: no match, no change, a bad path, a cut-off call", () => {
	const texts = [
		"Could not find the exact text in a.py. The old text must match exactly including all whitespace and newlines.",
		"No changes made to a.py. The replacement produced identical content.",
		"ENOENT: no such file or directory, mkdir '/tests'",
		'Tool call "write" was not executed: the response hit the output token limit, so its arguments may be truncated',
	];
	for (const [i, text] of texts.entries()) {
		const d = createMistakeDetector();
		const tool = i % 2 ? "write" : "edit";
		assert.equal(d.see(result(tool, { path: "a.py" }, { isError: true, text })), "change-failed", text);
	}
});


test("a Python file that does not parse is a mistake point, from pytest, ruff or python", () => {
	const texts = [
		"ERROR collecting tests/test_initials.py\nE     assert initials('ada') == 'A.''\nE                                 ^\nE   SyntaxError: unterminated string literal (detected at line 4)\n1 error in 0.05s",
		"initials.py:3:20: invalid-syntax: Expected ')', found newline",
		'  File "/w/roman.py", line 7\n    else\n        ^\nIndentationError: expected an indented block after \'else\' statement on line 6',
	];
	for (const text of texts) {
		const d = createMistakeDetector();
		assert.equal(d.see(result("bash", { command: "uv run python -m pytest" }, { isError: true, text })), "broken-file", text);
	}
});

test("a test that fails on an assertion is still normal work", () => {
	const d = createMistakeDetector();
	const text = "E   AssertionError: assert 'SyntaxError' == 'x'\nFAILED tests/test_a.py::test_a\n1 failed";
	assert.equal(d.see(result("bash", { command: "uv run python -m pytest" }, { isError: true, text })), null);
});

test("points can be narrowed to the ones being collected", () => {
	const d = createMistakeDetector({ points: ["broken-file"] });
	assert.equal(d.see(result("read", { path: "app.py" }, { isError: true, text: "ENOENT: no such file" })), null);
	for (let i = 0; i < 12; i++) assert.equal(d.see(result("bash", { command: "ls" })), null);
	const text = "E   SyntaxError: unterminated string literal (detected at line 4)";
	assert.equal(d.see(result("bash", { command: "pytest" }, { isError: true, text })), "broken-file");
});

test("a broken file seen on a repeated call is still a broken file", () => {
	const d = createMistakeDetector({ points: ["broken-file"] });
	const run = () => result("bash", { command: "pytest -v" }, { isError: true, text: "E   SyntaxError: invalid syntax" });
	assert.equal(d.see(result("bash", { command: "pytest -v" }, { isError: true, text: "Command exited with code 4" })), null);
	assert.equal(d.see(run()), "broken-file");
});

function fakePi() {
	const handlers = {};
	const pi = {
		chosen: [],
		on: (name, fn) => { handlers[name] = fn; },
		setModel: async (m) => { pi.chosen.push(m); return true; },
	};
	return { pi, fire: (name, event, ctx) => handlers[name](event, ctx) };
}

test("the extension switches to the teacher once, at the first mistake, and logs where", async () => {
	const log = join(mkdtempSync(join(tmpdir(), "takeover-")), "takeover.jsonl");
	process.env.TAKEOVER_LOG = log;
	process.env.TAKEOVER_TEACHER = "lab/mellum";
	const teacher = { provider: "lab", id: "mellum" };
	const ctx = { modelRegistry: { find: (p, id) => (p === "lab" && id === "mellum" ? teacher : undefined) } };
	const { pi, fire } = fakePi();
	install(pi);
	const ev = (toolName, input, isError, text) => ({ toolName, input, isError, content: [{ type: "text", text }] });
	await fire("tool_result", ev("bash", { command: "ls" }, false, "a"), ctx);
	assert.deepEqual(pi.chosen, []);
	await fire("tool_result", ev("read", { path: "app.py" }, true, "ENOENT: no such file"), ctx);
	await fire("tool_result", ev("read", { path: "b.py" }, true, "ENOENT: no such file"), ctx);
	assert.deepEqual(pi.chosen, [teacher]);
	const lines = readFileSync(log, "utf8").trim().split("\n").map((l) => JSON.parse(l));
	assert.equal(lines.length, 1);
	assert.equal(lines[0].reason, "missing-file");
	assert.equal(lines[0].afterToolResults, 2);
	assert.equal(lines[0].teacher, "lab/mellum");
	assert.equal(lines[0].switched, true);
});


test("TAKEOVER_THINKING=off turns thinking off in the teacher's requests only", async () => {
	process.env.TAKEOVER_LOG = "";
	process.env.TAKEOVER_TEACHER = "lab/mellum";
	process.env.TAKEOVER_THINKING = "off";
	const ctx = { modelRegistry: { find: () => ({ provider: "lab", id: "mellum" }) } };
	const { pi, fire } = fakePi();
	install(pi);
	const payload = { messages: [], chat_template_kwargs: { enable_thinking: true, preserve_thinking: true } };
	assert.equal(await fire("before_provider_request", { payload }, ctx), undefined);
	await fire("tool_result", { toolName: "read", input: { path: "a.py" }, isError: true,
		content: [{ type: "text", text: "ENOENT: no such file" }] }, ctx);
	await fire("tool_result", { toolName: "read", input: { path: "b.py" }, isError: true,
		content: [{ type: "text", text: "ENOENT: no such file" }] }, ctx);
	const out = await fire("before_provider_request", { payload }, ctx);
	assert.deepEqual(out.chat_template_kwargs, { enable_thinking: false, preserve_thinking: true });
	delete process.env.TAKEOVER_THINKING;
});

test("after the take-over, the teacher making the same call a third time with no change between ends the session", async () => {
	const log = join(mkdtempSync(join(tmpdir(), "takeover-")), "takeover.jsonl");
	process.env.TAKEOVER_LOG = log;
	process.env.TAKEOVER_TEACHER = "lab/mellum";
	let ended = 0;
	const ctx = { modelRegistry: { find: () => ({ provider: "lab", id: "mellum" }) }, abort: () => {},
		shutdown: () => { ended += 1; } };
	const { pi, fire } = fakePi();
	install(pi);
	const call = (toolName, input) => fire("tool_call", { toolName, input }, ctx);
	// before the take-over the student's repeats are not the teacher's loop
	for (let i = 0; i < 4; i++) assert.equal(await call("bash", { command: "ls" }), undefined);
	await fire("tool_result", { toolName: "read", input: { path: "a.py" }, isError: true,
		content: [{ type: "text", text: "ENOENT: no such file" }] }, ctx);
	assert.equal(ended, 0);
	const pytest = { command: "pytest -v" };
	assert.equal(await call("bash", pytest), undefined);
	assert.equal(await call("bash", pytest), undefined);
	assert.equal(await call("edit", { path: "a.py", edits: [] }), undefined); // a change: the next run is fresh
	assert.equal(await call("bash", pytest), undefined);
	assert.equal(await call("bash", pytest), undefined);
	const out = await call("bash", pytest);
	assert.equal(out.block, true);
	assert.equal(ended, 1);
	const lines = readFileSync(log, "utf8").trim().split("\n").map((l) => JSON.parse(l));
	assert.equal(lines.at(-1).reason, "repeat-cap");
	assert.deepEqual(lines.at(-1).input, pytest);
});
