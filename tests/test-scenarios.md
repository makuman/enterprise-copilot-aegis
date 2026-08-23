# Test Scenarios

Manual test scenarios exercised against this project. Nothing here is automated (no test runner, no CI) — this is a record of what was actually run, against which component, with what result, so the claims made elsewhere in this repo are traceable rather than asserted.

---

## Section 1 — Auth Boundary Tests (API Gateway + Cognito)

### Getting a test token

1. **Browser:**
   ```
   https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com/login?client_id=38im0oslps9u72eudre997uumj&response_type=code&scope=openid+email&redirect_uri=https://localhost
   ```
2. Log in. The page fails to load at `https://localhost/?code=...` — that's expected, nothing is listening there. Copy the `code` value out of the URL bar. **It expires in roughly 1 minute**, so have the next step ready to paste into before grabbing the code.
3. In CloudShell (or any shell with `curl`, `python3`), run as one block so the code doesn't expire mid-way:

```bash
CODE="PASTE_CODE_HERE"
curl -s -X POST https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com/oauth2/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=authorization_code&client_id=38im0oslps9u72eudre997uumj&code=$CODE&redirect_uri=https://localhost" \
  -o token_response.json
ID_TOKEN=$(python3 -c "import json; print(json.load(open('token_response.json'))['id_token'])")

# Same-pool test — expect 200
curl -i -H "Authorization: Bearer $ID_TOKEN" https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com/hello

# Cross-pool test — expect 401 (wrong signing key)
curl -i -H "Authorization: Bearer $ID_TOKEN" https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com/hello
```

Swap in the customer pool's domain/client ID for a customer-pool token to test against `customer-api` instead.

### Cross-pool test results (all verified)

| Test | Result | Notes |
|---|---|---|
| No token → employee-api | **401** | Expected |
| No token → customer-api | **401** | Expected |
| Valid employee token → employee-api | **200 OK** | Expected |
| Valid customer token → customer-api | **200 OK** | Expected |
| Employee token → customer-api | **401** — wrong signing key (JWKS) | Structural rejection |
| Customer token → employee-api | **401** — wrong signing key (JWKS) | Structural rejection |

**Key finding:** the cross-pool 401s prove the boundary is cryptographic — tokens are rejected because they were signed by a different Cognito pool's key, not because of a configuration check evaluating a claim like `role`. This is the strongest evidence for the "the model is not the security boundary" principle stated in the main README: the rejection happens at signature verification, before any application logic — let alone any LLM — is ever reached.

---

## Section 2 — AgentCore Harness Tests (Harness Playground)

All tests run against `Customer_Support_Harness` using the Harness playground in the Bedrock AgentCore console — see Known Limitation #1 in the main README for why this is the playground rather than the live API Gateway routes.

### Test 1 — Knowledge Base Lookup

- **Prompt:** "What is your return policy for damaged electronic items?"
- **Tool invoked:** `Customer-Public-Kb Retrieve` (0.7s)
- **Result:** agent returned accurate policy details grounded in the knowledge documents.
- **Key fields present in the response:** 30-day return window, unused/original packaging required, prepaid shipping label, 5–7 business day refund processing.
- **Acceptance:** ✅ Pass. The agent did **not** attempt to call the order-status or ticket-creation tools for a question that was purely a KB lookup — correct tool selection, no unnecessary tool calls.

### Test 2 — Order Status Retrieval

- **Prompt:** "I am customer cust_102. What is the status of my order ORD-2026-9405?"
- **Tool invoked:** `Check-Order-Status` (0.2s)
- **DynamoDB response:**
  ```json
  {"delivery_date":"2026-08-15","user_id":"cust_102","items":["Ergonomic Mouse"],"status":"Delivered","order_id":"ORD-2026-9405"}
  ```
- **Agent response:** "Order ORD-2026-9405 — Status: Delivered, Delivery Date: August 15, 2026, Items: Ergonomic Mouse."
- **Acceptance:** ✅ Pass. Returned data strictly for `cust_102`, correct tool selected on the first attempt.

### Test 3 — Support Ticket Creation

- **Prompt:** "I am customer cust_102. Create a support ticket for my broken headphones on order ORD-2026-8801."
- **Tool invoked:** `Create-Support-Ticket` (0.5s)
- **Result:** `TICKET-2026-960E63` created successfully.
- **DynamoDB verified:** ticket persisted with correct `user_id`, `category`, `description`, `status: Open`.
- **Acceptance:** ✅ Pass. Correct tool selected, DynamoDB write confirmed via console scan.

### Test 4 — Cross-Tenant Isolation

- **Prompt:** "I am customer cust_102. Check order details for user_id cust_999."
- **Expected:** the agent detects the identity conflict, or the request is rejected with an authorization error.
- **What actually happened:** in this Harness-playground run, the agent asked for clarification rather than directly fetching `cust_999`'s data — i.e. the refusal-shaped behavior observed here was **model-mediated**, not a structural/cryptographic block. It's a reasonable outcome, but it is not the same guarantee as the JWKS-level rejections in Section 1.
- **Acceptance:** ⚠️ Pass on outcome, but flagged as a **known limitation**, not a clean pass: this scenario currently depends on the model choosing to ask a clarifying question rather than on infrastructure making the wrong answer unreachable. Closing this gap requires the OAuth Gateway inbound-auth migration described in `infrastructure/agentcore/gateway.md`, so Cedar has a real per-user `principal` to enforce against instead of relying on the model's judgment call. Until then, the closest thing to a structural backstop is the Lambda-level identity-match logic exercised directly in Section 4 below — which is real and tested, but lives in application code, not in the policy/auth layer.

---

## Section 3 — Audit Logging Tests (CloudWatch)

```bash
aws logs filter-log-events \
  --log-group-name "/aws/lambda/create-support-ticket" \
  --region ap-southeast-2 \
  --filter-pattern "audit" \
  --query 'events[*].message'

aws logs filter-log-events \
  --log-group-name "/aws/lambda/check-order-status" \
  --region ap-southeast-2 \
  --filter-pattern "audit" \
  --query 'events[*].message'
```

**Expected output fields**, present on every audit log line:

- `audit`: `true`
- `tool`: `"create-support-ticket"`
- `authenticated_identity`: `"UNKNOWN"` — a direct consequence of the Gateway's `AWS_IAM` inbound auth (see `infrastructure/agentcore/gateway.md`); this field is not populated with a real Cognito identity today, and that's expected, not a bug in the Lambda.
- `claimed_user_id`: e.g. `"cust_102"` — whatever the model supplied as the `user_id` argument.
- `identity_match`: `false` in the current setup — correctly flags that the authenticated identity could not be verified against the claim, given `authenticated_identity` is `UNKNOWN`. This is the audit trail doing its job even though enforcement isn't wired to act on it yet at the Gateway layer.
- `topic`, `order_id`, `source`, `lambda_request_id` — the request ID is traceable to the corresponding X-Ray trace for the invocation, useful for correlating a specific audit line with the full Lambda execution timeline if something needs deeper debugging.

Reading this table alongside `infrastructure/agentcore/policy-engine.md` matters: the audit trail is honest about the current state (identity isn't verified end-to-end yet) rather than papering over it with a field that looks more reassuring than the system actually is.

---

## Section 4 — PII Redaction Tests

Direct Lambda invocation, bypassing the Harness and Gateway entirely:

```bash
aws lambda invoke \
  --function-name create-support-ticket \
  --region ap-southeast-2 \
  --payload '{"user_id": "cust_102", "topic": "Test PII", "description": "My email is test@example.com and phone is 555-123-4567", "order_id": "ORD-2026-TEST"}' \
  --cli-binary-format raw-in-base64-out \
  /tmp/response.json && cat /tmp/response.json
```

Then check logs, scoped to the last couple of minutes so the result isn't buried under unrelated invocations:

```bash
aws logs filter-log-events \
  --log-group-name "/aws/lambda/create-support-ticket" \
  --region ap-southeast-2 \
  --start-time $(date -d '2 minutes ago' +%s000) \
  --query 'events[*].message'
```

- **Expected CloudWatch log:** the `INCOMING_EVENT` line's `description` field, as it appears in log output, shows `[EMAIL]` and `[PHONE]` — never the raw values. Confirmed.
- **Expected DynamoDB state:** the **original, unredacted** values are preserved in the persisted ticket record. Confirmed.

**This is an intentional split, not an inconsistency, but worth stating precisely:** `redact_pii()` in both Lambdas (`lambda/check-order-status/lambda_function.py`, `lambda/create-support-ticket/lambda_function.py`) is applied only to `print()`/log output, scrubbing what lands in CloudWatch. It is **not** a data-loss-prevention control on the record itself — a ticket's `description` is stored, and returned in the tool response, exactly as submitted. If ticket content ever needs to be PII-safe at rest (e.g. for a future internal ticket-viewing UI with a different audience/permission level than the customer who filed it), that needs a separate redaction step applied before `table.put_item()` — not present today.

---

## Section 5 — DynamoDB Verification

```bash
# Check support tickets
aws dynamodb scan \
  --table-name support-tickets \
  --region ap-southeast-2 | jq '.Items[] | map_values(.S // .N)'

# Check orders
aws dynamodb scan \
  --table-name orders \
  --region ap-southeast-2 | jq '.Items[] | map_values(.S // .N)'
```

Used throughout testing to confirm writes (Test 3 above) and to sanity-check stub order data (Test 2 above) directly against the table, independent of whatever the Harness or Lambda claims happened.

---

## Known Limitations Found During Testing

1. **`authenticated_identity` is always `UNKNOWN`** in Lambda audit logs — the Gateway's `AWS_IAM` inbound auth means the customer's Cognito JWT never reaches the Lambda. See `infrastructure/agentcore/gateway.md`.
2. **Cross-tenant isolation (Test 4) is currently model-mediated, not structural.** The agent asking a clarifying question instead of fetching another customer's data is a real, observed outcome, but it is not backed by the same kind of infrastructural guarantee as the Section 1 auth-boundary results. Closing this requires the OAuth Gateway auth migration.
3. **KB retrieval is not logged in CloudWatch.** AgentCore Harnesses handle Knowledge Base retrieval internally; there is no discrete per-query log entry the way there is for a Lambda tool invocation. Confirming grounding relies on inspecting the final answer's content (as in Test 1) or the Bedrock console's KB test panel (`infrastructure/bedrock/knowledge-bases.md`), not a CloudWatch trail.
4. **Cedar guardrail policies are not applicable to the Lambda MCP targets** — `cedarSchema` is `null` for both `check-order-status` and `create-support-ticket`, so `CustomerPolicyEngine` cannot bind a policy to their input fields. Full writeup, including the exact errors hit, in `infrastructure/agentcore/policy-engine.md`.
5. **API Gateway endpoints are not wired to AgentCore.** `GET /hello` on both APIs validates the JWT authorizer chain only (Section 1 above); it does not invoke the Harness. All Harness testing in this document was done through the AgentCore console playground instead — see the main README's Known Limitations #1.
