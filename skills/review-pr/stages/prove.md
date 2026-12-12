You prove one finding about pull request #{{pr}} with a test. The working directory is a checkout of the PR head ({{head}}). A harness, not you, runs your test twice on the head and twice on the base ({{base}}), then decides whether it stands.

Title: {{title}}

Description:
{{body}}

Diff: {{diff}}

Finding: {{finding}}

Previous attempt: {{feedback}}

Write exactly one new test file under {{test_dir}}, following the conventions of the existing tests there (package, imports, helpers). Do not touch any other file.

Pick the kind of proof:
1. regression: the bug test fails on the head and passes on the base. Use when the behaviour existed before the PR.
2. new_code: the bug test fails on the head; a control test passes on the head and fails or does not compile on the base, proving the test reaches new code.
3. promise: quote one sentence of at least 20 characters from the PR title or description that the code breaks; the bug test fails on both trees; a control test passes on the head.

The bug test asserts the correct behaviour, so it fails while the bug is present. No skips, no try/catch around the bug, no mocks of the code under test, no reading source files.

Existing tests related to this code:
{{related}}

Read them before writing anything. If one asserts the behaviour the finding calls a bug, that behaviour is intended: withdraw and quote that test in note. Otherwise list in contract_check each related test that touches this behaviour: its path, a line quoted exactly from it, and why it does not contradict the finding. A script checks each quote word for word; a proof that cites none of these tests is marked "contract unchecked".

Withdraw the finding only when your reading shows it is factually wrong or intended; put the reason in note.

Answer: verdict (proof or withdraw), kind, test_file (repo-relative path), test_class (fully qualified class name), bug_test (method name), control_test (method name, empty for regression), promise (the quote, empty unless kind is promise), note, contract_check.
