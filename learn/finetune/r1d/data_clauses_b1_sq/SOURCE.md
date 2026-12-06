# data_clauses_b1_sq: data_clauses_b1 with the teacher's Python strings in single quotes

Built 2026-12-06 from `data_clauses_b1`, no new teacher runs, line for line (the same order and count, so `@N` samples
the same rows as the source set):

    uv run python r1d/single_quotes.py r1d/data_clauses_b1 r1d/data_clauses_b1_sq

- **Why:** the 1.5B breaks the strings it writes through a JSON tool call. 24 of the 34 unparsable modules in the t7cl and
  t7fx basic checks broke on a string: an empty string collapsed to one quote, a docstring that runs away, a
  message holding double quotes left unescaped in a double-quoted string. The quote probe on u900-t7cl wrote an
  empty `''` 20/20 but a message holding `"C"` 5/20, and a prompt line asking for single quotes made it worse.
  A single-quoted string needs no JSON escape; the theory is that rows written that way teach a string the
  student can get right. See the 2026-12-06 quote entries in
  `docs/superpowers/research/2026-11-28-tool-tokens-1-5b.md`.
- **What changed:** the code of `.py` `write` calls and the new text of `.py` edits, in the prompt's history and
  the completion. A plain double-quoted literal holding no single quote goes to single quotes; docstrings,
  f-strings and strings holding a single quote stay. A rewrite is kept only when the file parses to the same tree.
  An edit's old text and every read result are untouched, so an edit still matches the file the student read.
  The `tokens` field is the source row's count and is not recomputed (training does not read it).
- **Rows rewritten:** 2,010 of 4,110. Train strings in single quotes after the rewrite: about 93% (from 15%).
- **Held out:** as `data_clauses_b1`.
