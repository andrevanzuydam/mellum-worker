# data_ct3_b1_sq: data_ct3_b1 with the teacher's Python strings in single quotes

Built 2026-12-06 from `data_ct3_b1`, no new teacher runs, line for line (the same order and count, so `@N` samples
the same rows as the source set):

    uv run python r1d/single_quotes.py r1d/data_ct3_b1 r1d/data_ct3_b1_sq

- **Why:** the same theory as `data_clauses_b1_sq`: a single-quoted string needs no escape inside a tool call, so
  rows written that way may teach the student a string it can get right. The text-processing tasks are full of
  strings, which makes this set the one where the rewrite matters most.
- **What changed:** 1,215 of the 1,611 rows. Only the code of `.py` write calls and the new text of `.py` edits
  is rewritten, and only where the file parses to the same tree, so the code means the same thing.
- **When to use it:** only if u900-t7sq, trained on the single-quote copies of the earlier sets, beats u900-t7cl on
  the quote probe and the basic check. Otherwise the next round trains on `data_ct3_b1`.

Chosen for the next round (2026-12-07). u900-t7sq, trained on the single-quote copies of t7cl's sets, scored 19 of 96 on the basic check against t7cl's 29, but it broke 7 strings in 89 final modules against t7cl's 11. Andre chose to keep that gain, so u900-t8 resumes from t7sq on all of this set + 300 rows of `data_create_b2_sq` (`out/r1d-u900-t8.sh`, local, not yet run).
