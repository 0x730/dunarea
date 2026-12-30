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

## v1.1.3 delivery and live findings

Fresh independent Codex verification closed both third-review findings.
Ordinary and controls reviewers separately verified the repair and full
staged diff SHA-256 `de5ef5e4ff89a25121005073ad1fbd440db5fcde956cf6cef32d24cc7249779b`.
Same high effort and read-only limits as above. Zero unresolved required
findings before delivery.

- Forge site 3331936, repository, branch, script, process and four
  dedicated jobs matched. Quick Deploy and automatic sourcing off,
  zero GitHub workflows. Git checks, commit, tag and atomic push exited 0.
  The last shell comparison in the readback failed (exit 2, tab split
  the operands). Repeated only the readback with parsed ref pairs (exit 0).
  Local, tracking, remote main and peeled tag matched
  `19231162badcb61738e2385525d272fd78719f9f`, annotated tag object
  `c1e36160a869c737cc41af50cb5058090b303dc2`. Clean checkout.
- One explicit Forge deployment **87078793**, queued, deploying, finished
  08:03:44–08:03:58 UTC, same SHA. Separate log readback showed the
  receipt before 209 passing tests in 4.802 s, process restart, active
  87078793 and previous 78624979 retained. Host checkout, build file,
  receipt, loopback and public health matched. Report age initially null,
  then 3.8 s at uptime 30.5 s. Warmup true. Forge and SSH checks exited 0.
- Host `ops/verify_deploy.sh` per DEPLOY §8 exited 0 with 23 passes,
  no failures and four warnings. UFW state unreadable as the site user.
  Three schedules invisible in that crontab. The dedicated Forge records
  matched. Local integrity and authenticated off-site check passed.
  No recovery, mail test or private configuration change.
- A default Python static request returned 403 (exit 1). The curl comparison
  found extra HTML bytes (exit 1). The only addition was a `cdn-cgi`
  script at the closing body. The remaining page, JS and CSS matched
  the tag byte for byte (exit 0).
- Initial report had 22 sections without section errors, snow only.
  First desktop showed one layer. The immediate second browser hit
  the edge 429 limit (combined exit 1). Soil recovered independently
  at 08:05:31 UTC. Separate retries showed both 750 × 455 images,
  29 and 27 December. Both rendered 5,000 m³/s, the verified SNN
  schedule, no recent ANAR bulletin and expired satellite delivery.
  No pending requests failed or panel errors appeared on these retries.
  Desktop passed the seven views (exit 0). Phone failed the width check
  on România (exit 1, 731 px overflow at 390 px).
- No-alert scratch monitor at 08:08 UTC, timeout 90 s, returned 1 for
  stale data across 16 endpoints. Zero failed checks. Same three late
  gauges and two satellite fallbacks. At this point no scheduled
  maintenance cycle had run on this process.

## Mobile correction, ICE and plan

Keep the România view readable on phones. The existing CSS contract states
that operational history rows become labelled cards through 640 px, with
wider tables retaining their own scrolling. The 1,080 px minimum existed
in v1.1.2. The 390 px live check reproduced it on v1.1.3. Preserve the
labels, source links, data and desktop table. Avoid hiding clipped text.

Root owns tests, generated output, deployment and integration. Reproduce
offline using the browser, public România response and existing renderer.
Check the breakpoint on both sides, a narrow phone and desktop. Limit
changes to CSS, version and release documentation. No new boundary,
dependency, endpoint, configuration or provider change. Existing S3
release procedure and prior design apply. Use independent ordinary and
controls delivery review for this live issue. Full local checks, reviewed
push and explicit deployment as above. Use the next available patch
v1.1.4 and preserve the original tags. Last working reference is 87078793
for source and desktop behavior, with the mobile defect documented.
Stop on mismatched identity, failed gate or readiness regression. Verify
the public assets, live endpoints, desktop, phone and the first scheduled
cycle on the final release.

The v1.1.3 snapshot returned the previous copy marked refreshing at 339 s,
then a fresh copy generated at 08:10:11 UTC with both layers, no bulletin
and 22 sections without section errors (curl checks exit 0).

Isolated Chromium loaded the local page, styles and România renderer with
the public response, without starting a service. The initial evaluation
exited 1. Document width was 1,121 px at 320, 360, 375, 390, 430 and
640 px. Resetting only the operational table minimum still failed (exit 1).
The tributary observation table kept a second minimum of 1,040 px.
Apply the reset to the shared stacked table layout inside the existing
mobile media query. With that rule the browser exited 0 at all six phone
widths plus 641, 768, 900, 1,024 and 1,440 px. On phones both tables
matched the inner card width, all 65 labels and ten history links remained,
and zero data cells overflowed. Above 640 px the two desktop minimums and
scroll containers remained. No global clipping.

Five files excluding this note, staged SHA-256
`659de0a3a23a9f88d2868cb96e3d8fb423af549684e2f8503adeaeb88159acb9`
against v1.1.3. The full local suite exited 0 with 209 tests in 32.361 s
and no skips. Both diff checks, label comparison and documentation checks
exited 0 (three Markdown files, 44 links, six shell examples, no changed
YAML). No active hooks. v1.1.4 review, delivery and readback pending.

## v1.1.4 delivery

Two fresh high-effort Codex reviewers independently checked staged
SHA-256 `b853f7b0a2b2f30f25320b588f4d4caeb5a627f472db1b7881e7d5ab9c670f3c`
against v1.1.3. Ordinary and controls findings zero. Same read-only and
model-ID limits. A local preflight still searched the new footer for an
escaped v1.1.3 literal (exit 1). Fixed the comparison and reran the
preflight (exit 0). Site, GitHub workflows, process, script and jobs
confirmed unchanged. No competing deployment.

- Commit, annotated tag, atomic push and exact ref checks exited 0.
  Clean main, tracking and peeled v1.1.4 matched
  `d53edc6cb510b43b039a663d71b17b874ba8b3ae`, tag object
  `993ba652313a823d1d8244be9b5865cf6a3e823f`. v1.1.3 unchanged.
- Explicit Forge deployment **87079516** queued, deploying, finished
  08:14:04–08:14:19 UTC. Same commit. Log showed receipt then 209 tests
  in 4.876 s, OK. Process restarted. Active and 87078793 retained. Host
  revision, receipt, marker, loopback and public health agreed. CSS, JS
  and HTML matched the tag with the same edge inclusion as above.
  Provider, host, static and health checks exited 0. Warmup true, recent
  anomaly cache reused. The new versioned report was generated at
  08:14:14 UTC, all 22 sections populated and both layers present.
- Host verifier exited 0 (23 passes and same four warnings).
  Unprivileged check of the UFW unit showed enabled, active/exited,
  successful result (exit 0). Effective rules not independently read.
  Backup status OK at 03:15 UTC. The existing monitor ran at 08:17 UTC
  and reported fresh. Host hygiene healthy at 08:13 UTC.
- Separate 390 × 844 and 1,440 × 900 Chromium runs exited 0 (45 and
  17 s), zero horizontal overflow on all seven views, no HTTP, network
  or JS errors. Both maps valid, four charts, dated source warnings,
  verified SNN schedule and unavailable ANAR context as expected.
- Fifteen public data checks exited 0. The official bulletin, series,
  overview and report agreed on 5,000 m³/s for 29 December, confirmed
  by another independent source read. Separately, the model series agreed
  with the 30 December Baziaș model point at 4,394.42 m³/s. All 28 model
  points present. Source agreement and PNG comparison exited 0. Both
  public previews matched the publisher byte for byte. HydroWeb and GRACE
  fell back after 10.7 s and 10.8 s. Zero of 12 altimetry stations eligible,
  GRACE historical through August 2025.

## INHGA daily archive, ICE and plan

Before closing live review, comparing the previous 90 completed days found
84 published rows. The [official index](https://www.hidro.ro/bulletin_type/diagnoza-si-prognoza-pentru-dunare/)
contains dated titles with nonstandard links. Five expected URLs returned
404. Three first reads timed out at 18 seconds before retrying with the
existing 45-second per-operation budget. The [12 December bulletin](https://www.hidro.ro/bulletin/diagnoza-si-prognoza-hidrologica-pentru-dunare-la-intrarea-in-tara-si-pe-sectorul-romanesc-12-12-2026/)
uses *Bazias* in the observation and *Baziaș* in the forecast. Only the
forecast was recognized. All six full articles are available and contain
observations. Recover only verifiable gaps. Keep existing measurements,
models and forecasts separate.

Clean baseline v1.1.4 above. Root owns test, output, publication, data
refresh and deployment. The owner requested refreshed data, push and
redeploy. Existing `connectors.inhga_bulletin` fetches the latest index
and article and writes the daily row and short-lived cache.
`inhga_bulletin_for` builds a fixed URL, caches a result or failure and
honors the retry windows. `inhga_backfill` normally retries recent misses.
They cannot resolve articles whose date is only reliable in the heading or
retry a confirmed parser miss on demand. No new public endpoint, job,
credential or database purge.

1. Independent S4/S3 design check before widening the parser. Demonstrate
   the misses and false attribution paths in isolated tests first.
2. Recognize both spellings in observation, trend and forecast boundaries.
   Resolve dated daily headings under the same verified HTTPS publisher,
   cap lookups and verify the fetched article date. Reject ambiguity,
   invalid dates, future or wrong-day material, wrong host and unverified
   observations. Keep existing 30-minute and archive retry policies.
3. Use only a bounded missing-day repair, with no overwrite of a successful
   observation. Verify the adjusted report against the updated daily series.
   Restore no database, edit no secret or provider configuration and send
   no mail. Apply the same independent review, suite, Git, deployment and
   acceptance gates above to this source update. v1.1.4 is the working
   fallback. Stop for wrong revision, changed data outside scope or a
   failed verification. Verify maintenance on the final running process.

Independent fresh Codex design review at high effort on v1.1.4 (same
model-ID and read-only limits) added four acceptance controls.

- Use the daily title and its own link, then check the full article's
  daily heading and date on both paths. Keep the current read to one list
  and one article. Same-host HTTPS throughout, including redirects.
- Normalize both spellings in observation, trend and forecast boundaries.
  Require discharge units. Changing only a forecast must never produce
  or alter an observation.
- Only a genuine 404 permits alternate lookup. Share at most five fixed
  index reads per batch, including failures. Protect measurements against
  concurrent success and late failure. Latest-bulletin corrections remain
  separate. Use the existing 45-second per-request timeout. Test malformed
  dates, conflicts, failed input, replay and partial batches.
- Site-user refresh only after matching the deployed revision, shared
  database and local calendar date. Validate all six articles before any
  archive write. Use an atomic missing-only write. The existing
  `cache_put` replaces a row, so a separate check outside the transaction
  cannot protect it. Confirm all previously measured days unchanged.
  The existing `anomalii.report()` builds the full six-hour result. Check
  for errors, independent `measured_vs_model()` agreement and sample counts
  before replacing that derived cache. Verify the five-minute snapshot
  after refresh. A successful scheduled job alone cannot establish
  historical completeness.

### Accepted scope and v1.1.5 candidate

The owner accepted **84 completed days** in production. This supersedes
the proposed manual production batch and derived-cache replacement.
Neither was attempted. Removed the experimental explicit repair helper
and its two batch-only tests. Keep the daily parser and protection
against concurrent writes for ordinary refreshes. The normal schedule
can discover a missing observation. No forced archive run, data
substitution, manual report write or guarantee of 90 days. The source
update follows the existing push and deployment instructions.

The public index showed a previous date inside some links, a repeated
slug and a trailing letter. Verified 100 dated titles from five pages,
nine complete articles and the latest listing. All 82 observations
present in both the current 90-day history and the published index
excerpts matched. The other two recorded days, 4 and 6 October, were
absent from those index pages and the standard URLs returned HTTP errors.
Preserve the records. The additional observations were independently
verified on the full articles.

| Bulletin | Baziaș m³/s |
| --- | ---: |
| 9 October | 1,200 |
| 2 December | 4,500 |
| 4 December | 4,200 |
| 10 December | 2,800 |
| 12 December | 2,800 |
| 27 December | 4,800 |

- Initial isolated archive tests exited 1, nine tests with nine failing
  subcases and one missing-method error. After repairs they exited 0.
  Existing checks for the cache version and timeout call sites failed
  (each exit 1). Updated the parsed cache expectation to v3. Count the
  four shared readers including the two new private helper call sites,
  retaining all five runtime requests and their 45-second timeout checks.
- Expanded focus caught a lost decimal-comma reading (exit 1).
  Fixed that and retested (exit 0). Both the captured replay and a
  fresh independent six-article retrieval against temporary SQLite
  passed (exit 0). Additional forecast boundary checks reproduced four
  incorrect readings with an explicitly named forecast or extra whitespace
  (exit 1). Strengthened the diagnosis stop conditions.
- Final candidate uses the existing backfill path. Focused
  `python3 -m unittest discover -s tests -p test_core.py` with
  `-k InhgaArchiveTests`, `-k inhga` and `-k every_hidro` exited 0
  individually (10, 15 and 1 checks). Temporary SQLite replay of ordinary
  backfill twice preserved all 84 previous days, recovered the six omitted
  days, and ended at 90 (exit 0). This is isolated proof only.
- Eight files excluding this note have staged SHA-256
  `11cbde984d2a2acc48783d15eee026d801fc1b76feee73daac38fbee4c1466bc`
  against v1.1.4. Full suite exit 0 with 219 tests in 15.913 s,
  including Node and OpenSSL, no skips. Both diff checks, label comparison
  and document checks exited 0 (five files, 51 links, seven shell examples,
  no changed YAML). No active hooks. Review, publication and deployment
  pending at this checkpoint.

### Daily bulletin review

Independent fresh Codex ordinary and controls reviewers (high effort,
read-only, same model limits) checked the staged diff SHA-256
`61619bb747d956a77625e70c8ee020e7d4d99197ef6c1616022dc44c3ea4bb46`.
Ordinary review showed a future change in the same sentence could be
misread as the observation. Controls review reproduced another future
clause and a downstream value. It also required rejecting conflicting
measurements, independently suggested in ordinary review. Added eight
failing subcases (focused exit 1), then required one diagnosis with
recognized wording leading directly to the discharge. Missing or
ambiguous measurements carry no trend. Both current and archive paths
now reject the cases. No other required findings.

The new tests passed but an older test caught a comma after an observation
time and comparison to the monthly average (exit 1). Allowed that punctuation
within the recognized phrase. Focused archive and earlier INHGA tests
exited 0 (11 and 15). All 88 available observations in the last 90 days'
index excerpts parsed, with 82 of 82 overlapping production values equal.
Captured replay of the five pages and nine articles again passed through
normal backfill in temporary SQLite (exit 0).

Eight files excluding this note now have staged SHA-256
`d5fa8be4f190424b801a0c96c9d57feb2214e8d58820c7a5f8e8d5ccceb09f8b`.
Full suite exit 0 with 220 tests in 10.492 s, no skips. Both diff checks,
version comparison and documentation checks exited 0 with unchanged
counts. Re-review and release readback follow.

### Final release boundary

Two fresh high-effort Codex reviewers checked SHA-256
`52c25fe46ece21c54176ed41313d8ec228e62f4bcf1e12a81eed78a7573cafc0`
under the same limits. Both closed the earlier examples and found that
a statement about a previous forecast could still match before the station
name. The controls reviewer also demonstrated a downstream forecast being
attributed to Baziaș. Require the complete station subject in the bulletin
before counting observations. Read value and trend from that same clause.
Limit forecast extraction to the recognized wording for the station.

The new tests reproduced nine failing subcases before repair (exit 1).
Retried focused archive and legacy INHGA tests exited 0 (13 and 15).
All nine captured articles matched both the observed and forecast values.
All 88 index excerpts parsed with the same 82 overlaps. Ordinary backfill
in temporary SQLite still preserved 84 and filled six (all replays exit 0).
Eight files excluding this note have staged SHA-256
`703cea01f6a8b8e29539bf6cee792c610cd69a23cdc4bbd7996ef5b44bc66a4f`
against v1.1.4. Full suite exit 0 with 222 tests in 12.618 s, no skips.
Both diffs, version comparison and document checks exited 0, same counts.

The owner requested a stop after this release. v1.1.5 is the final
candidate. At this pre-publication checkpoint independent verification,
remote tag, Forge deployment, receipt, public checks and maintenance remain
separate gates. The release tag records the reviewed source. Return the
live outcome to the owner and stop. No manual backfill, additional release,
provider setting change, alert test, AI run or restore drill.
