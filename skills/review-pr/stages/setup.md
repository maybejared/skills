You write the test adapter that a PR review harness uses for the repository at {{repo}}. Read its README, AGENTS.md or CLAUDE.md, build files, task runners (justfile, Makefile, package.json) and test directories. Do not guess commands: use only ones the repo defines or its build tool provides.

Answer:
1. context_docs: repo-relative paths of documents that record architecture, invariants or coding conventions.
2. suites: one entry per independently tested part of the repo:
   1. paths: globs of source paths the suite covers, such as "core/*".
   2. suite: shell command, run from the repo root, that runs every test in that part and writes JUnit XML. It must rerun tests even when nothing changed.
   3. single: the same, restricted to one test class written as {test_class}.
   4. results: glob, from the repo root, of the JUnit XML files the commands write.
   5. test_dir: directory where a new test file belongs.
3. protected: globs a bug fix must never edit: tests, fixtures, CI config, build and lint config, task runners.
