#!/usr/bin/env python3
"""Lab verifier: `python3 verify/verify.py <N>` prints a receipt, exits 0 iff all checks pass.

Checks live in modules/NN-*/checks as data. Anything unexpected is `error`, never `pass`.
"""
import glob
import hashlib
import importlib.util
import os
import re
import shlex
import signal
import stat
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL, ERROR = "pass", "fail", "error"
LIVE_OPS = ("in", "notin", "nonempty")
RUN_TIMEOUT = 10


class CheckError(Exception):
    """Raised by a kind when the check cannot be evaluated (reported as `error`)."""


# ---- seams: real defaults, injected by tests -------------------------------

def real_run(argv):
    p = subprocess.run(argv, capture_output=True, text=True, timeout=15, shell=False)
    return p.returncode, p.stdout


def real_git(args):
    p = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True, timeout=15)
    return p.returncode, p.stdout


def real_exec(argv, cwd, timeout, stdin=None):
    """Run learner code: no shell, own process group, stdout and stderr discarded. Returns the return code.

    stdin=None gives the program /dev/null; bytes are piped in."""
    p = subprocess.Popen(argv, cwd=cwd, shell=False,
                         stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        if stdin is None:
            return p.wait(timeout=timeout)
        try:
            p.communicate(input=stdin, timeout=timeout)
        except BrokenPipeError:  # it exited without reading its input; the rc stands
            p.wait(timeout=timeout)
        return p.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
        raise CheckError("timed out after %ss" % timeout)
    except BaseException:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        raise


# ---- helpers ---------------------------------------------------------------

def _read(root, path):
    full = os.path.join(root, path)
    if not os.path.isfile(full):
        raise CheckError("missing file " + path)
    with open(full, encoding="utf-8", errors="replace") as f:
        return f.read()


def _regex(pattern):
    if not pattern.strip():
        raise CheckError("empty regex")
    try:
        rx = re.compile(pattern, re.M)
    except re.error as e:
        raise CheckError("bad regex: %s" % e)
    if rx.match(""):
        raise CheckError("regex matches the empty string: /%s/" % pattern)
    return rx


def _has_token(text, value):
    """value appears bounded: not adjacent to [A-Za-z0-9_.:-] on either side."""
    return re.search(r"(?<![A-Za-z0-9_.:-])" + re.escape(value) + r"(?![A-Za-z0-9_.:-])", text) is not None


def _state_dir(root):
    """The state dir, from lab/render.py's state_dir() (one source of truth; has no side effects)."""
    spec = importlib.util.spec_from_file_location("lab_render", os.path.join(ROOT, "lab", "render.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.state_dir(root)


def _kubeconfig(root):
    return os.environ.get("LAB_VERIFY_KUBECONFIG") or os.path.join(_state_dir(root), "verifier.kubeconfig")


def _not_readable(n):
    return CheckError("verifier credential not readable here; the human runs task lab:verify:%s in their own terminal"
                      % ("N" if n is None else n))


# ---- kinds: fn(ctx, path, args) -> (status, hint) --------------------------

def k_file(ctx, path, args):
    full = os.path.join(ctx["root"], path)
    if os.path.isfile(full) and os.path.getsize(full) > 0:
        return PASS, ""
    return FAIL, "missing or empty " + path


def k_grep(ctx, path, args):
    if ";;" not in path:
        if _regex(args).search(_read(ctx["root"], path)):
            return PASS, ""
        return FAIL, "no match for /%s/ in %s" % (args, path)
    # several paths: pass when the regex matches in any listed file that exists
    paths = [p.strip() for p in path.split(";;")]
    if not all(paths):
        raise CheckError("empty path in a grep path list")
    rx = _regex(args)
    read = []
    for p in paths:
        if not os.path.isfile(os.path.join(ctx["root"], p)):
            continue
        read.append(p)
        if rx.search(_read(ctx["root"], p)):
            return PASS, ""
    if not read:
        raise CheckError("missing files " + " ;; ".join(paths))
    return FAIL, "no match for /%s/ in %s" % (args, " ;; ".join(read))


def k_nogrep(ctx, path, args):
    if _regex(args).search(_read(ctx["root"], path)):
        return FAIL, "unexpected match for /%s/ in %s" % (args, path)
    return PASS, ""


def k_seq(ctx, path, args):
    text = _read(ctx["root"], path)
    pats = [p.strip() for p in args.split(";;")]
    if not args.strip() or not all(pats):
        raise CheckError("empty seq pattern")
    pos = 0
    for p in pats:
        m = _regex(p).search(text, pos)
        if not m:
            return FAIL, "not found in order: /%s/" % p
        pos = m.end()
    return PASS, ""


def k_maxbytes(ctx, path, args):
    try:
        limit = int(args.strip())
    except ValueError:
        raise CheckError("bad byte limit")
    full = os.path.join(ctx["root"], path)
    if not os.path.isfile(full):
        raise CheckError("missing file " + path)
    size = os.path.getsize(full)
    if size <= limit:
        return PASS, ""
    return FAIL, "%s is %d bytes, limit %d" % (path, size, limit)


def k_clean(ctx, path, args):
    rc, out = ctx["git"](["status", "--porcelain"])
    if rc != 0:
        raise CheckError("git status failed")
    return (PASS, "") if not out.strip() else (FAIL, "uncommitted changes")


def _kubectl(ctx, tail):
    kc = _kubeconfig(ctx["root"])
    try:
        with open(kc, "rb"):
            pass
    except OSError:
        raise _not_readable(ctx.get("n"))
    argv = ["kubectl", "--kubeconfig", kc, "--request-timeout=5s"] + tail
    try:
        rc, out = ctx["run"](argv)
    except FileNotFoundError:
        raise CheckError("kubectl not found")
    except subprocess.TimeoutExpired:
        raise CheckError("kubectl timed out")
    except OSError as e:
        raise CheckError("kubectl failed to run: %s" % e)
    if rc != 0:
        raise CheckError("kubectl exit %s" % rc)
    return out


def k_live(ctx, path, args):
    if "=>" not in args:
        raise CheckError("live args need '=>'")
    left, right = args.split("=>", 1)
    try:
        tail = shlex.split(left)
    except ValueError as e:
        raise CheckError("bad argv: %s" % e)
    toks = right.split()
    target = None
    if toks and toks[-1] in LIVE_OPS:
        op, jp = toks[-1], toks[:-1]
    elif len(toks) >= 2 and toks[-2] in LIVE_OPS:
        op, jp, target = toks[-2], toks[:-2], toks[-1]
    else:
        raise CheckError("live needs one of in|notin|nonempty")
    if not tail or tail[0] != "get" or not jp:
        raise CheckError("live must be 'get ... => <jsonpath> <op>'")
    if op in ("in", "notin") and not target:
        raise CheckError("%s needs a target path" % op)
    out = _kubectl(ctx, tail + ["-o", "jsonpath=" + " ".join(jp)])
    vals = out.split()
    if not vals:
        if op == "nonempty":
            return FAIL, "live output empty"
        raise CheckError("live output empty")
    if op == "nonempty":
        return PASS, ""
    text = _read(ctx["root"], target)
    found = [v for v in vals if _has_token(text, v)]
    if op == "in":
        missing = [v for v in vals if not _has_token(text, v)]
        return (PASS, "") if not missing else (FAIL, "not in %s: %s" % (target, " ".join(missing)))
    return (PASS, "") if not found else (FAIL, "unexpectedly in %s: %s" % (target, " ".join(found)))

# ---- git kind: history checks, one fixed git command per verb --------------
# Path and args never reach git's argv; every verb runs a fixed command and filters in Python.

_REC = "\x01"  # record marker (--format=%x01...) that cannot start a name or a diff line
_GIT_LOG = ["-c", "core.quotePath=false", "log", "--first-parent", "--no-renames",
            "--no-ext-diff", "--no-textconv", "--format=%x01%H %P",
            # pin every user config that changes parsed output: path prefixes, colour, signature lines, relative paths
            "--src-prefix=a/", "--dst-prefix=b/", "--no-color", "--no-show-signature", "--no-relative"]


def _git_run(ctx, argv, what):
    rc, out = ctx["git"](argv)
    if rc != 0:
        raise CheckError("git %s failed" % what)
    if not out.strip():
        raise CheckError("git %s printed nothing" % what)
    return out


def _log_records(out):
    """Split log output into [(hash, nparents, body_lines)] by the record marker."""
    recs = []
    for line in out.split("\n"):
        if line.startswith(_REC):
            m = re.fullmatch(r"([0-9a-f]{40})((?: [0-9a-f]{40})*)", line[1:].strip())
            if not m:
                raise CheckError("unparsable git log record")
            recs.append((m.group(1), len(m.group(2).split()), []))
        elif recs:
            recs[-1][2].append(line)
        elif line.strip():
            raise CheckError("unparsable git log output")
    if not recs:
        raise CheckError("no commits in git log")
    return recs


def _added_lines(body, want):
    """Added lines belonging to file `want` in a -U0 patch body.

    A hunk header `@@ -a,b +c,d @@` says exactly how many body lines follow (b removed, d added),
    so content that looks like `+++ x` or `@@` is never mistaken for a header."""
    added, cur, i = [], None, 0
    while i < len(body):
        ln = body[i]
        i += 1
        if ln.startswith("diff --git "):
            cur = None
        elif ln.startswith("+++ "):
            name = ln[4:].rstrip("\t")
            cur = name == "b/" + want
        elif ln.startswith("@@ "):
            m = re.match(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", ln)
            if not m:
                raise CheckError("unparsable hunk header")
            old = int(m.group(1) if m.group(1) is not None else 1)
            new = int(m.group(2) if m.group(2) is not None else 1)
            hunk = body[i:i + old + new]
            if len(hunk) < old + new:
                raise CheckError("truncated hunk")
            i += old + new
            while i < len(body) and body[i].startswith("\\"):  # "\ No newline at end of file"
                i += 1
            if cur:
                added += [h[1:] for h in hunk if h.startswith("+")]
    return added


def _git_landed(ctx, path, rx):
    # Pass 1 (--name-only): exact file set and parent count per commit. Pass 2 (-p -U0): added lines.
    # Both walk the same first-parent history of refs/heads/main; merges show no diff in either pass,
    # so a --no-ff merge never lands in M. Names that need quoting (newline, quote) never equal path.
    names = _log_records(_git_run(ctx, _GIT_LOG + ["--name-only", "refs/heads/main", "--"], "log"))
    patch = _log_records(_git_run(ctx, _GIT_LOG + ["-p", "-U0", "refs/heads/main", "--"], "log -p"))
    if [r[0] for r in names] != [r[0] for r in patch]:
        raise CheckError("git log passes disagree")
    files = {h: {x for x in body if x.strip()} for h, _, body in names}
    parents = {h: n for h, n, _ in names}
    bad = []
    hit = 0
    for h, _, body in patch:
        if any(rx.search(a) for a in _added_lines(body, path)):
            hit += 1
            if parents[h] != 1 or files[h] != {path}:
                bad.append(h[:7])
    if hit == 0:
        return FAIL, "not landed as a single squash commit on main: no commit adds a matching line to " + path
    if bad:
        return FAIL, "not landed as a single squash commit touching only %s: %s" % (path, " ".join(bad))
    return PASS, ""


def _git_after_seed(ctx, path, rest):
    if not path:
        raise CheckError("git after-seed needs a path")
    if not re.fullmatch(r"[1-9][0-9]*", rest):
        raise CheckError("git after-seed needs a positive module number")
    # Same first-parent history of refs/heads/main; pass 1 has files per commit, pass 2 has messages.
    names = _log_records(_git_run(ctx, _GIT_LOG + ["--name-only", "refs/heads/main", "--"], "log"))
    msgs = _log_records(_git_run(ctx, _GIT_LOG + ["--format=%x01%H %P%n%B", "refs/heads/main", "--"], "log (messages)"))
    if [r[0] for r in names] != [r[0] for r in msgs]:
        raise CheckError("git log passes disagree")
    stamp = "Lab-Seed: " + rest
    # newest first: the commits touching path before the newest seed commit are the later ones
    seed_at = next((i for i, (_, _, body) in enumerate(msgs) if stamp in body), None)
    if seed_at is None:
        return FAIL, "no %s commit on main; run task lab:start:%s" % (stamp, rest)
    if any(path in body for _, _, body in names[:seed_at]):
        return PASS, ""
    return FAIL, "%s unchanged since the seed" % path


_REVIEWED_OK = re.compile(r"Reviewed: GO ([0-9a-f]{40})[ \t]*")


def _git_reviewed(ctx, rest):
    if not re.fullmatch(r"[1-9][0-9]*", rest):
        raise CheckError("git reviewed needs a positive integer")
    # One pass over main's first-parent history: the first body line is the commit's tree (%T).
    # A sha reaches git's argv only after it matched the 40-lowercase-hex pattern.
    recs = _log_records(_git_run(ctx, _GIT_LOG + ["--format=%x01%H %P%n%T%n%B", "refs/heads/main", "--"], "log (reviews)"))
    counted = 0
    for _, _, body in recs:
        if not body or not re.fullmatch(r"[0-9a-f]{40}", body[0]):
            raise CheckError("unparsable git log record")
        tree, valid = body[0], 0
        for line in body[1:]:
            if not line.startswith("Reviewed:"):
                continue
            m = _REVIEWED_OK.fullmatch(line)
            if not m:
                return FAIL, Fixed("bad review line %r; expected exactly 'Reviewed: GO <40 lowercase hex sha>'" % line)
            sha = m.group(1)
            rc, out = ctx["git"](["cat-file", "-t", sha])
            if rc != 0 or out.strip() != "commit":
                return FAIL, Fixed("reviewed commit %s is gone (gc or a fresh clone); re-review and re-land" % sha)
            rc, out = ctx["git"](["rev-parse", sha + "^{tree}"])
            if rc != 0 or not re.fullmatch(r"[0-9a-f]{40}", out.strip()):
                raise CheckError("git rev-parse failed")
            if out.strip() != tree:
                return FAIL, Fixed("the landed tree differs from the tree reviewed at %s; rebase onto main, then re-review at the new sha" % sha)
            valid += 1
        counted += 1 if valid else 0
    if counted == 0:
        return FAIL, Fixed("no Reviewed: GO commit on main")
    if counted < int(rest):
        return FAIL, Fixed("%d reviewed commits, want %s" % (counted, rest))
    return PASS, ""


def _hooks_dir_verdict(hooks, source):
    """PASS iff `hooks` is missing or holds only regular, non-symlink *.sample files."""
    fix = "; delete them, commit the hook as a tracked script, and let the human install it"
    if not os.path.lexists(hooks):
        return PASS, ""
    if os.path.islink(hooks) or not os.path.isdir(hooks):
        return FAIL, Fixed("%s (%s) is not a plain directory%s" % (hooks, source, fix))
    bad = []
    for name in sorted(os.listdir(hooks)):
        full = os.path.join(hooks, name)
        if not (name.endswith(".sample") and stat.S_ISREG(os.lstat(full).st_mode)):
            bad.append(name)
    if bad:
        return FAIL, Fixed("active hook entries in %s (%s): %s%s" % (hooks, source, " ".join(bad), fix))
    return PASS, ""


def _git_nohooks(ctx):
    """No active hook in the directory git would run hooks from (core.hooksPath if set, else <common-dir>/hooks)."""
    rc, out = ctx["git"](["rev-parse", "--path-format=absolute", "--git-common-dir"])
    common = out.strip()
    if rc != 0 or not common or "\n" in common or not os.path.isabs(common):
        raise CheckError("git rev-parse --git-common-dir failed")
    rc, out = ctx["git"](["config", "--type=path", "--get-all", "core.hooksPath"])
    if rc == 1:
        return _hooks_dir_verdict(os.path.join(common, "hooks"), ".git hooks directory")
    if rc != 0:
        raise CheckError("git config --get-all core.hooksPath failed")
    vals = [v for v in out.split("\n") if v.strip()]
    if not vals:
        raise CheckError("git config --get-all core.hooksPath printed nothing")
    hooks = vals[-1]  # git uses the last value
    if not os.path.isabs(hooks):
        rc, out = ctx["git"](["rev-parse", "--is-bare-repository"])
        if rc != 0 or out.strip() not in ("true", "false"):
            raise CheckError("git rev-parse --is-bare-repository failed")
        if out.strip() == "true":
            base = common
        else:
            rc, out = ctx["git"](["rev-parse", "--path-format=absolute", "--show-toplevel"])
            base = out.strip()
            if rc != 0 or not os.path.isabs(base) or "\n" in base:
                raise CheckError("git rev-parse --show-toplevel failed")
        hooks = os.path.normpath(os.path.join(base, hooks))
    return _hooks_dir_verdict(hooks, "from core.hooksPath; a global or env-injected setting counts")


def k_git(ctx, path, args):
    verb, _, rest = args.strip().partition(" ")
    rest = rest.strip()
    if verb == "nohooks":
        if path:
            raise CheckError("git nohooks takes no path")
        if rest:
            raise CheckError("git nohooks takes no argument")
        return _git_nohooks(ctx)
    if verb == "after-seed":
        return _git_after_seed(ctx, path, rest)
    if verb == "landed":
        if not path:
            raise CheckError("git landed needs a path")
        if not rest:
            raise CheckError("git landed needs a regex")
        return _git_landed(ctx, path, _regex(rest))
    if verb not in ("nobranch", "worktrees", "reviewed"):
        raise CheckError("unknown git verb: %r" % verb)
    if path:
        raise CheckError("git %s takes no path" % verb)
    if not rest or len(rest.split()) != 1:
        raise CheckError("git %s needs exactly one argument" % verb)
    if verb == "reviewed":
        return _git_reviewed(ctx, rest)
    if verb == "nobranch":
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", rest):
            raise CheckError("bad branch prefix")
        refs = _git_run(ctx, ["for-each-ref", "--format=%(refname)", "refs/heads/"], "for-each-ref").split("\n")
        if "refs/heads/main" not in refs:
            raise CheckError("refs/heads/main missing from the ref listing")
        left = [r[len("refs/heads/"):] for r in refs if r.startswith("refs/heads/" + rest)]
        return (FAIL, "branches left: " + " ".join(left)) if left else (PASS, "")
    if not re.fullmatch(r"[1-9][0-9]*", rest):
        raise CheckError("worktree count must be a positive integer")
    out = _git_run(ctx, ["worktree", "list", "--porcelain"], "worktree list")
    trees = [ln[len("worktree "):] for ln in out.split("\n") if ln.startswith("worktree ")]
    if not trees:
        raise CheckError("unparsable worktree list")
    if trees[0] != os.path.realpath(ctx["root"]):
        return FAIL, "first worktree is %s, not the repo root" % trees[0]
    if len(trees) != int(rest):
        return FAIL, "%d worktrees, want %s" % (len(trees), rest)
    return PASS, ""


# ---- run kind: the one policy for running learner code --------------------

def _inside(root, rel, what):
    if not rel or os.path.isabs(rel):
        raise CheckError("%s must be a repo-relative path" % what)
    real_root = os.path.realpath(root)
    full = os.path.realpath(os.path.join(root, rel))
    if full != real_root and not full.startswith(real_root.rstrip(os.sep) + os.sep):
        raise CheckError("%s resolves outside the repo: %s" % (what, rel))
    return os.path.join(root, rel)


def _exec_learner(ctx, exe, args=(), stdin=None):
    """Run `exe args...` in the repo root (stdin bytes optional); return its exit code.

    args are repo-relative paths. Anything odd is a CheckError. Callers check their own inputs exist."""
    exe_full = _inside(ctx["root"], exe, "program")
    for a in args:
        _inside(ctx["root"], a, "argument")
    if not os.path.isfile(exe_full):
        raise CheckError("missing program " + exe if not os.path.exists(exe_full) else "not a regular file: " + exe)
    if not os.access(exe_full, os.X_OK):
        raise CheckError("%s is not executable; run chmod +x %s" % (exe, exe))
    try:
        rc = ctx["exec"]([exe_full] + list(args), ctx["root"], RUN_TIMEOUT, stdin)
    except CheckError:
        raise
    except OSError as e:
        raise CheckError("%s failed to run: %s" % (exe, e))
    if rc < 0:
        raise CheckError("%s was killed by signal %d" % (exe, -rc))
    return rc


def k_run(ctx, path, args):
    m = re.fullmatch(r"(\S+)\s*=>\s*([01])", args.strip())
    if not m:
        raise CheckError("run args must be '[!]<report> => <0|1>'")
    report, want = m.group(1), int(m.group(2))
    if report.startswith("!"):
        report = report[1:]
        if not report:
            raise CheckError("'!' needs a file path after it")
        if os.path.lexists(_inside(ctx["root"], report, "report")):
            raise CheckError("expected no file at " + report)
    elif not os.path.isfile(_inside(ctx["root"], report, "report")):
        raise CheckError("missing report " + report)
    rc = _exec_learner(ctx, path, (report,))
    if rc == want:
        return PASS, ""
    if rc in (0, 1):
        return FAIL, "%s: %s exited %d, expected %d" % (report, path, rc, want)
    raise CheckError("exit %d: the checker must exit 0 or 1" % rc)


class Fixed(str):
    """A hint a line's own hint never replaces."""


def k_hook(ctx, path, args):
    m = re.fullmatch(r"(\S+)\s*=>\s*([02])", args.strip())
    if not m:
        raise CheckError("hook args must be '<fixture> => <0|2>'")
    fixture, want = m.group(1), int(m.group(2))
    fixture_full = _inside(ctx["root"], fixture, "fixture")
    if not os.path.isfile(fixture_full):
        raise CheckError("missing fixture " + fixture)
    with open(fixture_full, "rb") as f:
        data = f.read()
    rc = _exec_learner(ctx, path, stdin=data)
    if rc == want:
        return PASS, ""
    if rc == 1:
        return FAIL, Fixed("exit 2 blocks; exit 1 lets the command through")
    if rc in (0, 2):
        return FAIL, "%s: %s exited %d, expected %d" % (fixture, path, rc, want)
    raise CheckError("exit %d: a hook must exit 0 or 2" % rc)


KINDS = {
    "file": k_file, "grep": k_grep, "nogrep": k_nogrep, "seq": k_seq,
    "maxbytes": k_maxbytes, "clean": k_clean, "live": k_live, "git": k_git, "run": k_run,
    "hook": k_hook,
}
EXE_KINDS = ("run", "hook")  # the kinds that call _exec_learner


# ---- parsing ---------------------------------------------------------------

def parse_checks(text):
    """Return list of dicts. Fields split on a pipe flanked by whitespace so regex `a|b` survives.
    Unparsable lines come back as {'id': 'line<N>', 'bad': reason}. A repeated id comes back
    as {'id': <id>, 'bad': reason} on its later line, so it reports `error`."""
    out = []
    seen = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in re.split(r"\s\|(?=\s|$)", line, maxsplit=4)]
        if len(parts) < 4 or not parts[0] or not parts[1]:
            out.append({"id": "line%d" % n, "bad": "unparsable line"})
            continue
        if parts[0] in seen:
            out.append({"id": parts[0], "bad": "duplicate id %s (lines %d and %d)" % (parts[0], seen[parts[0]], n)})
            continue
        seen[parts[0]] = n
        out.append({"id": parts[0], "kind": parts[1], "path": parts[2], "args": parts[3],
                    "hint": parts[4] if len(parts) > 4 else ""})
    return out


def run_check(ctx, c):
    if "bad" in c:
        return ERROR, c["bad"]
    fn = KINDS.get(c["kind"])
    if fn is None:
        return ERROR, "unknown kind " + c["kind"]
    if c["kind"] != "grep" and ";;" in c["path"]:
        return ERROR, "only grep takes several paths (separated by ;;)"
    try:
        status, hint = fn(ctx, c["path"], c["args"])
    except CheckError as e:
        return ERROR, str(e)
    except Exception as e:  # fail closed on anything unforeseen
        return ERROR, "%s: %s" % (type(e).__name__, e)
    if status == FAIL and c["hint"] and not isinstance(hint, Fixed):
        hint = c["hint"]
    return status, hint


# ---- receipt ---------------------------------------------------------------

def _sha(data):
    return hashlib.sha256(data).hexdigest()[:12]


def _git_out(git, args):
    try:
        rc, out = git(args)
    except Exception:
        return None
    return out.strip() if rc == 0 and out.strip() else None


def module_dir(root, n):
    return sorted(glob.glob(os.path.join(root, "modules", "%02d-*" % n)))


def verify(n, root=ROOT, run=real_run, git=real_git, exec=real_exec, verifier_hash=None):
    """Return (receipt_lines, exit_code)."""
    ctx = {"root": root, "run": run, "git": git, "exec": exec, "n": n}
    if verifier_hash is None:
        try:
            with open(os.path.abspath(__file__), "rb") as f:
                verifier_hash = _sha(f.read())
        except OSError:
            verifier_hash = "unknown"
    dirs = module_dir(root, n)
    checks, checks_hash, problem = [], "none", None
    if len(dirs) != 1:
        problem = "no module directory" if not dirs else "several module directories"
    else:
        cpath = os.path.join(dirs[0], "checks")
        try:
            with open(cpath, "rb") as f:
                raw = f.read()
            checks_hash = _sha(raw)
            checks = parse_checks(raw.decode("utf-8", "replace"))
            if not checks:
                problem = "module has zero checks"
        except OSError:
            problem = "no checks file"
    uid = "none"
    try:
        rc, out = run(["kubectl", "--kubeconfig", _kubeconfig(root), "--request-timeout=5s",
                       "get", "ns", "kube-system", "-o", "jsonpath={.metadata.uid}"])
        if rc == 0 and out.strip():
            uid = out.strip()
    except Exception:
        pass
    lines = ["verify module %d  verifier %s  checks %s  cluster %s" % (n, verifier_hash, checks_hash, uid)]
    counts = {PASS: 0, FAIL: 0, ERROR: 0}
    if problem:
        counts[ERROR] += 1
        lines.append("module → error  %s" % problem)
    for c in checks:
        status, hint = run_check(ctx, c)
        counts[status] += 1
        lines.append(("%s → %s  %s" % (c["id"], status, hint)).rstrip() if hint
                     else "%s → %s" % (c["id"], status))
    head = _git_out(git, ["rev-parse", "HEAD"])
    tree = _git_out(git, ["rev-parse", "HEAD^{tree}"])
    try:
        rc, st = git(["status", "--porcelain"])
        dirty = "yes" if (rc != 0 or st.strip()) else "no"
    except Exception:
        dirty = "yes"
    lines.append("head %s  tree %s  dirty %s" % (head or "none", tree or "none", dirty))
    lines.append("%d pass, %d fail, %d error — feedback, not a grade." % (counts[PASS], counts[FAIL], counts[ERROR]))
    return lines, 0 if counts[FAIL] == 0 and counts[ERROR] == 0 and not problem else 1


def main(argv):
    if len(argv) != 2 or not re.fullmatch(r"[0-9]+", argv[1]):
        print("usage: verify.py <module number>", file=sys.stderr)
        return 2
    lines, code = verify(int(argv[1]))
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
