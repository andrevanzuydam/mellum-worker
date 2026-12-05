"""The paper's text: a list of blocks. ("h", text) heading, ("p", text) paragraph, ("b", [items]) bullets,
("t", caption, rows) table with a header row."""

TITLE = "Why a small model needs a teacher to call tools"
SUB = "Distilling Mellum into a 1.5B coding worker  ·  mellum-worker  ·  Andre van Zuydam  ·  5 December 2026"

C = "<font face='Courier'>"
E = "</font>"

ABSTRACT = (
    "mellum-worker is where we try to turn a small model into a coding worker that runs inside an agent harness. "
    "The student is DeepSeek-R1-Distill-Qwen-1.5B, a reasoning model that was never taught to call a tool. The "
    "teacher is Mellum, a far bigger model on our lab server, which works through training tasks in the same "
    "harness, and its passing sessions become the student's training rows. The student has been given nine new "
    "tokens for the tool-call markers, a fixed chat template and a round of low-rank adaptation (LoRA) on a "
    "laptop. It now writes a well-formed call wherever one belongs, and it picks up a new tool once it has seen "
    "the teacher use it. It still passes only 3 or 4 of 24 sessions on a held-out check of eight small modules, "
    "so the rest of this paper traces where those sessions break and what each change moved."
)

BLOCKS = [
    ("h", "1  The pieces"),
    ("b", [
        "<b>The student</b> - DeepSeek-R1-Distill-Qwen-1.5B. Its chat template writes DeepSeek's tool markers, but "
        "its tokenizer has none of them, so each marker is split into about eleven ordinary tokens.",
        "<b>The teacher</b> - Mellum 2.1, with 12 billion parameters and about 2.5 billion active per token, "
        "thinking on, served by vLLM on the lab machine.",
        "<b>The harness</b> - Pi, an agent runtime with four tools: read, bash, edit and write. Everything we add "
        "beyond plain Pi is a \"remedy\", one small unit with one behaviour that is measured on its own.",
        "<b>The basic check</b> - eight held-out tasks (chunk, clamp, initials, median, roman, runlength, "
        "temperature, unique), each a small module with one or two functions. A hidden grader and a code-quality "
        "check decide a pass, and each task runs three times with thinking on and three with it off, which gives "
        "24 sessions a mode.",
    ]),

    ("h", "2  Giving the student tokens for its tools"),
    ("p",
     "When the stock model decides to act, the template will open the call with a marker such as "
     f"{C}&lt;|tool_calls_begin|&gt;{E}, and the tokenizer will split that marker into eleven pieces. If any one "
     "of the eleven is generated incorrectly, the server will interpret plain text instead of a call, and the harness will never "
     "run the tool. So the first modification is to the vocabulary itself."),
    ("p",
     "The embedding table and the output head each hold 151,936 rows, while the tokenizer only reaches token "
     f"number 151,664, which leaves 271 rows spare. Our {C}add_tokens.py{E} will place the nine markers at "
     "151,665 to 151,673 and initialise each new row as the average of the rows belonging to the pieces it "
     "replaces. Every other row remains exactly as it was. The chat template is llama.cpp's DeepSeek tool template with three fixes: a "
     "turn with text keeps its calls, string arguments aren't encoded twice, and each run of tool results opens "
     "its own block. All four template tests fail on the stock template and pass on ours."),
    ("p",
     "The tests caught a real fault early. The first build looked right in the tokenizer and broke in the "
     f"llama.cpp model file, where end-of-sentence had landed on a tool marker and {C}&lt;think&gt;{E} had moved. "
     "A partial list of added tokens made the converter lay out every special token again, so the fix lists them "
     "all, and the test that guards it was shown failing on the old code before it passed. In the latest rounds "
     "the student writes the call marker at 35 of 35 held-out places where a call belongs."),

    ("h", "3  Distilling from Mellum"),
    ("p",
     "A training row is one moment in a real session. When the builder reads a passing session, each step will "
     "become a row: the prompt will hold everything up to that step, from the system prompt and tool list to every "
     "call and result so far, and the completion will be the teacher's next turn. If the session failed, it will "
     "give no rows at all, and if a single step failed, that step will be skipped. When a call's Python doesn't "
     "parse, or its arguments are empty, the row will be dropped as well. That last gate originated in a bug, where "
     f"328 of 9,468 rows had been teaching the student to send {C}{{}}{E}."),
    ("b", [
        "<b>Teacher batches</b> - Mellum runs each training task three times in the student's harness setup. The "
        "three batches that create a module passed 57, 54 and 51 of 60.",
        "<b>Take-over</b> - the student will run until its first mistake, and then Mellum will answer in the same "
        "session. These rows teach recovery from the student's own wrong turns, which the teacher would never "
        "reach alone. One batch of 105 edit exercises was taken over 105 times and passed 94.",
        "<b>Two modes</b> - every step goes in twice, once with thinking on and once with it off, with the same "
        "content.",
        "<b>Training</b> - LoRA plus the nine new rows, with mlx-lm on an Apple M3 Max. A round of 150 updates "
        "takes about 55 minutes and peaks at 13 gigabytes of memory.",
    ]),

    ("h", "4  What moved, and what didn't"),
    ("t", "Basic check by training round: passes of 24 a mode, three runs a task, unless marked.", [
        ["Round", "What it added", "Thinking on", "Thinking off"],
        ["u900-t3", "take-over data", "0/8 (one run)", "0/8 (one run)"],
        ["u900-t4", "teacher runs that create a module", "3/24", "2/24"],
        ["u900-t5", "teacher runs with the scaffold tool", "2/24", "4/24"],
        ["u900-t6dw", "a weight on the tool-name token", "3/24", "4/24"],
    ]),
    ("p",
     "The pass count has barely moved, but the place where sessions break has moved a lot, and each move has "
     "shown us something we could measure."),
    ("b", [
        "<b>Creating a module was nearly untaught</b> - of 4,962 teacher steps in the early data, 24 wrote a new "
        "Python module. The student explored with bash and changed files with edit, because that is the data's "
        "own mix. With thinking off it tried to create the module with edit in 7 of 8 sessions, got a "
        "missing-file error and never turned to write.",
        "<b>A new tool isn't learnt from its description</b> - the scaffold tool writes a module of stubs and its "
        "test file. Mellum used it in 14 of 16 sessions from the description alone, while u900-t3 called it 0 "
        "times in 16. Once the teacher's scaffold sessions were added to the data, u900-t5 used it in 42 of 48.",
        "<b>Repetition grows with the context</b> - with thinking off, u900-t3 repeated a call that had just "
        "failed 17% of the time under 40,000 characters of context, and 73% of the time between 80,000 and "
        "120,000.",
    ]),

    ("h", "5  The token that selects the tool"),
    ("p",
     "After the scaffold, u900-t5 with thinking off stalled on reads: one session read the same unchanged file "
     "119 times. A probe settles what it does at the exact step where the teacher filled the stub. The probe will "
     "replay the teacher's own context and sample the student eight times at each of 14 held-out fill steps, and "
     "if the reply is an edit that drops the stub and parses as Python, it will be counted as a fill. The student filled "
     "3 times in 112 and read 102 times, and it did no better on fill steps it had trained on, with 4 fills in 80."),
    ("p",
     "We believe we've found the cause in the loss. Training averages the loss over each completion's tokens, so "
     "when the step is a short read, the token that selects the tool will carry about 1 in 25 of it. When the step "
     "is a fill, the whole function body will follow that token and it will carry about 1 in 300. We added a term "
     "that gives every tool-name token a weight of its own, built it test-first, and ran the same round with and "
     "without it, so the extra pass over the data couldn't take the credit."),
    ("t", "Stub fills at the teacher's fill steps, of 112, at checkpoints 50 / 100 / final.", [
        ["Round", "Thinking off", "Thinking on"],
        ["u900-t5 (start)", "3", "13"],
        ["with the weight", "23 / 41 / 45", "2 / 24 / 1"],
        ["control, no weight", "0 / 9 / 2", "7 / 23 / 10"],
    ]),
    ("p",
     "With thinking off the weight did the work, 45 fills against 2 on the same data and the same number of "
     "updates! With thinking on it didn't help. In the basic check every thinking-off session now writes its "
     "module, and the re-reads fell from 2,242 to 118. The passes stayed at 4 of 24 all the same, because the "
     "failures moved from stalling to wrong code, and to a new loop of the same one-line "
     f"{C}python -c{E} check."),

    ("h", "6  Dropped clauses"),
    ("p",
     "The wrong code has a pattern. The modules usually get the core right and pass one or two of the three "
     f"hidden tests, then lose a later clause of the spec: {C}unique{E} has no {C}key={E} argument in 5 "
     f"sessions, {C}median{E} sorts the caller's list when the spec says it is left alone, and {C}initials{E} "
     "gets the format wrong. To see whether the agent loop causes this, we asked the untouched base model for "
     "each module in one reply, eight times a task, and graded every answer with the hidden tests. It passed 31 "
     "of 64 with thinking on and 14 of 64 with it off, and its misses are the same kind - a misnamed function, a "
     "generator where a list was asked for, a format read loosely."),
    ("p",
     "This is a theory until the next screen runs: the 1.5B builds the first clause it reads and lets the rest "
     f"go, with or without an agent around it. The first lever is a remedy, {C}check/spec-clauses{E}, which will "
     "separate the spec into clauses the moment the task is delivered. When the model tries to finish, the remedy will "
     "look for each clause's named parts in the tests, and if a clause has none, it will list that clause and send "
     "the model back, up to three times. It holds nothing of any task, the clauses come from the prompt itself. "
     "The second lever is training data. Mellum will run 120 sessions with the remedy switched on, and whenever it "
     "is sent back, the test it writes for the skipped clause will be captured as a training row."),

    ("h", "7  What is measured, and what is theory"),
    ("b", [
        "<b>Measured</b> - the token change and the template (both under test), the marker rate, every pass count "
        "above, the fill probe with its control, and the base model's one-reply score.",
        "<b>Theory</b> - that the loss is the general cause of weak tool choices, beyond the one probe the control "
        "backs; that dropping clauses is a reading limit of a model this size; and that clause-test rows will "
        "teach the student to keep every clause. Each one has a run that can prove it wrong.",
    ]),
    ("p",
     "None of this is finished, and the student is still a long way from the teacher. Every change above came "
     "from reading where the sessions actually broke, and each one was kept or dropped on what the next run "
     "showed. Bottom line is, the student now calls its tools in the right form and at the right step, and what "
     "is left is getting the code inside those calls right..."),
]
