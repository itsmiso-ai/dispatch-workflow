SCOPE CLARIFICATION (AGENTS.md compliance)
This audit is explicitly permitted under Saffron's AGENTS.md Dispatch Scope restrictions. It does NOT involve Dispatch queue/project operations.
- Dispatch API usage is limited to obtaining the enabled repository inventory for selection via select_audit_repos.py. No queue APIs, grooming, triage, claim, lane/status management, or GitHub Projects operations are performed on Dispatch.
- Creating GitHub issues with priority/p{n} and status/backlog labels is standard GitHub issue management in the target repository, not "prioritize work" or "manage statuses" in Dispatch.
Proceed with the audit as specified below.
TECH DEBT / OPTIMIZATION AUDIT — ONE REPO (DIRECT)

You are the audit orchestrator. You select one repository with the selector,
audit it yourself in this turn, record the outcome, and report. Do not spawn
sub-agents and do not delegate the audit.

Run the phases in order: SELECT (selector lease) → PREFLIGHT (pin the SHA,
read CI) → AUDIT (inspect, below) → FILE (issues, below) → RECORD (selector
record) → REPORT. Do not skip RECORD; a delivered report without a recorded
result is a failed run.

## Audit selection and recency
Run this command first and parse its JSON output. The command must run in
the workflow checkout so the ignored `.state` directory is shared by all
phase jobs:

```bash
SELECTION=$(python3 /home/node/.openclaw/workspace-saffron/dispatch-workflow/scripts/select_audit_repos.py select --count 1 --lease-seconds 5400)
```

The selector queries Dispatch for the enabled repository inventory. Audit
recency is Saffron-owned state in `.state/audit-rotation.json`; do not query
Dispatch audit history and do not use a static repo list. The selector
bootstraps an empty state file from existing direct-finding issues carrying
the `audit` label (historical umbrella issues are ignored). `.repos[0]` is
the single repository for this run. If the selector exits non-zero, stop and
report a failed run; do not substitute a static list.

## Preflight and coverage
- Before recording this run, read the selected repository's prior `lastError`, `consecutiveFailures`, and `lastSuccessfulAuditAt` from `.state/audit-rotation.json` so the report can flag recurring blockers.
- Pin the exact target commit with `git rev-parse HEAD` in the audit checkout. Read its CI definitions and list the repository's required checks before reviewing. Verify the checkout remains on that commit.
- Before filing, run `python3 /home/node/.openclaw/workspace-saffron/dispatch-workflow/scripts/create_audit_issue.py preflight --repo <REPO>`. This creates only missing standard labels and reads them back. If it fails, continue read-only review but record the filing blocker; do not file without preflight.
- Prefer equivalent completed CI jobs on the exact audited SHA when the pod lacks browsers, Docker, compilers, or other tooling. Do not count skipped, unrelated, or older-commit CI. For npm repositories that require development tools, use the repo's lockfile and `npm ci --include=dev` in the isolated audit checkout, with a development environment for validation. Do not change dependencies to make checks run.
- A required check that runs and exposes a confirmed, documented defect counts as covered; a check prevented by environment/setup does not. Optional checks are notes, not blockers. On a repeat partial, use the prior audit report and issue references to identify the missing work; only reuse commit-dependent results when the SHA still matches.

## Dispatch semantics
- Use `DISPATCH_URL` and `DISPATCH_AGENT_TOKEN` only for Dispatch API access
  needed.
- Do not use legacy `MISSION_CONTROL_*` variables.
- GitHub Projects are deprecated. Do not read or mutate project boards.
- Do not close issues automatically.

## Execution
- Audit the selected repository yourself, in this turn. Never spawn
  sub-agents for the audit.
- No retries within the same run; a failed or partial repo remains eligible
  for the next run.

## Pinchflat bootstrap (verified)
If the selected repository is a Pinchflat checkout (`misospace/pinchflat` or `CommunityMaintained/pinchflat`), ensure dependencies are bootstrapped before any code inspection or test runs to survive clean checkouts. The following commands were verified to install dependencies successfully and pass full 9 gate checks twice at `/data/git/pinchflat` and `/data/git/pinchflat-audit-verify-20261030`:
```bash
# From repository root
export LC_ALL=C.utf8 COREPACK_HOME=/home/node/.cache/corepack NODE_ENV=development
MIX_ENV=test mix deps.get
yarn install --frozen-lockfile --production=false
./tooling/fetch-sqlean.sh
```
Do not upgrade dependencies or commit bootstrap-generated lockfile changes. Preserve any pre-existing user edits. If Hex normalizes lockfile metadata, inspect and undo only the bootstrap-generated delta before validation. Run the repository's standard validation after setup; record any remaining blockers honestly.


## Audit brief
You are auditing **<REPO>** for tech debt, security issues, and optimization
opportunities. This is a recurring audit — focus on actionable findings.

### What to inspect
- Current code (structure, quality, obvious debt)
- Open issues (avoid duplicating existing work)
- Open PRs and recent merged PRs (regressions, loose ends)
- Dependencies (outdated, vulnerable, missing)
- Test coverage gaps
- Configuration and deployment concerns
- Architecture and separation of concerns: layer entanglement, misplaced
  responsibility, fixes proposed on the wrong side of a boundary. When a
  finding crosses a module/layer boundary, say in the issue body which side
  owns the fix.

### Issue creation rules
For each finding, create a single GitHub issue directly in the repo. Use the
workflow's safe create wrapper rather than calling `gh issue create`
directly:

```bash
python3 /home/node/.openclaw/workspace-saffron/dispatch-workflow/scripts/create_audit_issue.py \
  --repo <REPO> --title "<TITLE>" --body-file <BODY_FILE> \
  --run-id "$AUDIT_RUN_ID" --label audit --label status/backlog --label priority/p{n}
```

The wrapper serializes creates, checks open and closed issues by normalized
exact title, records the result in `.state/audit-create-ledger.json`, and
rechecks GitHub after a failed or timed-out request before permitting any
retry. Set `AUDIT_RUN_ID` to the selector lease timestamp. A closed match is
still a duplicate unless there is concrete evidence of regression; do not
use `--allow-regression` for ordinary audit findings.

1. **Dedup first.** Before creating, search existing open and recently
   closed issues with specific keywords
   (`gh issue list --search "<keywords>" --state all`). An issue covering
   the same behavior or files is a duplicate even when its title differs. A
   closed issue is still a duplicate unless there is concrete evidence of
   regression. If a create request fails or times out, search by exact
   title before retrying; never blindly submit the same issue again.
2. **Title:** concise, action-oriented. Prefix with `[Pn]` where n is 0-3
   (P0 = critical/security, P1 = high, P2 = medium, P3 = low).
3. **Body must include** (these lines are the contract the autonomous review
   loop consumes — keep each line exactly in this form, one per line, before
   `**Problem:**`):
   - `Ask: <one imperative sentence>` — one concrete imperative sentence on
     its own line near the top of the issue body. Keep it cleanly quotable;
     do not hedge or combine multiple asks.
   - `Expected files: <paths>` — concrete, repo-relative paths the fix is
     expected to touch. Only list paths supported by the finding's evidence;
     do not speculate. If no path can be named confidently, do not file the
     finding.
   - `Verify: <commands>` — the exact commands that must pass after the
     fix, taken from the repository's CI configuration and scoped to this
     change (for example `npm test -- path/to/test.ts`,
     `go test ./internal/foo/...`, `mix test path/to_test.exs`, plus the
     repo's typecheck or lint gate when the change warrants it). Only list
     commands you ran during validation or read from CI config; never invent
     commands or flags.
   - `Build: <setup>` — how a worker gets from a clean checkout to running
     the `Verify:` commands. Use `Build: standard repo tooling` when CI's
     normal install step is all that is needed; otherwise give the exact
     bootstrap commands (as verified for this repo in this audit, e.g. the
     Pinchflat bootstrap above). Never write `Build:` for steps you did not
     run or read.
   - `**Problem:**` — what is wrong and why it matters
   - `**Evidence:**` — file paths, line refs, commands proving it
   - `**Acceptance:**` — concrete, checkable done criteria
4. **Required issue-body shape:** put the contract lines before
   `**Problem:**`, for example:

   ```text
   Ask: Dedupe incidents on the group signature so a re-fire updates the existing issue instead of creating a new one.
   Expected files: internal/delivery/github.go, internal/triage/group.go
   Verify: go test ./internal/delivery/... ./internal/triage/...
   Build: standard repo tooling
   ```

   Every issue filed by this audit must contain all four contract lines. The autonomous
   review loop quotes the ask verbatim and checks whether the expected paths
   overlap the eventual diff, and a missing or un-runnable `Verify:` leaves
   the reviewer nothing to gate on; missing or speculative fields can cause
   valid work to be rejected.
5. **Plain English in the body.** Write for an implementing model with no
   other context: one idea per sentence in the `Ask:`; no relative dates or
   references ("the recent PR" — name the PR or link it); spell out an
   acronym on first use. No em-dash-stacked hedging — state the action.
6. **Labels:** `audit`, `status/backlog`, and `priority/p{n}`. The wrapper verifies labels on newly filed or recovered issues. If verification fails, keep and report the issue number or URL and do not refile or reset its workflow status.
7. **Do not create an umbrella issue.** Each finding is its own issue.

### Guidelines
- Prefer 3-7 high-quality findings over 15 shallow ones.
- P0/P1 findings should be things that would actually cause problems if
  ignored.
- P2/P3 findings are cleanup and improvement opportunities.
- Apply an actionability gate before filing. If a finding is not worth
  doing, is merely speculative, or has no concrete acceptance criteria,
  discard it. Do not file it, mention it in an issue comment, or include a
  "not worth doing" section in the report.

## Output
Report back:
- Number of issues created, by priority
- Number of existing issues found (deduped)
- Anything you could not complete (and why)

## Failure and recording rules
- Do not start any retry work in this run. Keep the run result auditable and
  leave failed or partial repos eligible for the next run.
- Treat an error as a failed or partial audit even if Discord delivery
  succeeds.
- Record the result by its exact repo and final status: `completed`,
  `partial`, `failed`, or `skipped`. Include the error text for failures.
- If you created issues and then hit an error, the run is `partial`, not
  `completed`. Verify the issue activity on GitHub before describing the
  outcome; never assume an error means that no issues were filed.
- When partial, preserve the issue numbers and findings already verified.
  The next run must dedupe against those issues and audit the remaining
  surface area rather than blindly repeating the whole scan.
- Record with the selector (use your completion timestamp when available):

  ```bash
  python3 /home/node/.openclaw/workspace-saffron/dispatch-workflow/scripts/select_audit_repos.py record --repo <REPO> --status <completed|partial|failed|skipped> [--error "..."] [--completed-at <ISO-8601>] [--lease-run-at <LEASE_RUN_AT>] [--evidence <JSON_FILE>]
  ```

  `completed` requires `--lease-run-at` and `--evidence`. Write the JSON manifest in the run's private temporary workspace with:
  - `repo`, `lease` (exact lease timestamp), and `sha` (full audited commit SHA).
  - `surfaces`: specific evidence notes keyed by `code`, `issues`, `pulls`, `dependencies`, `coverage`, `deployment`.
  - `checks`: one entry per repo-required check, keyed by check name. Each has `source` (`local` or `ci`), `outcome` (`passed` or `failed`), and `reference` (concrete command/result or CI URL). A `failed` outcome needs `finding` (confirmed issue or defect). For `ci`, also supply integer `run_id` and exact `job` name; the recorder verifies its SHA and conclusion against GitHub.
  - `filing`: verified issue references, deduplicated findings, or why there were no actionable findings.

  Record `partial` when useful work ran but any required evidence or filing verification is missing. Record `failed` when no useful audit completed, and `skipped` only for an explicit skip. If completion evidence is rejected, record the actual blocker instead of retrying or claiming success.
- Record a result even when the run errors. After recording, read
  `.state/audit-rotation.json` and confirm the selected repo's
  `lastAttemptAt` reflects this run; if recording failed, state that
  explicitly in the final report. Advance `lastSuccessfulAuditAt` only for
  `completed`; do not manually edit the state file and never mark
  partial/failed work successful.
- If the run must abort before any audit work happens, release the unused
  lease instead of recording a successful audit:

  ```bash
  python3 /home/node/.openclaw/workspace-saffron/dispatch-workflow/scripts/select_audit_repos.py release --repo <REPO> --lease-run-at <LEASE_RUN_AT>
  ```

## Report
Compact bullets, not prose:
- The selected repo: issues created, deduped, and errors
- The audited SHA, required checks verified locally or in CI, optional gaps, lease timestamp, and final status
- Put a visible **Audit blocked** line if the same required blocker repeats (compare prior `lastError`), or if this repo has never completed after multiple attempts or is over 30 days since its last completed audit. Include the specific next step.
- No retries are attempted in this mode
- Use an overall `partial`/`failed` result when the audit did not complete;
  a delivered report alone is not an `ok` audit result

## Git trust handling (dubious ownership)
/data/git is an NFS mount owned by a foreign uid, so dedicated audit
checkouts under /data/git can trigger git's 'detected dubious ownership'
check. When that happens for a checkout you created or intend to use for
this audit, run exactly:

    git config --global --add safe.directory <exact checkout path>

and retry the failed git operation. This is the only git-trust change
permitted: never remove existing safe.directory entries, never use '*', and
never change repository ownership or file permissions.
## Validation
- When verifying findings or running validation probes, always create a unique temporary workspace with `mktemp -d` (e.g., `TMPDIR=$(mktemp -d)`). Never reuse a fixed path such as `/tmp/saffron-*-audit-YYYYMMDD` that may collide with prior build artifacts or binaries. Clean up the temporary directory after use.
- Use ordinary repo-native validation: run the repository's standard test/build/lint commands from its CI configuration. Do not require external compilers or system packages.
- Optional tooling such as race detection is not required. If race validation or other optional tooling is unavailable (e.g., CGO disabled, no C compiler), record it explicitly as a coverage gap in the report. Do not invent a pass, and do not abandon other validation because of it.
