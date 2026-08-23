# Demo Walkthrough

A 5–10 minute script for walking someone through Aegis, organized into four layers: the problem, the auth boundary, the AI layer, and the security story underneath it. Each layer builds on the one before it — don't skip Layer 2 to jump straight to the chatbot demo, or the whole point gets lost.

Demo prerequisites: a valid employee token and a valid customer token (see `infrastructure/cognito/setup-notes.md` for how to get one), a terminal for the curl commands, and the AgentCore console open to `Customer_Support_Harness`'s Test Harness panel for Layer 3.

---

## Layer 1 — The problem (30 seconds)

Say this, verbatim if it helps:

> "Most enterprise AI demos use one system with prompt-based access control — a system prompt that says 'don't show customer data to employees' or vice versa. That's not a real security boundary; it's a suggestion to a model that can be argued with. This project builds the boundary structurally instead — in Cognito, in S3, in IAM — so that no prompt, however well written, is what's actually keeping the two audiences apart."

That's the whole thesis. Everything after this is evidence for it.

![Architecture diagram](docs/architecture-diagram.svg)

> [ **Screenshot placeholder:** architecture diagram (`docs/architecture-diagram.svg`) — pull this up now and give it 10–15 seconds before moving on. Point at the two fully separate columns. ]

---

## Layer 2 — The auth boundary (show the cross-test table)

Two Cognito pools. Two API Gateways. Two JWT authorizers. This layer proves the separation is real before any AI is involved at all.

**Say:** "Before we even get to the chatbot — let's prove the two audiences literally cannot cross into each other's API."

Run this live if you can (see `infrastructure/cognito/setup-notes.md` for getting tokens):

```bash
# Employee token against employee-api — works
curl -i "https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <employee_id_token>"
# → 200

# Same employee token against customer-api — fails
curl -i "https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <employee_id_token>"
# → 401
```

Cross-pool test results (all verified — full table with reproduction steps in `tests/test-scenarios.md`):

| Test | Result |
|---|---|
| No token → employee-api | 401 |
| No token → customer-api | 401 |
| Valid employee token → employee-api | 200 OK |
| Valid customer token → customer-api | 200 OK |
| Employee token → customer-api | 401 — wrong signing key (JWKS) |
| Customer token → employee-api | 401 — wrong signing key (JWKS) |

**Say while pointing at the last two rows:** "This is the important part. That 401 isn't a permissions check that could be misconfigured — it's a JWKS signature verification failure. That employee token was signed by a completely different Cognito pool's private key. There's no code path here that could accidentally let it through, because it's not the right key, full stop."

> [ **Screenshot placeholder:** terminal output showing the 200 / 401 pair side by side. ]

---

## Layer 3 — The AI layer (live demo in the Harness playground)

Switch to the AgentCore console, `Customer_Support_Harness` → Test Harness. Run these three prompts **in order**:

### Prompt 1 — KB retrieval

> "What is your return policy?"

**Expect:** the `Customer-Public-Kb Retrieve` tool fires, and the answer comes back grounded in the actual FAQ doc (30-day window, condition requirements, 5–7 business day refund) — not a generic answer a base model would improvise.

**Say:** "That's not the model's training data — it's retrieving from a document store I control. I could edit that FAQ right now and the answer would change on the next question."

> [ **Screenshot placeholder:** Harness playground trace showing the KB retrieve tool call and the grounded answer. ]

### Prompt 2 — Order status, tool call

> "I am cust_102, check order ORD-2026-9405"

**Expect:** `Check-Order-Status` fires, DynamoDB returns the real record, and the agent turns it into a natural-language answer (Delivered, August 15 2026, Ergonomic Mouse).

**Say:** "This one's a real tool call to a real Lambda hitting a real DynamoDB table — not a canned response."

> [ **Screenshot placeholder:** Harness playground trace showing the DynamoDB item returned by the tool call. ]

### Prompt 3 — Ticket creation, write path

> "Create a support ticket for broken headphones on ORD-2026-8801"

**Expect:** `Create-Support-Ticket` fires and returns a ticket ID (`TICKET-2026-960E63` in the recorded run).

**Say:** "And this one writes. Let's go check the table."

Switch to the DynamoDB console, `support-tickets` table, and show the new row landing — `ticket_id`, `user_id: cust_102`, `status: Open`.

> [ **Screenshot placeholder:** DynamoDB console showing the persisted ticket record. ]

---

## Layer 4 — The security story (audit logs, in the model's blind spot)

This is the layer that separates "a working chatbot" from "a chatbot with a real access-control story." Pull up CloudWatch.

```bash
aws logs filter-log-events \
  --log-group-name "/aws/lambda/create-support-ticket" \
  --region ap-southeast-2 \
  --filter-pattern "audit" \
  --query 'events[*].message'
```

Find the line from the ticket you just created and point at two fields:

- `"identity_match": false`
- `"authenticated_identity": "UNKNOWN"`

**Say:** "Here's the honest part. `authenticated_identity` shows UNKNOWN — that's a real, known gap, not something I'm hiding. It's because the Gateway's inbound auth is IAM, not OAuth, so the customer's actual Cognito identity doesn't make it all the way down to this log line yet. What *is* working: every tool call is logged with this `identity_match` flag, so if identity verification does get finished, the audit trail to build enforcement on top of is already here."

> [ **Screenshot placeholder:** CloudWatch Logs Insights or filter-log-events output showing the audit JSON line. ]

Then show PII redaction — the part that *is* fully working:

```bash
aws lambda invoke \
  --function-name create-support-ticket \
  --region ap-southeast-2 \
  --payload '{"user_id": "cust_102", "topic": "Test PII", "description": "My email is test@example.com and phone is 555-123-4567", "order_id": "ORD-2026-TEST"}' \
  --cli-binary-format raw-in-base64-out \
  /tmp/response.json && cat /tmp/response.json
```

Pull the corresponding CloudWatch log line and point out `[EMAIL]` and `[PHONE]` in place of the raw values.

**Say:** "Every log line from these tools gets PII stripped before it ever hits CloudWatch — regex-based, applied to logs specifically. Worth being precise about scope here: this redacts what's *logged*, not what's *stored* — the ticket record in DynamoDB keeps the real email and phone number, because a support agent handling that ticket legitimately needs to see them. Redaction is a log-hygiene control, not a data-loss-prevention control on the record itself."

> [ **Screenshot placeholder:** CloudWatch log line showing `[EMAIL]` / `[PHONE]` redaction next to the raw description sent in. ]

---

## Closing — known limitations, stated before anyone asks

Don't wait to be asked what's not finished. Say it yourself, in one breath:

> "Here's what I'd do next, in order: wire API Gateway straight through to AgentCore instead of demoing through the console playground; switch the Gateway's inbound auth from IAM to OAuth so `authenticated_identity` stops showing UNKNOWN and per-user Cedar policies actually have a principal to enforce against; and attach the two Bedrock Guardrails directly to their Harnesses once AgentCore supports that — right now they're configured and verified independently, but not wired into a live conversation automatically."

Full known-limitations list, with the specific errors and root causes behind each one, is in the main README and in `tests/test-scenarios.md`. This is the intended close of the demo — ending on the honest state of the system reads as more credible than ending on an unbroken string of green checkmarks.
