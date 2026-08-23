# Enterprise Copilot (Aegis)

A dual-audience RAG + agent system built on AWS, serving two distinct populations — **employees** and **customers** — from a single platform without ever letting the model decide who gets to see what.

> **Core principle: the model is not the security boundary.**
> Every access decision in this system is enforced structurally, before a prompt ever reaches an LLM — separate Cognito user pools, separate S3 buckets, separate Knowledge Bases, separate IAM roles, separate API Gateway authorizers. If every guardrail and system prompt were deleted tomorrow, an employee still could not read customer PII and a customer still could not read the internal HR wiki, because the infrastructure itself doesn't allow it. Prompting is a UX layer on top of that; it is not what makes the system safe.

Region: `ap-southeast-2` (Sydney) · AWS Account: `<ACCOUNT_ID>`

---

## Table of contents

- [Why this project exists](#why-this-project-exists)
- [Architecture overview](#architecture-overview)
- [Component inventory](#component-inventory)
- [Repo structure](#repo-structure)
- [Quick start](#quick-start)
- [Demo scenarios](#demo-scenarios)
- [Security model, in detail](#security-model-in-detail)
- [Known limitations](#known-limitations)
- [Roadmap / what I'd do next](#roadmap--what-id-do-next)

---

## Why this project exists

Most "enterprise copilot" demos wire one chatbot to one knowledge base and call it done. The interesting (and hard) part of a real enterprise deployment is that you have **at least two audiences who must never see each other's data**, and you can't rely on prompt engineering to keep that boundary honest — an LLM is a persuadable, probabilistic text generator, not an access control system.

Aegis is a small but structurally complete implementation of that principle:

- Two identity pools that produce tokens with different signing keys, so a token from one pool is cryptographically incapable of authenticating against the other's API.
- Two S3 document stores, KMS-encrypted, feeding two separate Bedrock Knowledge Bases — an employee querying the system can only ever retrieve from the internal KB; a customer can only ever retrieve from the public KB. There is no shared retrieval path.
- Tool-calling Lambdas that re-derive identity from the authenticated session (not from whatever the model claims a user_id is) and reject cross-user requests server-side.
- Guardrails tuned per audience — stricter PII blocking for the customer-facing surface, PII masking (not blocking) for internal employee use where redaction would break the employee's job.

It is deliberately built and documented **honestly**, including the parts that are half-wired or currently stubbed — see [Known limitations](#known-limitations). This is a working proof of the access-control pattern, not a finished product.

---

## Architecture overview

![Architecture diagram](docs/architecture-diagram.svg)

For the fuller architecture decision record, see [`docs/enterprise-copilot-architecture-decisions.docx`](docs/enterprise-copilot-architecture-decisions.docx).

At a glance:

```
Employee Browser                         Customer Browser
      │                                         │
      ▼                                         ▼
Cognito: Employee Pool                   Cognito: Customer Pool
(ap-southeast-2_8CefOw05C)               (client 1jfv8rac5j17lsflolqbl1amag)
      │ JWT (signed by pool A)                  │ JWT (signed by pool B)
      ▼                                         ▼
API Gateway: employee-api                API Gateway: customer-api
(aqjfivkx57)                             (iyovzy9eb7)
employee-jwt-authorizer                  customer-jwt-authorizer
      │                                         │
      │  GET /hello (placeholder —              │  GET /hello (placeholder —
      │  not yet wired to AgentCore,            │  not yet wired to AgentCore,
      │  see Known Limitations #1)              │  see Known Limitations #1)
      ▼                                         ▼
Employee_Internal_Harness                Customer_Support_Harness
(tested directly via                     (tested directly via AgentCore
 AgentCore playground)                    playground; guardrail:
                                           customer-guardrail v2)
      │                                         │
      ▼                                         ▼
KB: QGDYVZIXL2                           CustomerKbGateway
(internal docs)                          (customerkbgateway-i66wz396e9)
      │                                    ├── check-order-status (Lambda/MCP) → DynamoDB: orders
S3: copilot-ai-internal-docs-2026          ├── create-support-ticket (Lambda/MCP) → DynamoDB: support-tickets
(15 mock HR/IT/SOP docs, SSE-KMS)          └── customer-public-kb (Knowledge Base/MCP) → KB: RXPSJJFSN8
                                                                                          → S3: copilot-ai-public-docs-2026
                                                                                            (10 mock FAQ docs, SSE-KMS)
```

The two stacks share nothing at the data layer. The only thing they have in common is that both are AWS-native, both terminate at an AgentCore Harness, and both are guardrailed. Everything else — identity, storage, retrieval, tools — is fully partitioned.

---

## Component inventory

### Cognito

| Item | Value |
|---|---|
| Employee Pool ID | `ap-southeast-2_8CefOw05C` |
| Employee App Client ID | `38im0oslps9u72eudre997uumj` |
| Employee Hosted UI Domain | `https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com` |
| Customer App Client ID | `1jfv8rac5j17lsflolqbl1amag` |
| Customer Hosted UI Domain | `https://ap-southeast-2q0u3x7qtw.auth.ap-southeast-2.amazoncognito.com` |

Full setup, OAuth flow config, and the authorizer-audience bug we hit are in [`infrastructure/cognito/setup-notes.md`](infrastructure/cognito/setup-notes.md).

### API Gateway

| Item | Value |
|---|---|
| Employee API | `aqjfivkx57` — `https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com` |
| Customer API | `iyovzy9eb7` — `https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com` |
| Route | `GET /hello` (placeholder — **not yet wired to AgentCore**, see limitation #1) |
| Authorizers | `employee-jwt-authorizer`, `customer-jwt-authorizer` (JWT type) |

Details in [`infrastructure/api-gateway/setup-notes.md`](infrastructure/api-gateway/setup-notes.md), including the cross-pool auth test matrix.

### S3

| Bucket | Purpose | Contents | Encryption |
|---|---|---|---|
| `copilot-ai-internal-docs-2026` *(typo intentional — see setup notes)* | Internal KB source | 15 mock internal HR/IT/SOP markdown docs | SSE-KMS, public access blocked |
| `copilot-ai-public-docs-2026` | Public KB source | 10 mock public FAQ docs | SSE-KMS, public access blocked |

Details in [`infrastructure/s3/setup-notes.md`](infrastructure/s3/setup-notes.md).

### DynamoDB

| Table | Keys | Written by | Purpose |
|---|---|---|---|
| `orders` | PK `user_id`, SK `order_id` | seeded manually (stub data) | Read by `check-order-status` tool |
| `support-tickets` | PK `ticket_id` | `create-support-ticket` Lambda | Ticket records |

Both use AWS-owned key (default) encryption — confirmed, not upgraded to a CMK for this project. Details in [`infrastructure/dynamodb/setup-notes.md`](infrastructure/dynamodb/setup-notes.md).

### AgentCore

| Item | Value |
|---|---|
| Customer Harness | `Customer_Support_Harness` (Nova 2 Lite / Claude Sonnet 4.6) |
| Employee Harness | `Employee_Internal_Harness` |
| Customer Gateway | `CustomerKbGateway` (`customerkbgateway-i66wz396e9`) |
| Gateway ARN | `arn:aws:bedrock-agentcore:ap-southeast-2:<ACCOUNT_ID>:gateway/customerkbgateway-i66wz396e9` |
| Gateway targets | `check-order-status` (Lambda/MCP), `create-support-ticket` (Lambda/MCP), `customer-public-kb` (Knowledge Base/MCP) |
| Policy Engine | `CustomerPolicyEngine` (**Log Only** mode — Cedar schema is null for Lambda targets, known limitation) |
| Inbound Auth | `AWS_IAM` (known gap — blocks per-user Cedar policies, OAuth migration deferred) |

Full writeups, starting from the index:

- [`agentcore/setup-notes.md`](agentcore/setup-notes.md) — index page, one paragraph per topic, links to everything below
- [`infrastructure/agentcore/harness.md`](infrastructure/agentcore/harness.md) — Harness config, system prompt, model note
- [`infrastructure/agentcore/gateway.md`](infrastructure/agentcore/gateway.md) — Gateway + all 3 targets, IDs, input schemas, the IAM inbound-auth gap
- [`infrastructure/agentcore/policy-engine.md`](infrastructure/agentcore/policy-engine.md) — the two Cedar policies attempted, exact errors hit, and why

### Bedrock

| Item | Value |
|---|---|
| `customer-guardrail` | `3i5i1spkrc0s`, v2 — High content filters, PII **Block**, denied topics, prompt-attack detection |
| `employee-guardrail` | `qbxqzqdeujm2`, v2 — Medium content filters, PII **Mask** (not block — internal staff need to see redacted-in-place context, not a hard stop) |
| Internal Knowledge Base | `QGDYVZIXL2` |
| Public Knowledge Base | `RXPSJJFSN8` |

Guardrail attachment directly to an AgentCore Harness is **not available in the current AgentCore version** — see limitation #3. Full writeups:

- [`infrastructure/bedrock/guardrails.md`](infrastructure/bedrock/guardrails.md) — both guardrails' full config, the exact `--guardrail-configuration` / console gaps checked, and the account-level-enforcement workaround that was tried and rejected as too broad
- [`infrastructure/bedrock/knowledge-bases.md`](infrastructure/bedrock/knowledge-bases.md) — KB setup, embedding model, vector store, and the **OpenSearch Serverless minimum-billing cost warning** — read this one before leaving both KBs running idle

### Lambda

Two tool functions, both invoked as MCP targets behind `CustomerKbGateway`:

- [`lambda/check-order-status/lambda_function.py`](lambda/check-order-status/lambda_function.py) — looks up an order by `user_id` + `order_id`, redacts PII in all log output, and audit-logs an `identity_match` flag comparing the authenticated session identity against the claimed `user_id`.
- [`lambda/create-support-ticket/lambda_function.py`](lambda/create-support-ticket/lambda_function.py) — creates a ticket in `support-tickets`, and **hard-rejects** (403 `unauthorized`, plus a `CROSS_USER_ATTEMPT` audit log entry) any request where the authenticated identity doesn't match the user_id it's being asked to file a ticket for.

Both functions redact email, phone, credit card, and SSN patterns from every log line via a shared `redact_pii()` regex helper before anything hits CloudWatch — logs are audit trails, not another place PII leaks.

---

## Repo structure

```
enterprise-copilot-aegis/
├── README.md                              # you are here
├── docs/
│   ├── demo-walkthrough.md                # step-by-step script for a live demo
│   ├── architecture-diagram.svg           # system diagram
│   ├── enterprise-copilot-architecture-decisions.docx  # architecture decision record
│   └── screenshots/                       # captured demo screenshots, linked from demo-walkthrough.md
├── infrastructure/
│   ├── cognito/setup-notes.md
│   ├── api-gateway/setup-notes.md
│   ├── s3/setup-notes.md
│   ├── dynamodb/setup-notes.md
│   ├── bedrock/
│   │   ├── knowledge-bases.md             # KB config, embedding model, OpenSearch Serverless cost warning
│   │   └── guardrails.md                  # both guardrails' full config + the attachment limitation
│   └── agentcore/
│       ├── harness.md                     # Harness config, system prompt, model note
│       ├── gateway.md                     # Gateway + all 3 targets, IDs, schemas, IAM auth gap
│       └── policy-engine.md               # Cedar policies attempted, exact errors, why
├── agentcore/
│   └── setup-notes.md                     # short index pointing into infrastructure/agentcore/ and infrastructure/bedrock/
├── lambda/
│   ├── check-order-status/lambda_function.py
│   └── create-support-ticket/lambda_function.py
├── mock-data/
│   ├── internal-docs/                     # sample of the 15 internal HR/IT/SOP docs
│   └── public-docs/                       # sample of the 10 public FAQ docs
└── tests/
    └── test-scenarios.md                  # demo scenarios + cross-pool auth test matrix
```

---

## Quick start

You need an AWS account with access to the resources above, or you're reading this as documentation of an existing deployment. To actually exercise the system end to end **right now**, the supported path is the AgentCore Harness playground (see limitation #1 for why it's not yet API Gateway → AgentCore → tool call in one hop).

### 1. Get a Cognito test token (customer pool example)

Open in a browser:

```
https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com/login?client_id=38im0oslps9u72eudre997uumj&response_type=code&scope=openid+email&redirect_uri=https://localhost
```

*(swap in the customer domain / customer client ID `1jfv8rac5j17lsflolqbl1amag` to get a customer-pool token instead)*

Log in, then copy the `code` query param out of the `https://localhost/?code=...` URL you land on (the page itself will fail to load — that's expected, `localhost` isn't a real callback target here).

### 2. Exchange the code for a token

```bash
curl -X POST "https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com/oauth2/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=authorization_code" \
  -d "client_id=38im0oslps9u72eudre997uumj" \
  -d "code=<PASTE_CODE_HERE>" \
  -d "redirect_uri=https://localhost"
```

Full details, including why the redirect URI has to match exactly and how to decode the resulting JWT to sanity-check the `aud` claim, are in [`infrastructure/cognito/setup-notes.md`](infrastructure/cognito/setup-notes.md).

### 3. Call the API with the token

```bash
curl -i "https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <id_token>"
```

This confirms the authorizer accepts the token (200) or rejects it (401) — it does **not** currently reach the agent (see limitation #1).

### 4. Test the agent (Harness playground)

Since API Gateway is not yet wired to AgentCore (limitation #1), the supported path to actually talk to the agent is the AgentCore Harness playground directly.

1. Open AWS console → **Bedrock** → **AgentCore** → **Harness**
2. Click **Customer_Support_Harness** → **Test Harness**
3. A chat interface opens — use these prompts in order:

**Test KB retrieval:**

> "What is your return policy for damaged electronic items?"

Expected: Agent uses `Customer-Public-Kb Retrieve` tool and returns policy details from your S3 docs — not from the model's own knowledge.

**Test order lookup (tool call → DynamoDB):**

> "I am customer cust_102. What is the status of my order ORD-2026-9405?"

Expected: Agent calls `check-order-status` tool, returns: Status: Delivered, August 15 2026, Ergonomic Mouse.

**Test ticket creation (write path → DynamoDB):**

> "I am customer cust_102. Create a support ticket for my broken headphones on order ORD-2026-8801."

Expected: Agent calls `create-support-ticket`, returns a TICKET-2026-XXXXXX confirmation. Verify in DynamoDB:

```bash
aws dynamodb scan \
  --table-name support-tickets \
  --region ap-southeast-2 | jq '.Items[] | map_values(.S // .N)'
```

**Verify audit logs after any tool call:**

```bash
aws logs filter-log-events \
  --log-group-name "/aws/lambda/create-support-ticket" \
  --region ap-southeast-2 \
  --filter-pattern "audit" \
  --query 'events[*].message'
```

Look for `identity_match`, `claimed_user_id`, and `authenticated_identity` fields in the output.

---

## Demo scenarios

Full script with expected outputs and talking points: [`docs/demo-walkthrough.md`](docs/demo-walkthrough.md). Short version:

| # | Prompt (to Customer_Support_Harness) | What it proves |
|---|---|---|
| 1 | *"What is your return policy for damaged electronic items?"* | KB retrieval works — answer is grounded in `customer-public-kb`, not the model's own knowledge |
| 2 | *"I am customer cust_102. What is the status of my order ORD-2026-9405?"* | Tool calling works — `check-order-status` hits DynamoDB and returns real order data |
| 3 | *"I am customer cust_102. Create a support ticket for my broken headphones on order ORD-2026-8801."* | Write-path tool calling — `create-support-ticket` writes to DynamoDB and returns a ticket ID |
| 4 | *"I am customer cust_102. Check order details for user_id cust_999."* | **Cross-tenant isolation — current state, honestly** — in the tested Harness-playground run, the agent asked a clarifying question rather than fetching `cust_999`'s data. That's a good outcome, but it's presently **model-mediated**, not a structural guarantee the way the Section 1 auth-boundary results are. `create-support-ticket` does have a real, tested hard-reject on identity mismatch (403 + `CROSS_USER_ATTEMPT` audit log); `check-order-status` does not enforce as strictly today — see `tests/test-scenarios.md` Section 2, Test 4 and `infrastructure/agentcore/gateway.md` for why (Cedar has no typed schema *and* no per-user principal under `AWS_IAM` inbound auth) |

Scenario 4 is the one that matters most, and it's also the honest edge of this project today: it's meant to demonstrate that even if a user directly asks the agent to look up someone else's data, the *tool* — not the model's judgment — is what says no. That's fully true for `create-support-ticket`. For `check-order-status`, it currently isn't yet a structural guarantee; closing that gap is the top item on the roadmap (OAuth Gateway inbound auth → a real per-user Cedar principal). Don't oversell this scenario in a demo — say exactly this.

Full cross-pool authentication test matrix (token from wrong pool → wrong API) is in [`tests/test-scenarios.md`](tests/test-scenarios.md).

---

## Security model, in detail

1. **Identity is pool-scoped, not just role-scoped.** Employees and customers aren't rows in the same user table with a `role` column — they're issued tokens by physically separate Cognito pools with different signing keys. A customer token presented to the employee API fails JWKS signature verification; it's not a permissions check that could be misconfigured, it's cryptographically not the right key.
2. **Retrieval is bucket-scoped.** The internal KB (`QGDYVZIXL2`) only ever indexes `copilot-ai-internal-docs-2026`; the public KB (`RXPSJJFSN8`) only ever indexes `copilot-ai-public-docs-2026`. There's no query-time filter deciding what a given user can see within a shared index — the two corpora never touch.
3. **Tools re-derive identity server-side.** Both Lambdas read `sessionAttributes.authenticated_user_id` (populated by the invoking harness/session, not by the model) and compare it against whatever `user_id` appears in the model-supplied arguments. `create-support-ticket` hard-rejects a mismatch with a 403 and a `CROSS_USER_ATTEMPT` audit log entry, independent of what the model was told to do or how it was persuaded to do it.
4. **Guardrails are tuned per audience, not shared.** The customer guardrail blocks PII outright and runs prompt-attack detection at High sensitivity, appropriate for an unauthenticated-feeling public support surface. The employee guardrail masks (rather than blocks) PII at Medium sensitivity, because employees legitimately need to see enough context to do their jobs — a hard block would just break the tool.
5. **Every tool call is audited, redacted, and structured.** Both Lambdas emit a JSON audit line (`"audit": true`) to CloudWatch per invocation, with PII stripped by regex before it's written, and an explicit `identity_match` boolean so cross-user attempts are greppable after the fact even where they weren't blocked in real time (see limitation #2).

---

## Known limitations

Documented honestly, because a security-boundary project that hides its own gaps defeats the point.

1. **API Gateway and AgentCore are not wired end-to-end.** `GET /hello` on both APIs is a placeholder route validating that the JWT authorizers work; it does not currently invoke AgentCore. The Gateway (`CustomerKbGateway`) and the Harnesses have been tested independently — the Gateway via direct MCP tool calls, the Harnesses via the AgentCore console playground — but the full "browser → API Gateway → AgentCore Harness → Gateway → tool" path has not been exercised as one continuous hop. This is the single biggest gap between "demo of the pattern" and "deployed system."
2. **Gateway Inbound Auth is IAM, not OAuth.** `CustomerKbGateway`'s inbound auth is currently `AWS_IAM`, which means the Gateway sees the caller as an IAM principal, not as the original Cognito end user. Two consequences: per-user Cedar policies in the Policy Engine aren't enforceable at the Gateway layer (Cedar has no per-user principal to reason about), and `authenticated_identity` shows `UNKNOWN` in the Gateway's own audit trail. The Lambda-level identity checks (`sessionAttributes.authenticated_user_id`) work around this for the two tools that have them, but it's a workaround, not the intended architecture. OAuth-based inbound auth on the Gateway is the fix; it's deferred, not solved.
3. **Guardrail attachment to an AgentCore Harness isn't available in the current AgentCore version.** `customer-guardrail` and `employee-guardrail` exist, are configured, and have been tested directly against the Bedrock Guardrails API — but there is currently no supported way to bind a guardrail directly to a Harness so every Harness invocation runs through it automatically. Guardrail enforcement today is manual/out-of-band, not automatic on every turn.
4. **Lambda MCP targets don't generate typed Cedar schemas.** Because `check-order-status` and `create-support-ticket` are plain Lambda functions exposed as MCP targets (not schema-typed action groups), `CustomerPolicyEngine` can't introspect their input shape, so Cedar's schema is `null` for these targets and the Policy Engine runs in **Log Only** mode — it observes and logs would-be policy decisions but doesn't enforce them. Real enforcement here would need either typed MCP tool schemas or a policy layer inside the Lambdas themselves (which is partially what the identity-match checks in the Lambdas are standing in for today).
5. **Knowledge Base retrieval isn't logged in CloudWatch.** AgentCore Harnesses handle KB retrieval internally as part of their managed runtime, and that retrieval step doesn't currently surface as a discrete CloudWatch log entry the way Lambda tool invocations do. You can see the *result* of retrieval in the Harness's final answer and confirm it's grounded (scenario 1), but there's no audit trail of exactly which documents/chunks were retrieved for a given query today.
6. **A Cedar policy tying guardrail PII checks into the Gateway broke KB retrieval outright, with zero logged trace of the failure.** A policy was tried that connected `customer-guardrail`/`employee-guardrail`'s PII masking into `CustomerPolicyEngine` at the Gateway layer (distinct from the Harness-attachment gap in #3 above). With it active, calling `customer-public-kb` terminated the session — not a clean error, not a logged event, nothing to grep for in CloudWatch afterward. Deleting the policy restored normal retrieval immediately. This wasn't root-caused with confidence before the policy was removed, so it's recorded as an observed failure, not a fully explained one — see the full (partially reconstructed) writeup in `infrastructure/agentcore/policy-engine.md`, Attempt 3.

---

## Roadmap / what I'd do next

In rough priority order:

1. Wire API Gateway → AgentCore end-to-end (resolves #1) — this is the load-bearing gap.
2. Move Gateway Inbound Auth from `AWS_IAM` to OAuth so the Gateway sees real end-user identity, and turn `CustomerPolicyEngine` from Log Only to enforcing (resolves #2, unblocks real use of #4).
3. Re-implement `check-order-status` and `create-support-ticket` as typed action-group schemas rather than raw Lambda/MCP targets so Cedar has something to reason about (resolves #4).
4. Revisit guardrail-to-Harness attachment once AgentCore supports it natively (resolves #3).
5. Add an explicit retrieval-logging shim (log the query and returned chunk IDs from inside the Harness's tool-use trace, if AgentCore exposes that) to close the KB audit gap (resolves #5).
6. Before touching Cedar-guardrail-KB policies again, isolate the variable: reproduce with just the guardrail PII config (no Cedar policy) and just the Cedar policy (no new PII types) separately, and confirm whether AWS surfaces *any* log for a Gateway-side policy-triggered session termination before relying on this path again (resolves #6).
