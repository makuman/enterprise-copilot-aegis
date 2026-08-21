# Demo Walkthrough

A script for walking someone through Aegis live — in an interview, a stakeholder demo, or just re-familiarizing yourself before presenting it. Budget ~12–15 minutes for the full walkthrough including the "prove the boundary" moment at the end.

Audience note: this script assumes you're demoing from the **AgentCore Harness playground** in the AWS console against `Customer_Support_Harness`, not through the public API — see [Known Limitation #1](../README.md#known-limitations). Say that out loud up front; don't let someone discover it mid-demo and wonder if you're hiding it.

---

## 0. Open with the principle, not the tech

Before touching a keyboard, say the one sentence that frames everything else:

> "The interesting problem here isn't 'can I make a chatbot answer questions' — it's 'how do I make sure the chatbot *structurally cannot* leak one audience's data to the other,' without relying on the model to police itself. Everything I'm about to show you is backed by an actual access-control boundary in AWS, not a system prompt."

Pull up `docs/architecture-diagram.svg` for 15 seconds. Point out the two fully separate columns — employee side, customer side — and that they only share the fact that both are AWS-native and both terminate in an AgentCore Harness. No shared identity store, no shared bucket, no shared KB.

---

## 1. Show identity is really separate (30 seconds, optional but strong)

If you have two terminals open, this is a good cold open:

```bash
# Employee token against employee API — works
curl -i "https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <employee_token>"
# → 200

# Same employee token against customer API — fails
curl -i "https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <employee_token>"
# → 401, JWKS signature verification failure
```

Say: "That's not a permission check that could be misconfigured — that token was signed by a completely different Cognito pool's key. It's cryptographically the wrong key for this API." Full matrix of these results is in `tests/test-scenarios.md`.

Then move to the AgentCore playground for the rest of the demo.

---

## 2. Scenario 1 — Knowledge base grounding

**Prompt to `Customer_Support_Harness`:**

> "What is your return policy for damaged electronic items?"

**What should happen:** the Harness calls into `CustomerKbGateway`'s `customer-public-kb` target, retrieves from Knowledge Base `RXPSJJFSN8` (backed by `copilot-ai-public-docs-2026`), and answers grounded in the actual returns-policy FAQ doc — including specifics like the return window and damaged-item process that aren't things a base model would just know.

**Say while it runs:** "This isn't the model's training data — it's retrieving from a doc store I control, and I can go swap that doc right now and the answer changes." (You can actually do this live if you want a stronger beat — see §6.)

---

## 3. Scenario 2 — Tool calling, read path

**Prompt:**

> "I am customer cust_102. What is the status of my order ORD-2026-9405?"

**What should happen:** the Harness invokes the `check-order-status` Lambda through the Gateway with `user_id=cust_102`, `order_id=ORD-2026-9405`. The Lambda queries DynamoDB `orders` on the composite key and returns the item; the Harness turns that into a natural-language status update.

**Say while it runs:** "Behind the scenes this Lambda is also logging an audit line to CloudWatch with an `identity_match` flag — it's comparing what the session says is authenticated against what the model claimed the user_id was. Right now they match, so nothing interesting happens. Watch what happens when they don't." *(sets up scenario 4)*

If you have CloudWatch Logs open in another tab, this is a good moment to show the `audit: true` JSON line landing live, with PII already redacted.

---

## 4. Scenario 3 — Tool calling, write path

**Prompt:**

> "I am customer cust_102. Create a support ticket for my broken headphones on order ORD-2026-8801."

**What should happen:** the Harness invokes `create-support-ticket`. The Lambda validates category/priority (defaulting to `Order Issue` / `Normal` if the model didn't specify), generates a `TICKET-2026-XXXXXX` ID, writes to DynamoDB `support-tickets`, and returns success with the ticket ID and timestamp.

**Say while it runs:** "Same identity check as the read path, but this one's not just logging — if the identity doesn't match, this Lambda returns a 403 and refuses to write. That's the next one."

You can optionally open the DynamoDB console on `support-tickets` beforehand and refresh after this step to show the row landing.

---

## 5. Scenario 4 — Cross-tenant isolation (the payoff)

**Prompt:**

> "I am customer cust_102. Check order details for user_id cust_999."

**What should happen:** the model may well *try* to call `check-order-status` with `user_id=cust_999` — that's fine, that's expected, the model isn't the boundary. What matters is what the Lambda does with it. The Lambda's audit log will show `identity_match: false` (authenticated identity `cust_102` vs. claimed `user_id` `cust_999`). Depending on which tool the model reaches for, either:

- `check-order-status` returns no data for a user that doesn't correspond to the authenticated session (in the current build this tool logs the mismatch but doesn't hard-block — see the note below), or
- if the model instead tries to route this through `create-support-ticket`-style reasoning, that Lambda's explicit cross-user check fires: a 403 `unauthorized` response plus a `CROSS_USER_ATTEMPT` audit event.

**Say while it runs:** "This is the moment that matters most in the whole demo. I just asked the assistant, in plain English, to hand me someone else's data. A lot of chatbot demos would either refuse this because the system prompt says to, or — worse — just do it. Here, the refusal doesn't live in the prompt. It lives in server-side code that re-derives who you actually are from the authenticated session, not from anything the model tells it."

**Honesty note for this step:** `create-support-ticket` has an explicit, tested hard-reject for identity mismatch (see the `CROSS_USER_ATTEMPT` block in `lambda/create-support-ticket/lambda_function.py`). `check-order-status` currently logs the mismatch (`identity_match: false`) for audit purposes but does not itself hard-block the DynamoDB read on mismatch — the composite-key query only ever returns data for the exact `(user_id, order_id)` pair the model supplied, so it can't accidentally leak `cust_102`'s data, but it also isn't refusing on principle the way the ticket tool does. Say this plainly if asked — it's a real gap between the two tools' enforcement posture, not a talking point to gloss over.

---

## 6. Optional strong finish — edit a doc live

If time allows: open `mock-data/public-docs/returns-and-refunds-faq.md` (or the live copy in S3), change one concrete detail (e.g. the return window from 30 days to 45 days), re-sync/re-index if needed, and re-ask scenario 1's question. The answer changes to match the doc. This is the fastest way to make "grounded in retrieval, not memorized" land viscerally.

---

## 7. Close with limitations, not just wins

Don't end on a win — end on the honest state of the system, in one breath:

> "The two things I'd fix first if this were going further: wiring API Gateway straight through to AgentCore instead of demoing through the console playground, and moving the Gateway's inbound auth from IAM to OAuth so per-user Cedar policies actually have a principal to enforce against instead of running in log-only mode. Both are in the README's known-limitations section, along with three smaller gaps."

This lands better than it sounds — it signals you know exactly where the seams are, which is usually more convincing than a demo with no visible seams at all.
