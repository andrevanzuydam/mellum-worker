# data_agentic_teacher_v2: whole solved teacher trajectories, Agentic SFT format

Built 2026-12-02 with:

    uv run --no-project python learn/finetune/r1d/agentic_export.py \
        learn/finetune/r1d/data_agentic_teacher_v2/train.jsonl runs/2026-11-28-teacher-v2

- **Source:** teacher batch `runs/2026-11-28-teacher-v2` (see `r1d/DISTILL.md`): Mellum 2.1 on the lab (vLLM) in
  Pi, remedies `preset:baseline-worker,context/trim-tool-output,context/narrow-tools,prompt/think-briefly`, over
  `tools-train`, `py-features-train` and Satyrn training tasks, 3 repeats each. No eval suites.
- **What a row is:** one whole run, in the Agentic SFT shape (satyrn-models `docs/dataset_formats.md`): `tools`
  (Pi's read, bash, edit, write), `prompt` (system and user), `completion` (every assistant turn with
  `reasoning_content` and tool calls, arguments as objects, each tool result, and the final answer). Metadata:
  `suite`, `run`, `teacher`, `tests_passed`, `quality_ok`.
- **Gates:** the run passed its hidden tests and its quality checks (ruff, complexity) and is not contaminated:
  46 of 126 runs. 16 of those are left out whole because one call's JSON did not parse (Pi answered "Invalid
  arguments" and the teacher retried): 30 trajectories, 17 suites (27 tools-train, 3 Satyrn).
- **As recorded:** tool results are as the harness served them, already trimmed by `context/trim-tool-output`.
  The run's workspace path is written as `/workspace`; other local paths (Pi's docs, the pytest header's
  interpreter) are left as they were.
- **Size:** median 18 assistant turns a run (8 to 42), 2.2 MB.
