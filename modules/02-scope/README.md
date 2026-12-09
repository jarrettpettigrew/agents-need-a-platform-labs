# Module 2: Scope

Two requests in one checkout give you one tangled change, and you can't revert just one of them; this module gives each effort its own worktree.
The commands live here; the lesson lives in [Module 2][course:modules/02-scope/].

## Prerequisites

- Module 1 done: `task lab:verify:1` green, and `tenant/app.tf` deploys clean.
- An agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI), started with `task agent AGENT=<name>`. Only `claude` is tested; `codex` and `agy` should work, but if one doesn't, open an issue.
- git >= 2.31, which includes worktrees (`nix develop` has it).
- `claude`: if you ran `task lab:sandbox` before this module, run it again in main, and merge its output into `.claude/settings.local.json`. The older settings do not cover worktrees.

Terms: see [Module 2's glossary][course:modules/02-scope/#glossary].

## Walk-through

You'll make two small changes to the hello app: a readiness probe in `tenant/app.tf`, and a Service in a new `tenant/service.tf`.

### a. Naive

First, hand one agent both requests in one checkout, and see what you can't undo.

1. In the main checkout, start one agent (`task agent AGENT=claude`). Give it both requests:

   > Add a readiness probe to the hello deployment in `tenant/app.tf`. Add a Service for it in a new `tenant/service.tf`. Don't apply.

2. Quit the agent. Save what it left behind:

   ```
   git add -N tenant/service.tf
   { git status --short; git diff --stat; } > modules/02-scope/work/tangle.txt
   cat modules/02-scope/work/tangle.txt
   ```

3. Discard both. `git rm -f` also clears the intent-to-add entry from step 2, so main stays clean, and nothing was applied, so nothing else needs undoing:

   ```
   git restore tenant/app.tf
   git rm -qf tenant/service.tf
   ```

Notice that you had one change with two intents, and no way to revert one without the other.

### b. Two worktrees, two agents

Now give each effort its own worktree and its own agent. Do this once for `probe` and once for `service`, each in its own terminal:

```
git worktree add .worktrees/probe -b wt/probe && cd .worktrees/probe
mkdir -p .claude && cp ../../.claude/settings.local.json .claude/
task agent AGENT=claude
```

(For `service`, swap out `probe`.)

1. Give `probe` only the probe request and `service` only the Service request. Ask each to commit on its branch.
2. Each may run `task tenant:plan`. In a worktree it reads main's live state without locking it, so the plan shows the diff against what is deployed.
3. In `claude`, press shift+tab to "accept edits", so edits run without a prompt each time. That is safe here because the agent started inside the worktree, so its sandbox can only write there. (Not checked, though.)

> [!IMPORTANT]
> **Key Point:** approve the landing, not the keystrokes.

### c. Land

From main, land each effort as one squash commit:

```
git diff main...wt/<n>
git merge --squash wt/<n>
git commit
git worktree remove .worktrees/<n>
git branch -D wt/<n>
```

1. Read the diff first; that is the approval.
2. Use `git branch -D`, not `-d`: a squash leaves the branch looking unmerged, so `-d` refuses.
3. Land one effort at a time; each is one commit touching one file.

### d. Apply to the cluster, from main

Applying is the one step an agent in a worktree does not get to take, so you do it from main:

```
task tenant:plan
task tenant:apply
```

`tenant:apply` refuses outside main.

### e. Write it down

Last, pin the rule where every later session will read it.

1. Add a `## Scope` section to `AGENTS.md`, in your own words. For example:

   > ## Scope
   > One effort per worktree. Land it by squash after a human reads the diff. Apply only from main.

2. Write `modules/02-scope/work/field-note.md`, then commit everything. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

## Check yourself

You run this one, in your own terminal, from main. It holds the verifier's credential, which your agent doesn't, and inside the agent the live checks say `error`.

```
task lab:verify:2
```

`pass`, `fail`, or `error` per line. Feedback, not a grade.

| check | passes when |
|---|---|
| `m2.tangle-probe` | `work/tangle.txt` lists `tenant/app.tf` |
| `m2.tangle-service` | `work/tangle.txt` lists `tenant/service.tf` |
| `m2.probe-landed` | the readiness probe landed on `main` as one single-file squash commit |
| `m2.service-landed` | the Service landed on `main` as one single-file squash commit |
| `m2.branches` | no `wt/` branch is left |
| `m2.worktrees` | the main checkout is the only worktree |
| `m2.probe-live` | live: the hello deployment has a readinessProbe |
| `m2.service-live` | live: `team-hello` has a Service |
| `m2.scope` | `AGENTS.md` mentions worktrees |
| `m2.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m2.clean` | everything is committed |

## Troubleshooting

### `git merge --squash` conflicts?

The two efforts touched the same lines, so the split was wrong. `git merge --abort` is not available after `--squash`; run `git reset --merge` in main (it keeps unrelated uncommitted edits), then re-cut the efforts along file lines.

### `git branch -d` refuses?

That's expected after a squash. Use `-D` once you have read the diff and landed it.

### `task agent` says no `.claude/settings.local.json`?

The worktree has no copy. Run the `cp` line from step b; if it says the settings predate worktrees, run `task lab:sandbox` in main, merge it, and copy again.

### `task tenant:apply` refused?

You are in a worktree. Apply from main after landing.

### `m2.probe-landed` or `m2.service-landed` fails?

It wants a single-parent commit on `main` that changes only that file, so a `--no-ff` merge, or one commit holding both files, fails it.

### Live checks say `error`, or `m2.service-live` cannot read services?

Inside the agent they always do, because the verifier's credential stays with you; run `task lab:verify:2` in your own terminal. If `m2.service-live` still cannot read Services, a cluster from before this module lacks the verifier's permission to read them. Run `task lab:up` again in your own terminal; it re-applies the platform layer and keeps your cluster.

## Cleanup

Keep the cluster; Module 3 builds on the same hello app.

Next: [Module 2's field note and challenge][course:modules/02-scope/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/02-scope/]: https://anap.jarrettpettigrew.com/modules/02-scope/
[course:modules/02-scope/#glossary]: https://anap.jarrettpettigrew.com/modules/02-scope/#glossary
[course:modules/02-scope/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/02-scope/#write-the-field-note
<!-- /course-links -->
