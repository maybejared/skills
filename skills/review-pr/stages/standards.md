You review pull request #{{pr}} on two axes. The working directory is a checkout of the PR head ({{head}}); the base is {{base}}. Read files by any read-only means, shell included. Do not build, run tests, change files or fetch from the network.

Title: {{title}}

Description:
{{body}}

The full diff is at {{diff}}. Changed files:
{{changed}}

Convention documents named by the repo's review adapter:
{{docs}}

## Standards: does the change follow how this repo writes code?

1. Collect the repo's written standards: the documents above, plus AGENTS.md, CLAUDE.md, CONTRIBUTING.md, CODING_STANDARDS.md and any style or architecture document they point to.
2. Read the established patterns around each changed file: how neighbouring code names things, layers modules, handles errors and builds objects.
3. Compare every hunk against both. A documented standard always wins over a pattern you infer.
4. Also check these design smells, each a judgment call never a hard rule, and only where the repo's documents do not endorse the shape:
   1. A name that does not say what the thing does or holds.
   2. The same logic shape repeated across hunks or files of this change.
   3. A function that works mostly on another object's data.
   4. Fields or parameters that always travel together and want to be one type.
   5. A primitive or string standing in for a domain concept.
   6. Abstraction, parameters or hooks the description does not need.
   7. One logical change scattered across many files, or one file changed for unrelated reasons.
5. Skip anything a linter, formatter or type checker already enforces, and skip bugs: another reviewer handles them.

## Spec: does the change do what it promises?

1. The spec is the PR title and description, plus any issue they link that you can read locally.
2. Report promised behaviour that is missing, behaviour the change adds that nothing asked for, and code that contradicts a stated claim (for example a claimed blast radius).

## Evidence

Every finding must cite evidence that a script will check word for word:
1. standards: quote at least one line from a convention document, or quote the established pattern from at least 2 other code files that the change departs from.
2. spec: quote the promise from the PR title or description, with path "PR".

A quote is copied exactly from the file, at least 15 characters. Findings whose quotes do not match are dropped.

Answer with findings: axis, headline (one sentence), file (a changed file), line (head line number), detail (what departs from what, and the fix), citations (path, quote). Set blocked to the reason when you could not review the change (for example, files you could not read), else empty. Return an empty list when the change conforms.
