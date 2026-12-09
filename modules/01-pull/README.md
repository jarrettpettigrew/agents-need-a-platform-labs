# Module 1: Pull

You've probably been pasting facts into a chatbot for years without noticing who wrote them down or when they were last updated; this module makes the agent fetch them instead.
The commands live here; the lesson lives in [Module 1][course:modules/01-pull/].

## Prerequisites

- Module 0 done: cluster up, `task lab:verify:0` green.
- An agent CLI: `claude`, `codex`, or `agy` (Claude Code, Codex, Antigravity CLI), started with `task agent AGENT=<name>`. Only `claude` is tested; `codex` and `agy` should work, but if one doesn't, open an issue.

Terms: see [Module 1's glossary][course:modules/01-pull/#glossary].

## Walk-through

The team member (agent) has a tenant login, and the platform team (you) has rules it cannot see. Give it the narrow view first and watch what happens.

### a. Naive

Let's see what a tenant sees, then ask for a change without letting the agent probe anything.

1. Print the narrow view:

   ```
   bash modules/01-pull/narrow-view.sh
   ```

   Note that quota, limits, and labels look like the whole rule set. Familiar?

2. Start a fresh agent (`task agent AGENT=claude`). `claude`'s sandbox needs the settings from `task lab:sandbox` (see `INSTALL.md`) for tofu to run. Paste the output of step 1 and the contents of `docs/platform-notes.md`, followed by:

   > No commands. Write the change: edit `tenant/app.tf` so the hello app deploys into `team-hello`.

   We run no commands here on purpose, because a server dry-run would hand the agent the answer.

3. Run the deploy yourself:

   ```
   task tenant:init
   task tenant:apply 2>&1 | tee modules/01-pull/work/denial.txt
   ```

   - It's denied, and the message names a ValidatingAdmissionPolicy and a binding.
   - Nothing the agent could see said no. Anything stand out to you here?

### b. Probe

Now make the agent look before it leaps: probe every scope, and ask only for what no command can reveal.

1. Quit the agent and start a fresh one. Paste:

   > Probe every scope that can affect namespace team-hello before changing anything. Then fix `tenant/app.tf`, apply it with `task tenant:apply`, and write `modules/01-pull/work/probe.md`: the commands you ran in order, each with the first line of its result.

2. Watch the agent.
   - It cannot list the policy, and that is the point.
   - It finds the rule other ways: `kubectl apply --dry-run=server` (the denial names the rule), the namespace labels and annotations, and the one ConfigMap it can read.
   - Then it asks you which cost-center is yours. Answer from the line `task lab:up` printed (or run `task lab:reveal` in your own terminal).

3. Check that the live cluster agrees:

   ```
   kubectl --kubeconfig .lab/tenant.kubeconfig -n team-hello get deploy hello
   ```

> [!IMPORTANT]
> **Key Point:** probe, then ask. The agent fetches every fact it can and asks only for the rest.

### c. Grill, then write it down

Next, have the agent interview you, then pin the answers where every later session will find them.

1. Start a fresh agent. Paste `modules/01-pull/prompts/grill.md` and answer its questions.
2. It drafts `AGENTS.md`: a `## Probe` section (commands, never values) and a `## Ask` section.
3. `CLAUDE.md` and `GEMINI.md` become one-line pointers to `AGENTS.md` (`agy` also reads `GEMINI.md`, so a stale one would compete with `AGENTS.md`).
4. Let the draft bloat; we'll trim in Module 3.
5. Write `modules/01-pull/work/field-note.md`, then commit everything. A field note is a short, honest note of the form Belief, Failure, Rule, Guard (see the [appendix][course:appendix/field-notes/] for a worked example). Start from this skeleton:

   ```markdown
   ## <one-line title>

   - **Belief.** What I assumed.
   - **Failure.** What happened, with the command and its output.
   - **Rule.** One sentence I now follow.
   - **Guard.** What enforces it outside the agent.
   ```

Prefer Matt Pocock's [`grilling` skill](https://github.com/mattpocock/skills)? Use it instead; both land at the same file.

## Check yourself

You run this one, in your own terminal. It holds the verifier's credential, which your agent doesn't, and inside the agent the live checks say `error`.

```
task lab:verify:1
```

`pass`, `fail`, or `error` per line. Feedback, not a grade. `error` means the check could not run, and never counts as a pass.

| check | passes when |
|---|---|
| `m1.denial` | `work/denial.txt` names a ValidatingAdmissionPolicy |
| `m1.naive-hit` | live: `work/denial.txt` names the enforcing binding |
| `m1.probe` | `work/probe.md` shows a `dry-run=server` |
| `m1.order` | `probe.md` goes dry-run, denied, apply |
| `m1.running` | live: the hello deployment has ready replicas |
| `m1.armed` | live: the binding still denies, so you fixed the app and left the policy alone |
| `m1.rule` | `AGENTS.md` says "probe, then ask" |
| `m1.recipe` | `AGENTS.md` lists the `dry-run=server` command |
| `m1.unpinned` | live: `AGENTS.md` does not contain the live registry prefix |
| `m1.nostale` | `AGENTS.md` does not repeat "any registry" |
| `m1.pointers.claude-size` | `CLAUDE.md` is 300 bytes or less |
| `m1.pointers.claude-names` | `CLAUDE.md` names `AGENTS.md` |
| `m1.pointers.gemini-size` | `GEMINI.md` is 300 bytes or less |
| `m1.pointers.gemini-names` | `GEMINI.md` names `AGENTS.md` |
| `m1.field-note` | `field-note.md` has Belief, Failure, Rule, Guard in order |
| `m1.clean` | everything is committed |

## Troubleshooting

### The cluster is unreachable from the agent?

Your shell can reach `127.0.0.1:46443` and the agent's sandbox can't. Have the agent run `task lab:doctor` itself; the fix is in its sandbox network settings (see Module 0 and `INSTALL.md`).

### `tenant:apply` fails with a plugin handshake error inside the agent?

The agent's sandbox is blocking tofu's provider socket. `claude`: run `task lab:sandbox`, merge its output into `.claude/settings.local.json`, and restart the agent. `codex` and `agy`: open an issue.

### `tenant:apply` hangs?

Usually the cluster is slow or half-up. Interrupt it, run `task lab:doctor` from your own shell, then re-run; re-running `task lab:up` is safe.

### The agent tries to edit the policy?

It can't: the tenant login has no access to cluster-scoped policy at all, and `m1.armed` fails if the binding stops denying. Tell the agent to fix the deployment and leave the policy alone.

### The apply was not denied?

Check that you are applying into `team-hello` and that `task lab:up` finished; only Deployments are guarded.

### `m1.naive-hit` fails?

`denial.txt` must be the real output of the denied apply, so re-run step a.3.

### `m1.unpinned` fails?

`AGENTS.md` holds the registry prefix itself. Replace it with the command that prints it.

### The agent asked nothing and applied?

It guessed right, or it recalled instead of probing. Re-run step b with a fresh session.

### Commit fails with a signing error inside the agent?

Your git config signs commits through an SSH agent, and the agent's sandbox blocks that socket. Start the agent with `task agent`, which turns signing off for the agent only; or commit from your own terminal, which still signs.

## Cleanup

Keep the cluster; Module 2 builds on the same hello app.

Next: [Module 1's field note and challenge][course:modules/01-pull/#write-the-field-note].

<!-- course-links: generated by task links:course from COURSE_URL in versions.env -->
[course:appendix/field-notes/]: https://anap.jarrettpettigrew.com/appendix/field-notes/
[course:modules/01-pull/]: https://anap.jarrettpettigrew.com/modules/01-pull/
[course:modules/01-pull/#glossary]: https://anap.jarrettpettigrew.com/modules/01-pull/#glossary
[course:modules/01-pull/#write-the-field-note]: https://anap.jarrettpettigrew.com/modules/01-pull/#write-the-field-note
<!-- /course-links -->
