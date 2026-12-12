"""Deterministic pass/fail rules. A repo overrides them in .agents/review/gates.py."""

from fnmatch import fnmatch

PASS, FAIL, SKIP, MISSING, NO_BUILD = "pass", "fail", "skip", "missing", "no-build"
KINDS = ("regression", "new_code", "promise")
MIN_PROMISE = 20


def status(run, test):
    """Outcome of one test in one run: pass, fail, skip, missing or no-build."""
    if not run["built"]:
        return NO_BUILD
    return run["cases"].get(test, MISSING)


def statuses(runs, test):
    return {status(run, test) for run in runs}


def squash(text):
    return " ".join(text.split())


def proof_rule(kind, head_runs, base_runs, bug, control, promise, pr_text):
    """Return (stands, why). Every run of one tree must agree."""
    if kind not in KINDS:
        return False, f"unknown kind {kind!r}"
    head_bug = statuses(head_runs, bug)
    base_bug = statuses(base_runs, bug)
    if head_bug != {FAIL}:
        return False, f"bug test on head was {sorted(head_bug)}, needs fail on every run"
    if kind == "regression":
        if base_bug != {PASS}:
            return False, f"bug test on base was {sorted(base_bug)}, needs pass on every run"
        return True, "fails on head, passes on base"
    if not control:
        return False, f"{kind} proof needs a control test"
    head_control = statuses(head_runs, control)
    if head_control != {PASS}:
        return False, f"control on head was {sorted(head_control)}, needs pass on every run"
    if kind == "new_code":
        base_control = statuses(base_runs, control)
        if not base_control <= {FAIL, NO_BUILD}:
            return False, f"control on base was {sorted(base_control)}, needs fail or no-build"
        return True, "fails on new code; control proves the test reaches new code"
    if len(squash(promise)) < MIN_PROMISE or squash(promise) not in squash(pr_text):
        return False, "promise is not a quote of at least 20 characters from the PR text"
    if not base_bug <= {FAIL, NO_BUILD}:
        return False, f"bug test on base was {sorted(base_bug)}, a broken promise fails on both"
    return True, "the PR's own promise fails; control passes"


def fix_rule(proof_run, bug, control, suite_after, suite_before, changed, protected, proof_class):
    """Return (stands, why). All four checks must hold."""
    wanted = [t for t in (bug, control) if t]
    proof = {t: status(proof_run, t) for t in wanted}
    if any(s != PASS for s in proof.values()):
        return False, f"proof after fix: {proof}"
    if not suite_after["built"]:
        return False, "suite did not build after the fix"

    def outside(run, wanted_status):
        return {
            t for t, s in run["cases"].items()
            if s == wanted_status and not t.startswith(proof_class + ".")
        }

    new_failures = outside(suite_after, FAIL) - outside(suite_before, FAIL)
    if new_failures:
        return False, f"new suite failures: {sorted(new_failures)[:5]}"
    if len(outside(suite_after, PASS)) < len(outside(suite_before, PASS)):
        return False, "fewer suite tests pass after the fix"
    touched = [f for f in changed if any(fnmatch(f, p) for p in protected)]
    if touched:
        return False, f"edits protected paths: {touched}"
    if not changed:
        return False, "patch changes no file"
    return True, "proof passes, suite holds, no protected path touched"
