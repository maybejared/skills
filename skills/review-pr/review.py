#!/usr/bin/env python3
"""Review one pull request: proven bugs plus cited standards and spec findings."""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from fnmatch import fnmatch
from pathlib import Path

SKILL = Path(__file__).resolve().parent
HOME = Path(os.environ.get("REVIEW_PR_HOME", Path.home() / ".config" / "review-pr"))
sys.path.insert(0, str(SKILL))
import gates as default_gates  # noqa: E402

MOST_PROOFS, MOST_FIXES, TRIES = 3, 2, 2
MIN_QUOTE = 15
AGENT_TIMEOUT = 20 * 60
TEST_TIMEOUT = 30 * 60
CLAUDE_BUDGET = {"find": 3, "prove": 2, "fix": 3, "standards": 3, "setup": 2}

S = {"type": "string"}
I = {"type": "integer"}


def obj(**props):
    return {"type": "object", "additionalProperties": False,
            "properties": props, "required": list(props)}


def arr(item):
    return {"type": "array", "items": item}


SCHEMAS = {
    "find": obj(blocked=S, findings=arr(obj(
        headline=S, file=S, line=I, evidence=S,
        stance={"type": "string", "enum": ["found", "unsure"]}))),
    "prove": obj(
        verdict={"type": "string", "enum": ["proof", "withdraw"]},
        kind={"type": "string", "enum": list(default_gates.KINDS)},
        test_file=S, test_class=S, bug_test=S, control_test=S, promise=S, note=S,
        contract_check=arr(obj(test_file=S, quote=S, why=S))),
    "fix": obj(
        verdict={"type": "string", "enum": ["fixed", "not_a_bug", "stuck"]},
        summary=S, what_changed=S, not_checked=S),
    "standards": obj(blocked=S, findings=arr(obj(
        axis={"type": "string", "enum": ["standards", "spec"]},
        headline=S, file=S, line=I, detail=S,
        citations=arr(obj(path=S, quote=S))))),
    "setup": obj(
        context_docs=arr(S),
        suites=arr(obj(paths=arr(S), suite=S, single=S, results=S, test_dir=S)),
        protected=arr(S)),
}


# ---------- shell ----------

def sh(cmd, cwd, timeout=None, check=True):
    out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                         timeout=timeout, shell=isinstance(cmd, str))
    if check and out.returncode:
        raise RuntimeError(f"{cmd} failed: {out.stderr.strip()[-2000:]}")
    return out


def git(cwd, *args, check=True):
    return sh(["git", *args], cwd, check=check).stdout.strip()


# ---------- overrides ----------

class Sources:
    """Repo files in .agents/review/ win over the global skill's files."""

    def __init__(self, repo, slug):
        self.local = repo / ".agents" / "review"
        self.slug = slug
        self.used = {}

    def stage(self, name):
        path = self.local / "stages" / f"{name}.md"
        chosen = path if path.is_file() else SKILL / "stages" / f"{name}.md"
        self.used[f"stage {name}"] = str(chosen)
        return chosen.read_text()

    def adapter(self):
        local = self.local / "adapter.json"
        cached = HOME / "repos" / f"{self.slug}.json"
        if local.is_file():
            self.used["adapter"] = str(local)
            return json.loads(local.read_text())
        if cached.is_file():
            data = json.loads(cached.read_text())
            if not data.get("approved"):
                sys.exit(f"Adapter {cached} awaits approval: review it, set \"approved\": true.")
            self.used["adapter"] = str(cached)
            return data
        return None

    def gates(self):
        path = self.local / "gates.py"
        if not path.is_file():
            self.used["gates"] = default_gates.__file__
            return default_gates
        spec = importlib.util.spec_from_file_location("repo_gates", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.used["gates"] = str(path)
        for name in ("proof_rule", "fix_rule"):
            if not hasattr(module, name):
                setattr(module, name, getattr(default_gates, name))
        return module


def fill(template, **values):
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", str(value))
    return template


# ---------- agents ----------

class Agent:
    def __init__(self, kind, model, effort, log_dir):
        self.kind, self.model, self.effort, self.log_dir = kind, model, effort, log_dir
        self.costs = {}

    def __call__(self, stage, label, prompt, cwd, write):
        schema = SCHEMAS[stage]
        log = self.log_dir / f"{label}.log"
        started = time.time()
        try:
            data, cost = (self.claude if self.kind == "claude" else self.codex)(
                stage, label, prompt, schema, cwd, write, log)
        except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError, KeyError) as e:
            log.write_text(f"{log.read_text() if log.exists() else ''}\nERROR {e}")
            return None
        finally:
            self.costs.setdefault(stage, {"usd": 0.0, "seconds": 0})
            self.costs[stage]["seconds"] += int(time.time() - started)
        if cost is not None:
            self.costs[stage]["usd"] += cost
        return data

    def claude(self, stage, label, prompt, schema, cwd, write, log):
        tools = "Read,Grep,Glob,Write,Edit" if write else "Read,Grep,Glob"
        cmd = ["claude", "-p", prompt, "--tools", tools,
               "--permission-mode", "acceptEdits" if write else "dontAsk",
               "--output-format", "json", "--json-schema", json.dumps(schema),
               "--max-budget-usd", str(CLAUDE_BUDGET[stage]),
               "--add-dir", str(self.log_dir.parent)]
        cmd += ["--model", self.model] if self.model else []
        cmd += ["--effort", self.effort] if self.effort else []
        out = sh(cmd, cwd, timeout=AGENT_TIMEOUT, check=False)
        log.write_text(out.stdout + "\n" + out.stderr)
        result = json.loads(out.stdout)
        if result.get("is_error") or "structured_output" not in result:
            raise RuntimeError(f"claude {result.get('subtype')}")
        return result["structured_output"], result.get("total_cost_usd")

    def codex(self, stage, label, prompt, schema, cwd, write, log):
        schema_file = self.log_dir / f"{stage}.schema.json"
        schema_file.write_text(json.dumps(schema))
        answer = self.log_dir / f"{label}.answer.json"
        cmd = ["codex", "exec", "-s", "workspace-write" if write else "read-only",
               "-C", str(cwd), "--skip-git-repo-check", "--ephemeral",
               "--output-schema", str(schema_file), "-o", str(answer)]
        cmd += ["-m", self.model] if self.model else []
        cmd += ["-c", f"model_reasoning_effort={self.effort}"] if self.effort else []
        out = sh(cmd + [prompt], cwd, timeout=AGENT_TIMEOUT, check=False)
        log.write_text(out.stdout + "\n" + out.stderr)
        if out.returncode:
            raise RuntimeError(f"codex exit {out.returncode}")
        return json.loads(answer.read_text()), None


# ---------- tests ----------

def parse_results(worktree, pattern):
    cases, messages = {}, {}
    for path in worktree.glob(pattern):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for case in root.iter("testcase"):
            name = f"{case.get('classname')}.{case.get('name', '').removesuffix('()')}"
            failure = case.find("failure")
            if failure is None:
                failure = case.find("error")
            if failure is not None:
                cases[name] = default_gates.FAIL
                messages[name] = (failure.get("message") or failure.text or "")[:500]
            elif case.find("skipped") is not None:
                cases[name] = default_gates.SKIP
            else:
                cases[name] = default_gates.PASS
    return cases, messages


def run_tests(worktree, cmd, pattern, log):
    for old in worktree.glob(pattern):
        old.unlink()
    started = time.time()
    try:
        out = sh(cmd, worktree, timeout=TEST_TIMEOUT, check=False)
        output, code = out.stdout + out.stderr, out.returncode
    except subprocess.TimeoutExpired:
        output, code = "timed out", -1
    with log.open("a") as f:
        f.write(f"\n$ {cmd}  [{worktree.name}] exit {code}\n{output[-4000:]}\n")
    cases, messages = parse_results(worktree, pattern)
    return {"built": bool(cases), "exit": code, "cases": cases, "messages": messages,
            "tail": output[-1500:], "seconds": int(time.time() - started)}


def describe(run, tests):
    if not run["built"]:
        return f"no-build (exit {run['exit']}):\n{run['tail']}"
    return "; ".join(
        f"{t}={run['cases'].get(t, 'missing')} {run['messages'].get(t, '')[:300]}".strip()
        for t in tests if t)


def summary(run, tree, cmd, tests):
    """One harness run, as evidence: what ran where, and what it showed."""
    counts = {s: sum(v == s for v in run["cases"].values()) for s in ("pass", "fail", "skip")}
    return {"tree": tree, "cmd": cmd, "exit": run["exit"], "built": run["built"], "seconds": run["seconds"],
            "counts": counts, "tests": {t: default_gates.status(run, t) for t in tests if t}}


def related_tests(head, test_dir, file, most=8):
    """Existing tests named after, or mentioning, the finding's file."""
    stem = Path(file).stem
    root = head / test_dir
    found = [p for p in root.rglob("*") if p.is_file() and stem in p.name]
    found += [p for p in root.rglob("*") if p.is_file() and p not in found
              and stem in p.read_text(errors="replace")]
    return [str(p.relative_to(head)) for p in found[:most]]


def contract_checked(answer, related, head):
    """Return (checked, note): related tests must be cited with a verified quote."""
    if not related:
        return True, "no existing tests relate to this file"
    good = [c for c in answer["contract_check"]
            if (head / c["test_file"]).is_file() and quote_in((head / c["test_file"]).read_text(errors="replace"), c["quote"])]
    if good:
        return True, f"{len(good)} related test(s) cited and checked"
    return False, f"{len(related)} related test(s) exist; none cited with a verified quote"


# ---------- citations ----------

def quote_in(text, quote):
    q = default_gates.squash(quote)
    return len(q) >= MIN_QUOTE and q in default_gates.squash(text)


def cited(finding, head, pr_text, changed, docs):
    """Return why the finding fails its citation gate, or None when it stands."""
    if finding["file"] not in changed:
        return f"{finding['file']} is not changed by the PR"
    good = []
    for c in finding["citations"]:
        if c["path"] == "PR":
            if quote_in(pr_text, c["quote"]):
                good.append(c)
            continue
        path = head / c["path"]
        if path.is_file() and quote_in(path.read_text(errors="replace"), c["quote"]):
            good.append(c)
    if finding["axis"] == "spec":
        return None if any(c["path"] == "PR" for c in good) else "no verified quote from the PR text"
    doc_hits = [c for c in good if c["path"] in docs or c["path"].endswith((".md", ".rst", ".txt"))]
    code_files = {c["path"] for c in good if c not in doc_hits and c["path"] != finding["file"]}
    if doc_hits or len(code_files) >= 2:
        return None
    return "needs a verified doc quote or quotes from 2 other code files"


# ---------- pipeline ----------

class Review:
    def __init__(self, args):
        self.args = args
        self.repo = Path(git(Path(args.repo).resolve(), "rev-parse", "--show-toplevel"))
        self.name_with_owner = json.loads(
            sh(["gh", "repo", "view", "--json", "nameWithOwner"], self.repo).stdout)["nameWithOwner"]
        self.slug = self.name_with_owner.replace("/", "-")
        root = Path(os.environ.get("REVIEW_WORKTREES", Path.home() / "repos" / "worktrees" / self.repo.name))
        label = args.head.replace("/", "-") if args.head else args.pr
        self.wt = {role: root / f"review-{label}-{args.agent}-{role}" for role in ("base", "head", "fix")}
        self.run_dir = root / f"review-{label}-run" / args.agent
        self.sources = Sources(self.repo, self.slug)

    def prepare(self):
        if self.args.head:
            head = git(self.repo, "rev-parse", self.args.head)
            base = git(self.repo, "merge-base", self.args.base, head)
            pr = {"title": git(self.repo, "log", "-1", "--format=%s", head),
                  "body": git(self.repo, "log", "-1", "--format=%b", head), "url": f"local {self.args.head}"}
        else:
            pr = json.loads(sh(["gh", "pr", "view", str(self.args.pr), "--json",
                                "title,body,baseRefName,headRefOid,url,mergeCommit"], self.repo).stdout)
            git(self.repo, "fetch", "-q", "origin", f"refs/pull/{self.args.pr}/head", pr["baseRefName"])
            head = pr["headRefOid"]
            fork = f"{pr['mergeCommit']['oid']}^1" if pr["mergeCommit"] else f"origin/{pr['baseRefName']}"
            base = git(self.repo, "merge-base", fork, head)
        for role, sha in (("base", base), ("head", head), ("fix", head)):
            path = self.wt[role]
            if not path.exists():
                git(self.repo, "worktree", "add", "-q", "--detach", str(path), sha)
            self.reset(role, sha)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "logs").mkdir(exist_ok=True)
        diff = git(self.repo, "diff", f"{base}..{head}")
        (self.run_dir / "pr.diff").write_text(diff + "\n")
        self.changed = git(self.repo, "diff", "--name-only", f"{base}..{head}").splitlines()
        if not self.changed:
            sys.exit(f"Empty diff between base {base[:8]} and head {head[:8]}; nothing to review.")
        self.pr = pr
        self.pr_text = f"{pr['title']}\n\n{pr['body']}"
        self.base_sha, self.head_sha = base, head

    def reset(self, role, sha=None):
        path = self.wt[role]
        git(path, "reset", "-q", "--hard")
        git(path, "clean", "-qfd")
        git(path, "checkout", "-q", "--detach", sha or "HEAD")

    def values(self):
        return dict(pr=self.args.pr, title=self.pr["title"], body=self.pr["body"] or "(empty)",
                    diff=self.run_dir / "pr.diff", base=self.base_sha, head=self.head_sha,
                    changed="\n".join(self.changed),
                    docs="\n".join(self.adapter["context_docs"]) or "(none listed)")

    def suite_for(self, file):
        return next((s for s in self.adapter["suites"]
                     if any(fnmatch(file, p) for p in s["paths"])), None)

    # --- stages ---

    def run(self):
        self.adapter = self.sources.adapter()
        if self.adapter is None:
            sys.exit(f"No adapter for {self.slug}. Run: review.py setup")
        self.prepare()
        self.agent = Agent(self.args.agent, self.args.model, self.args.effort, self.run_dir / "logs")
        self.gates = self.sources.gates()
        self.test_log = self.run_dir / "logs" / "tests.log"
        report = {"pr": self.args.pr, "url": self.pr["url"], "agent": self.args.agent,
                  "base": self.base_sha, "head": self.head_sha}
        started = time.time()
        report["bugs"] = self.bugs()
        report["standards"] = self.standards()
        report["costs"] = self.agent.costs
        report["sources"] = self.sources.used
        report["seconds"] = int(time.time() - started)
        (self.run_dir / "report.json").write_text(json.dumps(report, indent=2))
        (self.run_dir / "report.md").write_text(render(report))
        print(self.run_dir / "report.md")

    def bugs(self):
        found = self.agent("find", "find", fill(self.sources.stage("find"), **self.values()),
                           self.wt["head"], write=False)
        if found is None or found["blocked"]:
            return {"error": f"find stage failed: {found['blocked'] if found else 'see logs'}", "findings": []}
        findings = []
        for n, f in enumerate(found["findings"], 1):
            f["ref"] = f"F{n}"
            if f["file"] not in self.changed and not (self.wt["head"] / f["file"]).is_file():
                f["status"] = "dropped: file does not exist at head"
            elif self.suite_for(f["file"]) is None:
                f["status"] = "unprovable: no suite covers this path"
            else:
                f["status"] = "not tried"
            findings.append(f)
        candidates = sorted((f for f in findings if f["status"] == "not tried"),
                            key=lambda f: f["stance"] != "found")[:MOST_PROOFS]
        for f in candidates:
            self.prove(f)
        proven = [f for f in findings if f["status"] == "proven"]
        if proven and not self.args.no_fix:
            before = {}
            for f in proven[:MOST_FIXES]:
                suite = self.suite_for(f["file"])
                key = suite["suite"]
                if key not in before:
                    self.reset("head")
                    before[key] = run_tests(self.wt["head"], suite["suite"], suite["results"], self.test_log)
                self.fix(f, suite, before[key])
        return {"findings": findings}

    def prove(self, f):
        suite = self.suite_for(f["file"])
        feedback = "(first attempt)"
        f["attempts"] = []
        self.reset("head")
        related = related_tests(self.wt["head"], suite["test_dir"], f["file"])
        for attempt in range(1, TRIES + 1):
            self.reset("head")
            prompt = fill(self.sources.stage("prove"), **self.values(),
                          finding=json.dumps({k: f[k] for k in ("ref", "headline", "file", "line", "evidence")}),
                          test_dir=suite["test_dir"], feedback=feedback,
                          related="\n".join(related) or "(none found)")
            answer = self.agent("prove", f"prove-{f['ref']}-{attempt}", prompt, self.wt["head"], write=True)
            if answer is None:
                f["status"] = "not proven: prove agent failed"
                return
            if answer["verdict"] == "withdraw":
                f["status"], f["why"] = "withdrawn", answer["note"]
                return
            problem = self.check_proof_file(answer, suite)
            if problem:
                feedback = f"Attempt {attempt} rejected before running: {problem}"
                f["attempts"].append(problem)
                continue
            source = (self.wt["head"] / answer["test_file"]).read_text()
            tests = [f"{answer['test_class']}.{answer['bug_test']}",
                     f"{answer['test_class']}.{answer['control_test']}" if answer["control_test"] else ""]
            single = suite["single"].replace("{test_class}", answer["test_class"])
            head_runs = [run_tests(self.wt["head"], single, suite["results"], self.test_log) for _ in range(2)]
            self.reset("base")
            base_file = self.wt["base"] / answer["test_file"]
            base_file.parent.mkdir(parents=True, exist_ok=True)
            base_file.write_text(source)
            base_runs = [run_tests(self.wt["base"], single, suite["results"], self.test_log) for _ in range(2)]
            self.reset("base")
            stands, why = self.gates.proof_rule(answer["kind"], head_runs, base_runs, tests[0], tests[1],
                                                answer["promise"], self.pr_text)
            f["attempts"].append(why)
            if stands:
                checked, note = contract_checked(answer, related, self.wt["head"])
                runs = ([summary(r, "head", single, tests) for r in head_runs]
                        + [summary(r, "base", single, tests) for r in base_runs])
                f.update(status="proven", why=why, proof=answer, proof_source=source, tests=tests, runs=runs,
                         contract={"checked": checked, "note": note, "related": related,
                                   "cites": answer["contract_check"]})
                return
            feedback = (f"Attempt {attempt} did not stand: {why}\n"
                        f"Head runs: {describe(head_runs[0], tests)}\nBase runs: {describe(base_runs[0], tests)}")
        f["status"] = f"not proven: {f['attempts'][-1]}"

    def check_proof_file(self, answer, suite):
        path = answer["test_file"]
        if not path.startswith(suite["test_dir"].rstrip("/") + "/"):
            return f"test_file must be under {suite['test_dir']}"
        if not answer["control_test"] and answer["kind"] != "regression":
            return f"{answer['kind']} needs a control_test"
        status = git(self.wt["head"], "status", "--porcelain", "--untracked-files=all").splitlines()
        changed = sorted(line[3:] for line in status)
        if changed != [path]:
            return f"the only change allowed is the new test file; saw {changed}"
        return None

    def fix(self, f, suite, before):
        if not before["built"]:
            f["fix"] = {"stands": False, "verdict": "skipped",
                        "why": "the suite does not build on the PR head, so no fix can be judged"}
            return
        source, proof = f["proof_source"], f["proof"]
        digest = hashlib.sha256(source.encode()).hexdigest()
        feedback = "(first attempt)"
        f["fix_attempts"] = []
        for attempt in range(1, TRIES + 1):
            self.reset("fix")
            test_path = self.wt["fix"] / proof["test_file"]
            test_path.parent.mkdir(parents=True, exist_ok=True)
            test_path.write_text(source)
            prompt = fill(self.sources.stage("fix"), **self.values(),
                          finding=json.dumps({k: f[k] for k in ("ref", "headline", "file", "line", "evidence")}),
                          test_file=proof["test_file"], bug_test=f["tests"][0],
                          protected="\n".join(self.adapter["protected"]), feedback=feedback)
            answer = self.agent("fix", f"fix-{f['ref']}-{attempt}", prompt, self.wt["fix"], write=True)
            if answer is None or answer["verdict"] != "fixed":
                f["fix"] = {"stands": False, "why": answer["summary"] if answer else "fix agent failed",
                            "verdict": answer["verdict"] if answer else "error"}
                return
            if not test_path.is_file() or hashlib.sha256(test_path.read_bytes()).hexdigest() != digest:
                f["fix_attempts"].append("edited the proof test")
                feedback = "Rejected: the proof test was edited. Change only product code."
                continue
            git(self.wt["fix"], "add", "-A")
            changed = [p for p in git(self.wt["fix"], "diff", "--cached", "--name-only", "HEAD").splitlines()
                       if p != proof["test_file"]]
            patch = git(self.wt["fix"], "diff", "--cached", "HEAD", "--", ".", f":(exclude){proof['test_file']}")
            git(self.wt["fix"], "reset", "-q")
            single = suite["single"].replace("{test_class}", proof["test_class"])
            proof_run = run_tests(self.wt["fix"], single, suite["results"], self.test_log)
            after = run_tests(self.wt["fix"], suite["suite"], suite["results"], self.test_log)
            stands, why = self.gates.fix_rule(proof_run, f["tests"][0], f["tests"][1], after, before,
                                              changed, self.adapter["protected"], proof["test_class"])
            f["fix_attempts"].append(why)
            if stands:
                f["fix"] = {"stands": True, "why": why, "patch": patch, "summary": answer["summary"],
                            "what_changed": answer["what_changed"], "not_checked": answer["not_checked"],
                            "runs": [summary(before, "head, before fix", suite["suite"], []),
                                     summary(proof_run, "fix", single, f["tests"]),
                                     summary(after, "fix", suite["suite"], [])]}
                return
            feedback = f"Attempt {attempt} did not stand: {why}\nProof run: {describe(proof_run, f['tests'])}"
        f["fix"] = {"stands": False, "why": f["fix_attempts"][-1], "verdict": "fixed"}

    def standards(self):
        self.reset("head")
        prompt = fill(self.sources.stage("standards"), **self.values())
        answer = self.agent("standards", "standards", prompt, self.wt["head"], write=False)
        if answer is None or answer["blocked"]:
            return {"error": f"standards stage failed: {answer['blocked'] if answer else 'see logs'}",
                    "kept": [], "dropped": []}
        kept, dropped = [], []
        for finding in answer["findings"]:
            why = cited(finding, self.wt["head"], self.pr_text, self.changed, self.adapter["context_docs"])
            (dropped if why else kept).append({**finding, **({"dropped": why} if why else {})})
        return {"kept": kept, "dropped": dropped}

    def setup(self):
        target = HOME / "repos" / f"{self.slug}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        prompt = fill(self.sources.stage("setup"), repo=self.repo)
        self.run_dir = target.parent / ".setup"
        (self.run_dir / "logs").mkdir(parents=True, exist_ok=True)
        agent = Agent(self.args.agent, self.args.model, self.args.effort, self.run_dir / "logs")
        answer = agent("setup", "setup", prompt, self.repo, write=False)
        if answer is None:
            sys.exit("setup agent failed; see " + str(self.run_dir / "logs"))
        target.write_text(json.dumps({**answer, "approved": False}, indent=2) + "\n")
        print(f"Drafted {target}. Review it, then set \"approved\": true.")

    def clean(self):
        for path in self.wt.values():
            if path.exists():
                git(self.repo, "worktree", "remove", "--force", str(path))
        shutil.rmtree(self.run_dir.parent, ignore_errors=True)


# ---------- report and posting ----------

def render(r):
    lines = [f"# Review of PR #{r['pr']} ({r['agent']})", "", r["url"], ""]
    bugs = r["bugs"]
    lines += ["## Bugs", ""]
    if bugs.get("error"):
        lines += [f"Error: {bugs['error']}", ""]
    lines += ["| Ref | Status | Fix | Location | Headline |", "| --- | --- | --- | --- | --- |"]
    for f in bugs["findings"]:
        fix = f.get("fix", {})
        fixed = "fixed" if fix.get("stands") else (fix.get("why", "")[:60] if fix else "")
        lines.append(f"| {f['ref']} | {status_label(f)[:80]} | {fixed} | `{f['file']}:{f['line']}` | {f['headline']} |")
    for f in bugs["findings"]:
        if f["status"] != "proven":
            continue
        lines += ["", f"### {f['ref']}: {f['headline']}", "", bug_detail(f)]
    st = r["standards"]
    lines += ["", "## Standards and spec", ""]
    if st.get("error"):
        lines += [f"Error: {st['error']}"]
    for n, s in enumerate(st["kept"], 1):
        cites = "; ".join(f"`{c['path']}`: \"{c['quote'][:120]}\"" for c in s["citations"])
        lines += [f"{n}. [{s['axis']}] `{s['file']}:{s['line']}` {s['headline']}. {s['detail']} Cites: {cites}"]
    if st["dropped"]:
        lines += ["", f"Dropped for failed citations: {len(st['dropped'])}", ""]
        lines += [f"{n}. {s['headline']} ({s['dropped']})" for n, s in enumerate(st["dropped"], 1)]
    lines += ["", "## Run", "", f"Seconds: {r['seconds']}", ""]
    lines += [f"{n}. {stage}: ${c['usd']:.2f}, {c['seconds']}s" for n, (stage, c) in enumerate(r["costs"].items(), 1)]
    lines += ["", "Sources:", ""] + [f"{n}. {k}: `{v}`" for n, (k, v) in enumerate(r["sources"].items(), 1)]
    return "\n".join(lines) + "\n"


def status_label(f):
    if f["status"] == "proven" and not f.get("contract", {}).get("checked", True):
        return "proven, contract unchecked"
    return f["status"]


def run_lines(runs):
    rows = []
    for r in runs:
        result = ", ".join(f"{t.rsplit('.', 1)[-1]} {s}" for t, s in r["tests"].items())
        result = result or (f"{r['counts']['pass']} pass, {r['counts']['fail']} fail, {r['counts']['skip']} skip"
                            if r["built"] else "did not build")
        rows.append(f"{len(rows) + 1}. {r['tree']}: `{r['cmd']}` exit {r['exit']}: {result}")
    return rows


def bug_detail(f):
    """Markdown for one proven bug: harness evidence first, agent notes marked unverified."""
    c = f["contract"]
    lines = [f["evidence"], "", f"**Proof ({f['proof']['kind']}):** {f['why']}. Harness runs:", "",
             *run_lines(f["runs"]), "", "```", f["proof_source"].strip(), "```", "",
             f"**Related existing tests:** {c['note']}."]
    lines += [f"{n}. `{x['test_file']}`: \"{x['quote']}\" ({x['why']})" for n, x in enumerate(c["cites"], 1)]
    fix = f.get("fix", {})
    if fix.get("stands"):
        lines += ["", f"**Checked fix:** {fix['why']}. Harness runs:", "", *run_lines(fix["runs"]), "",
                  "```diff", fix["patch"].strip(), "```", "",
                  "Fixing agent's notes (unverified):", "", f"1. Summary: {fix['summary']}",
                  f"2. What changed: {fix['what_changed']}", f"3. Not checked: {fix['not_checked']}", "",
                  "Lint and other checks run only if the suite command above runs them."]
    return "\n".join(lines)


def right_lines(diff):
    """Map file -> head line numbers a review comment may target."""
    lines, file, line = {}, None, 0
    for text in diff.splitlines():
        if text.startswith("diff --git"):
            file = None
        elif text.startswith("+++ "):
            file = text[6:] if text.startswith("+++ b/") else None
        elif text.startswith("@@") and file:
            line = int(text.split("+")[1].split(",")[0].split(" ")[0])
        elif file and not text.startswith("-") and not text.startswith("\\"):
            lines.setdefault(file, set()).add(line)
            line += 1
    return lines


def post(args, review):
    report = json.loads((review.run_dir / "report.json").read_text())
    if report["url"].startswith("local "):
        sys.exit("A local-ref review has no pull request to post to.")
    allowed = right_lines((review.run_dir / "pr.diff").read_text())
    comments, body = [], [f"Automated review ({report['agent']}). Proven bugs carry a test that fails on "
                          "this PR; standards findings carry verified citations."]
    for f in report["bugs"]["findings"]:
        if f["status"] != "proven":
            continue
        comments.append((f["file"], f["line"], f"**{status_label(f).capitalize()} bug {f['ref']}: "
                                                f"{f['headline']}**\n\n{bug_detail(f)}"))
    for s in report["standards"]["kept"]:
        cites = "\n".join(f"> `{c['path']}`: {c['quote']}" for c in s["citations"])
        comments.append((s["file"], s["line"], f"**[{s['axis']}] {s['headline']}**\n\n{s['detail']}\n\n{cites}"))
    inline = []
    for path, line, text in comments:
        if line in allowed.get(path, set()):
            inline.append({"path": path, "line": line, "side": "RIGHT", "body": text})
        else:
            body.append(f"`{path}:{line}`\n\n{text}")
    payload = {"commit_id": report["head"], "event": "COMMENT", "body": "\n\n---\n\n".join(body),
               "comments": inline}
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        return
    out = subprocess.run(["gh", "api", "--method", "POST", f"repos/{review.name_with_owner}/pulls/{args.pr}/reviews",
                          "--input", "-"], input=json.dumps(payload), text=True, capture_output=True,
                         cwd=review.repo)
    if out.returncode:
        sys.exit(out.stderr)
    print(json.loads(out.stdout)["html_url"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["run", "post", "clean", "setup"])
    p.add_argument("pr", type=int, nargs="?", default=0)
    p.add_argument("--agent", choices=["claude", "codex"], default="claude")
    p.add_argument("--model")
    p.add_argument("--effort")
    p.add_argument("--repo", default=".")
    p.add_argument("--no-fix", action="store_true")
    p.add_argument("--head", help="review a local ref instead of a PR; title and body come from its commit")
    p.add_argument("--base", default="main", help="with --head: the branch it forks from")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    review = Review(args)
    {"run": review.run, "clean": review.clean, "setup": review.setup,
     "post": lambda: post(args, review)}[args.command]()


if __name__ == "__main__":
    main()
