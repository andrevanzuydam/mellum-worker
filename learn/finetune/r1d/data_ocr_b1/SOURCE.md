# data_ocr_b1 - OpenCodeReasoning in the DeepSeek format

- **Source:** [nvidia/OpenCodeReasoning](https://huggingface.co/datasets/nvidia/OpenCodeReasoning), licensed
  [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode). Taken from the satyrn-models copy
  (`datasets/opencode-reasoning/sft-max16k-split01..30.jsonl`, branch `mk/dataset_io`, large-file hashes checked),
  which keeps the 7,405 rows of 16,384 tokens or fewer. The rows over 16k were left out.
- **What a row is:** a programming problem as the user turn, then the reasoning trace (written by DeepSeek-R1, per
  the source) and a Python answer. No tools, no system prompt.
- **Built:** 2026-12-07 with `r1d/opencode_export.py`, the same rendering as our own runs (`build_sft.examples`).
  Thinking on teaches the trace, `</think>` and the answer; thinking off teaches the answer alone.
- **Figures:** 7,405 problems, none skipped (every trace is non-empty and every answer parses). Train 7,013
  problems, 14,026 rows, 60.9M tokens: thinking on a median of 7,599 tokens (max 16,160), thinking off a median
  of 717. Valid 392 problems, 784 rows, 3.2M tokens, held out by problem id (5%), no id in both.
- **Why:** after u900-t7sq the zero tasks (initials, runlength, temperature) fail on wrong logic in 23 of 36
  sessions, and our teacher batches are too small to teach logic. This is the largest source of written-out
  reasoning for Python answers, and it has nothing from the basic check in it.
- **Not yet trained on.** A round takes a cut of it with `--data r1d/data_ocr_b1@N`. Whether reasoning without
  tool calls helps a tool-calling worker is a theory until a round is screened on the basic check.

    uv run --no-project --with jinja2 --with tokenizers python r1d/opencode_export.py \
        ~/datasets/satyrn/opencode-reasoning/sft-max16k-split*.jsonl \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --out r1d/data_ocr_b1
