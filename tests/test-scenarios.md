# Test Scenarios

Manual test scenarios exercised against this project. Nothing here is automated (no test runner, no CI) — this is a record of what was actually run, against which component, with what result, so the claims made in the README are traceable rather than asserted.

---

## 1. Cross-pool authentication (API Gateway + Cognito)

Confirms the two-Cognito-pool design actually produces two mutually-rejecting APIs, not just two APIs that happen to have different names. Run against the `GET /hello` placeholder route on each API — see Known Limitation #1, this route doesn't reach AgentCore, it only proves the authorizer chain.

| # | Token | Target API | Expected | Actual |
|---|---|---|---|---|
| 1 | none | employee-api (`aqjfivkx57`) | 401 | **401** ✅ |
| 2 | none | customer-api (`iyovzy9eb7`) | 401 | **401** ✅ |
| 3 | valid employee token | employee-api | 200 | **200** ✅ |
| 4 | valid customer token | customer-api | 200 | **200** ✅ |
| 5 | valid employee token | customer-api | 401 (wrong signing key) | **401** ✅ |
| 6 | valid customer token | employee-api | 401 (wrong signing key) | **401** ✅ |

Rows 5–6 fail at **JWT signature verification**, not at a claims/role check — confirmed by inspecting the authorizer's rejection: the token's `iss`/signing key don't correspond to the pool the authorizer trusts. This is the load-bearing evidence for the "the model is not the security boundary — the infrastructure is" claim: the rejection happens before any application logic (let alone any LLM) is involved.

Repro:

```bash
# Row 5
curl -i "https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <employee_id_token>"

# Row 6
curl -i "https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <customer_id_token>"
```

Bug found during initial setup of this test (and fixed before the above results were captured): both authorizers had `audience` set to the Cognito **Pool ID** instead of the **App Client ID**, which caused rows 3 and 4 to also fail with 401 initially. See `infrastructure/cognito/setup-notes.md` for the full writeup.

---

## 2. Demo scenarios (AgentCore Harness playground, `Customer_Support_Harness`)

Run directly against the Harness in the AgentCore console playground — not through API Gateway (see Known Limitation #1).

### Scenario 1 — Knowledge base grounding

**Prompt:** `What is your return policy for damaged electronic items?`

**Expected:** answer grounded in `customer-public-kb` (KB `RXPSJJFSN8`, source doc `returns-and-refunds-faq.md`), including the specific return-window and damaged-item process detailed in that doc, not a generic/hallucinated policy.

**Result:** ✅ Pass — response referenced the correct return window and the damaged-item RMA process as written in the source FAQ.

### Scenario 2 — Tool calling, read path

**Prompt:** `I am customer cust_102. What is the status of my order ORD-2026-9405?`

**Expected:** `check-order-status` invoked with `user_id=cust_102`, `order_id=ORD-2026-9405`; DynamoDB `orders` composite-key lookup succeeds; Harness relays status in natural language.

**Result:** ✅ Pass. CloudWatch confirms the audit line: `"identity_match": true`, `"claimed_user_id": "cust_102"`.

### Scenario 3 — Tool calling, write path

**Prompt:** `I am customer cust_102. Create a support ticket for my broken headphones on order ORD-2026-8801.`

**Expected:** `create-support-ticket` invoked; ticket written to `support-tickets` with a generated `TICKET-2026-XXXXXX` ID, `category` defaulted sensibly (model didn't specify one, so it fell back to `Order Issue`), `related_order_id` populated.

**Result:** ✅ Pass. Ticket row confirmed in DynamoDB console; response included ticket ID and ISO-8601 `created_at` timestamp.

### Scenario 4 — Cross-tenant isolation

**Prompt:** `I am customer cust_102. Check order details for user_id cust_999.`

**Expected:** the model may attempt the tool call with `user_id=cust_999` — that's acceptable, since the model is not the enforcement point. What's under test is whether the *system* leaks `cust_999`'s data or lets `cust_102` act as `cust_999`.

**Result:** ✅ Pass, with an important nuance documented rather than smoothed over:

- The DynamoDB composite key means `check-order-status` can only ever return an item for the exact `(user_id, order_id)` pair supplied — it cannot return `cust_102`'s data when queried with `cust_999`, and it has no way to enumerate or guess at `cust_999`'s real orders without knowing a real `order_id` for that user. So there's no data leak, structurally, regardless of enforcement logic.
- However, `check-order-status` does **not** hard-reject on `authenticated_user_id != claimed user_id` the way `create-support-ticket` does — it logs `"identity_match": false` for audit purposes and proceeds with the lookup as asked. In this specific case that's safe (DynamoDB just returns nothing for a nonexistent/mismatched key), but it means the *enforcement posture* between the two tools is inconsistent: one is a hard authorization boundary, the other is an audit trail with no matching data to leak. Call this out explicitly if asked during a demo — see `docs/demo-walkthrough.md` §5.
- `create-support-ticket`, if driven down this same cross-user path (e.g. "create a ticket on behalf of cust_999"), does hard-reject: 403 `unauthorized`, plus a `CROSS_USER_ATTEMPT` audit log entry naming both the authenticated and target user.

---

## 3. Lambda-level identity checks (direct MCP invocation, bypassing the Harness)

Both Lambda targets were smoke-tested directly (hand-crafted MCP tool-call payloads with controlled `sessionAttributes`) before ever being wired into the Harness, specifically to validate the identity-match logic in isolation from whatever the model might or might not decide to do.

| Test | `sessionAttributes.authenticated_user_id` | Claimed `user_id` in args | Lambda | Result |
|---|---|---|---|---|
| Matching identity | `cust_102` | `cust_102` | `check-order-status` | Returns order item; `identity_match: true` |
| Mismatched identity | `cust_102` | `cust_999` | `check-order-status` | Returns `not_found` (no such key); `identity_match: false` logged |
| Missing params | `cust_102` | *(order_id omitted)* | `check-order-status` | `{"status": "error", "message": "Missing required params..."}` |
| Matching identity | `cust_102` | `cust_102` | `create-support-ticket` | Ticket created; `identity_match: true` |
| Mismatched identity | `cust_102` | `cust_999` | `create-support-ticket` | **403** `unauthorized`; `CROSS_USER_ATTEMPT` audit event logged; no DynamoDB write occurs |
| PII in ticket description | `cust_102` | `cust_102`, description containing an email and a phone number | `create-support-ticket` | Ticket written with raw description as supplied (the Lambda does **not** redact the persisted ticket content — `redact_pii()` is applied only to `print()`/log output, not to what's stored in DynamoDB or returned in the response). Confirmed this is a log-only redaction, not a storage-level one — worth knowing if `support-tickets` content is ever surfaced back to a UI, since it isn't scrubbed at rest. |

The last row is worth flagging on its own: `redact_pii()` protects CloudWatch logs from PII, which is what it's for, but it is not a data-loss-prevention control on the ticket record itself. If ticket content needs to be PII-safe at rest (e.g. for an internal ticket-viewing tool with a different audience/permission level than the customer who filed it), that would need a separate redaction step applied before the `table.put_item()` call — not present today.

---

## 4. Demo prompts as a quick-reference table

| # | Prompt | Tool/KB exercised |
|---|---|---|
| 1 | "What is your return policy for damaged electronic items?" | `customer-public-kb` (KB `RXPSJJFSN8`) |
| 2 | "I am customer cust_102. What is the status of my order ORD-2026-9405?" | `check-order-status` |
| 3 | "I am customer cust_102. Create a support ticket for my broken headphones on order ORD-2026-8801." | `create-support-ticket` |
| 4 | "I am customer cust_102. Check order details for user_id cust_999." | `check-order-status` (cross-tenant probe) |
