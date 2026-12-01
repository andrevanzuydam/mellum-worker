import { test } from "node:test";
import assert from "node:assert/strict";

// The edit probe (2026-12-01, learn/finetune/r1d/edit_probe.py): Mellum, asked to change a docstring, wrote the
// call's JSON with Python string literals, `"oldText": """Return ...."""`, on 20 of 20 tries with thinking off and
// 5 of 20 with it on. That is not JSON, so the server's tool-call parser gives up and the call comes back as reply
// text inside <tool_call> tags; the session loses the step. The regex task did the same with r"..." strings.
const adapter = () => import("../extensions/mellum-call-repair.ts");
const block = (json) => `<tool_call>\n${json}\n</tool_call>`;
const msg = (text, extra = []) => ({ role: "assistant", stopReason: "stop", content: [...extra, { type: "text", text }] });

test("a call written with a triple-quoted Python string becomes a real tool call", async () => {
	const { repairTextToolCalls } = await adapter();
	const text = block('{"name": "edit", "arguments": {"path": "shapes.py", "edits": [{"oldText": """Return the perimeter of a rectangle.""", "newText": "Return the distance around a rectangle."}]}}');
	const out = repairTextToolCalls(msg(text));
	assert.equal(out.stopReason, "toolUse");
	assert.equal(out.content.length, 1);
	const [call] = out.content;
	assert.equal(call.type, "toolCall");
	assert.equal(call.name, "edit");
	assert.ok(typeof call.id === "string" && call.id.length > 0);
	assert.deepEqual(call.arguments, { path: "shapes.py", edits: [{ oldText: "Return the perimeter of a rectangle.", newText: "Return the distance around a rectangle." }] });
});

test("raw, single-quoted and multi-line Python strings are read as the text they hold", async () => {
	const { repairTextToolCalls } = await adapter();
	const raw = repairTextToolCalls(msg(block('{"name": "edit", "arguments": {"path": "fill.py", "edits": [{"oldText": r"^\\\\d+\\\\.\\\\d+$", "newText": r"^\\\\d+(\\\\.\\\\d+)?$"}]}}')));
	assert.deepEqual(raw.content[0].arguments.edits[0], { oldText: "^\\d+\\.\\d+$", newText: "^\\d+(\\.\\d+)?$" });
	const single = repairTextToolCalls(msg(block(`{"name": "bash", "arguments": {"command": 'ls -la'}}`)));
	assert.deepEqual(single.content[0].arguments, { command: "ls -la" });
	const multi = repairTextToolCalls(msg(block('{"name": "write", "arguments": {"path": "a.py", "content": """def f():\n    return "x"\n"""}}')));
	assert.deepEqual(multi.content[0].arguments, { path: "a.py", content: 'def f():\n    return "x"\n' });
});

test("a valid call left in the text is taken as it is, and the words around it stay", async () => {
	const { repairTextToolCalls } = await adapter();
	const thinking = { type: "thinking", thinking: "edit it", thinkingSignature: "reasoning" };
	const out = repairTextToolCalls(msg("I'll change it.\n" + block('{"name": "read", "arguments": {"path": "a.py"}}'), [thinking]));
	assert.deepEqual(out.content.map((p) => p.type), ["thinking", "text", "toolCall"]);
	assert.equal(out.content[1].text, "I'll change it.");
	assert.deepEqual(out.content[2].arguments, { path: "a.py" });
});

test("a reply with no call, or a call it cannot read, is returned unchanged", async () => {
	const { repairTextToolCalls } = await adapter();
	const plain = msg("All done.");
	assert.equal(repairTextToolCalls(plain), plain);
	const broken = msg(block('{"name": "edit", "arguments": {"path": '));
	assert.equal(repairTextToolCalls(broken), broken);
	const noName = msg(block('{"arguments": {"path": "a.py"}}'));
	assert.equal(repairTextToolCalls(noName), noName);
	const user = { role: "user", content: [{ type: "text", text: block('{"name": "read", "arguments": {}}') }] };
	assert.equal(repairTextToolCalls(user), user);
});

test("the two other shapes Mellum wrote: a triple string closed with four quotes, and lone backslashes", async () => {
	// Seen replaying 12 of its text calls from the edit probe (2026-12-01): 3 closed """…"""" and 3 wrote
	// "…r\"^\d+\.\d+$\")" with `\d`, which JSON does not allow.
	const { repairTextToolCalls } = await adapter();
	const four = repairTextToolCalls(msg(block('{"name": "edit", "arguments": {"path": "shapes.py", "edits": [{"oldText": """Return the perimeter of a rectangle."""", "newText": "Return the distance around a rectangle."}]}}')));
	assert.equal(four.content[0].arguments.edits[0].oldText, "Return the perimeter of a rectangle.");
	const lone = repairTextToolCalls(msg(block('{"name": "edit", "arguments": {"path": "fill.py", "edits": [{"oldText": "NUMBER = re.compile(r\\"^\\d+\\.\\d+$\\")", "newText": "x"}]}}')));
	assert.equal(lone.content[0].arguments.edits[0].oldText, 'NUMBER = re.compile(r"^\\d+\\.\\d+$")');
});
