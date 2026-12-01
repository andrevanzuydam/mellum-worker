/** Remedy unit: a tool call the server could not parse, left in the reply text, becomes a tool call again. */
import repairToolCalls from "../../extensions/mellum-call-repair.ts";
import { type PiLike, type UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "A call written with Python strings in its JSON is left as reply text, and the step is lost",
	does: "Reads the `<tool_call>` block, turns its Python strings into JSON strings, and makes it a tool call",
	lesson: "H4",
	evidence: "edit probe, lab Mellum: docstring edit left as text 20/20 thinking off, 5/20 on (2026-12-01)",
};

export function install(pi: PiLike): void {
	repairToolCalls(pi);
}

export default install;
