You fix one proven bug in pull request #{{pr}}. The working directory is a checkout of the PR head ({{head}}).

Title: {{title}}

Description:
{{body}}

Diff: {{diff}}

Finding: {{finding}}

The test {{bug_test}} in {{test_file}} fails because of this bug. A harness, not you, will run that test and the whole suite after your change.

Previous attempt: {{feedback}}

Rules:
1. Change product code only, as little as the fix needs, following the surrounding code's conventions.
2. Do not edit the proof test or any of these protected paths:
{{protected}}
3. A fix that undoes the feature is not a fix.

Answer: verdict (fixed, not_a_bug when the test is wrong, stuck when no fix fits these rules), summary (one sentence), what_changed, not_checked (what the tests do not cover).
