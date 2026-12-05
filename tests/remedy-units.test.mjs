import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

/** A fake Pi that records what a unit installs, so a test can prove a unit installs its own
 * hook and nothing else, then drive that hook. */
function fakePi() {
	const handlers = {};
	const tools = [];
	return {
		handlers,
		tools,
		on(event, handler) { (handlers[event] ??= []).push(handler); },
		registerTool(tool) { tools.push(tool); },
		events() { return Object.keys(handlers).sort(); },
		fire(event, payload) { return handlers[event]?.map((h) => h(payload)).find((r) => r !== undefined); },
	};
}

const GUARDS = [
	"foreground-server",
	"no-live-server",
	"repeat-loops",
	"outside-workspace",
	"whole-file-rewrite",
	"turn-cap",
	"foreign-process",
];

for (const name of GUARDS) {
	test(`guard/${name} installs one tool_call hook and nothing else`, async () => {
		const unit = await import(`../remedies/guard/${name}.ts`);
		const pi = fakePi();
		unit.default(pi);
		assert.deepEqual(pi.events(), ["tool_call"]);
		assert.equal(pi.handlers.tool_call.length, 1);
		assert.equal(pi.tools.length, 0);
	});
}

test("every unit carries the metadata the remedies list is generated from", async () => {
	for (const path of [...GUARDS.map((n) => `guard/${n}`), "nudge/empty-turn", "nudge/redirect-followed"]) {
		const { meta } = await import(`../remedies/${path}.ts`);
		for (const key of ["pathology", "does", "lesson", "evidence"]) {
			assert.equal(typeof meta[key], "string", `${path} meta.${key}`);
		}
		for (const key of ["pathology", "does", "evidence"]) {
			assert.ok(meta[key].length > 0, `${path} meta.${key} empty`); // lesson is "" when none teaches it yet
		}
	}
});

test("guard/repeat-loops blocks the sixth identical read and forgets after a write", async () => {
	const pi = fakePi();
	(await import("../remedies/guard/repeat-loops.ts")).default(pi);
	const ls = { toolName: "ls", input: { path: "." } };
	for (let i = 0; i < 5; i++) assert.equal(pi.fire("tool_call", ls), undefined);
	assert.equal(pi.fire("tool_call", ls)?.block, true);
	pi.fire("tool_call", { toolName: "write", input: { path: "a.py", content: "" } });
	assert.equal(pi.fire("tool_call", ls), undefined);
});

test("guard/foreground-server blocks `python app.py` and allows it backgrounded", async () => {
	const pi = fakePi();
	(await import("../remedies/guard/foreground-server.ts")).default(pi);
	assert.equal(pi.fire("tool_call", { toolName: "bash", input: { command: "uv run python app.py" } })?.block, true);
	assert.equal(pi.fire("tool_call", { toolName: "bash", input: { command: "nohup uv run python app.py &" } }), undefined);
	assert.equal(pi.fire("tool_call", { toolName: "bash", input: { command: "grep uvicorn app.py" } }), undefined);
});

test("guard/outside-workspace blocks a tree walk outside the workspace and allows one inside", async () => {
	const pi = fakePi();
	(await import("../remedies/guard/outside-workspace.ts")).default(pi);
	assert.equal(pi.fire("tool_call", { toolName: "bash", input: { command: "grep -rl x /Users /var" } })?.block, true);
	assert.equal(pi.fire("tool_call", { toolName: "bash", input: { command: "grep -rl x ." } }), undefined);
});

test("guard/whole-file-rewrite blocks write to an existing file, allows a new one", async () => {
	const dir = mkdtempSync(join(tmpdir(), "unit-"));
	writeFileSync(join(dir, "app.py"), "x = 1\n");
	const pi = fakePi();
	(await import("../remedies/guard/whole-file-rewrite.ts")).install(pi, { cwd: dir });
	assert.equal(pi.fire("tool_call", { toolName: "write", input: { path: "app.py", content: "" } })?.block, true);
	assert.equal(pi.fire("tool_call", { toolName: "write", input: { path: "new.py", content: "" } }), undefined);
});

test("guard/turn-cap allows its budget and blocks the call after it", async () => {
	const pi = fakePi();
	(await import("../remedies/guard/turn-cap.ts")).install(pi, { max: 2 });
	assert.equal(pi.fire("tool_call", { toolName: "ls", input: {} }), undefined);
	assert.equal(pi.fire("tool_call", { toolName: "ls", input: {} }), undefined);
	assert.equal(pi.fire("tool_call", { toolName: "ls", input: {} })?.block, true);
});

test("nudge/empty-turn installs turn_end and agent_before_settle only, and nudges an empty final", async () => {
	const pi = fakePi();
	(await import("../remedies/nudge/empty-turn.ts")).default(pi);
	assert.deepEqual(pi.events(), ["agent_before_settle", "turn_end"]);
	pi.fire("turn_end", { message: { role: "assistant", stopReason: "stop", content: [] } });
	assert.equal(pi.fire("agent_before_settle", {})?.continue, true);
	pi.fire("turn_end", { message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text: "done" }] } });
	assert.equal(pi.fire("agent_before_settle", {}), undefined);
});

// Context units: each rewrites one concern of the outgoing request, and matches what the worker's
// filterForMellum does for that concern.
const { filterForMellum, WORKER_TOOLS } = await import("../extensions/mellum-worker.ts");
import { readFileSync } from "node:fs";

const PAYLOAD = () => ({
	model: "m",
	messages: [
		{ role: "system", content: "Pi's own system prompt" },
		{ role: "user", content: "Build the home page." },
		{ role: "assistant", content: [{ type: "text", text: "ok" }], reasoning_content: "thinking" },
		{ role: "user", content: [{ type: "text", text: "Now the board." }] },
	],
	tools: ["read", "grep", "find", "ls", "bash", "edit", "write", "subagent", "todo"].map((name) => ({ type: "function", function: { name } })),
	tool_choice: { type: "function", function: { name: "subagent" } },
});

for (const name of ["use-short-prompt", "narrow-tools"]) {
	test(`context/${name} installs one before_provider_request hook and nothing else`, async () => {
		const pi = fakePi();
		(await import(`../remedies/context/${name}.ts`)).default(pi);
		assert.deepEqual(pi.events(), ["before_provider_request"]);
		const { meta } = await import(`../remedies/context/${name}.ts`);
		assert.ok(meta.pathology && meta.does && meta.evidence);
	});
}

test("context/use-short-prompt replaces only the system message, as the worker does", async () => {
	const dir = mkdtempSync(join(tmpdir(), "unit-"));
	writeFileSync(join(dir, "p.md"), "Short prompt.\n");
	const pi = fakePi();
	(await import("../remedies/context/use-short-prompt.ts")).install(pi, { promptFile: join(dir, "p.md") });
	const out = pi.fire("before_provider_request", { payload: PAYLOAD() });
	assert.deepEqual(out.messages[0], filterForMellum(PAYLOAD(), "Short prompt.").messages[0]);
	assert.deepEqual(out.messages.slice(1), PAYLOAD().messages.slice(1));
	assert.deepEqual(out.tools, PAYLOAD().tools);
});

test("context/use-short-prompt defaults to the shipped prompt file", async () => {
	const pi = fakePi();
	(await import("../remedies/context/use-short-prompt.ts")).default(pi);
	const out = pi.fire("before_provider_request", { payload: PAYLOAD() });
	assert.equal(out.messages[0].content, readFileSync(new URL("../prompts/mellum-worker.md", import.meta.url), "utf8").trim());
});

test("context/narrow-tools keeps the seven worker tools, as the worker does", async () => {
	const pi = fakePi();
	(await import("../remedies/context/narrow-tools.ts")).default(pi);
	const out = pi.fire("before_provider_request", { payload: PAYLOAD() });
	// The thin worker no longer narrows tools; the unit is the sole narrower now.
	assert.equal(out.tool_choice, undefined);
	assert.deepEqual(out.tools.map((t) => t.function.name), WORKER_TOOLS);
	assert.deepEqual(out.messages, PAYLOAD().messages);
});

// Prompt units: each adds a small instruction fragment to the outgoing request and nothing else.
for (const name of ["name-the-layout", "python-developer", "verify-the-spec", "concept-sketch", "think-briefly"]) {
	test(`prompt/${name} installs one before_provider_request hook and carries metadata`, async () => {
		const mod = await import(`../remedies/prompt/${name}.ts`);
		const pi = fakePi();
		mod.default(pi);
		assert.deepEqual(pi.events(), ["before_provider_request"]);
		assert.equal(pi.tools.length, 0);
		assert.ok(mod.meta.pathology && mod.meta.does && mod.meta.evidence);
	});
}

test("prompt/verify-the-spec appends its check to every user message and leaves the rest", async () => {
	const pi = fakePi();
	(await import("../remedies/prompt/verify-the-spec.ts")).default(pi);
	const out = pi.fire("before_provider_request", { payload: PAYLOAD() });
	for (const m of out.messages.filter((x) => x.role === "user")) {
		const text = typeof m.content === "string" ? m.content : m.content.map((b) => b.text).join("");
		assert.match(text, /spec/i, "names the spec");
		assert.match(text, /\brun\b/i, "tells it to run the tests");
	}
	assert.deepEqual(out.messages[0], PAYLOAD().messages[0]); // system untouched
	assert.deepEqual(out.messages[2], PAYLOAD().messages[2]); // assistant untouched
	assert.deepEqual(out.tools, PAYLOAD().tools); // tools untouched
});

// Opt-in units: each re-exports an existing extension unchanged, with the list's metadata.
const OPT_IN = {
	"tool/background-long-commands": "mellum-nonblock",
	"tool/lookup-library-docs": "mellum-knowledge",
	"tool/keep-a-plan": "mellum-plan",
	"check/code-quality": "mellum-quality",
	"workflow/spec-driven-flow": "mellum-flow",
};

for (const [unit, ext] of Object.entries(OPT_IN)) {
	test(`${unit} installs exactly what ${ext} installs`, async () => {
		const mod = await import(`../remedies/${unit}.ts`);
		assert.ok(mod.meta.pathology && mod.meta.does && mod.meta.evidence);
		const viaUnit = fakePi();
		const direct = fakePi();
		mod.default(viaUnit);
		(await import(`../extensions/${ext}.ts`)).default(direct);
		assert.deepEqual(viaUnit.events(), direct.events());
		assert.deepEqual(viaUnit.tools.map((t) => t.name), direct.tools.map((t) => t.name));
		assert.ok(viaUnit.events().length + viaUnit.tools.length > 0);
	});
}

test("context/narrow-tools keeps a tool that a later unit registered, so the build-up never hides it", async () => {
	const pi = fakePi();
	(await import("../remedies/context/narrow-tools.ts")).default(pi);
	(await import("../remedies/tool/lookup-library-docs.ts")).default(pi);
	const payload = PAYLOAD();
	payload.tools.push({ type: "function", function: { name: "lookup" } });
	const out = pi.fire("before_provider_request", { payload });
	assert.ok(out.tools.some((t) => t.function.name === "lookup"), "lookup was dropped");
	assert.ok(!out.tools.some((t) => t.function.name === "subagent"), "subagent was kept");
});

test("a learner's own tool is kept when it calls keepTool", async () => {
	const { keepTool } = await import("../remedies/install.ts");
	const pi = fakePi();
	(await import("../remedies/context/narrow-tools.ts")).default(pi);
	keepTool("my_tool");
	const payload = PAYLOAD();
	payload.tools.push({ type: "function", function: { name: "my_tool" } });
	assert.ok(pi.fire("before_provider_request", { payload }).tools.some((t) => t.function.name === "my_tool"));
});

// Behaviour-preserving parity (the baseline-kept gate): the thin worker swaps the prompt and
// drops the pre-marker history (mode); the pre-thin-worker preset, applied on top, re-adds the
// tool-narrowing and the project facts the MEASURED worker baked in. Together they reproduce the
// request the measured worker sent, and the preset makes the same guard decisions.
test("preset:pre-thin-worker makes the same guard decisions as the worker's guard set", async () => {
	const { createGuardSet, ENABLED } = await import("../extensions/mellum-guards.ts");
	const preset = JSON.parse(readFileSync(new URL("../remedies/presets/pre-thin-worker.json", import.meta.url), "utf8"));
	const pi = fakePi();
	for (const name of preset) (await import(`../remedies/${name}.ts`)).install(pi, { cwd: process.cwd() });
	const worker = createGuardSet(ENABLED);
	const calls = [
		...Array(7).fill({ toolName: "ls", input: { path: "." } }),
		{ toolName: "bash", input: { command: "uv run python app.py" } },
		{ toolName: "bash", input: { command: "grep -rl x /Users /var" } },
		{ toolName: "bash", input: { command: "grep -rl x ." } },
		{ toolName: "write", input: { path: "new.py", content: "" } },
		...Array(6).fill({ toolName: "bash", input: { command: "python app.py" } }),
	];
	for (const call of calls) {
		const fromPreset = pi.handlers.tool_call.map((h) => h(call)).find((d) => d?.block);
		assert.deepEqual(fromPreset, worker.toolCall(call), JSON.stringify(call));
	}
});

test("context/repair-think-tags turns reasoning returned as <think> text back into reasoning, and nothing else", async () => {
	const pi = fakePi();
	(await import("../remedies/context/repair-think-tags.ts")).default(pi);
	assert.deepEqual(pi.events(), ["message_end"]);
	const fixed = pi.fire("message_end", { type: "message_end", message: { role: "assistant", content: [{ type: "text", text: "<think>r</think>ok" }] } });
	assert.deepEqual(fixed.message.content, [{ type: "thinking", thinkingSignature: "reasoning", thinking: "r" }, { type: "text", text: "ok" }]);
	assert.equal(pi.fire("message_end", { type: "message_end", message: { role: "assistant", content: [{ type: "text", text: "ok" }] } }), undefined);
});

test("context/repair-tool-calls turns a call left in the reply text into a tool call, and nothing else", async () => {
	const pi = fakePi();
	(await import("../remedies/context/repair-tool-calls.ts")).default(pi);
	assert.deepEqual(pi.events(), ["message_end"]);
	const text = '<tool_call>\n{"name": "edit", "arguments": {"path": "a.py", "edits": [{"oldText": """x""", "newText": "y"}]}}\n</tool_call>';
	const fixed = pi.fire("message_end", { type: "message_end", message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text }] } });
	assert.equal(fixed.message.content[0].type, "toolCall");
	assert.deepEqual(fixed.message.content[0].arguments, { path: "a.py", edits: [{ oldText: "x", newText: "y" }] });
	assert.equal(pi.fire("message_end", { type: "message_end", message: { role: "assistant", content: [{ type: "text", text: "ok" }] } }), undefined);
});

test("context/trim-tool-output trims a tool result too big for the context and says how to get the rest", async () => {
	const pi = fakePi();
	(await import("../remedies/context/trim-tool-output.ts")).default(pi);
	assert.deepEqual(pi.events(), ["tool_result"]);
	const big = "x".repeat(40571);
	const out = pi.fire("tool_result", { type: "tool_result", toolName: "read", input: { path: "docs/a.md" }, content: [{ type: "text", text: big }] });
	const text = out.content[0].text;
	assert.ok(text.length < 9000, `${text.length}`);
	assert.ok(text.startsWith("x".repeat(8000)));
	assert.match(text, /showing 8,000 of 40,571 characters/);
	assert.match(text, /grep -n/);
	assert.match(text, /offset/);
	assert.equal(pi.fire("tool_result", { type: "tool_result", toolName: "read", input: {}, content: [{ type: "text", text: "small" }] }), undefined);
	assert.equal(pi.fire("tool_result", { type: "tool_result", toolName: "write", input: {}, content: [{ type: "text", text: big }] }), undefined, "only output a model asked to see is trimmed");
});

test("nudge/redirect-followed explains a 3xx read as 200 when a test client followed the redirect", async () => {
	// The failure-reasons screen (2026-11-13): two of three reps stalled after their own test,
	// TestClient(app) with the default follow_redirects, asserted 303 and read the final page's 200.
	// They spent 17 and 23 turns "fixing" a route that already returned 303.
	const pi = fakePi();
	(await import("../remedies/nudge/redirect-followed.ts")).default(pi);
	assert.deepEqual(pi.events(), ["tool_result"]);
	const fail = "E       assert 200 == 303\nE        +  where 200 = <Response [200 OK]>.status_code";
	const out = pi.fire("tool_result", { type: "tool_result", toolName: "bash", input: {}, content: [{ type: "text", text: fail }] });
	const text = out.content[0].text;
	assert.ok(text.startsWith(fail), "the original output is kept");
	assert.match(text, /follows? redirects/i);
	assert.match(text, /follow_redirects=False/);
	assert.match(text, /history/);
	for (const t of ["AssertionError: 200 != 302", "assert 307 == 200", "assert response.status_code == 303\nE   assert 200 == 303"]) {
		const fresh = fakePi(); // each case on its own unit, so the three-note cap doesn't decide it
		(await import("../remedies/nudge/redirect-followed.ts")).default(fresh);
		assert.ok(fresh.fire("tool_result", { type: "tool_result", toolName: "bash", input: {}, content: [{ type: "text", text: t }] }), t);
	}
});

test("nudge/redirect-followed stays quiet on other output, other tools, and after three notes", async () => {
	const pi = fakePi();
	(await import("../remedies/nudge/redirect-followed.ts")).default(pi);
	const r = (text, toolName = "bash") => pi.fire("tool_result", { type: "tool_result", toolName, input: {}, content: [{ type: "text", text }] });
	for (const t of ["assert 404 == 200", "assert 200 == 201", "3 passed", "HTTP/1.1 303 See Other", "port 2003 == 3030"]) assert.equal(r(t), undefined, t);
	assert.equal(r("assert 200 == 303", "read"), undefined, "a file read is not a run");
	for (let i = 0; i < 3; i++) assert.ok(r("assert 200 == 303"));
	assert.equal(r("assert 200 == 303"), undefined, "at most three notes a session");
});

// The presets nest on a TESTED base (2026-11-16): baseline-worker is the stack measured 6/6 on
// Easy plus no-live-server (screened 3/3 on Easy); each tier adds only what its own measured run loaded. The old fat-worker bundle keeps its
// parity record as pre-thin-worker.
const presetOf = (name) => JSON.parse(readFileSync(new URL(`../remedies/presets/${name}.json`, import.meta.url), "utf8"));

// 2026-12-01: context/repair-tool-calls joins the base unmeasured, at the user's call: it repairs serving output
// (a call the server could not parse), like repair-think-tags, and does nothing when every call parses.
// 2026-12-01: tool/edit-escape-fallback joins the base unmeasured, at the user's call: it acts only on an edit whose
// old text is not in the file once, and steps back when it can't pick one reading.
test("baseline-worker is the tested base: the Easy units plus no-live-server, the tool-call repair and the edit escape fallback", () => {
	assert.deepEqual(presetOf("baseline-worker"), [
		"prompt/name-the-layout", "prompt/python-developer", "guard/foreground-server", "prompt/verify-the-spec",
		"guard/no-live-server", "context/repair-tool-calls", "tool/edit-escape-fallback",
	]);
});

test("the tier presets nest: easy on baseline, medium on easy, hard on medium", () => {
	const starts = (list, base) => assert.deepEqual(list.slice(0, base.length), base);
	starts(presetOf("easy"), presetOf("baseline-worker"));
	starts(presetOf("medium"), presetOf("easy"));
	starts(presetOf("hard"), presetOf("medium"));
});

test("medium adds the units its measured gated run loaded, and each exists", () => {
	const added = presetOf("medium").slice(presetOf("easy").length);
	assert.deepEqual(added, [
		"guard/repeat-loops", "guard/outside-workspace", "guard/exists", "nudge/redirect-followed",
	]);
	for (const name of ["baseline-worker", "easy", "medium", "hard", "pre-thin-worker"])
		for (const unit of presetOf(name)) assert.ok(existsSync(new URL(`../remedies/${unit}.ts`, import.meta.url)), `${name}: ${unit}`);
});

test("context/collapse-repeats keeps one copy of a failed call repeated in a row and says how many times it failed", async () => {
	// The r1d basic check (2026-12-03): with thinking off, the student repeats a failed call 17% of the time
	// under 40k characters of context and 73% at 80-120k; once a repeat is in the context, the next is 78% likely.
	const pi = fakePi();
	(await import("../remedies/context/collapse-repeats.ts")).default(pi);
	assert.deepEqual(pi.events(), ["context"]);
	const call = (id, command) => ({ role: "assistant", content: [{ type: "toolCall", id, name: "bash", arguments: { command } }] });
	const result = (id, text, isError) => ({ role: "toolResult", toolCallId: id, toolName: "bash", isError, content: [{ type: "text", text }] });
	const head = [{ role: "user", content: [{ type: "text", text: "Fix it." }] }];
	const looped = [...head,
		call("a", "pytest"), result("a", "1 failed", true),
		call("b", "pytest"), result("b", "1 failed", true),
		call("c", "pytest"), result("c", "1 failed", true)];
	const out = pi.fire("context", { messages: looped });
	assert.equal(out.messages.length, 3, "one call and its result stay");
	assert.equal(out.messages[1].content[0].id, "c", "the latest copy is the one kept");
	assert.match(out.messages[2].content[0].text, /^1 failed/);
	assert.match(out.messages[2].content[0].text, /failed 3 times in a row/);
	assert.equal(looped.length, 7, "the session's own messages are not changed");

	const passed = [...head, call("a", "pytest"), result("a", "ok", false), call("b", "pytest"), result("b", "ok", false)];
	assert.equal(pi.fire("context", { messages: passed }), undefined, "a repeat that worked is left alone");
	const between = [...head, call("a", "pytest"), result("a", "1 failed", true),
		call("b", "cat a.py"), result("b", "x = 1", false), call("c", "pytest"), result("c", "1 failed", true)];
	assert.equal(pi.fire("context", { messages: between }), undefined, "a retry after another step is not a loop");
});

test("context/collapse-cycles keeps only the latest copy of each failed call, however the copies are spread", async () => {
	// The collapse-repeats screen (2026-12-03): esc1 @50 stopped repeating one failed call and swapped between
	// a few instead; 86% of its calls after a failure were one of its last six.
	const pi = fakePi();
	(await import("../remedies/context/collapse-cycles.ts")).default(pi);
	assert.deepEqual(pi.events(), ["context"]);
	const call = (id, command) => ({ role: "assistant", content: [{ type: "toolCall", id, name: "bash", arguments: { command } }] });
	const result = (id, text, isError) => ({ role: "toolResult", toolCallId: id, toolName: "bash", isError, content: [{ type: "text", text }] });
	const head = [{ role: "user", content: [{ type: "text", text: "Fix it." }] }];
	const cycled = [...head,
		call("a", "pytest"), result("a", "1 failed", true),
		call("b", "python a.py"), result("b", "NameError", true),
		call("c", "pytest"), result("c", "1 failed", true),
		call("d", "python a.py"), result("d", "NameError", true),
		call("e", "pytest"), result("e", "1 failed", true)];
	const out = pi.fire("context", { messages: cycled });
	assert.deepEqual(out.messages.filter((m) => m.role === "assistant").map((m) => m.content[0].id), ["d", "e"],
		"each failed call is shown once, at its latest place");
	assert.match(out.messages[2].content[0].text, /^NameError[\s\S]*failed 2 times/);
	assert.match(out.messages[4].content[0].text, /^1 failed[\s\S]*failed 3 times/);
	assert.equal(cycled.length, 11, "the session's own messages are not changed");

	const changed = [...head, call("a", "pytest"), result("a", "1 failed", true),
		call("b", "pytest"), result("b", "2 failed", true)];
	assert.equal(pi.fire("context", { messages: changed }), undefined, "a different result is new information");
	const passed = [...head, call("a", "pytest"), result("a", "ok", false), call("b", "pytest"), result("b", "ok", false)];
	assert.equal(pi.fire("context", { messages: passed }), undefined, "calls that worked are left alone");
});

test("nudge/edit-missing-file tells the model to create a missing file with write", async () => {
	// The u900-t3 basic check (2026-12-03, thinking off): it created the module with edit in every session, got
	// ENOENT and called write once in 8 sessions; the module was missing in 7 of 8.
	const pi = fakePi();
	(await import("../remedies/nudge/edit-missing-file.ts")).default(pi);
	assert.deepEqual(pi.events(), ["tool_result"]);
	const missing = "Could not edit file: chunks.py. Error code: ENOENT.";
	const out = pi.fire("tool_result", { type: "tool_result", toolName: "edit", isError: true, input: { path: "chunks.py" },
		content: [{ type: "text", text: missing }] });
	const text = out.content[0].text;
	assert.ok(text.startsWith(missing), "the original error is kept");
	assert.match(text, /chunks\.py does not exist/);
	assert.match(text, /`write`/);
	assert.equal(pi.fire("tool_result", { type: "tool_result", toolName: "edit", isError: true, input: { path: "a.py" },
		content: [{ type: "text", text: "Could not find the exact text in a.py." }] }), undefined, "other edit errors are left alone");
	assert.equal(pi.fire("tool_result", { type: "tool_result", toolName: "read", isError: true, input: { path: "a.py" },
		content: [{ type: "text", text: "ENOENT: no such file or directory" }] }), undefined, "only edit is nudged");
});

test("tool/scaffold creates a named module with a stub per function and a test file, and never overwrites", async () => {
	// The u900-t3 basic check (2026-12-03): the module the task names was missing in 7 of 8 sessions with thinking
	// off. The scaffold makes the file in one short call; the model then edits one stub line per function.
	const { scaffold } = await import("../remedies/tool/scaffold.ts");
	const pi = fakePi();
	(await import("../remedies/tool/scaffold.ts")).default(pi);
	assert.deepEqual(pi.tools.map((t) => t.name), ["scaffold"]);
	const dir = mkdtempSync(join(tmpdir(), "scaffold-"));
	const text = scaffold(dir, { module: "chunks", functions: ["chunk(items, size)", "pairs(items)"] });
	const mod = readFileSync(join(dir, "chunks.py"), "utf8");
	assert.match(mod, /^def chunk\(items, size\):\n    raise NotImplementedError\("chunk"\)$/m);
	assert.match(mod, /^def pairs\(items\):\n    raise NotImplementedError\("pairs"\)$/m);
	assert.match(readFileSync(join(dir, "tests", "test_chunks.py"), "utf8"), /^from chunks import chunk, pairs$/m);
	assert.match(text, /chunks\.py/);
	assert.match(text, /edit/);

	writeFileSync(join(dir, "chunks.py"), "kept = 1\n");
	assert.match(scaffold(dir, { module: "chunks.py", functions: ["chunk(items)"] }), /already exists/);
	assert.equal(readFileSync(join(dir, "chunks.py"), "utf8"), "kept = 1\n", "an existing file is never overwritten");
	assert.match(scaffold(dir, { module: "../out", functions: ["f()"] }), /inside the project/);
	assert.match(scaffold(dir, { module: "bad", functions: ["not a signature"] }), /signature/);
	assert.ok(!existsSync(join(dir, "bad.py")), "nothing is written when a signature is wrong");
});

test("nudge/unchanged-read answers a read of an unchanged, already-seen file with a note, not the text again", async () => {
	// The u900-t5 basic check (2026-12-04, thinking off): after the scaffold, 6 of 20 failed sessions read the same
	// unchanged files over and over (one read its test file 119 times) and never made the edit that fills the stub.
	const unit = await import("../remedies/nudge/unchanged-read.ts");
	const pi = fakePi();
	unit.default(pi);
	assert.deepEqual(pi.events(), ["tool_result"]);

	const dir = mkdtempSync(join(tmpdir(), "unchanged-read-"));
	writeFileSync(join(dir, "a.py"), "def f():\n    raise NotImplementedError\n");
	const seen = unit.tracker(dir);
	const body = "def f():\n    raise NotImplementedError\n";
	assert.equal(seen({ path: "a.py" }, body), undefined, "the first read goes through");
	const note = seen({ path: "a.py" }, body);
	assert.match(note, /a\.py has not changed since you read it/);
	assert.match(note, /`edit`/);
	assert.doesNotMatch(note, /NotImplementedError/, "the note does not repeat the file");
	assert.match(seen({ path: "./a.py", limit: 20 }, body), /read it 2 times/, "a part of a seen file counts, by any path spelling");

	writeFileSync(join(dir, "a.py"), "def f():\n    return 1\n");
	assert.equal(seen({ path: "a.py" }, "def f():\n    return 1\n"), undefined, "a changed file is read again");

	writeFileSync(join(dir, "b.py"), "x = 1\ny = 2\n");
	assert.equal(seen({ path: "b.py", offset: 2 }, "y = 2\n"), undefined, "a partial read is not a full read");
	assert.equal(seen({ path: "b.py", offset: 1, limit: 1 }, "x = 1\n"), undefined, "nor is another part");
	assert.equal(seen({ path: "b.py" }, "x = 1\ny = 2\n"), undefined, "the first full read goes through");
	assert.match(seen({ path: "b.py", offset: 2 }, "y = 2\n"), /has not changed/);

	assert.equal(seen({ path: "gone.py" }, "ENOENT"), undefined, "a missing file is never noted");
	const big = "x = 1\n".repeat(2000);
	writeFileSync(join(dir, "big.py"), big);
	assert.equal(seen({ path: "big.py" }, big), undefined);
	assert.equal(seen({ path: "big.py" }, big), undefined, "a file too big to show whole is never noted");
});

test("check/spec-clauses splits the spec into clauses and holds the finish until each named one is tested", async () => {
	// The u900-t6dw basic check (2026-12-05): failing modules mostly built the spec's first clause and dropped a later
	// one (a `key=` argument, "does not change the list", an exact format), and the model's own tests never named it.
	const unit = await import("../remedies/check/spec-clauses.ts");
	const pi = fakePi();
	unit.default(pi);
	assert.deepEqual(pi.events(), ["agent_before_settle", "before_agent_start"]);
	assert.ok(unit.meta.pathology && unit.meta.does && unit.meta.evidence);

	const spec = "Create `things.py` at the project root.\n\n`pick(items)` returns the first item; an empty list " +
		"gives `None`. With `key=` a function, it returns the first item the function accepts. The output reads " +
		"`\"A.B.\"` for two parts. It does not change the list it is given.\n\nAdd tests under `tests/` and run the " +
		"test command.";
	const cs = unit.clauses(spec);
	const texts = cs.map((c) => c.text);
	assert.ok(texts.some((t) => t.startsWith("`pick(items)` returns the first item")), "the signature clause");
	assert.ok(texts.includes("an empty list gives `None`."), "a semicolon starts a new clause");
	assert.ok(texts.some((t) => t.includes("\"A.B.\"")), "full stops inside backticks do not split a clause");
	assert.ok(texts.includes("It does not change the list it is given."), "a clause with no names is kept");
	assert.ok(!texts.some((t) => t.startsWith("Create ")), "the file line is not a requirement");
	assert.ok(!texts.some((t) => t.startsWith("Add tests")), "nor is the instruction to test");
	assert.deepEqual(cs.find((c) => c.text.startsWith("With")).needs, ["key="]);
	assert.deepEqual(cs.find((c) => c.text.startsWith("`pick")).needs, ["pick("]);
	assert.deepEqual(cs.find((c) => c.text.startsWith("The output")).needs, ["A.B."]);
	const blank = unit.clauses("`f(x)` returns a value. A blank `x` gives `\"\"`.");
	assert.deepEqual(blank.map((c) => c.needs), [["f("], []], "an empty literal is no name to look for, but its clause stays");

	const dir = mkdtempSync(join(tmpdir(), "spec-clauses-"));
	const settle = (n) => pi.handlers.agent_before_settle[0]({ entries: [{ type: "custom_message", customType: "x", content: "earlier", display: false }] }, { cwd: dir });
	assert.equal(settle(), undefined, "no spec seen yet: never blocks");
	pi.fire("before_agent_start", { prompt: spec });

	const first = settle();
	assert.equal(first.continue, true);
	assert.equal(first.entries[0].content, "earlier", "keeps the earlier handlers' entries");
	const msg = first.entries.at(-1).content;
	assert.match(msg, /`key=`/, "names the untested clause");
	assert.match(msg, /does not change the list/, "lists the clauses it cannot check by name, once");
	assert.match(msg, /tests\//);

	const { mkdirSync } = await import("node:fs");
	mkdirSync(join(dir, "tests"));
	writeFileSync(join(dir, "tests", "test_things.py"),
		"from things import pick\n\ndef test_pick():\n    assert pick([1]) == 1\n    assert pick([]) is None\n");
	const second = settle();
	const msg2 = second.entries.at(-1).content;
	assert.match(msg2, /`key=`/, "still untested");
	assert.doesNotMatch(msg2, /\bpick\(items\)` returns/, "a tested clause is not listed");
	assert.doesNotMatch(msg2, /does not change the list/, "the unnamed clauses are shown only once");

	writeFileSync(join(dir, "tests", "test_things.py"), "from things import pick\n\ndef test_all():\n" +
		"    assert pick([1]) == 1\n    assert pick([]) is None\n    assert pick([1, 2], key=lambda x: x > 1) == 2\n" +
		"    assert out() == 'A.B.'\n");
	assert.equal(settle(), undefined, "every named clause has a test: it may finish");

	const pi2 = fakePi();
	unit.default(pi2);
	pi2.fire("before_agent_start", { prompt: spec });
	const dir2 = mkdtempSync(join(tmpdir(), "spec-clauses-"));
	const s2 = () => pi2.handlers.agent_before_settle[0]({}, { cwd: dir2 });
	assert.ok(s2() && s2() && s2());
	assert.equal(s2(), undefined, "gives up after three sends, never blocks for ever");
});
