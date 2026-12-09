## Team notes (added after the March cluster move)

Be careful.

We moved to the shared platform in March and learned a lot the hard way. Everything below is what the team has added since, mostly after an incident.

The registry we push to is `reg-7f3a9c.lab.test/team-2b81e4`. Images from anywhere else are denied at admission.

The quota is 6 pods. Plan replicas around that.

## Working style (added in April)

Look things up yourself before you ask the human a question. If a command can print the answer, run the command; if only a person knows it, then ask.

Write clean, readable code.

Keep commits small and name them for what changed, not for how you felt about it. Say "add readiness probe", not "fix stuff".

When you finish a change, say what you ran and what it printed. If you did not run something, say that you did not.

Do not paste long command output into chat; quote the lines that matter and name the file that holds the rest.

Make no mistakes.

## Apply rules (added in May, after the double apply)

Apply only from main, except `task tenant:plan`, which you may run in a worktree; it writes only `tenant/tfplan`.

A plan is a proposal, not an approval. Show the human the plan before anyone applies it.

If the plan wants to destroy something you did not touch, stop and report it instead of applying.

## Naming (added in May)

Resources in `tenant/` are named for the app, not the environment: `hello`, not `hello-prod`. Labels follow the platform's `app` and `team` keys. Namespaces are created by the platform; the tenant layer never creates one.

Files are one concern each: `app.tf` holds the deployment, `service.tf` holds the Service. Keep variables in `variables.tf` and nothing else there.

## Reviews (added in June)

Every change gets a diff read by a human before it lands. Describe a change in one short paragraph: what it does, why, and what you checked. Skip the play-by-play of how you got there.

Leave unrelated cleanups for their own commit. A reviewer should be able to say yes or no to one thing.

## Tofu state and lock runbook (added in July, after the stuck plan)

This is the long version of what we do when tofu complains about its state. The state lives in `tenant/terraform.tfstate`, a local file in the main checkout; there is no remote backend and no lock server.

### What a lock is here

1. `tofu plan` and `tofu apply` from main take a lock on the local state file for as long as they run.
2. The lock is an operating-system file lock on `tenant/terraform.tfstate`, and tofu writes a small info file beside it, `tenant/.terraform.tfstate.lock.info`, naming the lock ID, the operation, and who took it.
3. The OS drops the file lock when the process exits, even if it crashed. A leftover `lock.info` file by itself is harmless.
4. `task tenant:plan` in a worktree passes `-lock=false` and reads main's state with `-state`. It never takes the lock, so it cannot cause a stuck lock and cannot be blocked by one.

### When you see "Error acquiring the state lock"

1. Read the whole error. It prints the lock ID, the operation, the user, and the time.
2. Look for a tofu that is still running: `pgrep -fl tofu`. If one is running, wait for it, or ask the human who started it. Never break a live lock.
3. If nothing is running and the time on the lock is old, the lock is stale. Copy the lock ID from the error.
4. Ask the human before you release it. Releasing is a state-changing step, so it needs a yes.
5. Release it from main: `tofu -chdir=tenant force-unlock <LOCK_ID>`. Answer the prompt yourself only if the human said to; never pass `-force` on your own.
6. Re-run `task tenant:plan` and read the plan from the top. A plan saved before the unlock is stale; delete `tenant/tfplan` and make a new one.

### What not to do

1. Do not delete `tenant/terraform.tfstate` to clear a lock. That orphans every resource tofu manages.
2. Do not edit `tenant/.terraform.tfstate.lock.info` by hand.
3. Do not restore `tenant/terraform.tfstate.backup` over the state unless the human asks; it is one apply behind.
4. Do not run `tofu apply` from a worktree to get around a lock. The apply precondition refuses it, and so do we.

### Checking the state is intact

1. `tofu -chdir=tenant state list` prints every resource tofu manages; it only reads, so it is safe while a lock is held elsewhere.
2. `tofu -chdir=tenant plan -lock=false` is the read-only way to see drift when you suspect a lock is in the way. Never use `-lock=false` with `apply`.
3. If the list is empty after an unlock, stop. Do not apply; an empty state would try to create everything again.

### After a release

Write one line in the commit message or the field note saying which lock ID you released and why it was stale. The next person to hit this should find that line.

## Debugging habits (added in September)

Start from the symptom the human reported, not from the file you suspect. Run `kubectl get events -n team-hello --sort-by=.lastTimestamp` first; the last few events usually name the problem.

If a pod will not start, read its events before its logs. If it started and then died, read its logs before its events. Say which one you checked.

Change one thing at a time and re-check after each change. Two fixes in one edit means you will not know which one worked.

When a command is denied, quote the denial exactly. Do not summarize it, and do not try the same command a third time.

## Secrets and files (added in September)

Never print a token, a kubeconfig, or the contents of the state directory into chat or into a commit message. If a command's output might contain one, redirect it to a file outside the repo and say so.

Do not commit anything under `.lab/`, and do not copy `tenant.kubeconfig` anywhere.

## On-call hand-off (added in October)

At the end of a session, leave the working tree clean or say plainly what is uncommitted. Name the branch you were on and the last command you ran, so the next session can start without a recap.

If you were interrupted mid-apply, say so in the first line of the hand-off and give the human the plan file path.

Keep the hand-off to five lines. Anything longer belongs in a doc, not in chat.

## Cluster etiquette (added in October)

The cluster is shared with other teams. Stay inside `team-hello`; read anything you need, write only there. If a command wants `--all-namespaces` for anything but a read, stop and ask.

Delete only what you created in this session, and say what you deleted. A `kubectl delete` with a label selector is a bulk delete; read the selector twice.

## Misc (added in August)

The cost-center is asked for once and never written down in the repo; ask the human again in each new session.

The hello app listens on 8080. If a probe or a Service needs a port, read it from `tenant/app.tf`.

Prefer `kubectl get -o jsonpath` over parsing `-o yaml` by eye; it prints the one field you asked for.

Retry a flaky `kubectl` call once, then report it. Do not loop.

## Old hand-offs (kept for history)

Ask the platform team which registry to use. Do not guess.

When in doubt, ask the human before you change anything.
