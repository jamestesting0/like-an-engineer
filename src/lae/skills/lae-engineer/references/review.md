# Reviewing your own change

Before saving, read your whole diff (`git diff`) as a strict reviewer would (after Google's code review guide), in this order:

1. **Design:** does it belong where you put it, and does it fit how the project is built? Would the next person find it where they'd look?
2. **Does what was asked:** each requirement it delivers, including the unhappy paths (empty input, a failed call, a double click). Nothing the owner didn't ask for.
3. **Complexity:** could it be simpler? No options, layers or generality nobody needs yet; no clever code where plain code works.
4. **Tests:** they fail when the behaviour breaks and pass when it works; a bug fix has a test that failed on the old code for the stated reason (not because a name didn't exist yet). A test for a hang has a time limit; a test of two things at once uses a barrier, not a sleep, and checks every response. Tests are code too: readable, no randomness left uncontrolled.
5. **Names and comments:** names say what things are; comments say why, never what the code already says; no commented-out code.
6. **Consistency:** the project's style and patterns, its formatter and linter (`lae quality`).
7. **House rules, one at a time:** take each rule `lae context` gives for the files you touched, tests and scripts included (they're files too: a test that opens the database itself breaks "only db.py talks to the database"), and check the diff against it; `lae playbook check` runs the ones the playbook enforces. A rule the change doesn't meet, or that you left unchecked, is a deviation, not a pass: first try the plainest check that works (a test can read a page's template file for the words customers see, with no extra library). For a rule over every case of something, list each case the diff adds, then find its check: every message, error, page text and email a customer can see, not only the main one. What still doesn't meet a rule goes in the log entry's **Problems and follow-ups** with why, and to the owner, or becomes a proposed rule change, never silently and never as "house rules: pass".
8. **Failure and safety:** `references/reliability.md` for anything touching data, money, accounts or outside services; no secrets anywhere.
9. **Leftovers:** debug prints, temporary files, unused imports and functions you made unused.

Then **verify before claiming** (evidence before assertions): run the command that proves each claim, read its full output and exit code, and only then say it works, quoting what was checked and what wasn't. In the log entry, name every check you ran and every one you couldn't.

If the diff turns out bigger than the change needed, split it: separate the refactor from the feature, and the formatting from both.
