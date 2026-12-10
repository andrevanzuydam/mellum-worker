# data_synth_breaks_b1: synthetic repairs of a file broken in transit (built 2026-12-10)

    uv run --no-project --with jinja2 --with tokenizers --with pytest python r1d/synth_breaks.py \
        --source ../../runs/2026-12-05-teacher-clauses --source ../../runs/2026-12-04-teacher-scaffold \
        --source ../../runs/2026-12-04-teacher-ct2 --source ../../runs/2026-12-06-teacher-ct3 \
        --tokenizer ~/models/r1d-1.5b/hf-tooltokens-v3 --max 150 --out r1d/data_synth_breaks_b1

- **Why:** the t9 census found a file that does not parse in 65 of 117 failed sessions, and no row in the replay
  sets that repairs one. This set is the minority partner of the take-over batch `runs/2026-12-10-takeover-broken-b1`
  (the teacher repairing the student's own breaks), added at Andre's ask.
- **How:** in a teacher run that passed tests and quality, at a step that writes or edits a .py file and is followed by
  a pytest run, one line of the new text is broken: an extra closing quote, a missing closing quote, or a stray `}`
  at the end (the three string-transit kinds the census counted). The pytest output is real: the teacher's own
  pytest arguments, run on a copy of the final workspace with the broken line in it, paths written back. The taught
  step is an edit that restores the line. One break per run, kinds in rotation.
- **Synthetic:** the broken step and the repair are not the teacher's; the repair's thinking is a fixed sentence.
- **Counts:** 150 breaks, 50 per kind, both modes: train 270 rows, 1.07M tokens; valid 30 rows, 0.11M tokens.
  Skipped: 53 runs not passed or held out, 76 steps with no breakable string line, 4 where pytest did not show it.
