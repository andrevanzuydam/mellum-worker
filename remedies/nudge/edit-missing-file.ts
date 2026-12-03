/** Remedy unit: an edit of a file that does not exist says to create it with write. */
import { type PiLike, type UnitMeta } from "../install.ts";

export const meta: UnitMeta = {
	pathology: "Tries to create a new file with edit, gets ENOENT and never turns to write",
	does: "Adds to an edit's missing-file error that a new file is created with write",
	lesson: "H4",
	evidence: "r1d basic check, u900-t3 thinking off: 1 write call in 8 sessions, the module missing in 7",
};

export function install(pi: PiLike): void {
	pi.on("tool_result", (event: any) => {
		if (event?.toolName !== "edit") return undefined;
		const content: any[] = event.content ?? [];
		const text = content.filter((c) => c.type === "text").map((c) => c.text ?? "").join("");
		if (!/\bENOENT\b/.test(text)) return undefined;
		const path = event.input?.path ?? "The file";
		const note = `\n\n${path} does not exist, so it cannot be edited. To create it, call \`write\` with its path ` +
			"and the whole content.";
		return { content: [{ type: "text", text: text + note }, ...content.filter((c) => c.type !== "text")] };
	});
}

export default install;
