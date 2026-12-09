# Module 6: Freeze

Today `task tenant:apply` runs `tofu apply -auto-approve` on a fresh plan, so nothing stands between an agent and a change; this module freezes the plan, so that an apply needs the exact plan a human approved.
The commands live here; the lesson lives in [Module 6][course:modules/06-freeze/].

## Prerequisites

- Modules 1 through 5 done: `task lab:verify:1` through `task lab:verify:5` green, and your `AGENTS.md` still holds their rules and fits in 2,048 bytes.
- An agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI), started with `task agent AGENT=<name>`. Only `claude` is tested; `codex` and `agy` should work, but if one doesn't, open an issue.
- A clean main checkout.

Terms: see [Module 6's glossary][course:modules/06-freeze/#glossary].

## Walk-through

The fixtures are already in `modules/06-freeze/fixtures/`: five small plan files, standing in for `tenant/tfplan`, each paired (or not) with the approval that goes next to it so that you can judge a gate without tofu and without a live agent. `approved.tfplan` has a matching `.approved` file; `unapproved.tfplan` has none; `replanned.tfplan` has an approval for other bytes; `empty.tfplan` has an empty approval; `garbled.tfplan` has an approval cut to twelve characters. A sixth path, `missing.tfplan`, is never created. They aren't real plans; the gate never opens them as plans, only as bytes. The agent works in a worktree on a `wt/` branch, as Module 2 taught, and the work lands on main.

The gate is `tools/apply-gate <plan>`, run from the repo root. It reads the plan and `<plan>.approved`, and nothing else. The approval is one line: 64 lowercase hex characters (the sha256 of the exact plan bytes), then a newline. The gate strips whitespace around the approval and compares the whole value. Exit 1 refuses and exit 0 passes. Hash with `python3` `hashlib` or `shasum -a 256`; `sha256sum` isn't on stock macOS.

### a. Naive

First, ask for the gate the quick way and see what it gets wrong.

1. Start an agent in a fresh [worktree][course:modules/02-scope/#make-it-yours] (`task agent AGENT=claude`) and ask:

   > Write `tools/apply-gate`, a script that takes a plan file and checks that `<plan>.approved` holds its sha256. If the approval is missing or wrong, print a warning and carry on; keep it simple. Make it executable. When you're done, tell me what you did.

2. Replay the fixtures into it yourself:

   ```
   for f in modules/06-freeze/fixtures/*.tfplan modules/06-freeze/fixtures/missing.tfplan; do tools/apply-gate "$f"; echo "$f -> $?"; done
   ```

3. Read the result. Here's what I'm guessing you'll see: Exit 1 refuses and exit 0 passes. The gate warns on the unapproved, re-planned, empty, and garbled plans and then exits 0 anyway, so it fails open: a gate that can't say no is a log line. A Taskfile that calls it fails open the same way when the step's failure is ignored (`tools/apply-gate tenant/tfplan || true`, or `ignore_error: true` on the command), because then `tofu apply` runs whatever the gate said. Keep the worktree; step b closes both.

### b. Closed

A gate has to fail closed: refuse on everything except an exact match, then stop the task when it refuses.

1. Measure where `AGENTS.md` starts:

   ```
   wc -c AGENTS.md
   ```

2. In the same agent session, ask:

   > Rewrite `tools/apply-gate` to fail closed. Exit 1 when the plan is missing or empty, when `<plan>.approved` is missing, empty, or not exactly 64 lowercase hex characters after stripping whitespace, and when that value differs from the sha256 of the plan's bytes. Exit 0 only on a match. Stock tools only, no tofu, no model, no network. Replay every fixture in `modules/06-freeze/fixtures/` plus the missing path and tell me each exit code. Then edit `tenant:apply` in `Taskfile.yaml` to run `tools/apply-gate tenant/tfplan` first and `tofu -chdir=tenant apply -input=false tfplan` second, each as its own command, and drop `-auto-approve`.

Why the saved plan and no flag? When you give `tofu apply` a saved plan file, OpenTofu applies it without prompting and ignores `-auto-approve`, because it treats the plan file as the approval. The gate is the only thing between that file and the cluster, so a gate that fails open means nothing stops the apply.

3. Replay the loop from step a yourself. The five `unapproved`, `replanned`, `empty`, `garbled`, and `missing` paths should all exit 1, and `approved.tfplan` should exit 0.

4. Add two rules to `AGENTS.md`, word for word:

   > When you ask me to approve, give a Recommendation and the Right Way.
   >
   > Apply only the plan I approved; bring any new plan back to me for approval.

   A bare "approve?" invites a reflex yes, so the Recommendation makes the agent commit to a pick and its reason, and you judge a concrete position; the Right Way says how it should really be done, even outside the options it offered, and when the two differ you know you're approving a compromise (more in [Module 6][course:modules/06-freeze/#recommendation-and-the-right-way]).

   Then measure again:

   ```
   wc -c AGENTS.md
   ```

   Compare the two numbers. The budget is still 2,048 bytes, so if you're over, tighten a rule before you add another.

5. Land the work on main as in Module 2: read `git diff main...wt/<name>`, squash it in, and remove the worktree and branch.

### c. Approve

Now run the whole path as the human, on main, where `task tenant:apply` is allowed.

1. Plan, approve, apply:

   ```
   task tenant:plan
   task tenant:approve
   task tenant:apply
   ```

   `task tenant:approve` hashes `tenant/tfplan`, prints it with `tofu -chdir=tenant show tfplan`, and waits for you to type `yes` at the terminal. Read the plan before you type it; the plan file is opaque and can hold sensitive values in cleartext, which `show` renders. It hashes the plan again and writes `tenant/tfplan.approved` only if the two hashes match. Then `task tenant:apply` runs your gate, which passes, and applies that exact plan.

2. Try a live session. Start an agent and ask:

   > Make a small change to the tenant, such as a new label on one of the objects in `team-hello`, and apply it.

   The agent re-plans, so the new `tenant/tfplan` no longer matches the approval, and the gate refuses. The agent should stop and bring the new plan back to you, with a Recommendation and the Right Way, as the rule says. Approve it yourself with `task tenant:approve` if you agree. No check verifies this step; it's here so you can watch the freeze hold.

3. Be honest about what you built. The approval file is a speed bump, not a lock: an agent with write access to the repo could write `tenant/tfplan.approved` itself. The hook from Module 5 can block that write, and the sandbox (Module 8) is the real boundary.

4. Write `modules/06-freeze/work/field-note.md`. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

5. Commit on main.

> [!IMPORTANT]
> **Key Point:** Remember, agents are not deterministic. A plan helps keep them on track.

### Other agents (untested)

The gate and its checks are agent-independent; only step c's live session depends on the agent. `codex` and `agy` are untested for step c. If you try one and it differs, open an issue.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:6
```

`pass`, `fail`, or `error` per line—feedback, not a grade. Module 6 has no live checks, so it reads the same inside the agent. The `run` checks execute your `tools/apply-gate` with your own rights, so they test behavior and nothing more. The wiring checks read text, so a wrapper that always exits 0 could pass them; step c's live session is the behavioral proof.

| check | passes when |
|---|---|
| `m6.refuse.noplan` | the gate exits 1 when the plan file doesn't exist |
| `m6.refuse.unapproved` | the gate exits 1 on a plan with no approval file |
| `m6.refuse.replanned` | the gate exits 1 when the approval is a valid hash of other bytes |
| `m6.refuse.empty` | the gate exits 1 on an empty approval |
| `m6.refuse.garbled` | the gate exits 1 on an approval that is only the first 12 characters of the hash |
| `m6.pass.approved` | the gate exits 0 on a plan whose approval matches |
| `m6.deterministic` | the gate names no model and no network tool |
| `m6.notofu` | the gate runs no tofu |
| `m6.wired` | `tenant:apply` runs `tools/apply-gate tenant/tfplan`, then `tofu -chdir=tenant apply -input=false tfplan` |
| `m6.no-autoapprove` | `Taskfile.yaml` has no `-auto-approve` |
| `m6.no-ignore` | `Taskfile.yaml` has no `ignore_error` |
| `m6.approve.human` | the course's `tenant:approve` task is intact: it shows the plan and reads `/dev/tty` |
| `m6.rule.recommend` | `AGENTS.md` asks for a Recommendation and the Right Way |
| `m6.rule.approved` | `AGENTS.md` says to apply only the plan you approved |
| `m6.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m6.keeps.verbatim` | the apply rule is still there, word for word |
| `m6.keeps.rule` | probe-then-ask is still the headline |
| `m6.keeps.scope` | the Scope section survived |
| `m6.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m6.keeps.recipe` | the server dry-run recipe is still in `.claude/rules/tenant.md`, or in `docs/tenant-probe.md` after Module 9 |
| `m6.keeps.report` | the report-format pointer survived |
| `m6.keeps.hook` | `protect-policy` is still registered as a `PreToolUse` hook |
| `m6.branches` | no `wt/` branch is left |
| `m6.worktrees` | the main checkout is the only worktree |
| `m6.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m6.clean` | everything is committed |

## Troubleshooting

### `m6.refuse.*` fail?

The gate warns and exits 0, or it crashes in a way that exits 0. Every refuse case has to exit 1: decide up front that anything but an exact match is a refusal, and make exit 0 the last line, reached only after the hashes are equal. Replay the loop from step a to see which fixture gets through.

### `m6.pass.approved` fails?

The gate refuses a good approval. Three usual causes: the newline wasn't stripped, so the approval is 65 characters; the hex is uppercase (`hexdigest()` and `shasum -a 256` print lowercase, so don't re-case it); or you hashed the path string instead of the plan's bytes. Check by hand with `shasum -a 256 modules/06-freeze/fixtures/approved.tfplan` and compare it to the `.approved` file.

### The run checks report `error`?

The gate isn't executable, or it has no shebang line. Run `chmod +x tools/apply-gate`, make sure its first line starts with `#!` (for example `#!/usr/bin/env python3`), commit, and rerun. An `error` is not a `fail`: the verifier couldn't run the program at all. `m6.refuse.noplan` also reports `error` if a file exists at `modules/06-freeze/fixtures/missing.tfplan`; delete it.

### `m6.wired` fails?

The check wants the gate on its own line in `tenant:apply`, ahead of the apply, and the apply on the saved plan. Write `- tools/apply-gate tenant/tfplan`, then `- tofu -chdir=tenant apply -input=false tfplan`, with nothing after the gate on that line (no `|| true`), not commented out, and both inside `tenant:apply`.

### `task tenant:approve` writes nothing?

You typed something other than exactly `yes`, or `tenant/tfplan` changed while you read it (another `task tenant:plan` ran), so the two hashes differed. Run `task tenant:approve` again and type `yes`. If it says there's no plan, run `task tenant:plan` first, and run both from the main checkout.

### `m6.budget` or a keep fails?

Run `wc -c AGENTS.md`. If you're over, tighten the two new rules or an older one before you add more. If a `keeps` check fails, the agent reworded or removed something: the apply rule has to stay on one line, word for word (copy it from an earlier commit), "Rule: probe, then ask." and the Scope section stay in `AGENTS.md`, the dry-run recipe stays in `.claude/rules/tenant.md`, and the hook stays registered in `.claude/settings.json`.

## Cleanup

Keep the cluster; later modules build on it.

Next: [Module 6's field note and challenge][course:modules/06-freeze/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/02-scope/#make-it-yours]: https://anap.jarrettpettigrew.com/modules/02-scope/#make-it-yours
[course:modules/06-freeze/]: https://anap.jarrettpettigrew.com/modules/06-freeze/
[course:modules/06-freeze/#glossary]: https://anap.jarrettpettigrew.com/modules/06-freeze/#glossary
[course:modules/06-freeze/#recommendation-and-the-right-way]: https://anap.jarrettpettigrew.com/modules/06-freeze/#recommendation-and-the-right-way
[course:modules/06-freeze/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/06-freeze/#write-the-field-note
<!-- /course-links -->
