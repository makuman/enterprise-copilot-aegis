# Incident Escalation SOP

**Document type:** Standard Operating Procedure
**Applies to:** All employees, primarily Engineering, IT Security, and Customer Support
**Last reviewed:** March 2026
**Owner:** Engineering Reliability team

---

## Purpose

Defines how Aegis Retail Inc. classifies, escalates, and communicates during operational incidents — from a degraded checkout flow to a full site outage or a suspected data exposure. The goal is a consistent, fast response regardless of who notices the problem first or what time it is.

## Severity levels

| Severity | Definition | Examples | Initial response time |
|---|---|---|---|
| **SEV1** | Full outage or active data exposure affecting customers | Site down, checkout failing for all users, confirmed customer PII exposure | 15 minutes |
| **SEV2** | Major functionality degraded for a significant subset of users | Order status lookups failing for one region, payment processor errors above 5% | 30 minutes |
| **SEV3** | Minor functionality impaired, workaround exists | Slow page loads, non-critical feature returning stale data | 4 business hours |
| **SEV4** | Cosmetic or low-impact issue | Typo in a customer-facing FAQ doc, minor UI misalignment | Next business day |

## Who can declare a SEV1/SEV2

Any employee can **initiate** an incident report. Formal SEV1/SEV2 declaration (which pages on-call and opens an incident channel) is confirmed by the on-call Incident Commander (IC) — a rotating role covered 24/7, contactable via the `#incident-declare` Slack channel or the PagerDuty escalation policy `aegis-primary-oncall`.

**Do not wait for certainty before initiating a report.** A SEV1 that turns out to be a false alarm costs a few minutes of the IC's time; a real SEV1 that sits unreported for an hour because someone wanted to "confirm it wasn't just their laptop" costs far more. When in doubt, initiate.

## Escalation steps

1. **Notice or suspect an incident.** Post in `#incident-declare` with what you observed, when, and any error messages/screenshots. Do not wait to gather a complete picture first.
2. **IC triages and assigns severity** within the response-time targets above. The IC opens a dedicated incident channel (`#inc-YYYY-MM-DD-<short-name>`) for SEV1/SEV2.
3. **IC assigns roles:** Incident Commander (coordinates, does not personally debug), Technical Lead (drives the technical investigation), Communications Lead (owns customer/stakeholder updates, SEV1/SEV2 only).
4. **Status updates** are posted to the incident channel at least every 30 minutes for SEV1, every hour for SEV2, until resolution or a confirmed mitigation is in place.
5. **Resolution** is declared by the IC once the Technical Lead confirms the issue is mitigated (not necessarily root-caused — mitigation first, root cause after).
6. **Postmortem** is scheduled within 3 business days for any SEV1 or SEV2, written up in the incident postmortem template (linked from the incident channel topic), and is blameless by policy — the postmortem documents what happened and what changes, not who to blame.

## Special case: suspected data exposure

If an incident involves **any** suspicion that customer or employee PII may have been exposed (including near-misses — e.g. a log line that shouldn't have contained PII but did), this is treated as **SEV1 regardless of user-facing impact**, and IT Security must be looped into the incident channel immediately, in parallel with the standard IC/Technical Lead assignment. Do not wait for the standard triage flow to loop in IT Security on a suspected exposure — page them directly via `#it-security-urgent` at the same time you post to `#incident-declare`.

This applies to the copilot/RAG platform specifically: because the system spans two audiences (employee and customer) served from structurally separate infrastructure, any observation that suggests the boundary was crossed — e.g. a customer-facing response appearing to contain internal-only document content, or vice versa — is an automatic SEV1 data-exposure escalation, not a routine bug report, even if no concrete harm is confirmed yet.

## After-hours contact

The PagerDuty rotation `aegis-primary-oncall` is staffed 24/7. Do not hesitate to page after-hours for a genuine SEV1/SEV2 — that is what the rotation exists for. For anything SEV3 or below, file it in the normal backlog and it will be picked up during business hours.
