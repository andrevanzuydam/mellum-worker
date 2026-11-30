# data_quotes_v1: teacher steps whose tool call writes an empty string

Built 2026-11-30 from the current sets, no new teacher runs. A row is kept when its tool calls (not its
thinking) hold an escaped empty string, `\"\"`, that is not part of a triple quote. The pattern is the
regex `(?<!\\")\\"\\"(?!\\")` over the completion after the first `<｜tool▁sep｜>`.

- **Why:** the quote probe (`r1d/quote_probe.py`, see the 2026-11-30 entries in
  `docs/superpowers/research/2026-11-28-tool-tokens-1-5b.md`) found takeover-t1 writes `""` correctly 0 of
  20 times and takeover-t2 8 of 20, against 20 of 20 for sft-v3-u900. In the training completions, escaped
  triple quotes outnumber escaped empty strings about seven to one.
- **Sources (train rows):** data_sft_v2 52, data_takeover_b1 6, data_takeover_b2 4, data_takeover_edit_b1 4,
  data_takeover_edit_b2 18. 84 in all, 42 per thinking mode. Valid: data_sft_v2 6, data_takeover_edit_b1 2.
- **Held out:** the sources hold no eval content; data_sft_v1 (superseded, mostly AgentClinic) is not used.
- **Rows** are copied unchanged, so they also appear in their source sets.

Command:

    uv run --no-project python - <<'EOF'
    import json, re, glob
    EMPTY = re.compile(r'(?<!\\")\\"\\"(?!\\")')
    SRC = ['data_sft_v2', 'data_takeover_b1', 'data_takeover_b2', 'data_takeover_edit_b1', 'data_takeover_edit_b2']
    for split in ('train', 'valid'):
        out = open(f'r1d/data_quotes_v1/{split}.phase.01.jsonl', 'w')
        for ds in SRC:
            for fn in sorted(glob.glob(f'r1d/{ds}/{split}.*.jsonl')):
                for l in open(fn):
                    _, s, calls = json.loads(l)['completion'].partition('<｜tool▁sep｜>')
                    if s and EMPTY.search(calls):
                        out.write(l if l.endswith('\n') else l + '\n')
    EOF

Train file 2.2 MB.
