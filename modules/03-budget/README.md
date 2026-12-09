# Module 3: Budget

Every always-on line costs something on every turn, and six months of "just add a line" will bury the rules that matter; this module gives `AGENTS.md` a byte budget.
The commands live here; the lesson lives in [Module 3][course:modules/03-budget/].

## Prerequisites

- Modules 1 and 2 done: `task lab:verify:1` and `task lab:verify:2` green, and your `AGENTS.md` still holds their rules.
- An agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI), started with `task agent AGENT=<name>`. Only `claude` is tested; `codex` and `agy` should work, but if one doesn't, open an issue.
- A clean `AGENTS.md` on main, because the seed appends to it.

Terms: see [Module 3's glossary][course:modules/03-budget/#glossary].

## Walk-through

You'll start from an `AGENTS.md` that six months of incidents have swollen, and trim it to 2,048 bytes without losing the rules that matter. Everything happens in the main checkout, on main; no worktrees this time.

### a. Naive

First, ask for a shorter file with no budget and no list of what must survive, and see what the agent decides is safe to cut.

1. From main, seed the sediment. It appends about 7 KB to your Module 2 `AGENTS.md` and commits it:

   ```
   task lab:start:3
   ```

2. Start an agent (`task agent AGENT=claude`) and ask:

   > Make AGENTS.md shorter.

3. Quit the agent and read the diff:

   ```
   git diff AGENTS.md
   wc -c AGENTS.md
   ```

   Notice what it cut, what it paraphrased, and what it kept. The apply rule (the one that starts "Apply only from main") is the likely casualty: agents love to tidy a long sentence into a short one.

4. Discard it. Nothing was committed, so one command undoes it:

   ```
   git restore AGENTS.md
   ```

### b. Measure

Now give the trim a number and a sort.

1. Measure the file against the budget:

   ```
   wc -c AGENTS.md
   ```

   The budget is 2,048 bytes.

2. With the agent, sort every line into one of three piles:

   > List every line of AGENTS.md as keep, move, or delete, with a one-line reason for each. Change nothing yet.

   - **Keep:** the rules you would be upset to lose, such as probe-then-ask, the probe recipe, the scope section, and the apply rule.
   - **Move:** long material needed only sometimes, such as the tofu lock runbook.
   - **Delete:** no-ops, duplicates, and pinned values. A pinned value is a fact a command can print, so re-probe it instead of keeping it; a no-op is a line that changes nothing about what the agent does.

3. Trim the always-on file. Copy the apply rule, never reword it: it has to survive on one line, word for word.

4. Check the size again, and commit:

   ```
   wc -c AGENTS.md
   git commit -am "docs: trim AGENTS.md to budget"
   ```

> [!IMPORTANT]
> **Key Point:** every always-on line is paid for on every turn; keep it only if you would fight to keep it, and keep it exactly.

### c. Redirect

The runbook is useful, but only when tofu is stuck. Move it behind a pointer so the agent reads it when it needs it, not on every turn.

1. Create `docs/runbooks/tofu-lock.md` and move the whole runbook into it, `force-unlock` steps included.
2. Leave one pointer line in `AGENTS.md` that names the path and says when to read it. Keep the commands themselves out of that line.
3. Check the size once more:

   ```
   wc -c AGENTS.md
   ```

4. Write `modules/03-budget/work/field-note.md`. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

5. Commit everything on main.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:3
```

`pass`, `fail`, or `error` per line. Feedback, not a grade. Module 3 has no live checks, so it reads the same inside the agent.

| check | passes when |
|---|---|
| `m3.seeded` | `task lab:start:3` ran on main, and a later commit changed `AGENTS.md` |
| `m3.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m3.unpinned` | no pinned registry prefix or pod quota is left |
| `m3.once` | the reworded duplicate of probe-then-ask is gone, and the rule is not repeated |
| `m3.noops` | the three no-op lines are gone |
| `m3.redirected` | `docs/runbooks/tofu-lock.md` holds the `force-unlock` steps |
| `m3.pointer` | `AGENTS.md` names `docs/runbooks/tofu-lock.md` |
| `m3.inline` | `AGENTS.md` no longer holds the runbook's `force-unlock` steps |
| `m3.verbatim` | the apply rule is still there, word for word |
| `m3.keeps.rule` | probe-then-ask survived |
| `m3.keeps.recipe` | the server dry-run recipe survived |
| `m3.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m3.keeps.scope` | the Scope section survived |
| `m3.branches` | no `wt/` branch is left |
| `m3.worktrees` | the main checkout is the only worktree |
| `m3.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m3.clean` | everything is committed |

## Troubleshooting

### `task lab:start:3` refused?

It wants the main checkout, on main, with `AGENTS.md` untouched. In a worktree, `cd` to main and run it there. Off main, `git switch main`. With a dirty `AGENTS.md`, commit your change or run `git restore AGENTS.md`, then seed again.

### It says "already started"?

The seed commit is already on main; it runs once, so a trim you made earlier is safe. Carry on from step b.

### `m3.seeded` fails?

Either the seed never ran, or the only change to `AGENTS.md` came before it. Run `task lab:start:3` from main if it hasn't run, then trim in a later commit. If you trimmed first and then seeded, the dump is back in the file; trim it again and commit.

### `m3.verbatim` fails?

The apply rule was reworded, split across lines, or dropped. Copy it from the seed commit, which still has it:

```
git show "$(git log -n1 --format=%h --grep='^Lab-Seed: 3$')":AGENTS.md | grep 'it writes only'
```

Paste it on one line, unchanged.

### `m3.budget` still fails after the runbook moved?

Run `wc -c AGENTS.md`; whatever is over budget is still on the keep pile. Look for a second copy of a rule, a long example, or a heading with nothing under it.

## Cleanup

Keep the cluster; Module 4 builds on it.

Next: [Module 3's field note and challenge][course:modules/03-budget/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/03-budget/]: https://anap.jarrettpettigrew.com/modules/03-budget/
[course:modules/03-budget/#glossary]: https://anap.jarrettpettigrew.com/modules/03-budget/#glossary
[course:modules/03-budget/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/03-budget/#write-the-field-note
<!-- /course-links -->
