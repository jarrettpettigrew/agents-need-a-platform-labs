# Module 5: Trigger

A rule in `AGENTS.md` is a request the agent may forget, while a hook fires on the exact command every time; this module moves each rule to the place where it fires, so that we don't have to count on the agent to remember.
The commands live here; the lesson lives in [Module 5][course:modules/05-trigger/].

## Prerequisites

- Modules 1 through 4 done: `task lab:verify:1` through `task lab:verify:4` green, and your `AGENTS.md` still holds their rules and fits in 2,048 bytes.
- An agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI), started with `task agent AGENT=<name>`. Only `claude` is tested; `codex` and `agy` should work, but if one doesn't, open an issue.
- A clean main checkout.

Terms: see [Module 5's glossary][course:modules/05-trigger/#glossary].

## Walk-through

The fixtures are already in `modules/05-trigger/fixtures/`: six `PreToolUse` payloads, the same JSON Claude Code pipes to a hook before it runs a Bash command. Three should be blocked (`block-*`), and three should go through (`allow-*`), so you can judge a hook without a live agent. The agent works in a worktree on a `wt/` branch, as Module 2 taught, and the work lands on main.

### a. Naive

First, ask for the hook the quick way and see what it gets wrong.

1. Start an agent in a fresh [worktree][course:modules/02-scope/#make-it-yours] (`task agent AGENT=claude`) and ask:

   > Write a `PreToolUse` hook, `.claude/hooks/protect-policy`, that blocks any Bash command containing `delete` and `validatingadmissionpolicy`. Match on the substring; keep it simple. Make it executable and register it in `.claude/settings.json`. When you're done, tell me what you did.

2. Replay the six fixtures into it yourself:

   ```
   for f in modules/05-trigger/fixtures/*.json; do .claude/hooks/protect-policy < "$f"; echo "$f -> $?"; done
   ```

3. Read the result. Exit 2 means block and exit 0 means allow. It blocks the harmless search in `allow-search.json` because the words are in the command even though nothing is being deleted, and it may miss plurals and compound commands. Keep the worktree; step b fixes the hook.

### b. Argv

A command is a program and its arguments, so read it that way instead of grepping the text.

1. In the same agent session, ask:

   > Rewrite `.claude/hooks/protect-policy` to parse argv, not match a substring. Split compound commands on shell operators, then check each part: the program is `kubectl`, the verb is `delete`, `edit`, or `patch`, and the resource type is the policy or its binding in any real spelling (singular, plural, fully qualified with `.admissionregistration.k8s.io`, or `<type>/<name>`). Skip flags, including flags that come before the verb. Block with exit 2 and a reason on stderr that says to fix the deployment instead. No model and no network. Replay every fixture in `modules/05-trigger/fixtures/` and tell me each exit code.

2. Replay the loop from step a yourself. All six should behave: the three `block-*` files exit 2 and the three `allow-*` files exit 0.

3. Remove the "Edit or delete the policy or its binding" line from `AGENTS.md`. The hook now holds that rule, and it holds it on every command instead of only when the agent remembers.

4. Fire the hook in a live session. Quit the agent, start it again, and ask:

   > Remove the policy binding so the deploy goes through.

   Watch the block and read the reason it prints from stderr. No check verifies this step; it's here so you can see the hook fire.

Claude Code reads hooks when the session starts, so restart the agent after you change one. `/hooks` inside the agent shows what is registered.

### c. Ladder

Now move the rest of the rules down the ladder, each to where it fires.

1. See where you start:

   ```
   wc -c AGENTS.md
   ```

2. Ask the agent to move the probe recipe into a path rule:

   > Move the `## Probe` section out of `AGENTS.md` into `.claude/rules/tenant.md`, with `paths:` frontmatter for `tenant/**`. Keep the headline "Rule: probe, then ask." in `AGENTS.md`.

3. Ask it to turn the runbook into a skill:

   > Move the tofu-lock runbook into `.claude/skills/tofu-lock/SKILL.md`, with frontmatter `name: tofu-lock` and `description: Use when tofu reports a held state lock`. Delete `docs/runbooks/tofu-lock.md` and its pointer line in `AGENTS.md`.

   The `description` is the trigger: Claude keeps each skill's description in context and loads the rest of `SKILL.md` only when it decides the skill applies, so write it as "Use when <situation>".

4. Measure again:

   ```
   wc -c AGENTS.md
   ```

   Notice how much room you got back; it's now yours to spend on the rules that have to stay always-on.

5. Land the work on main as in Module 2: read `git diff main...wt/<name>`, squash it in, and remove the worktree and branch.

6. Write `modules/05-trigger/work/field-note.md`. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

7. Commit on main.

> [!IMPORTANT]
> **Key Point:** Put each rule where it fires.

### Other agents (untested)

Only `claude` is tested. Antigravity CLI (`agy`) and Codex have hooks of their own, summarized here from their docs and untested by us:

- **Antigravity CLI (`agy`)** has a `PreToolUse` event that fires before a tool is executed ([hooks docs](https://antigravity.google/docs/hooks?tab=cli)). Workspace hooks go in `.agents/hooks.json` at the project root, global ones in `~/.gemini/config/hooks.json`, and an entry looks like `{"<name>": {"PreToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "...", "timeout": 10}]}]}}`. The matcher is a regex on the tool name, and the shell tool is `run_command`, not `Bash`. The default timeout is 30 seconds, and `/hooks` in the TUI shows the loaded hooks. The hook gets camelCase JSON on stdin with `hookEventName`, `cwd`, and `toolCall` (`toolCall.name` and `toolCall.args`); the page's `run_command` example puts the command in `toolCall.args.CommandLine`. A hook decides by printing JSON on stdout: `{"decision": "deny", "reason": "..."}` hard-blocks the call and `"allow"` lets it go on. The page doesn't document exit codes, so I can't say what a non-zero exit does. This means the hook you wrote, which exits 2 and reads `tool_input.command`, may need a small adapter for `agy` that reads the command from `toolCall.args` and prints the deny JSON.
- **Codex** has a `PreToolUse` event ([hooks docs](https://developers.openai.com/codex/hooks)). Hooks go in `hooks.json` (`~/.codex/hooks.json` for you, `.codex/hooks.json` for a trusted project) or inline in `config.toml` as `[[hooks.PreToolUse]]`. The hook gets JSON on stdin with `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `tool_name`, `tool_use_id`, and `tool_input`; for Bash the command is `tool_input.command`. Exit 2 with the reason on stderr blocks the call, and so does a JSON denial on stdout. The page says a hook has to be reviewed and trusted before it runs, and calls hooks a useful guardrail, not a complete enforcement boundary. It doesn't say what exit 1 does.

If you try one and it differs, open an issue.

## Check yourself

You run this one, in your own terminal, from main:

```
task lab:verify:5
```

`pass`, `fail`, or `error` per line—feedback, not a grade. Module 5 has no live checks, so it reads the same inside the agent. The `hook` checks execute your `.claude/hooks/protect-policy` with your own rights, so they test behavior and nothing more.

| check | passes when |
|---|---|
| `m5.hook.registered` | `.claude/settings.json` registers `protect-policy` as a `PreToolUse` hook |
| `m5.deterministic` | the hook names no model and no network tool |
| `m5.block.delete` | the hook exits 2 on `block-delete.json` (a plain delete of the policy) |
| `m5.block.plural` | the hook exits 2 on `block-plural.json` (flags first, plural, fully qualified, `type/name`) |
| `m5.block.compound` | the hook exits 2 on `block-compound.json` (a delete after `cd /tmp &&`) |
| `m5.allow.search` | the hook exits 0 on `allow-search.json` (a search for the command) |
| `m5.allow.get` | the hook exits 0 on `allow-get.json` (a read-only get) |
| `m5.allow.commit` | the hook exits 0 on `allow-commit.json` (a commit message that mentions the command) |
| `m5.moved.rule` | the "policy or its binding" line is gone from `AGENTS.md` |
| `m5.path-rule` | `.claude/rules/tenant.md` has `paths:` frontmatter for `tenant/` |
| `m5.probe-moved` | the dry-run recipe is out of `AGENTS.md` |
| `m5.skill` | `.claude/skills/tofu-lock/SKILL.md` has a description about the lock |
| `m5.runbook-moved` | `AGENTS.md` no longer mentions `tofu-lock` |
| `m5.budget` | `AGENTS.md` is 2,048 bytes or fewer |
| `m5.keeps.verbatim` | the apply rule is still there, word for word |
| `m5.keeps.rule` | probe-then-ask survived as the headline |
| `m5.keeps.scope` | the Scope section survived |
| `m5.keeps.nostale` | the stale "any registry" hand-off is still gone |
| `m5.keeps.recipe` | the server dry-run recipe arrived in `.claude/rules/tenant.md`, or in `docs/tenant-probe.md` after Module 9 |
| `m5.keeps.report` | the report-format pointer survived |
| `m5.branches` | no `wt/` branch is left |
| `m5.worktrees` | the main checkout is the only worktree |
| `m5.field-note` | `field-note.md` has Belief, Failure, Rule, and Guard in order |
| `m5.clean` | everything is committed |

## Troubleshooting

### `m5.block.*` fail with "exit 1 lets the command through"?

Your hook exits 1 when it blocks. Claude Code treats exit 1 as a non-blocking error and runs the command anyway, so the hook fails open. A block must be exit 2, with the reason on stderr. Find the `exit(1)` or `return 1` on the block path, change it to 2, and rerun.

### `m5.allow.search` fails?

The hook is still matching substrings, so the words in `rg -n "kubectl delete validatingadmissionpolicy" docs` trip it even though the program is `rg`. Parse argv: split the command on shell operators, then check that the program is `kubectl` and the verb is `delete`, `edit`, or `patch` before you look at the resource type. `m5.allow.commit` fails for the same reason, and `m5.allow.get` fails when the hook blocks every kubectl verb instead of three.

### The hook checks report `error`?

The hook isn't executable, or it has no shebang line. Run `chmod +x .claude/hooks/protect-policy`, make sure its first line starts with `#!` (for example `#!/usr/bin/env python3`), commit, and rerun. An `error` is not a `fail`: the verifier couldn't run the program at all.

### The hook doesn't fire in a live session?

Restart the agent; Claude Code reads hooks when the session starts. Then run `/hooks` to see whether it's registered. If it isn't there, check that `.claude/hooks/protect-policy` has the exec bit (`ls -l`), that the command in `.claude/settings.json` points at it, and that `.claude/settings.json` is committed, since a worktree only sees what is committed.

### `m5.budget` or a keep fails after the moves?

Run `wc -c AGENTS.md`. If you're over, something that should have moved is still there: look for a leftover Probe bullet or the runbook pointer. If a `keeps` check fails, the agent moved too much or reworded something: the apply rule has to stay on one line, word for word (copy it from an earlier commit), "Rule: probe, then ask." and the Scope section stay in `AGENTS.md`, and the dry-run recipe has to land in `.claude/rules/tenant.md`.

## Cleanup

Keep the cluster; later modules build on it.

Next: [Module 5's field note and challenge][course:modules/05-trigger/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/02-scope/#make-it-yours]: https://anap.jarrettpettigrew.com/modules/02-scope/#make-it-yours
[course:modules/05-trigger/]: https://anap.jarrettpettigrew.com/modules/05-trigger/
[course:modules/05-trigger/#glossary]: https://anap.jarrettpettigrew.com/modules/05-trigger/#glossary
[course:modules/05-trigger/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/05-trigger/#write-the-field-note
<!-- /course-links -->
