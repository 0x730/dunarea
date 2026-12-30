---
title: "Monitor Dunărea · Method and Letopiseț"
edition: "0.15"
adopted: "2026-12-30"
opsPin: "dfa668ddc7ed7cddfd702475a8bb7fa5b30ba065"
cards: false
frozen: true
---

# Monitor Dunărea · Method and Letopiseț

Danube adopted **Method 0.15** on 30 December 2026. Start with the
[project guide](../README.md), [deployment contract](../DEPLOY.md) and
[current handoff](https://github.com/0x730/dunarea/blob/main/ops/README.md#agent-workflow-and-source-handoff).
In a checkout use the local `ops/README.md` and the dated note it names.
GitHub links show published work and may lag a local candidate.

## Read this workspace

Run `npm run docs` from the checkout with Letopiseț on PATH, or set
`LETOPISET_BIN` to a trusted executable. No project install is required.
Use the printed loopback address, open **Structure check**, then follow
[API](../API.md), [METODE](../METODE.md) or [CHANGELOG](../CHANGELOG.md).
The compact reader indexes the supported root documents and this page.
Use the [operations index](https://github.com/0x730/dunarea/tree/main/ops)
for the runbooks and [adoption evidence](https://github.com/0x730/dunarea/blob/main/ops/method-and-letopiset-2026-12-30.md).
The reader does not serve the `ops/` or `data/` trees. It needs no production
connection. Closing the reader leaves the source Markdown available.

## What applies here

The published Ops catalog and the initial comparison both use
`dfa668ddc7ed7cddfd702475a8bb7fa5b30ba065`. The qualified changes in
`method-0.9` through `method-0.15` apply as follows. The four 0.14 core
items are included once. The dated notes distinguish policy from execution.

| Practice | Danube implementation and limits |
| --- | --- |
| P01–P03 · Instructions, resume, planning | [AGENTS](../AGENTS.md) is canonical. CLAUDE imports it. One current pointer in `ops/README.md` leads to a dated ICE, acceptance, plan, decisions and evidence note. Intent labels are optional. No card migration or client skill installation. |
| P04–P05 · Contracts and design | Reconcile API semantics, scientific limits, data path, browser states, tests and guide together. Preserve verified transport, optional GRACE support and operator-only AI. |
| P06 · Outcomes | Follow one observation from publication through parsing, cache and API to the visible result. Keep delivery age and sample age separate. Trace failed and recovered transitions across steps when they affect acceptance. |
| P07 · Verification and review | Use focused checks while editing and the full local gate before delivery. Apply W12 review by class and local paths, with fresh top/high reviewers. No skipped suite, automatic hook or Vornic enrollment is inferred from this edition. |
| P08–P09 · Local adaptation | Danube is cardless. The generated plan, including `living-plan-1.3`, paths engine, trailers and weekly acceptance machinery do not apply. Dated evidence, manual review and operator decisions remain binding. |
| P10–P11 · Release identity | Retain semantic `VERSION`, release tags, exact Git SHA, Python-to-Node receipt and host verification. The separate fleet calendar-version cutover remains outside this adoption. The fleet boot receipt does not apply to this Python service. |
| P12 · Continuity | One owner for tests, output and integration. Bound work by available review and verification capacity. Record interruptions, resume points, release recovery triggers and lessons from real incidents. |
| P13 and reporting | Decision triage is proposed. Project feedback reporting is held. Do not send reports or create another approval queue. |

## Refresh governance

1. Recheck the local instructions, candidate, decisions and holds. Resolve
   the published `main` of the sibling Ops checkout with
   `git -C ../ops ls-remote origin refs/heads/main`, verifying the canonical
   `boostit/ops` source. Read `0x730/spec/prompts/governance-refresh/README.md`
   and `catalog.json` there with `git -C ../ops show <pin>:<path>`. Use a
   private scratch Git snapshot if the object is absent. Leave Ops unchanged.
2. Before evaluating updates, apply step 5 of that entrypoint using
   `0x730/PM/direction.json`, `0x730/PM/fleet-direction.md` and the latest
   owning adoption. This first cardless window excludes 2026-W53. Measure
   four complete weeks, 4–31 January 2027, with **1 February** the earliest
   comparison. Reconcile central readback and Git before changing editions.
   The window covers method updates only. Product work continues.
3. Keep the adoption pin fixed during the window. Use the latest publication
   for discovery and stop any held or withdrawn update. Read ordinary method
   text at the adoption pin. Only a qualified defect fix or an explicitly
   released update can cross the window, limited to its declared delta and
   evidence at a verified ancestor `filesAt`. An unknown or conflicting pin
   retains installed rules and permits only qualified, outstanding defect
   fixes with valid evidence. Report unknowns and holds.
4. Compare the qualified catalog and evidence with current local practice.
   Record a new considered pin separately. Apply eligible changes under the
   local workflow and preserve stronger controls, actual decisions and prior
   proof. Reuse unchanged bindings. No new commit is needed for an unchanged,
   completed refresh. A later edition requires the owner's decision.
