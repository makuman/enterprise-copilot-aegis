# AgentCore Setup Notes

This is where the two audiences' infrastructure converges into an actual conversational agent. Two Harnesses (one per audience), one Gateway (customer-side only, so far), a Policy Engine sitting in front of the Gateway's tool calls, and two Guardrails that exist but aren't yet bound directly to their Harnesses.

## Harnesses

| Harness | Audience | Model |
|---|---|---|
| `Customer_Support_Harness` | Customer | Nova 2 Lite / Claude Sonnet 4.6 |
| `Employee_Internal_Harness` | Employee | *(same tier of model, no tool-calling wired up yet — KB-only)* |

`Customer_Support_Harness` is the more built-out of the two: it's connected to `CustomerKbGateway`, which exposes both DynamoDB-backed tools and the public Knowledge Base as MCP targets, giving it a genuine retrieve-and-act loop. `Employee_Internal_Harness` currently only has its Knowledge Base (`QGDYVZIXL2`, internal docs) — no Gateway or tools have been built for the employee side yet. That's a reasonable "customer support demo first" prioritization, not an oversight, but it does mean the employee side of this project is intentionally the thinner half.

Both Harnesses were tested directly via the **AgentCore console playground** rather than through the API Gateway routes — see Known Limitation #1 in the main README.

## Customer Gateway: `CustomerKbGateway`

| Setting | Value |
|---|---|
| Gateway ID | `customerkbgateway-i66wz396e9` |
| Gateway ARN | `arn:aws:bedrock-agentcore:ap-southeast-2:532260185737:gateway/customerkbgateway-i66wz396e9` |
| Inbound Auth | `AWS_IAM` |
| Protocol | MCP |

### Targets

| Target | Type | Backs |
|---|---|---|
| `check-order-status` | Lambda / MCP | `orders` DynamoDB table |
| `create-support-ticket` | Lambda / MCP | `support-tickets` DynamoDB table |
| `customer-public-kb` | Knowledge Base / MCP | KB `RXPSJJFSN8` (public docs) |

All three targets are exposed to `Customer_Support_Harness` as callable MCP tools/resources. From the model's perspective, "look something up in the FAQ" and "look up an order" are the same shape of action (an MCP tool call) — the Gateway is what fans that out to a Lambda invocation in two cases and a Knowledge Base retrieval in the third.

Each Gateway target was smoke-tested **independently** before wiring into the Harness — invoking `check-order-status` and `create-support-ticket` directly as MCP tool calls with hand-crafted `sessionAttributes` to confirm the identity-match logic in each Lambda behaved as expected (see `tests/test-scenarios.md`), and separately confirming `customer-public-kb` retrieval returned grounded chunks from `RXPSJJFSN8` before trusting the Harness's end-to-end answers.

### Inbound Auth: `AWS_IAM` (known gap)

The Gateway's inbound auth is currently IAM-based rather than OAuth-based. Practically, this means:

- The Gateway authenticates the *caller* (the Harness's execution identity) via SigV4/IAM, not via the original Cognito end-user's token.
- The Gateway itself has no notion of "which Cognito user is this request ultimately on behalf of" — that context doesn't propagate through IAM auth the way it would through an OAuth token pass-through.
- As a workaround, the two Lambda targets accept `sessionAttributes` (populated upstream, currently in ad hoc fashion for testing rather than via a real, automatic Cognito-to-session-attribute pipeline) containing `authenticated_user_id` and `pool`, and do their own identity comparison against the model-supplied arguments. This is what makes the cross-tenant-isolation demo (scenario 4) work today — but it's a Lambda-level workaround standing in for what should be Gateway-level, OAuth-backed identity propagation.
- Because the Gateway itself doesn't have real per-user identity, `CustomerPolicyEngine`'s audit logs show `authenticated_identity: UNKNOWN` at the Gateway layer even when the Lambda-level logs correctly show the real authenticated user. Don't be confused by that split when reading logs across both layers — they're two different points in the request path with two different levels of identity visibility today.

OAuth-based inbound auth is the documented fix (see README roadmap item #2) — deferred rather than solved, because it also requires resolving how a Cognito ID token gets forwarded/exchanged into whatever the Gateway's OAuth inbound auth expects, which wasn't scoped into this phase of the project.

## Policy Engine: `CustomerPolicyEngine`

Cedar-based policy engine sitting in front of `CustomerKbGateway`'s targets. Currently running in **Log Only** mode — it evaluates and logs what a Cedar policy decision *would* be, but does not block/enforce.

### Why Log Only, and why Cedar schema is null for the Lambda targets

Cedar policy evaluation needs a typed schema for the resources/actions it's reasoning about. The Knowledge Base target (`customer-public-kb`) has a well-defined MCP resource shape the Policy Engine can introspect. The two Lambda targets (`check-order-status`, `create-support-ticket`) are plain Lambda functions exposed as MCP tools with an untyped/freeform input contract — from the Policy Engine's point of view, their input schema is effectively opaque, so Cedar has nothing to build a typed schema against for them. The console reflects this directly: schema is `null` for both Lambda targets.

Without a schema, Cedar can't write a meaningful `permit`/`forbid` policy referencing, say, `context.input.user_id` — there's no typed `user_id` field for the policy language to bind to. That's the direct cause of running in Log Only rather than Enforce mode: enforcing policies against fields the engine can't see the shape of isn't meaningfully possible yet.

**What's actually enforcing identity today, in the absence of Cedar enforcement:** the Lambdas' own hand-written identity checks (comparing `sessionAttributes.authenticated_user_id` against the claimed `user_id`) are doing the job Cedar would ideally be doing at the Gateway layer. This is functionally adequate for the two tools that have it, but it means enforcement logic lives in two different places with two different levels of rigor (hard 403 in `create-support-ticket`, log-only mismatch flag in `check-order-status`) rather than one consistent policy layer.

### Path to fixing this

Converting the Lambda targets to typed MCP tool schemas (explicit `user_id: string`, `order_id: string` parameter definitions rather than a freeform event payload) would give Cedar something to bind policies to, at which point `CustomerPolicyEngine` could plausibly move from Log Only to Enforce for both tools. This is README roadmap item #3.

## Guardrails

| Guardrail | ID | Version | Config |
|---|---|---|---|
| `customer-guardrail` | `3i5i1spkrc0s` | 2 | High content filters, PII **Block**, denied topics, prompt-attack detection |
| `employee-guardrail` | `qbxqzqdeujm2` | 2 | Medium content filters, PII **Mask** |

Both were built and tested directly against the Bedrock Guardrails `ApplyGuardrail` API (feeding representative prompts/responses through each and confirming the expected block/mask behavior) — **not** through an end-to-end Harness conversation, because:

### Known limitation: guardrail-to-Harness attachment isn't available in the current AgentCore version

There is currently no supported mechanism in AgentCore to bind a Bedrock Guardrail directly to a Harness so it runs automatically on every turn (input and output) the way it would if wired into, say, a direct Bedrock `InvokeModel` call or a Bedrock Agent. This means the guardrails exist, are correctly configured, and have been validated in isolation — but a live conversation with `Customer_Support_Harness` today does not automatically pass through `customer-guardrail` unless that gets manually re-integrated (e.g. calling `ApplyGuardrail` as an explicit pre/post step around the Harness invocation, which hasn't been built here). Flagged as README roadmap item #4 — revisit once AgentCore supports native attachment, since building a manual wrapper around this now would likely be throwaway work.

**Why the two guardrails' PII behavior differs (Block vs. Mask):** the customer guardrail blocks on PII because the customer-facing surface should treat any PII showing up in a *generated response* as something to stop outright — there's no legitimate reason a support answer to a customer needs to echo raw PII back. The employee guardrail masks instead of blocking because internal staff frequently need enough surrounding context to actually do their job (e.g. seeing that *a* customer's account had *a* flagged transaction, even if the raw card number itself is masked) — a hard block would make internal tooling frequently unusable rather than just safer.

## Knowledge Bases

| KB | ID | Backing bucket | Used by |
|---|---|---|---|
| Internal | `QGDYVZIXL2` | `copilor-ai-internal-docs-2026` | `Employee_Internal_Harness` (direct) |
| Public | `RXPSJJFSN8` | `copilot-ai-public-docs-2026` | `Customer_Support_Harness` (via `customer-public-kb` Gateway target) |

### Known limitation: KB retrieval isn't logged in CloudWatch

Both Harnesses handle Knowledge Base retrieval as part of their managed runtime — there is currently no discrete CloudWatch log entry emitted for "query X was sent to KB Y, chunks A/B/C were retrieved," the way there is for a Lambda tool invocation (which logs explicitly via `print()` in both Lambda functions). You can confirm retrieval happened and is grounded by inspecting the Harness's final answer for content that only exists in the source docs (this is exactly what demo scenario 1 relies on), but there's no query-level audit trail today. README roadmap item #5.
