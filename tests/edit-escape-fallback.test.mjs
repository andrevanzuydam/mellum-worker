import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// The edit probe (2026-12-01, learn/finetune/r1d/edit_probe.py): asked to change a line holding `"\t"`, lab Mellum
// with thinking on wrote the JSON escape "\t" (a real tab) where the file holds backslash-t, 17 of 18 times;
// Tsunami 12 and 11 of 20. The teacher traces had whole old texts written with a literal `\n` for each newline (7)
// and lines differing only in backslashes (23). The JSON is valid, so only the file can say which was meant.
const unit = () => import("../remedies/tool/edit-escape-fallback.ts");
const FILE = 'def row(name, value):\n    return name + "\\t" + str(value) + "\\n"\n\n\ndef header(title):\n    return title\n';

test("a tab written for backslash-t is read as backslash-t when only that reading is in the file", async () => {
	const { fixEdits } = await unit();
	const { edits, notes } = fixEdits(FILE, [{ oldText: '"\t"', newText: '": "' }]);
	assert.deepEqual(edits, [{ oldText: '"\\t"', newText: '": "' }]);
	assert.equal(notes.length, 1);
	assert.match(notes[0], /\\t/);
});

test("a literal \\n written for each newline is read as newlines, in the new text too", async () => {
	const { fixEdits } = await unit();
	const { edits } = fixEdits(FILE, [{ oldText: "def header(title):\\n    return title", newText: "def header(title):\\n    return title.upper()" }]);
	assert.deepEqual(edits, [{ oldText: "def header(title):\n    return title", newText: "def header(title):\n    return title.upper()" }]);
});

test("doubled backslashes are read as single ones when only that is in the file", async () => {
	const { fixEdits } = await unit();
	const { edits } = fixEdits('X = re.compile(r"^\\d+$")\n', [{ oldText: 'r"^\\\\d+$"', newText: 'r"^\\\\d*$"' }]);
	assert.deepEqual(edits, [{ oldText: 'r"^\\d+$"', newText: 'r"^\\d*$"' }]);
});

test("an edit already found once, or one no reading finds once, is left alone", async () => {
	const { fixEdits } = await unit();
	const found = [{ oldText: "def header(title):", newText: "def head(title):" }];
	assert.deepEqual(fixEdits(FILE, found), { edits: found, notes: [] });
	const missing = [{ oldText: "def nothing():", newText: "x" }];
	assert.deepEqual(fixEdits(FILE, missing), { edits: missing, notes: [] });
	const twice = 'a = "\\t"\nb = "\\t"\n';  // the backslash-t reading is in the file twice: not unique, so no change
	const ambiguous = [{ oldText: '"\t"', newText: '" "' }];
	assert.deepEqual(fixEdits(twice, ambiguous), { edits: ambiguous, notes: [] });
});

test("the unit corrects the edit's input in place and says so in the result", async () => {
	const dir = mkdtempSync(join(tmpdir(), "escape-fallback-"));
	writeFileSync(join(dir, "report.py"), FILE);
	const handlers = {};
	const pi = { on(e, h) { (handlers[e] ??= []).push(h); } };
	(await unit()).default(pi);
	assert.deepEqual(Object.keys(handlers).sort(), ["tool_call", "tool_result"]);
	const event = { type: "tool_call", toolName: "edit", toolCallId: "c1", input: { path: "report.py", edits: [{ oldText: '"\t"', newText: '": "' }] } };
	assert.equal(handlers.tool_call[0](event, { cwd: dir }), undefined, "never blocks");
	assert.equal(event.input.edits[0].oldText, '"\\t"');
	const result = handlers.tool_result[0]({ type: "tool_result", toolName: "edit", toolCallId: "c1", input: event.input, content: [{ type: "text", text: "Edited report.py" }] });
	assert.match(result.content[0].text, /^Edited report\.py/);
	assert.match(result.content[0].text, /\[note:/);
	const other = { type: "tool_call", toolName: "write", toolCallId: "c2", input: { path: "report.py", content: "\t" } };
	handlers.tool_call[0](other, { cwd: dir });
	assert.equal(other.input.content, "\t", "only edits are touched");
	assert.equal(handlers.tool_result[0]({ type: "tool_result", toolName: "edit", toolCallId: "c3", input: {}, content: [{ type: "text", text: "ok" }] }), undefined);
});

test("the fallback steps back when the new text would leave the quotes unbalanced", async () => {
	// Tsunami replay (2026-12-01): 5 of 10 string-escape edits the fallback could match had new text that dropped
	// a closing quote; applied, the file stops parsing. Left alone, the edit fails and the model tries again.
	const { fixEdits } = await unit();
	const bad = [{ oldText: '    return name + "\t" + str(value) + "\n"', newText: '    return name + ": " + str(value) + "\n' }];
	assert.deepEqual(fixEdits(FILE, bad), { edits: bad, notes: [] });
	const good = [{ oldText: '    return name + "\t" + str(value) + "\n"', newText: '    return name + ": " + str(value) + "\n"' }];
	assert.equal(fixEdits(FILE, good).edits[0].newText, '    return name + ": " + str(value) + "\\n"');
});
