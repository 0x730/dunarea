# Live sources and delivery, 30 December 2026

## ICE and baseline

The owner asked to update the sources, review production, push all work
and redeploy if data or runtime changed. This follows the
[Method and Letopiseț adoption](method-and-letopiset-2026-12-30.md).
Ordinary and separate controls re-review found zero required corrections
on the full adoption diff SHA-256
`2205b8f382251df47bd08f6944d78904a372c2b6c85950efa9c9b7618c0db8cf`.
Both used fresh Codex contexts with high effort and inherited model, without
independent model-ID readback. Quick Deploy was off and zero GitHub workflows
were registered. Normal commit, push and readback exited 0. Clean main, tracking
and GitHub all matched `89c237f00eaaefe0305465c0ae5449f3d8922fdf`.
No active hook or custom hooks path. The runtime still served
`6e3bb9afc73cdcf361739c66ddea82f0c7e42012`, version 1.1.2.

At 01:24–01:27 UTC health and the core data responded. The public monitor
(`python3 ops/source_freshness.py --base-url https://dunarea.info --status-file <scratch> --timeout 55`,
no alert) exited 1 across 16 endpoints. ANAR maintenance failed, both
HydroWeb calls timed out and the three old DanubeHIS Q dates matched the
publisher tables exactly (Gönyű 13 August, Podari 18 December, Hoghiz
20 December). INHGA reported 5,000 m³/s at Baziaș for 29 December.
EDO capabilities and service page both gave CDI 1 December and soil
11 December. Keep the existing observation limits and warnings.

## Contract and durable plan

Follow [API §5](../API.md#5-prospețime), [methods](../METODE.md) and
[deployment](../DEPLOY.md). Preserve transport, scientific provenance,
optional h5py and manual AI. Root owns the checkout, tests and output.
Native Plan mode was unavailable. No provider settings, manual job runs,
mail, destructive recovery or other repository writes.

1. Get independent design review for S4 external input and S3 delivery.
   Demonstrate the failures first in isolated Python and Node tests.
2. Repair `connectors.py`, composed reports in `server.py`, `anomalii.py`
   and `romania.py` as needed, and the dashboard in `static/app.js`.
   Check these outcomes in the APIs, reports and reader views.
   - A valid ANAR list with no national bulletin in 120 days means
     unavailable context. The 11 December project announcement was the
     only post. Today the connector throws, the public route returns 502
     (curl 22) and maintenance fails. Keep malformed responses, HTTP errors
     and fallback distinct. Never archive absence as a measurement or treat
     future, stale or older than 14 days as current.
   - Reconcile the [SNN report](https://nuclearelectrica.ro/ir/wp-content/uploads/sites/3/2026/11/RC-U1-decalare.pdf)
     by its exact digest. Read the one-page PDF and visually checked its
     announcement. On 11 November SNN scheduled U1 reconnection for 13
     November after repairs. No completed event, U2 status or water cause
     follows. Preserve the three-day rule. Newer operational reports across
     year boundaries or changed bytes must require review.
   - The previous CDSE STAC feed returned empty windows for both layers.
     Its COG and NetCDF collections stopped in September. The official
     [successor catalog](https://dataspace.copernicus.eu/news/2026-12-9-replacement-current-stac-catalogue-api-sfeos-stac-api)
     and OData agreed on snow 29 December and soil 27 December. Both public
     previews returned PNG. Use only these two fixed STAC origins with the
     same collection, bounding box, lookbacks and capped reads. Account for
     the announced 12 January switch. Validate the returned product, date,
     HTTPS thumbnail host and redirects. A missing layer must clear its
     previous map. Keep context separate from flow observations.
   - HydroWeb and GRACE retries returned stale copies after 40.50 and
     40.33 seconds. The provider home and news timed out (curl 28).
     Limit catalog waits without changing the authenticated destination,
     asset limits, cache keys for observations or retry policy. Reevaluate
     station ages at read time. Expired delivery cannot support the
     satellite signal. Carry fallback into reports and UI, keeping GRACE
     explicitly historical. Test fresh, stale, future and partial cases.
3. Check live public responses against isolated parser replays, the suite,
   changed docs and both diffs. Refresh derived cache keys whose semantics
   changed. No SQLite purge. Reconcile documentation and Unreleased.
   Obtain fresh ordinary and separate controls delivery reviews. Repair and
   rerun affected checks. Stop for unresolved required findings.
4. Recheck push automation and remote, push through normal hooks, verify
   exact SHA. Only the operator-authorized Danube site may deploy. Read
   Forge site, script, jobs, process and current deployment first. Stop for
   wrong target, competing deploy, changed ref or failed gate. Submit once,
   poll that ID and reconcile its SHA, host receipt, verifier, public health,
   source APIs, browser, maintenance and scratch monitor. A timeout does
   not authorize a duplicate submission. Preserve the shared host and
   previous release. Record evidence separately from recipient or restore proof.

## Design review before implementation

Independent fresh Codex design review at high effort on `89c237f`
(inherited model, no independent model-ID readback) raised four issues.
Accept all four as additional checks.

- A digest alone cannot earn a verified badge. Require audited bytes and
  successful delivery. Even a recent scheduled event cannot establish operation.
- Share a catalog time budget below the browser's 45-second wait. Test both
  sides of cutover, empty and failed alternatives, expired fallback, cleared
  maps and binding by product identity, including same-day replacements.
- A full page of 100 unrelated ANAR posts cannot prove absence. Treat that
  and malformed data as incomplete retrieval.
- Retain deployment `78624979` at the baseline runtime SHA as the recovery
  reference. Check runtime VERSION and release label against the candidate.
  The initial plan to follow September’s untagged deployment was
  superseded by the versioned release decision below. Stop acceptance for receipt, runtime SHA or verifier mismatch, or
  lack of warmup after 10 minutes. Allow 40 minutes for first maintenance.
  Recovery requires separate authority. Track existing publisher gaps
  apart from any new regressions.

## Verification before delivery

- The public no-alert monitor repeated at 07:37:58 UTC with a 90-second
  timeout (exit 1). ANAR maintenance still failed. HydroWeb and GRACE
  returned stale copies and the same three Q dates remained delayed.
  The CDSE collection list request with limit 1000 returned 429 (curl 22).
  A later request for 500 returned 443 collections (curl 0). The fixed
  product calls, independent OData comparison and both PNG reads exited 0.
- Before implementation, `python3 -m unittest discover -s tests -p test_source_refresh.py`
  exited 1 (13 tests, 13 failed subcases and 4 errors). The browser test
  selected through `test_freshness.py -k browser_refresh` exited 1. After
  the first repairs both exited 0. The full suite exited 0 with 201 tests
  in 13.509 s. Additional cases reproduced acceptance of a mismatched
  layer, replacing valid history when every series failed, treating a
  schedule as operational with contradictory input, and a verified badge
  on a stale composed report (focused exits 1 and 1). Repairs require a
  matching product in the layer path, at least one measured level and
  independent schedule and delivery checks. Focused retries exited 0 and
  0 (14 Python tests and the browser gate).
- Replayed the actual public inputs twice using temporary SQLite
  databases (exit 0 on both). The archived INHGA parser gave 5,000.
  ANAR gave `no_bulletin`, no fallback and zero history writes. SNN
  matched SHA-256 `c6eb9f08caf347e812dc0a43c2a8d4c5ce9277dacb1a2dc2d7aa06c91922544c`
  and status unavailable. The 750 × 455 snow and soil PNGs were 104,395
  and 205,044 bytes. Their differing ratio from the shared EDO frame
  prompted preserving the native thumbnail proportions. The catalog
  budget limits new requests. Network timeouts apply per operation and
  cannot guarantee an absolute wall-clock response.
- The 13 files excluding this evolving evidence note have staged diff
  SHA-256 `2c1bca713a24558b3a50fcafdcfaeb2e9a298a66b494cb3c89b71fc681f6b0b2`
  against the clean adoption commit. `python3 -m unittest discover -s tests -v`
  exited 0 with 202 tests in 18.107 s, including Node and OpenSSL,
  no skips. `node --check static/app.js`, both diff checks and the
  document check exited 0 (six Markdown files, 81 local links, 14 Bash
  examples, no changed YAML). Checked current cache names, dates, source
  labels, tag wording and historical references separately.
- Initial Forge readback matched the dedicated script after joining shell
  continuations and normalizing whitespace. Automatic sourcing was off.
  The Danube process was running, four jobs installed and no deploy in
  flight. A non-interactive user change from the fleet SSH account failed
  (exit 1, password required). Direct site-user SSH exited 0. Deployment
  78624979, checkout, receipt, build marker and loopback SHA agreed on the
  recovery reference. No credentials were requested or changed.
- No delivery from this candidate yet. Review, remote comparison, explicit
  Forge deployment and post-deploy verification remain separate.

## Delivery review and second candidate

Two fresh independent Codex contexts, high effort, inherited model without
separate model-ID readback, reviewed staged SHA-256
`091185e73adbbeeae7101e86228cb03804bba04699ff2ce75ff025bae53a6494`.
They used files and read-only Git. Root ran the tests and applied the repairs.

- Ordinary review found a mismatched map ID returned 502. Return 400
  through `BadRequest`, leaving 502 for actual fetch failures. The same
  review found expired parent reports could retain a current ANAR label
  and GRACE synthesis. It also suggested clarifying the footer, now linked
  to installed revision and last tag separately.
- Separate controls review also found ANAR could survive midnight and the
  parent fallback, HydroWeb could remain eligible on an expired anomaly
  report, and PNG failures could reuse expired bytes. Recheck ANAR on
  delivery, including claim, missing evidence and details. Suppress stale
  satellite signals and require a successful PNG refresh. A negative fixture
  also reproduced the suggested supply wording issue. Preserve negation.
- Additional regressions before repair exited 1 in both focused lanes
  (Python 18 tests with six failures and two errors, including the missing
  age and wrong exception type, plus the browser gate). Both retries
  exited 0. Full suite exited 0 with 206 tests in 12.770 s and no skips.
- Chromium against the old production build exercised seven views in
  102 s. The browser check completed (exit 0) but CDSE returned 502 with
  both maps empty and the GRACE request failed. The Forge collection
  pagination check initially assumed an object for links (exit 1).
  Checking the actual `meta.next_cursor` returned no next page (exit 0).
- A further isolated replay failed its two-layer assertion (exit 1).
  Snow returned HTTP 429 and soil still worked. A later fresh snow
  query succeeded. One regression showed that a partial result would
  then hold that failure for six hours (exit 1). The two layers now
  cache independently, preserving the existing one-minute failure
  backoff. Focused 19-test and browser checks exited 0. The repeated
  isolated replay exited 0 with both original PNG sizes and hashes.
  Full suite exited 0 with 207 tests in 9.082 s, no skips.

The owner confirmed pushing and deploying an updated version. Use the
next patch **v1.1.3** for the runtime corrections since v1.1.2. The tag is
free locally and remotely. Keep the existing tag, semantic versioning and
Unreleased documentation entry. Push main and a new annotated tag together.
The runtime's exact identity must match the peeled tag, receipt and public
health. The evidence-only follow-up will not require another deployment.

The 15-file change excluding this note has staged SHA-256
`35e52ed954ddc0841423bfb068d469eb15c76319fdeae45b6aabed9b1c150126`.
Final local versioned suite exited 0, 207 tests in 11.193 s, no skips.
JS syntax, both diff checks, label comparison (VERSION, health, footer,
README and CHANGELOG) and documentation checks exited 0. The six changed
Markdown files still have 81 local targets and 14 shell examples. No
applicable YAML changed. Remote deployment and acceptance still pending.

## Second review and release candidate

Two new high-effort Codex reviewers independently read staged diff SHA-256
`9e3a49d042d4f8450b72336d2af03011d846cdd268f0d4622bf7e8d03750ea10`.
Same context and model limits as above. Both confirmed the earlier delivery
repairs. Ordinary review showed that declining reserves could override a
statement of sufficiency. Controls review reproduced a reversed assessment
with *nefiind suficient* and flagged the doubled verb in the earlier fixture.
Both raised the negation with *încă*. Readiness also needs a fresh report
and working responses because the warmup marker can predate a release.

The expanded test reproduced nine wording failures (Python focus exit 1,
browser exit 0). A separate regression reproduced reuse of the old parsed
answer from cache (exit 1). Restrict the assessment to explicit affirmative
or negative clauses. Leave unsupported, ambiguous and conflicting evidence
unknown. Check the national conclusion too. The UI distinguishes a shortage
from a trend. Use a new parsed ANAR cache key and preserve the archive.
Both focused checks exited 0 (20 Python tests plus browser). Replaying
the captured public list again returned `no_bulletin` (exit 0).

Against `89c237f`, the 15 files excluding this note have staged diff SHA-256
`7c94065f92b0339bff8448ccea73d1d68580f22c0a023147308e09475be19260`.
The full suite exited 0 with 208 tests in 32.790 s, no skips. JS syntax,
both diff checks and documentation checks exited 0 (six files, 81 local
links, 14 Bash examples, no changed YAML). No active hooks. Final review,
publication and runtime verification follow this checkpoint.

## Third review and scope of the ANAR assessment

Independent fresh high-effort Codex ordinary and controls reviewers
(same model limits) checked the full staged SHA-256
`ae623990ee7b37609a675750700e874869fafdced41ee3f0952dfafaff9bf415`.
Ordinary review showed a national clause followed by a comma and a
local shortage could be read as a national shortage. Controls review
showed a condition before a comma could become an unconditional fact.
Both arise from discarding the beginning of a sentence. No other required
findings. Stopped publication and referred both to the owner. They were
reproducible on fixtures, absent from the December source.

Rechecked [ANAR's 28 July bulletin](https://rowater.ro/2026/07/28/28-iulie-2026/)
through the public article and its JSON (post 50054, curl 0). The short
example missed the publisher's longer description of centralized supply.
The historical replay failed (exit 1). The 21-test focus failed ten
subcases (exit 1, browser 0). Limit recognition to one explicit assessment
in a complete national sentence. Unrecognized wording stays unknown.
Test both comma cases through the parser and the national conclusion.
The July replay then passed for its own date and expired correctly in
December. Today's list still gives no bulletin (exit 0). Both focused
checks passed (exit 0 each).

The repair in API, parser and tests has diff SHA-256
`2a02902981d9d6aa506af1f459104ea84beb04a9da059382ae9983f294f51356`
against the reviewed tree `feadec94732b38c7eb25f9978d95c94e0aaa4452`.
The 15 files excluding this note now have staged SHA-256
`c47817fca2cfe1ed277136db4f27df1578a663a7eae113370c72c6ab316b3123`
against the adoption commit. Full suite exit 0 with 209 tests in
26.678 s and no skips. JS syntax, both diff checks and documentation
checks passed (exit 0). Hold delivery until independent verification of
the corrections closes both findings.
