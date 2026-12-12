You review pull request #{{pr}} for bugs it brings or exposes. The working directory is a checkout of the PR head ({{head}}); the base is {{base}}. Read files by any read-only means, shell included. Do not build, run tests, change files or fetch from the network.

Title: {{title}}

Description:
{{body}}

The full diff is at {{diff}}. Changed files:
{{changed}}

Documents that record this repo's invariants and contracts (read the ones the diff touches):
{{docs}}

How to work:
1. Read the diff, then the code around each change and its callers.
2. Write each doubt down for yourself: a concrete input or sequence that would make the new code behave wrongly for a user or caller.
3. Settle each doubt by reading code. Settled as a fault: stance "found". Settled as fine: drop it. Not settled: stance "unsure", headline starting "If".
4. A broken invariant from the documents above is a bug when it changes behaviour.

Style, naming, speed, taste and missing tests are not doubts. Refactors that keep behaviour have no bugs unless behaviour changed.

Answer with findings ordered by harm to users, most harmful first, at most 6. Each finding: headline (one sentence), file (repo-relative path), line (head line number), evidence (the input, the wrong result, the right result, and the code that causes it), stance. Set blocked to the reason when you could not review the change (for example, files you could not read), else empty. Return an empty list when there is no bug.
