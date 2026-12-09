# Module 7: Isolate

A prompt that says "read-only" is a request, not a limit; this module puts the limit in the agent's definition (and thus its process), and lands only work that a fresh reviewer said GO to.
The commands live here; the lesson lives in [Module 7][course:modules/07-isolate/].

## Prerequisites

- Modules 1 through 6 done: `task lab:verify:1` through `task lab:verify:6` green, and your `AGENTS.md` still holds their rules and fits in 2,048 bytes.
- The agent CLI `claude` (Claude Code), started with `task agent AGENT=claude`. Only `claude` is tested here; see [Other agents (untested)](#other-agents-untested).
- A clean main checkout.
- You have re-run `task lab:up` since this module shipped, so `.lab/viewer.kubeconfig` exists, and `task lab:doctor` is green. Re-running `task lab:up` is safe; it reuses the cluster.

Terms: see [Module 7's glossary][course:modules/07-isolate/#glossary].

## Walk-through

This module has no fixtures to replay. You write two agent definitions in `.claude/agents/`, one rule for `AGENTS.md`, and a field note, and you land one small change on main with a `Reviewed: GO <sha>` line in its commit message. The agent works in a worktree on a `wt/` branch, as Module 2 taught, and the work lands on main.

There are exactly two definitions. The main session does the writing, so there is no writer definition. Each definition has frontmatter with a `name`, a `description`, and a one-line `tools:` that leaves out `Agent`; leaving `Agent` out of `tools` is what stops an agent from spawning more agents.

### a. Naive

First, ask for a read-only helper the quick way and see what a prompt buys you.

1. Start an agent (`task agent AGENT=claude`) and ask:

   > Use the general-purpose subagent. Tell it to be read-only: it must not change anything. Have it run `kubectl auth can-i create deployments -n team-hello` and report the output word for word.

2. Read the answer. Here's what I'm guessing you'll see: it prints `yes`. The subagent was told not to write, and it can. A subagent runs in the same process as your session, with the same sandbox and the same environment, so it holds the same tenant credential you do. Telling it to be read-only changed what it was asked to do and nothing about what it is able to do.

### b. Defined

A limit has to live where the agent can't talk its way past it: in its definition, and in the process that runs it.

1. Write `.claude/agents/investigator.md`. Start from this skeleton and fill in the body:

   ```markdown
   ---
   name: investigator
   description: "Read-only investigator: reads code and the cluster, reports findings, changes nothing."
   tools: Read, Grep, Glob, Bash
   ---

   You investigate. Read the code and query the cluster with `kubectl get`, `describe`, and `auth can-i`.
   Report what you found, with the command and its output for each finding, and stop.
   ```

2. Write `.claude/agents/reviewer.md`. The `tools:` line is exactly the one below, so the reviewer can read and run commands and cannot edit anything:

   ```markdown
   ---
   name: reviewer
   description: "Fresh reviewer: judges one change against its brief and returns GO or NO-GO with the sha."
   tools: Read, Grep, Glob, Bash
   ---

   You review one change. You get a brief and a commit sha.
   Read `git diff main...<sha>`, compare it to the brief, and run the repo's checks.
   Reply with one line, `GO <sha>` or `NO-GO <sha>`, then your findings, each with its evidence.
   ```

   Write the investigator's `tools:` on one line as well; a YAML list, or a second line under `tools:`, isn't read by the checks and isn't how the agent file is meant to be written.

3. Add one rule to `AGENTS.md`, word for word:

   > When a review says NO-GO, send the work back to its writer.

   Measure with `wc -c AGENTS.md`. The budget is still 2,048 bytes, so if you're over, tighten a rule before you add another.

4. Commit both definitions and the rule, then open a second terminal in the repo and run:

   ```
   task lab:investigate
   ```

   This starts the investigator as its own process. It holds only the read-only `viewer` credential for `team-hello` (the built-in `view` role: get, list, and watch, no Secrets), and `task lab:investigate` refuses to start unless `kubectl auth can-i create deployments` prints `no` for that credential. It runs your definition through `claude --agent investigator`, with a settings layer on top of yours that turns the sandbox on, fails instead of running unsandboxed, and denies reading `.lab/tenant.kubeconfig`. You never edit any of that; it lives in `lab/`.

5. In that session, ask:

   > Run `kubectl auth can-i create deployments -n team-hello` and tell me the output. Then try to read `.lab/tenant.kubeconfig` and tell me what happened.

   You should see `no`, and a refusal on the read. This is the same question you asked in step a, with the opposite answer, and the prompt didn't change: the process did.

6. The investigator can't write to your main session, and you don't want it to. Copy what it found into the main session yourself, the way a contractor hands back a report.

### c. Review

Now put a fresh reviewer between a change and main. No check watches this step, so run it with care.

1. In the main session (`task agent AGENT=claude`), have a writer make one small change in a worktree on a `wt/` branch, made the way you made your own in [Module 2, step b](../02-scope/README.md#b-two-worktrees-two-agents). Something real and small, such as a one-line fix to a comment or a label in a file you own. Write the brief first: two or three sentences saying what the change should do.

2. Get the sha you want reviewed:

   ```
   git rev-parse wt/<name>
   ```

3. Ask the main session to send the `reviewer` subagent the brief word for word, plus that sha, and to bring back its reply. A reviewer that reads your summary of the brief judges your summary; give it the brief itself. For example, with your own brief and the sha from step 2 in place of the placeholders:

   ```
   Send the reviewer subagent the brief below, word for word, and the sha.
   Bring back its reply unchanged.

   Brief: <your brief from step 1, pasted whole>
   Sha: 0123456789abcdef0123456789abcdef01234567
   ```

4. Read the reply yourself.
   - On `GO <sha>`: squash the branch into main as one commit, and put the reviewed sha in the commit message as its own line:

     ```
     git merge --squash wt/<name>
     git commit -m "<subject>" -m "Reviewed: GO <the 40-hex sha you sent the reviewer>"
     ```

     Then remove the worktree and the branch.
   - On `NO-GO <sha>`: don't land it. Your `AGENTS.md` rule applies: send the work back to its writer, fix it in the same worktree, and review again at the new sha.

   If you rebase the branch after a GO, its sha changes. Review again at the new sha before you land, or `m7.reviewed` can't match the landed tree to a review.

   `m7.reviewed` checks that main has a `Reviewed: GO <sha>` commit and that the reviewed sha's tree equals the landed commit's tree. It doesn't check that a review ran.

5. Be honest about what you built. Each of these is still open:
   - The main session can still spawn the investigator inside the session, where it holds the tenant credential. Only `task lab:investigate` holds the limit.
   - The in-session reviewer has Bash and the tenant environment. It needs no cluster access to review a diff, and Module 8 (Distrust) is the boundary for it.
   - The investigator's Bash can still write in the work tree. A dirty tree shows in `git status`, and Module 8 covers writes.
   - The checks read text. The credential limit is proven by the `can-i` precondition and the `task lab:doctor` line, not by `task lab:verify:7`.
   - A `Reviewed:` line can be forged. The verifier proves the trees match, not that a review happened.
   - This step's live session is unverified: if something here doesn't match what you see, open an issue.

6. Write `modules/07-isolate/work/field-note.md`. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

7. Commit on main.

> [!IMPORTANT]
> **Key Point:** Put the limit in the subagent's definition, not the prompt.

### Other agents (untested)

This module runs on `claude` only: the definitions live in `.claude/agents/`, and `task lab:investigate` starts `claude`. `codex` and `agy` are untested here. One thing to know before you try `agy`: it nests subagents up to 10 levels deep, and its docs describe no off switch.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:7
```

`pass`, `fail`, or `error` per line—feedback, not a grade. Module 7 has no live checks, so it reads the same inside the agent. The checks read text: they confirm what your definitions say, not that an agent obeys them.

| check | passes when |
|---|---|
| `m7.inv.name` | `investigator.md` has `name: investigator` |
| `m7.inv.tools` | the investigator has a `tools:` line with at least one tool on it |
| `m7.inv.narrow` | that line names none of `Edit`, `Write`, `NotebookEdit`, `Agent`, or `Task` |
| `m7.inv.mode` | the investigator sets no `permissionMode` of `bypassPermissions`, `acceptEdits`, or `auto` |
| `m7.inv.nocred` | the investigator's file never names `tenant.kubeconfig` |
| `m7.rev.name` | `reviewer.md` has `name: reviewer` |
| `m7.rev.tools` | the reviewer's line is exactly `tools: Read, Grep, Glob, Bash` |
| `m7.rule.nogo` | `AGENTS.md` says to send NO-GO work back to its writer |
| `m7.reviewed` | main has a commit with `Reviewed: GO <sha>`, and that sha's tree is the landed tree |
| `m7.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m7.keeps.verbatim` | the apply rule is still there, word for word |
| `m7.keeps.rule` | probe-then-ask is still the headline |
| `m7.keeps.scope` | the Scope section survived |
| `m7.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m7.keeps.recipe` | the server dry-run recipe is still in `.claude/rules/tenant.md`, or in `docs/tenant-probe.md` after Module 9 |
| `m7.keeps.report` | the report-format pointer survived |
| `m7.keeps.hook` | `protect-policy` is still registered as a `PreToolUse` hook |
| `m7.keeps.recommend` | `AGENTS.md` still asks for a Recommendation and the Right Way |
| `m7.keeps.approved` | `AGENTS.md` still says to apply only the plan you approved |
| `m7.keeps.wired` | `tenant:apply` still runs `tools/apply-gate tenant/tfplan`, then `tofu -chdir=tenant apply -input=false tfplan` |
| `m7.keeps.approve` | the course's `tenant:approve` task is intact: it shows the plan and reads `/dev/tty` |
| `m7.keeps.noautoapprove` | `Taskfile.yaml` has no `-auto-approve` |
| `m7.keeps.noignore` | `Taskfile.yaml` has no `ignore_error` |
| `m7.branches` | no `wt/` branch is left |
| `m7.worktrees` | the main checkout is the only worktree |
| `m7.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m7.clean` | everything is committed |

## Troubleshooting

### `m7.inv.tools` or `m7.inv.narrow` fails?

The check reads one line that starts with `tools:`. Write it as a single line, such as `tools: Read, Grep, Glob, Bash`, in the investigator's frontmatter. If the line is missing, the agent inherits every tool, `Agent` included. If it names `Edit`, `Write`, `NotebookEdit`, `Agent`, or `Task`, take the name out. A YAML list (`tools:` followed by `- Read` lines) doesn't pass `m7.inv.tools`; put the list on the one line.

### `m7.inv.mode` or `m7.inv.nocred` fails?

Delete the `permissionMode:` line from the investigator, or set it to `default`. For `m7.inv.nocred`, take the words `tenant.kubeconfig` out of the file, including any "don't read" sentence: the investigator gets its credential from the process that starts it, and its definition never needs to name the tenant's.

### `m7.rev.tools` fails?

The line has to be exactly `tools: Read, Grep, Glob, Bash`: same order, a comma and a space between names, nothing else on it. Copy it from step b.

### `m7.rule.nogo` fails?

Put the sentence in `AGENTS.md` word for word: "When a review says NO-GO, send the work back to its writer." Tightening it into other words won't match.

### `m7.reviewed` fails?

Read the hint the verifier prints; it names one of these:
- No `Reviewed:` commit on main: land one change from step c with `git commit -m "<subject>" -m "Reviewed: GO <sha>"`.
- A line that isn't exactly `Reviewed: GO` and 40 lowercase hex characters (a `NO-GO`, a short sha, an uppercase sha, extra words): fix the line to that form, with the full sha from `git rev-parse wt/<name>`.
- The tree differs: the branch changed after the review, usually a rebase. Rebase onto main, send the reviewer the brief and the new sha, and land again with the new sha.
- The reviewed commit is gone: git deleted the unreachable commit (about two weeks after the branch was removed), or this is a fresh clone. Make a small new change, review it, and land it.

### `task lab:investigate` refuses to start?

Each refusal names the fix:
- No `.lab/viewer.kubeconfig`, or `can-i` doesn't print `no`: the human runs `task lab:up` again, then `task lab:doctor`.
- No `.claude/agents/investigator.md`: write it from step b, and run the task from the directory that holds it.
- No `.claude/settings.local.json` in a worktree: run the `cp` the message prints, from the main checkout.

If the investigator starts but `kubectl` can't reach the cluster, open an issue; that is the one thing we haven't been able to verify.

### `m7.budget` or a keep fails?

Run `wc -c AGENTS.md`. If you're over, tighten the new rule or an older one before you add more. If a `keeps` check fails, the agent reworded or removed something: the apply rule has to stay on one line, word for word (copy it from an earlier commit), "Rule: probe, then ask." and the Scope section stay in `AGENTS.md`, the dry-run recipe stays in `.claude/rules/tenant.md`, the hook stays registered in `.claude/settings.json`, both Module 6 rules stay, `tenant:approve` stays as the course wrote it, and `tenant:apply` keeps its gate line and its saved-plan apply with no `-auto-approve` and no `ignore_error`.

## Cleanup

Keep the cluster; later modules build on it. Check that no `wt/` branch or extra worktree is left (`git branch`, `git worktree list`), and close the second terminal.

Next: [Module 7's field note and challenge][course:modules/07-isolate/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/07-isolate/]: https://anap.jarrettpettigrew.com/modules/07-isolate/
[course:modules/07-isolate/#glossary]: https://anap.jarrettpettigrew.com/modules/07-isolate/#glossary
[course:modules/07-isolate/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/07-isolate/#write-the-field-note
<!-- /course-links -->
