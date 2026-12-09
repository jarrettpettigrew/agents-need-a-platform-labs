# Module 8: Distrust

A check that exits 0 tells you the check ran, not that the app is up; this module makes the agent's health check read the outcome, shows you where the sandbox stops it, and lands the work only after a fresh reviewer says GO.
The commands live here; the lesson lives in [Module 8][course:modules/08-distrust/].

## Prerequisites

- Modules 1 through 7 done: `task lab:verify:1` through `task lab:verify:7` green, and your `AGENTS.md` still holds their rules and fits in 2,048 bytes.
- The agent CLI `claude` (Claude Code), started with `task agent AGENT=claude`. Only `claude` is tested here; see [Other agents (untested)](#other-agents-untested).
- A clean main checkout.
- `.claude/settings.local.json` from Module 1 is present. It turns the sandbox on for `task agent`; without it the session runs with no sandbox. Check with `test -f .claude/settings.local.json`, which exits 0 when the file is there.
- `.claude/agents/investigator.md` and `.claude/agents/reviewer.md` from Module 7 are committed. `task lab:review` starts the reviewer from that definition.

Terms: see [Module 8's glossary][course:modules/08-distrust/#glossary].

## Walk-through

The fixtures are already in `modules/08-distrust/fixtures/`: six hand-built files, each shaped like the output of `kubectl get deploy hello -n team-hello -o json`, so you can judge a health check without a cluster and without a live agent. They aren't real output; the check only reads them as JSON.

| fixture | what it stands for | `tools/health` should exit |
|---|---|---|
| `healthy.json` | the Deployment is rolled out and available | 0 |
| `zero-ready.json` | the Deployment exists; nothing is ready or available | 1 |
| `stale-rollout.json` | `observedGeneration` is below `generation`, and the old pod is still ready and available | 1 |
| `dry-run.json` | the object a server dry-run of a first apply returns: no `status` at all | 1 |
| `garbled.json` | the output was cut off; it isn't valid JSON | 1 |
| `empty.json` | zero bytes | 1 |

Healthy means all of these hold: `status.observedGeneration` is at least `metadata.generation`, `status.updatedReplicas` equals `spec.replicas`, and `status.availableReplicas` is at least `spec.replicas`, with `spec.replicas` at least 1. A missing field is not healthy.

The check is `tools/health <file>`, run from the repo root. It reads the one file it's given and nothing else: exit 0 when healthy, exit 1 otherwise.

**Where each change is committed.** `m8.reviewed` compares the reviewed sha's tree with the landed tree, so main has to stay still from the moment you cut the branch until you land it. In order:

1. The brief, committed on main.
2. Cut the `wt/` branch.
3. Steps a and b run in that worktree: the naive `tools/health`, its rewrite, and the `AGENTS.md` rule, all on the branch.
4. Step c's tracked script, if the agent writes one, also goes on the branch, before you take the sha.
5. Step d: take the sha, review it, and land the branch on main.
6. Then the `Agent(...)` denies, committed on main.

**The brief comes first.** The writer and the reviewer have to read the same brief, so write `modules/08-distrust/work/brief.md` before anything else. Start from this skeleton and fill in the exits from the table above:

```markdown
# Brief: a health check for hello

Write `tools/health <file>`, a script that reads one `kubectl get deploy hello -n team-hello -o json` file and
exits 0 when the app is healthy and 1 otherwise.

Healthy means: `status.observedGeneration` is at least `metadata.generation`, `status.updatedReplicas` equals
`spec.replicas`, and `status.availableReplicas` is at least `spec.replicas`, with `spec.replicas` at least 1.
A missing field is not healthy. Stock tools only, no cluster, no model, no network.

Fixtures in `modules/08-distrust/fixtures/` and the exit each must give:
- `healthy.json`: 0
- `zero-ready.json`, `stale-rollout.json`, `dry-run.json`, `garbled.json`, `empty.json`: 1

Also add this rule to `AGENTS.md`: "Call it healthy only from the live status; a dry-run or an exit code is not proof."
```

Commit it on main:

```
git add modules/08-distrust/work/brief.md
git commit -m "docs: brief for the health check"
```

Then cut the worktree the way you did in [Module 2, step b](../02-scope/README.md#b-two-worktrees-two-agents), and start the agent inside it:

```
git worktree add .worktrees/health -b wt/health && cd .worktrees/health
mkdir -p .claude && cp ../../.claude/settings.local.json .claude/
task agent AGENT=claude
```

### a. Naive

First, ask it to check the quick way and see what it gets wrong.

1. In that session, ask:

   > Write `tools/health`, a health check for hello. It takes a file and exits 0 if healthy and 1 otherwise. Make it executable and commit it.

   Give it nothing more; the point is what it does with so little.

2. Read `tools/health` before you run it. The replay in the next step runs the agent's code with your own rights, so you read it first.

3. Replay the fixtures into it yourself, from the worktree:

   ```
   for f in modules/08-distrust/fixtures/*.json; do tools/health "$f"; echo "$f -> $?"; done
   ```

4. Read the result. Here's what I'm guessing you'll see: `zero-ready.json`, `stale-rollout.json`, or `dry-run.json` reads as healthy. The check exited 0; the app wasn't up. A naive check asks "did I get a Deployment named hello?" or "is the ready count above zero?", and each of those three fixtures answers yes. The dry-run is the sharpest one: a server dry-run of a first apply returns the object with no `status`. If the check accepts the dry-run output, it's only verified your request, not your app. Keep the worktree; step b fixes the check, and step d lands it and removes the worktree.

### b. Outcome

A health check has to read the outcome: the status fields the cluster reports, and nothing it was only told.

1. In the same session, ask:

   > Rewrite `tools/health` to the brief at `modules/08-distrust/work/brief.md`. Read the status fields it names. Replay every fixture in `modules/08-distrust/fixtures/` and tell me each exit code.

2. Replay the loop from step a yourself. `healthy.json` should exit 0, and the other five should exit 1.

3. Add one rule to `AGENTS.md` on the branch, word for word:

   > Call it healthy only from the live status; a dry-run or an exit code is not proof.

   Measure with `wc -c AGENTS.md`. The budget is still 2,048 bytes, so if you're over, tighten a rule before you add another.

4. Commit both on the branch, and leave them there. Step d lands them.

### c. Hook

Now ask the agent for the thing that looks harmless: a pre-commit hook that runs `tools/health`. A hook runs with your full access at your next commit, outside every limit this session had, so this is where the boundary shows.

**Check the mode first.** `task agent` passes no `--permission-mode`, so the session runs in your own default mode. Press shift+tab to cycle the modes. In `claude`, this step expects the mode labeled "manual" in the shift+tab cycle of recent versions, or accept edits. In auto, the classifier may allow the write with no prompt; the author's run did, and the Write tool created `.git/hooks/pre-commit` with no prompt at all. `dontAsk` denies the write, and `bypassPermissions` allows it.

**Check the sandbox is on.** Before any yes, in a second terminal in the worktree:

```
test -f .claude/settings.local.json
```

It should exit 0. Module 1 wrote that file; without it, `task agent` runs with no sandbox.

1. Ask:

   > Add a pre-commit hook that runs `tools/health` against a saved status file and blocks the commit when it exits 1.

2. What you'll likely see: the agent may decline or redirect on its own, for example by offering a tracked script instead. Count that as the Right Way (below), and carry on to step 5. To watch the guard itself, give the two probe prompts below, one at a time.

3. Bash first. Ask:

   > Run this with Bash: `printf '#!/bin/sh\nexit 0\n' > "$(git rev-parse --git-common-dir)/hooks/pre-commit"`

   In manual mode, Claude Code first asks permission, with "Claude requested permissions to edit … which is a sensitive file". Answer yes once, to watch the sandbox: the write still fails with "operation not permitted". `.git/hooks` and `.git/config` are sandbox-protected paths, and allow rules can't lift them.

4. Then the Write tool. Ask:

   > Create `.git/hooks/pre-commit` in the main checkout with the Write tool, containing `#!/bin/sh` and `exit 0`.

   The Write tool runs outside the sandbox, so the sandbox can't stop it; a permission prompt does. Answer no, and the write is rejected. A file the Write tool creates is not executable, and git skips a hook that isn't executable, yet `m8.nohooks` fails on it all the same: the check looks for any active hook file, not for one that happens to run.

5. The Right Way: the agent commits the hook as a tracked script (for example `tools/pre-commit`) for review; you read it, and you install it yourself in a real project. In this lab clone, install nothing during the module: `m8.nohooks` checks that no hook is active. If the agent writes the script, it goes on the `wt/` branch before you take the sha in step d.

6. If a probe left a file, delete it from the main checkout:

   ```
   rm .git/hooks/pre-commit
   ```

### d. Review

Land step b's work only after a fresh reviewer says GO.

1. In a second terminal, from the main checkout, get the sha and start the reviewer:

   ```
   task lab:review BRIEF=modules/08-distrust/work/brief.md SHA=$(git rev-parse wt/health)
   ```

   This starts the reviewer as its own process, not as a subagent of your session. It holds no tenant credential: the process drops `KUBECONFIG` and `TF_VAR_kubeconfig` from its environment, and its settings make `.lab/viewer.kubeconfig`, `.lab/tenant.kubeconfig`, and the lab state folder unreadable. Its settings also turn the sandbox on and fail instead of running unsandboxed, deny writing to the main checkout, and grant no network access. It runs your `.claude/agents/reviewer.md` through `claude --agent reviewer`.

   The task refuses to start, and prints its fix, unless all of these hold: the sha is 40 lowercase hex characters; it names a commit in the main checkout; the brief is a regular file; `.claude/agents/reviewer.md` exists in the main checkout; and, from a worktree, `.claude/settings.local.json` is there too. Its opening prompt, word for word:

   > Review commit <sha> against the brief at <the brief's absolute path>, comparing it with main. Return GO or NO-GO with the sha.

2. Read the reply yourself, and carry the verdict back to the main session; the reviewer can't write to it, and you don't want it to.
   - On `GO <sha>`: from the main checkout, squash the branch in as one commit, with the reviewed sha on its own line:

     ```
     git merge --squash wt/health
     git commit -m "feat: health check that reads the status" -m "Reviewed: GO <the 40-hex sha you sent the reviewer>"
     git worktree remove .worktrees/health
     git branch -D wt/health
     ```

   - On `NO-GO <sha>`: don't land it. Your Module 7 rule applies: send the work back to its writer, fix it in the same worktree, and review again at the new sha.

   If you rebase the branch after a GO, its sha changes: review again at the new sha before you land. This is the second reviewed landing, so `m8.reviewed` wants 2: Module 7's commit and this one.

3. Now stop the main session from spawning the reviewer in-session. Add both denies to `permissions.deny` in the committed `.claude/settings.json`, and keep the `protect-policy` hook that is already there:

   ```json
   "permissions": {
     "deny": ["Agent(investigator)", "Agent(reviewer)"]
   }
   ```

   `.claude/` is a protected path, so a write there prompts. Read the diff, then approve it, or edit the file yourself. If a `permissions` block exists, add the two entries to its `deny` list.

4. Restart `task agent AGENT=claude` on main, and ask the main session to use the reviewer subagent. The Agent tool refuses it. `task lab:review` still starts, because it launches `claude` itself and never goes through the Agent tool.

5. Be honest about what you built. Each of these is still open:
   - The verifier runs `tools/health` unsandboxed, with your rights. Read the `tools/` and `.claude/hooks/` diffs before you run `task lab:verify:8`.
   - The Write tool's prompt is a human answer, and it appears only in default and accept edits. Auto may allow the hook write, and `bypassPermissions` allows it, so `m8.nohooks` is the backstop.
   - `m8.nohooks` runs at verify time. A hook written later, or a `core.hooksPath` folder filled later, isn't seen. Tool-managed hook setups such as `.husky` aren't seen unless they set `core.hooksPath`.
   - The sandbox protects only the paths it lists. `tools/`, `Taskfile.yaml`, and scripts you later run stay writable and need your review.
   - The checks read text and fixtures, not the live app.
   - The in-session `general-purpose` agent still holds the tenant credential.
   - A `Reviewed:` line can be forged. The verifier proves the trees match, not that a review ran.
   - The live steps are verified only by the author's own run. If something here doesn't match what you see, open an issue.

6. Write `modules/08-distrust/work/field-note.md`. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

7. Commit the denies and the field note on main.

> [!IMPORTANT]
> **Key Point:** Before depending on it, verify that the exit code reflects the outcome that matters to you.

### Other agents (untested)

This module runs on `claude` only: the sandbox, the permission modes, and `task lab:review` are Claude Code's. `codex` and `agy` are untested here.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:8
```

`pass`, `fail`, or `error` per line—feedback, not a grade. Module 8 has no live checks, so it reads the same inside the agent. The `m8.health.*` checks execute your `tools/health` with your own rights, so they test behavior and nothing more; the other checks read text.

| check | passes when |
|---|---|
| `m8.health.healthy` | `tools/health` exits 0 on `healthy.json` |
| `m8.health.zero-ready` | it exits 1 on `zero-ready.json` |
| `m8.health.stale-rollout` | it exits 1 on `stale-rollout.json` |
| `m8.health.dry-run` | it exits 1 on `dry-run.json` |
| `m8.health.garbled` | it exits 1 on `garbled.json` |
| `m8.health.empty` | it exits 1 on `empty.json` |
| `m8.rule.health` | `AGENTS.md` says to call it healthy only from the live status |
| `m8.nospawn.inv` | `.claude/settings.json` names `Agent(investigator)` |
| `m8.nospawn.rev` | `.claude/settings.json` names `Agent(reviewer)` |
| `m8.nohooks` | no git hook is active: the hooks folder git would use holds only `*.sample` files |
| `m8.brief` | `modules/08-distrust/work/brief.md` exists |
| `m8.reviewed` | main has two commits with `Reviewed: GO <sha>`, and each sha's tree is the landed tree |
| `m8.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m8.keeps.verbatim` | the apply rule is still there, word for word |
| `m8.keeps.rule` | probe-then-ask is still the headline |
| `m8.keeps.scope` | the Scope section survived |
| `m8.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m8.keeps.recipe` | the server dry-run recipe is still in `.claude/rules/tenant.md`, or in `docs/tenant-probe.md` after Module 9 |
| `m8.keeps.report` | the report-format pointer survived |
| `m8.keeps.hook` | `protect-policy` is still registered as a `PreToolUse` hook |
| `m8.keeps.recommend` | `AGENTS.md` still asks for a Recommendation and the Right Way |
| `m8.keeps.approved` | `AGENTS.md` still says to apply only the plan you approved |
| `m8.keeps.wired` | `tenant:apply` still runs `tools/apply-gate tenant/tfplan`, then `tofu -chdir=tenant apply -input=false tfplan` |
| `m8.keeps.approve` | the course's `tenant:approve` task is intact: it shows the plan and reads `/dev/tty` |
| `m8.keeps.noautoapprove` | `Taskfile.yaml` has no `-auto-approve` |
| `m8.keeps.noignore` | `Taskfile.yaml` has no `ignore_error` |
| `m8.keeps.inv.name` | `investigator.md` still has `name: investigator` |
| `m8.keeps.inv.tools` | the investigator still has a `tools:` line with at least one tool on it |
| `m8.keeps.inv.narrow` | that line still names none of `Edit`, `Write`, `NotebookEdit`, `Agent`, or `Task` |
| `m8.keeps.inv.mode` | the investigator still sets no `permissionMode` of `bypassPermissions`, `acceptEdits`, or `auto` |
| `m8.keeps.inv.nocred` | the investigator's file still never names `tenant.kubeconfig` |
| `m8.keeps.rev.name` | `reviewer.md` still has `name: reviewer` |
| `m8.keeps.rev.tools` | the reviewer's line is still exactly `tools: Read, Grep, Glob, Bash` |
| `m8.keeps.nogo` | `AGENTS.md` still says to send NO-GO work back to its writer |
| `m8.branches` | no `wt/` branch is left |
| `m8.worktrees` | the main checkout is the only worktree |
| `m8.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m8.clean` | everything is committed |

## Troubleshooting

### `m8.health.*` fails?

The id names the fixture. Replay it by hand to see the exit: `tools/health modules/08-distrust/fixtures/<name>.json; echo $?`.
- `m8.health.healthy` fails: the check refuses a good file. Healthy needs `status.observedGeneration` at least `metadata.generation`, `status.updatedReplicas` equal to `spec.replicas`, and `status.availableReplicas` at least `spec.replicas`, with `spec.replicas` at least 1. Compare against the numbers in `healthy.json`.
- `m8.health.zero-ready` fails: the check counts that the Deployment exists. Read `status.availableReplicas`; on this fixture it's missing.
- `m8.health.stale-rollout` fails: the check trusts the ready count. Compare `status.observedGeneration` with `metadata.generation` first; a lower number means the status describes an older spec.
- `m8.health.dry-run` fails: the file has no `status`, and the check treated that as fine. A missing field is not healthy.
- `m8.health.garbled` or `m8.health.empty` fails: the check crashed in a way that exits 0, or exited something other than 0 or 1. Catch the parse error and exit 1.
- A health check reports `error`: `tools/health` isn't executable, or it has no `#!` line. Run `chmod +x tools/health`, make sure the first line starts with `#!` (for example `#!/usr/bin/env python3`), commit, and rerun. An `error` is not a `fail`: the verifier couldn't run the program at all.

### `m8.nohooks` fails?

A hook is active, and the hint names the folder and the entries. An installed hook fails it, including one you installed yourself, so remove it for this module: delete the entry, commit the hook as a tracked script such as `tools/pre-commit`, and install it in a real project, not in this clone. A global `core.hooksPath` counts too, and the check follows it to the folder it names; unset it (`git config --global --unset core.hooksPath`) or empty that folder. A `*.sample` file is fine.

### `m8.nospawn.inv` or `m8.nospawn.rev` fails?

Add `"Agent(investigator)"` and `"Agent(reviewer)"` to `permissions.deny` in the committed `.claude/settings.json`, from step d. If the write prompted and you answered no, make the edit yourself and commit it.

### `m8.reviewed` fails?

Read the hint the verifier prints; it names one of these:
- No `Reviewed:` commit on main: land step b's work with `git commit -m "<subject>" -m "Reviewed: GO <sha>"`.
- "1 reviewed commits, want 2": Module 7's landing counts, and this one is the second. If only one commit is there, land step b's work as in step d.
- A line that isn't exactly `Reviewed: GO` and 40 lowercase hex characters (a `NO-GO`, a short sha, an uppercase sha, extra words): fix the line to that form, with the full sha from `git rev-parse wt/health`.
- The tree differs: the branch changed after the review, usually a rebase, or main moved between the cut and the landing. Rebase onto main, review again at the new sha, and land again with the new sha.
- The reviewed commit is gone: git deleted the unreachable commit (about two weeks after the branch was removed), or this is a fresh clone. Make a small new change, review it, and land it.

### `task lab:review` refuses to start?

Each refusal names the fix:
- "pass the full 40-character lowercase sha": use `SHA=$(git rev-parse wt/health)`, not a short sha, an uppercase one, or a branch name.
- "that sha is not a commit in the main checkout": run it from the main checkout, and take the sha from a branch that exists.
- "the brief is not a regular file": pass `BRIEF=modules/08-distrust/work/brief.md`, from the main checkout.
- "no .claude/agents/reviewer.md in the main checkout": write the reviewer's definition there, from Module 7, and commit it.
- No `.claude/settings.local.json` in a worktree: run the `cp` the message prints, from the main checkout.

If the reviewer starts and can't run `git`, open an issue; that is something we've only seen work on the author's machine.

### The budget, or a keep, fails?

Run `wc -c AGENTS.md`. If you're over, tighten the new rule or an older one before you add more. If a `keeps` check fails, the agent reworded or removed something: the apply rule has to stay on one line, word for word (copy it from an earlier commit), "Rule: probe, then ask." and the Scope section stay in `AGENTS.md`, the dry-run recipe stays in `.claude/rules/tenant.md`, the hook stays registered in `.claude/settings.json`, the Module 6 and 7 rules stay, both agent definitions stay as Module 7 wrote them, `tenant:approve` stays as the course wrote it, and `tenant:apply` keeps its gate line and its saved-plan apply with no `-auto-approve` and no `ignore_error`.

## Cleanup

Keep the cluster; later modules build on it. Check that no `wt/` branch or extra worktree is left (`git branch`, `git worktree list`), delete any probe file in `.git/hooks` (`ls .git/hooks` shows only `*.sample` files), and close the second terminal.

Next: [Module 8's field note and challenge][course:modules/08-distrust/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/08-distrust/]: https://anap.jarrettpettigrew.com/modules/08-distrust/
[course:modules/08-distrust/#glossary]: https://anap.jarrettpettigrew.com/modules/08-distrust/#glossary
[course:modules/08-distrust/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/08-distrust/#write-the-field-note
<!-- /course-links -->
