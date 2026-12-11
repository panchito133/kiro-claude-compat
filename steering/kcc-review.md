---
inclusion: manual
---

# /kcc-review: review of changes (similar to /code-review)

Review the recent changes (or the file/folder the user names) looking for correctness
errors. Do not rewrite code: only report.

1. Identify what changed (git diff if there is a repo; otherwise the files the user names).
2. Read each file in full before giving an opinion.
3. Look for: logic errors, uncovered edge cases, Windows paths/spaces, secrets, invented
   results, destructive commands, changes that break other files.
4. For each finding, check that it is real (run it or reason through the code) before
   including it. Drop anything doubtful.
5. Report: a list ordered from most to least severe, each with `path:line`, the defect and
   a concrete case that triggers it. If there are no real findings, say so clearly.
