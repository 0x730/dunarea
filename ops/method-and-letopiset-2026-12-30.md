# Method and Letopiseț adoption · 30 December 2026

## Intent, context and acceptance

The owner asked for the Ops reader and working method adapted to Monitor
Dunărea, then a live source review, updates where warranted, conditional
redeployment and publication of all changes. This first checkpoint covers
the working method and local reader. A separate dated note will carry the
live review and any release. The starting tree was clean. Local, tracking
and remote `main` agreed on `aa04335fd3aebf73b04fa04cb9f0e47f1f763d22`.

The published Ops `main` was `dfa668ddc7ed7cddfd702475a8bb7fa5b30ba065`.
Read its governance-refresh entrypoint, catalog, direction register and page,
Danube process guidance, Method 0.15 paper, handbook, adoption and cited
qualification records, Letopiseț specification and compact reader contract.
Neither adoption record showed an earlier Danube edition or freeze. The Ops
workspace had unpublished changes. Only the published pin governs adoption.

| Accepted outcome | Distinguishing evidence |
| --- | --- |
| Discover and repeat the local method | One compact record identifies the edition, adoption pin, measuring window, practices, holds and next step. A fresh agent can follow AGENTS and the existing Claude import to the local workflow. A later publication cannot silently move the pin. |
| Open the actual Danube documents | The optional launcher uses PATH or an explicit binary, passes only viewing options and propagates errors. Without the tool it gives setup guidance. Doctor and a loopback reader show the Danube profile, contracts, adoption and structure. No copied app, PM tree, installation or application dependency. |
| Preserve project controls | Keep the scientific, transport, optional AI, shared-host, receipt, test, review and release contracts. Check new instructions against an outdated observation, a failing check and a mismatched release. A document check cannot operate production. |
| Deliver reviewed source | Resolve findings, inspect push automation, publish only the agreed files through normal checks and verify the exact remote SHA. Reader and publication proof are separate from live data and release. |

## Plan before implementation

1. Reconcile [AGENTS](../AGENTS.md), [workflow](README.md#agent-workflow-and-source-handoff),
   [deployment](../DEPLOY.md), [API](../API.md) and [methods](../METODE.md)
   with the published practices. Record the missing behaviour and review the design.
2. Use a private, dependency-free root package with a single optional docs
   command and a named compact `letopiset.json` profile. Check the six
   existing root documents and `docs` against the standard allowlist. Keep one adoption record in
   `docs/adoption.md`, the compact Doctor location. Link the existing `ops/`
   procedures and this evidence through the public repository where the
   viewer cannot serve them. Update AGENTS, README, ops/README and Unreleased.
3. Root owns all edits, tests, local services, scratch output and Git. Run
   the full local gate, document, configuration and launcher checks. Review
   the exact candidate and reconcile evidence before publishing. Retain the
   manual fallback. No new hooks, shared settings or Ops changes.
4. Continue separately with live source checks and any justified correction.
   Stop at unexpected remote work, resource mismatch or an unverified release
   gate. Preserve the previous release and data. No paid inference, real
   alerts, recovery drill or unrelated host work.

The dated note is the durable plan in this execution session. Independent
reviewers use fresh contexts at top/high for design of the new controls and
for ordinary and separate control review at delivery. They can read this
checkout, published reference text, diff and sanitized evidence only. They
report findings to root and leave edits, execution, network and Git delivery
to root.

## Design and initial evaluation

The operator controls scope, the maker selects and verifies a candidate,
reviewers assess it, and Git and Forge return distinct identities. Adding
a docs command and review rules affects agent instructions and controls
(S6/S8). A premature publish, a suppressed failure or treating a viewer
status as approval could pass an unreviewed change. Preserve failed attempts,
check all stage exits and reject an unreviewed or mismatched candidate.
An unintended docs root could expose unrelated material. Restrict the
workspace, inspect rendered routes and verify absent surfaces. Trust only
the operator's local viewer installation, never an installer fetched by
the command. Reverting the adoption change restores direct Markdown use.

At baseline `letopiset check . --json` exited 0 with compact layout, three
passes, ten noted omissions, one informational result and no embedded app.
It returned a null edition. No launcher, adoption record, refresh instruction
or current resume line existed. These fail the requested adoption even though
the existing files are structurally valid. Git used `.git/hooks` with only
samples (`core.hooksPath` unset, lookup exit 1). The two initial remote
queries failed on sandbox DNS, then both returned the pins above (exit 0).
The sandbox port probe exited 1. The authorized `letopiset --print-config .`
retry exited 0 and selected the root, with the local shim in dev mode.

Stage 1 (fresh Codex, inherited model, high) found two issues. The optional
`documentPolicy` would disable edition detection and all but one check.
Use the standard compact allowlist and verify the actual inventory. Also,
the existing Ops `letopiset open .` starts a loopback reader but the same
CLI accepts installer flags. It lacks a project-bound shortcut that rejects
those operations. Add `ops/letopiset.sh` for `npm run docs` with only
`--port N` and `--print-config`. Check with an inert stub before using
the trusted binary. No runtime, package install or provider operation follows.
The pinned reader in an isolated scratch checkout returned 200 for `/` and
`/structure-check` but 404 for `/docs/adoption`. The process was stopped.

## Candidate and evidence

The [adoption record](../docs/adoption.md) maps P01–P13 and the
qualified changes to their local owners. The published entrypoint rehearsal
(0171/0173/0176), W12, measuring-window and 0.14 exercises and promotion
(0271/0293) support the procedure. The Vornic pilot is separate and still in
progress. The release rollout (0131) keeps Danube separate. The existing
writer matches its [September source](release-receipt-evidence-2026-09-10.md)
at SHA-256 `62b385d083478c568e3988f8f56da3546f1436c8e0680e33c8349d7e3b84c48d`.
The later kit change concerns `release.json`, absent here. Keep the existing
receipt and semantic version. Neither a client refresh skill nor a hooks
framework was installed. No claim of fresh client instruction loading.

The ten files other than this evolving evidence note have combined
`git diff --cached --binary aa04335 -- . ':(exclude)ops/method-and-letopiset-2026-12-30.md'`
SHA-256 `63a5f6b33df0ee05b5afab72dafb87d280b1c53c5b7e1e523c3b28cb72375ed9`.
No runtime, data, API, scientific or release-version change. Ubuntu 24.04,
Python 3.12.3, Node 24.13.0. Checks were manual.

| Check | Observed result |
| --- | --- |
| `python3 -m unittest discover -s tests -p test_letopiset.py -v` | Before implementation exit 1, nine failed cases because the shortcut was absent. After implementation exit 0, three tests passed. `bash -n ops/letopiset.sh` exit 0. |
| `npm run --silent docs` with controlled executables | Missing binary exits 0 with guidance. Installation flag rejected with exit 2 before invocation. A failing executable returns 1. PATH `--print-config` exit 0 selected this checkout in compact mode. |
| `letopiset check . --json` | Installed and pinned checks exit 0. Edition 0.15, window active, five passes and nine intentional omissions, zero warnings, missing or unsafe checks. The pin was rechecked after the local Ops branch advanced. The installed skill differs on card guidance only. No global edits. |
| `npm run docs -- --port 5097` with the pinned reader | Isolated dev mode, sidebar limited to Danube. A first curl timed out during compilation (28, parser exit 1). Retry with a longer limit exited 0. Home, structure, adoption, README, AGENTS, API, METODE, CHANGELOG, DEPLOY and search returned 200. Search found the record. The absent PM board and out-of-scope ops route returned 404. Intentional Ctrl+C after verification returned 1 through npm. |
| Chromium navigation | The offline wrapper lacked cached registry metadata and the installed CLI's default browser was absent (exit 1). Using the installed CLI and available Chromium, open, sidebar click, snapshot and close exited 0. The adoption page rendered at the pinned revision with zero browser errors and four development warnings about font preload and scrolling. |
| `python3 -m unittest discover -s tests -v` | Sandbox exit 1, 187 tests in 21.900 s with five Git receipt failures. A Node Git probe reproduced EPERM despite status 0 (probe exit 1). Normal subprocess access cleared it (probe exit 0). Unchanged full retry exit 0, 187 in 21.761 s, no skips including OpenSSL. Embedded JS ran with the suite. |
| Direct document evaluation, `git diff --check`, `git diff --cached --check` | Exit 0. Checked local links and anchors, the import, 22 Bash blocks with parse-only Forge substitution, the adoption YAML and both JSON files. No operational example executed. |
| Publication preflight | `git fetch origin main` exit 0. A first read assertion expected a string repository (exit 1). Checking the nested URL, branch and status exited 0. Forge Quick Deploy off, installed main, GitHub workflow count zero, remote still at the baseline. |

Walkthroughs under the [local workflow](README.md#agent-workflow-and-source-handoff):
a bulletin from today or yesterday without discharge is unknown. An older
bulletin stays stale even if the download succeeds. Changing a forecast alone
must preserve both results. An ordinary new edition is
held during this window, and a held report stays stopped. A later diff check
cannot turn a failed suite green. A changed candidate needs affected review
again. A finished deployment with another SHA fails acceptance. These are
contract readings, with no simulation of a live incident or provider write.

## Independent review and repair

The initial 11-file diff SHA-256 was
`c73453ada437f87c1a6f606ea539a62e4d460eb41f25b3e12af5f89d0d056ca9`.
Design, ordinary and separate W12 reviewers used fresh Codex contexts
with high effort and the inherited model. The launcher exposes no independent
model-ID readback. Root alone ran checks.

- Ordinary review identified the missing age qualification on INHGA.
  Corrected the workflow, Unreleased and walkthrough to match API §5 and
  the two cases in `tests/test_freshness.py`.
- W12 found that inherited `CDPATH` could redirect the relative npm entrypoint.
  A temporary second directory reproduced it before repair (focused exit 1,
  one failure). Clearing `CDPATH` bound the same invocation to this checkout
  (focused exit 0, four tests). The workflow now requires invariant or
  transformation checks and reachability before severity. The relative
  invocation demonstrates actual reachability and a directory invariant.
- Full local retry after repair exited 0, 188 tests in 9.081 s without skips.
  Document checks exited 0 with 111 links, 22 examples, one YAML header and
  two JSON files. Rechecking the actual launcher inputs requires no new
  install. No Danube deployment, alert, backup or restore in this checkpoint.
