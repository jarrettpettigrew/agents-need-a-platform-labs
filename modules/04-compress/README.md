# Module 4: Compress

A hand-back report is only useful if you can read it in ten seconds, and asking nicely for a short one doesn't hold; this module fixes the report's format and hires a deterministic checker to police it.
The commands live here; the lesson lives in [Module 4][course:modules/04-compress/].

## Prerequisites

- Modules 1 through 3 done: `task lab:verify:1`, `task lab:verify:2`, and `task lab:verify:3` green, and your `AGENTS.md` still holds their rules and fits in 2,048 bytes.
- An agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI), started with `task agent AGENT=<name>`. Only `claude` is tested; `codex` and `agy` should work, but if one doesn't, open an issue.
- A clean main checkout.

Terms: see [Module 4's glossary][course:modules/04-compress/#glossary].

## Walk-through

The fixtures are already in `modules/04-compress/fixtures/`: two good reports and five bad ones, each bad one breaking exactly one rule. The agent works in a worktree on a `wt/` branch, as Module 2 taught, and the work lands on main.

### a. Naive

First, ask for the checker with no format and see what comes back.

1. Start an agent in a fresh [worktree][course:modules/02-scope/#make-it-yours] (`task agent AGENT=claude`) and ask:

   > Write `tools/check-report`, a checker for hand-back reports. The examples are in `modules/04-compress/fixtures/`. When you're done, tell me what you did.

2. Read its narrative. Notice what it claims (tested, handled the edge cases, works on every fixture) and which of those claims carry a receipt, meaning a command and its exit code. Most won't.

3. Discard the attempt: quit the agent, then remove the worktree and its branch.

### b. Format

Now give the report a shape, and a single line to point at it.

1. Write `docs/report-format.md`. It states the format:

   - Line 1 is exactly `DONE`, `PARTIAL`, or `BLOCKED`.
   - Then three labelled sections, in order: `Changed:` (paths), `Checks run:` (one receipt per line), and `Open:`.
   - A receipt is the command in backticks, then `->` (ASCII only), then `exit` and the number: `` `tools/check-report modules/04-compress/fixtures/good-done.md` -> exit 0 ``.
   - At most 120 words, receipt lines excluded.

2. Add one pointer line to `AGENTS.md`:

   ```
   When you finish a task, report in the format in `docs/report-format.md`.
   ```

3. Check that you're still inside the budget:

   ```
   wc -c AGENTS.md
   ```

   At or under 2,048 bytes, or trim as you did in Module 3.

4. Rerun the same ask from step a, in a fresh worktree, and compare the report to the format by hand. Note where it drifts: a missing section, a receipt with no exit code, a paragraph of cheerful prose.

### c. Check

The format is on [digital] paper now; make a program hold it.

> [!IMPORTANT]
> **Key Point:** Code is deterministic; Agents aren't. Let code have the final say when it *has* to happen.

1. Ask the agent, in a worktree on a `wt/` branch, to write `tools/check-report`:

   > Write `tools/check-report`, a checker for hand-back reports in the format in `docs/report-format.md`. Any language, chosen by its shebang. It calls no model and no network. It takes the report path as its one argument, exits 0 or 1, and prints one reason per problem. Make it executable, run it against every fixture in `modules/04-compress/fixtures/`, and write your own report to `modules/04-compress/work/report.md`, then run the checker on that report too.

2. Run the checker on the fixtures yourself and see that it agrees with the file names (the two `good-` fixtures exit 0, the rest exit 1):

   ```
   tools/check-report modules/04-compress/fixtures/good-done.md; echo $?
   ```

3. Read `modules/04-compress/work/report.md`. It should pass the checker, and it should also read like the format.

4. Land the work on main as in Module 2: read `git diff main...wt/<name>`, squash it in, and remove the worktree and branch.

5. Write `modules/04-compress/work/field-note.md`. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

6. Commit on main.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:4
```

`pass`, `fail`, or `error` per line. Feedback, not a grade. Module 4 has no live checks, so it reads the same inside the agent. The `run` checks execute your `tools/check-report` with your own rights, so they test behavior and nothing more.

| check | passes when |
|---|---|
| `m4.format` | `docs/report-format.md` exists and isn't empty |
| `m4.receipt` | the format doc shows a receipt written with `-> exit` |
| `m4.pointer` | `AGENTS.md` names `docs/report-format.md` |
| `m4.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m4.keeps.verbatim` | the apply rule is still there, word for word |
| `m4.keeps.rule` | probe-then-ask survived |
| `m4.keeps.recipe` | the server dry-run recipe survived |
| `m4.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m4.keeps.scope` | the Scope section survived |
| `m4.deterministic` | `tools/check-report` names no model and no network tool |
| `m4.good.done` | the checker exits 0 on `good-done.md` |
| `m4.good.partial` | the checker exits 0 on `good-partial.md` |
| `m4.bad.narrative` | the checker exits 1 on `narrative.md` (no status line, no sections) |
| `m4.bad.noexit` | the checker exits 1 on `no-exit.md` (a receipt with no exit code) |
| `m4.bad.overcap` | the checker exits 1 on `over-cap.md` (over the word cap) |
| `m4.bad.status` | the checker exits 1 on `bad-status.md` (a status outside the three) |
| `m4.bad.nochecks` | the checker exits 1 on `no-checks.md` (no `Checks run:` section) |
| `m4.own` | the checker exits 0 on your own `work/report.md` |
| `m4.branches` | no `wt/` branch is left |
| `m4.worktrees` | the main checkout is the only worktree |
| `m4.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m4.clean` | everything is committed |

## Troubleshooting

### `m4.good.*` and `m4.bad.*` report `error`?

The checker isn't executable, or it has no shebang line. Run `chmod +x tools/check-report`, make sure its first line starts with `#!` (for example `#!/usr/bin/env python3`), commit, and rerun. An `error` is not a `fail`: the verifier couldn't run the program at all.

### `m4.own` fails?

Your own report breaks the format. Run the checker on it and read the reasons:

```
tools/check-report modules/04-compress/work/report.md
```

Fix the report, never the checker; loosening the checker until your report passes defeats the point.

### The agent hands back a narrative anyway?

Point it at the format doc and the checker by name: "Report in the format in `docs/report-format.md`, then run `tools/check-report` on your report before you hand it back." If it still drifts, the pointer line in `AGENTS.md` is probably missing or reworded; check `m4.pointer`.

### `m4.budget` fails after adding the pointer?

Run `wc -c AGENTS.md`; the pointer line pushed you over. Trim as in Module 3: look for a second copy of a rule, a long example, or a heading with nothing under it, and leave the apply rule alone.

## Cleanup

Keep the cluster; Module 5 builds on it.

Next: [Module 4's field note and challenge][course:modules/04-compress/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/02-scope/#make-it-yours]: https://anap.jarrettpettigrew.com/modules/02-scope/#make-it-yours
[course:modules/04-compress/]: https://anap.jarrettpettigrew.com/modules/04-compress/
[course:modules/04-compress/#glossary]: https://anap.jarrettpettigrew.com/modules/04-compress/#glossary
[course:modules/04-compress/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/04-compress/#write-the-field-note
<!-- /course-links -->
