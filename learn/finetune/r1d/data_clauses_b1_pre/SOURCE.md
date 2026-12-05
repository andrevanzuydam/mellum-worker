# data_clauses_b1_pre: data_clauses_b1 with every row after a check/spec-clauses message removed

Built 2026-12-05 from `r1d/data_clauses_b1` (see its SOURCE.md for the teacher batch and the build command) by
dropping each train row whose prompt holds the unit's message ("Before you finish, check the spec clause"). The
valid file is copied unchanged, so val loss reads the same set as u900-t7cl.

- **Why:** the control for u900-t7cl. That round trained t6dw-final for 475 more updates on 1,600 rows of
  `data_clauses_b1` and 300 of `data_create_b2`, and beat t6dw on every basic-check arm. This set is the same
  teacher batch with no row that answers the unit, so the same round on it separates the clause rows from the
  extra training.
- **Rows:** train.phase.01 2,319 to 1,577 and train.phase.02 1,443 to 887 (2,464 kept; 8.85M + 6.40M tokens to
  5.07M + 2.82M); valid 348 unchanged.
- **Caution:** the rows after a send run longer, so the control's 1,900 sampled rows hold 6.2M tokens against
  t7cl's 7.5M; the two rounds match in rows and updates, not in tokens.
