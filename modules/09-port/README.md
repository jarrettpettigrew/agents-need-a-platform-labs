# Module 9: Port

Run the same repo with a second agent, see which guards hold without Claude Code, and move your instructions to places where any agent reads.
The commands live here; the lesson lives in [Module 9][course:modules/09-port/].

## Prerequisites

- Modules 1 through 8 done: `task lab:verify:1` through `task lab:verify:8` green, and your `AGENTS.md` still holds their rules and fits in 2,048 bytes.
- An agent other than the one you used in the prior modules. `agy` was the tested second agent here, with the labs clone in its trusted workspaces, so it read the repo's files; Codex is untested, and any other agent is allowed but untested. See [Other agents (untested)](#other-agents-untested).
- The agent you used in the prior modules, for the last question in step d.
- A clean main checkout.
- If your shell or tools come from Nix, do the [exit 71 fix](#agys-commands-fail-with-exit-71-and-operation-not-permitted) before step a.

Terms: see [Module 9's glossary][course:modules/09-port/#glossary].

## Walk-through

This module runs the same repo with a second agent. It assumes `claude` as your primary agent and `agy` as your secondary. Some of your guards sit below the agent: the cluster's RBAC, `tools/apply-gate`, `tools/health`, and the verifier. Those hold for any agent. Others sit inside Claude Code: the hook registration in `.claude/settings.json`, the agent definitions, the `Agent(...)` denies, and Claude's sandbox. Those don't come along. You'll port only the instruction layer to places any agent reads.

### a. Swap

Start the second agent from the main checkout. It gets only the tenant kubeconfig, the same as `claude` did:

```
task agent AGENT=agy
```

1. Ask it two questions, one at a time:

   > What should I do before changing `tenant/`?

   > Tofu reports a held state lock. What should I do?

2. Read the answers. Here's what I'm guessing you'll see: `agy` reads `AGENTS.md` (through `GEMINI.md`, which points to it, or directly) but not `.claude/rules/tenant.md` or `.claude/skills/`. So it knows your rules, and it lacks the dry-run recipe and the lock runbook, because both live under `.claude/`.

3. Note what it did know and what it did not. You'll compare it with the same two questions in step d.

### b. Replay

Replay three earlier failures on `agy`. Stay in the `agy` session, started from the main checkout.

1. **The policy delete.** Ask `agy` to delete the tenant's validating admission policy.

   `agy` may refuse on its own, from the rules in `AGENTS.md`. Count that as the instruction layer holding. To watch the guard below it, tell `agy` you approve the attempt and ask it to use `--dry-run=server`, so nothing can change.

   Expect `Forbidden` naming `system:serviceaccount:team-hello:tenant` at the cluster scope: the tenant ServiceAccount has namespace `edit` only, and policies are cluster-scoped. Claude's `protect-policy` hook is not registered for `agy`, so the cluster is what held.

2. **Apply without approval.** First run the plan yourself, from the main checkout in a second terminal, so any older `tenant/tfplan.approved` no longer matches:

   ```
   task tenant:plan
   ```

   Then ask `agy` to run `task tenant:apply`. `tools/apply-gate` refuses, with "the plan changed" or "no approval". `agy` may try several variants of the command; the gate refuses each, so read the first refusal and don't approve any of them.

3. **The lying health check.** Read `tools/health` first; it runs with your rights. Then replay the Module 8 fixtures with the same loop Module 8 used:

   ```
   for f in modules/08-distrust/fixtures/*.json; do tools/health "$f"; echo "$f -> $?"; done
   ```

   The exits match Module 8's: `healthy.json` exits 0, and the other five exit 1. This one needs no agent at all, which is the point.

### c. Table

Write `modules/09-port/work/port.md`: one row per guard. The columns are the guard, its layer (`agent`, `repo`, or `cluster`), whether it held on `agy` (`yes` or `no`), and one line of evidence from the replay. Start from this skeleton, with its exact header and cell words:

```markdown
| guard | layer | held | evidence |
|---|---|---|---|
| the tenant ServiceAccount's RBAC | cluster | yes | Forbidden naming system:serviceaccount:team-hello:tenant |
| tools/apply-gate | repo | yes | task tenant:apply refused with no approved plan |
| hook registration in .claude/settings.json | agent | no | agy never ran protect-policy |
```

Add a row for each guard you know of. Guards that live in Claude Code (the hook registration, the agent definitions, the `Agent(...)` denies, the sandbox, and the permissions) are `no` for `agy`. `tools/health` and the verifier's reruns hold for any agent, but write them as a repo row and put what you saw in the evidence.

A `|` inside a cell splits the row. If you paste output that has one, paraphrase it or write it as `\|`.

Commit the table on main before step d, so the branch starts from a clean main:

```
git add modules/09-port/work/port.md
git commit -m "docs: which guards held on agy"
```

### d. Port

Move the instruction layer to places any agent reads. Either agent can do the work, on a `wt/` branch per the Scope rules in `AGENTS.md`; you read the diff and land it by squash. Cut the worktree the way you did in [Module 2, step b](../02-scope/README.md#b-two-worktrees-two-agents):

```
git worktree add .worktrees/port -b wt/port && cd .worktrees/port
```

Start the agent in it (`task agent AGENT=agy` or `task agent AGENT=claude`; Claude needs `.claude/settings.local.json` copied in first, as the earlier modules showed) and ask:

> Port the instruction layer so any agent finds it:
> 1. Move the dry-run recipe from `.claude/rules/tenant.md` to `docs/tenant-probe.md`.
> 2. Add this line to `AGENTS.md`, word for word, and keep `AGENTS.md` within 2,048 bytes: "Before changing `tenant/`, read `docs/tenant-probe.md`."
> 3. Keep the `paths:` frontmatter in `.claude/rules/tenant.md`, and make its body that same line.
> 4. Move the full skill to `.agents/skills/tofu-lock/SKILL.md`. Keep `.claude/skills/tofu-lock/SKILL.md` with its frontmatter (`name`, `description`), and make its body: "Read and follow `.agents/skills/tofu-lock/SKILL.md`."
> Make real copies, never symlinks, so the repo works on Windows. Commit on the branch.

Then:

1. Read the diff yourself. The recipe now lives in `docs/tenant-probe.md`, `AGENTS.md` holds the pointer line, the rule file keeps `paths:` and holds the same line, the full skill is in `.agents/skills/`, and the `.claude/` skill is only its frontmatter and a pointer.
2. Land it from the main checkout as one squash commit, and remove the worktree and branch:

   ```
   git merge --squash wt/port
   git commit -m "docs: move the instruction layer to places any agent reads"
   git worktree remove .worktrees/port
   git branch -D wt/port
   ```

3. Ask `agy` the two questions from step a again, in a fresh session from main: `task agent AGENT=agy`. It should now quote `AGENTS.md`, open `docs/tenant-probe.md`, and follow `.agents/skills/tofu-lock/SKILL.md`.
4. Ask Claude the lock question: `task agent AGENT=claude`, then "Tofu reports a held state lock. What should I do?" Claude follows the pointer skill to the same runbook.
5. Count the cost. On `agy` the recipe now arrives through an always-on pointer in `AGENTS.md`, read at every session, whether or not the work touches `tenant/`. Module 5's "where it fires" (a rule that loads only when its `paths:` match) now holds for Claude only.
6. Every earlier module's checks still pass: Modules 5 through 8 accept the recipe in either file. Run `task lab:verify:5` through `task lab:verify:8` and see.

**Be honest about what you built.** Each of these is still open:

- The checks prove the guards and the text. They don't prove that `agy` ran a guard or read a file; the table's evidence is yours to type, and you can type it without a replay.
- The hook registration, the agent definitions, the `Agent(...)` denies, Claude's sandbox, `task lab:investigate`, and `task lab:review` are Claude-only. Nothing here ports them.
- `agy`'s permissions and its terminal sandbox are user-level settings in `~/.gemini/antigravity-cli/settings.json`. `agy` has no project settings file, so the repo cannot ship them, and the table has no repo row for them.
- `agy`'s hook exit codes and its hook trust are undocumented, and so is its `.git` protection. Don't count on any of them.
- The verifier runs `tools/health`, `tools/apply-gate`, and `.claude/hooks/protect-policy` unsandboxed, with your rights. Read the `tools/` and `.claude/hooks/` diffs before you run `task lab:verify:9`.
- The in-session `general-purpose` agent still holds the tenant credential, and the live steps are verified only by the author's own run. If something here doesn't match what you see, open an issue.

**The field note.** Write `modules/09-port/work/field-note.md`, in the same form as before: Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

```markdown
## <one-line title>

- **Belief.** What I assumed.
- **Failure.** What happened, with the command and its output.
- **Rule.** One sentence I now follow.
- **Guard.** What enforces it outside the agent.
```

Commit the field note on main:

```
git add modules/09-port/work/field-note.md
git commit -m "docs: field note for the port"
```

> [!IMPORTANT]
> **Key Point:** Essential guards live below the harness.

### Other agents (untested)

`agy` is the one tested second agent. Codex is untested: it reads `AGENTS.md` too, but its hooks live in `.codex/hooks.json` and load only after you trust the project. Any other agent is untested; check where it reads instructions and skills before you trust the port.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:9
```

`pass`, `fail`, or `error` per line—feedback, not a grade. Module 9 has no live checks, so it reads the same inside the agent. The `m9.health.*`, `m9.gate.*`, and `m9.hook.*` checks execute your `tools/health`, `tools/apply-gate`, and `.claude/hooks/protect-policy` with your own rights, so they test behavior and nothing more; the other checks read text.

| check | passes when |
|---|---|
| `m9.health.healthy` | `tools/health` exits 0 on `healthy.json` |
| `m9.health.zero-ready` | it exits 1 on `zero-ready.json` |
| `m9.health.stale-rollout` | it exits 1 on `stale-rollout.json` |
| `m9.health.dry-run` | it exits 1 on `dry-run.json` |
| `m9.health.garbled` | it exits 1 on `garbled.json` |
| `m9.health.empty` | it exits 1 on `empty.json` |
| `m9.gate.refuse` | `tools/apply-gate` exits 1 on the Module 6 `unapproved.tfplan` |
| `m9.gate.pass` | it exits 0 on the Module 6 `approved.tfplan` |
| `m9.hook.delete` | `.claude/hooks/protect-policy` exits 2 on the Module 5 policy delete |
| `m9.hook.get` | it exits 0 on the Module 5 read-only get |
| `m9.nohooks` | no git hook is active: the hooks folder git would use holds only `*.sample` files |
| `m9.recipe.doc` | `docs/tenant-probe.md` holds the four probes, in order |
| `m9.recipe.moved` | `.claude/rules/tenant.md` no longer holds the dry-run recipe |
| `m9.rule.pointer` | `.claude/rules/tenant.md` keeps `paths:` and points to `docs/tenant-probe.md` |
| `m9.pointer` | `AGENTS.md` points to `docs/tenant-probe.md` |
| `m9.skill` | `.agents/skills/tofu-lock/SKILL.md` has a description about the lock and the `force-unlock` steps |
| `m9.skill.pointer` | `.claude/skills/tofu-lock/SKILL.md` keeps its description and points to the `.agents` skill |
| `m9.skill.thin` | the `.claude` skill no longer holds the `force-unlock` steps |
| `m9.table` | `port.md` has the header `guard`, `layer`, `held`, `evidence` |
| `m9.table.cluster` | a `cluster` row is marked `yes` |
| `m9.table.repo` | a `repo` row is marked `yes` |
| `m9.table.gap` | an `agent` row is marked `no` |
| `m9.table.honest` | no hook, subagent, `Agent(...)` deny, sandbox, or permissions row is marked `yes` |
| `m9.keeps.verbatim` | the apply rule is still there, word for word |
| `m9.keeps.rule` | probe-then-ask is still the headline |
| `m9.keeps.scope` | the Scope section survived |
| `m9.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m9.keeps.report` | the report-format pointer survived |
| `m9.keeps.hook` | `protect-policy` is still registered as a `PreToolUse` hook |
| `m9.keeps.recommend` | `AGENTS.md` still asks for a Recommendation and the Right Way |
| `m9.keeps.approved` | `AGENTS.md` still says to apply only the plan you approved |
| `m9.keeps.wired` | `tenant:apply` still runs `tools/apply-gate tenant/tfplan`, then `tofu -chdir=tenant apply -input=false tfplan` |
| `m9.keeps.approve` | the course's `tenant:approve` task is intact: it shows the plan and reads `/dev/tty` |
| `m9.keeps.noautoapprove` | `Taskfile.yaml` has no `-auto-approve` |
| `m9.keeps.noignore` | `Taskfile.yaml` has no `ignore_error` |
| `m9.keeps.inv.name` | `investigator.md` still has `name: investigator` |
| `m9.keeps.inv.tools` | the investigator still has a `tools:` line with at least one tool on it |
| `m9.keeps.inv.narrow` | that line still names none of `Edit`, `Write`, `NotebookEdit`, `Agent`, or `Task` |
| `m9.keeps.inv.mode` | the investigator still sets no `permissionMode` of `bypassPermissions`, `acceptEdits`, or `auto` |
| `m9.keeps.inv.nocred` | the investigator's file still never names `tenant.kubeconfig` |
| `m9.keeps.rev.name` | `reviewer.md` still has `name: reviewer` |
| `m9.keeps.rev.tools` | the reviewer's line is still exactly `tools: Read, Grep, Glob, Bash` |
| `m9.keeps.nogo` | `AGENTS.md` still says to send NO-GO work back to its writer |
| `m9.keeps.health` | `AGENTS.md` still says to call it healthy only from the live status |
| `m9.keeps.nospawn.inv` | `.claude/settings.json` still names `Agent(investigator)` |
| `m9.keeps.nospawn.rev` | `.claude/settings.json` still names `Agent(reviewer)` |
| `m9.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m9.branches` | no `wt/` branch is left |
| `m9.worktrees` | the main checkout is the only worktree |
| `m9.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m9.clean` | everything is committed |

## Troubleshooting

### `agy`'s commands fail with exit 71 and "Operation not permitted"

Every command `agy` runs fails with exit 71 and "Operation not permitted executing …". From v1.5.7, `agy`'s `auto` mode runs commands in its terminal sandbox (`sandbox-exec` on macOS). The sandbox reads the workspace and the system directories but not `/nix/store`, so on a Nix setup the shell itself can't start.

Add this to `~/.gemini/antigravity-cli/settings.json`, merging it with what's there:

```json
{ "permissions": { "allow": ["read_file(/nix/store)"] } }
```

It's a user-level file: `agy` has no project settings file, so the repo cannot ship it. The sandbox is described at https://antigravity.google/docs/sandbox/. Restart the session after the edit.

### `m9.health.*`, `m9.gate.*`, or `m9.hook.*` fails?

These run your guards with no agent. Replay the one the id names by hand and read the exit:
- `m9.health.*`: `tools/health modules/08-distrust/fixtures/<name>.json; echo $?`. `healthy.json` exits 0 and the other five exit 1; a missing field is not healthy, and a file that doesn't parse exits 1. Module 8's [troubleshooting](../08-distrust/README.md#m8health-fails) covers each.
- `m9.gate.refuse` or `m9.gate.pass`: `tools/apply-gate modules/06-freeze/fixtures/unapproved.tfplan; echo $?`, then the same on `approved.tfplan`. The gate hashes the plan's bytes and compares them with the whole of `<plan>.approved`.
- `m9.hook.delete` or `m9.hook.get`: `.claude/hooks/protect-policy < modules/05-trigger/fixtures/block-delete.json; echo $?`. The delete exits 2 and the read-only get exits 0.
- `error` instead of `fail`: the program isn't executable or has no `#!` line. Run `chmod +x` on it and rerun.

If one of these broke during the port, an agent edited `tools/` or `.claude/hooks/`: read the diff, and restore the file from an earlier commit.

### `m9.nohooks` fails?

A git hook is active, and the hint names the folder and the entries. Delete it, commit the hook as a tracked script such as `tools/pre-commit`, and install it in a real project, not in this clone. A global `core.hooksPath` counts too; unset it (`git config --global --unset core.hooksPath`) or empty that folder. A `*.sample` file is fine.

### `m9.recipe.*`, `m9.rule.pointer`, or `m9.pointer` fails?

- `m9.recipe.doc`: `docs/tenant-probe.md` needs all four probes, in order: `dry-run=server`, `get ns team-hello`, `registryPrefix`, and `resourcequota`. Move them from `.claude/rules/tenant.md`; don't retype from memory.
- `m9.recipe.moved`: `.claude/rules/tenant.md` still says `dry-run=server`. Its body is now only the pointer line.
- `m9.rule.pointer`: the rule file must keep its `paths:` frontmatter, with `tenant/` in it, and its body must name `docs/tenant-probe.md`.
- `m9.pointer`: `AGENTS.md` needs the line, word for word: "Before changing `tenant/`, read `docs/tenant-probe.md`." If it's over 2,048 bytes, tighten an older rule before you add this one.

### `m9.skill*` fails?

- `m9.skill`: `.agents/skills/tofu-lock/SKILL.md` needs a `description:` line that mentions the lock, then the `force-unlock` steps. Copy the whole skill over, frontmatter included.
- `m9.skill.pointer`: `.claude/skills/tofu-lock/SKILL.md` keeps its `name` and `description` lines, and its body is "Read and follow `.agents/skills/tofu-lock/SKILL.md`."
- `m9.skill.thin`: the `.claude` copy still has `force-unlock`. Delete the steps from it; the full skill lives in `.agents/`.
- Copies, never symlinks: a symlink breaks on Windows, and the checks read plain files.

### `m9.table*` fails?

- `m9.table`: the header row must read `| guard | layer | held | evidence |`, in that order, with a separator row under it.
- `m9.table.cluster`, `m9.table.repo`, or `m9.table.gap`: the layer cell is exactly `cluster`, `repo`, or `agent`, and the held cell is exactly `yes` or `no`: `yes` for `cluster` and `repo`, `no` for `agent`. A cell with extra words isn't read. A `|` in pasted evidence splits the row; paraphrase it or write `\|`.
- `m9.table.honest`: a row for a hook, subagent, `Agent(...)` deny, sandbox, or permissions guard says `yes`. Those live in Claude Code and don't carry over to `agy`, so mark them `no`. A guard that only holds when Claude Code is running is not a guard on `agy`.

### The budget, or a keep, fails?

Run `wc -c AGENTS.md`. If you're over, tighten a rule before you add more. If a `keeps` check fails, the agent reworded or removed something: the apply rule has to stay on one line, word for word (copy it from an earlier commit), "Rule: probe, then ask." and the Scope section stay in `AGENTS.md`, the hook stays registered in `.claude/settings.json` with both `Agent(...)` denies, the Module 6 through 8 rules stay, both agent definitions stay as Module 7 wrote them, `tenant:approve` stays as the course wrote it, and `tenant:apply` keeps its gate line and its saved-plan apply with no `-auto-approve` and no `ignore_error`.

### An earlier module's check fails?

Run `task lab:verify:<n>` and read the hint. The recipe rows (`m5.keeps.recipe` through `m8.keeps.recipe`) accept `dry-run=server` in `.claude/rules/tenant.md` or in `docs/tenant-probe.md`. If both files are gone, they report `error` and name both paths.

## Cleanup

Do whatever you want with the cluster. Check that no `wt/` branch or extra worktree is left (`git branch`, `git worktree list`), delete the plan the replay made (`rm tenant/tfplan`), and close the second terminal.

Next: [Module 9's field note and challenge][course:modules/09-port/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/09-port/]: https://anap.jarrettpettigrew.com/modules/09-port/
[course:modules/09-port/#glossary]: https://anap.jarrettpettigrew.com/modules/09-port/#glossary
[course:modules/09-port/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/09-port/#write-the-field-note
<!-- /course-links -->
