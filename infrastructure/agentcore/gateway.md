# AgentCore Gateway: `CustomerKbGateway`

The Gateway is what turns `Customer_Support_Harness` from "a model with a Knowledge Base" into "a model that can retrieve, look up structured order data, and write support tickets" — it's the MCP server sitting between the Harness and the three concrete targets below.

## Gateway details

| Setting | Value |
|---|---|
| ID | `customerkbgateway-i66wz396e9` |
| ARN | `arn:aws:bedrock-agentcore:ap-southeast-2:532260185737:gateway/customerkbgateway-i66wz396e9` |
| URL | `https://customerkbgateway-i66wz396e9.gateway.bedrock-agentcore.ap-southeast-2.amazonaws.com/mcp` |
| Protocol | MCP |
| Inbound Auth | `AWS_IAM` |
| IAM role | `AmazonBedrockAgentCoreGatewayDefaultServiceRole1787149215270` |
| Status | READY |
| Policy Engine | `CustomerPolicyEngine` (`LOG_ONLY` mode — see `infrastructure/agentcore/policy-engine.md`) |
| Supported MCP versions | `2025-11-25`, `2026-07-28` |

## Targets

Three targets, all currently `READY`:

### 1. `check-order-status`

| Setting | Value |
|---|---|
| Type | Lambda / MCP |
| Target ID | `VLX8MGRONW` |
| Path | `/check-order-status` |
| Lambda ARN | `arn:aws:lambda:ap-southeast-2:532260185737:function:check-order-status` |
| Status | READY |

**Input schema:**

| Field | Type | Required |
|---|---|---|
| `user_id` | string | yes |
| `order_id` | string | yes |

### 2. `create-support-ticket`

| Setting | Value |
|---|---|
| Type | Lambda / MCP |
| Target ID | `KVT1FLB3OF` |
| Path | `/create-support-ticket` |
| Lambda ARN | `arn:aws:lambda:ap-southeast-2:532260185737:function:create-support-ticket` |
| Status | READY |

**Input schema:**

| Field | Type | Required |
|---|---|---|
| `user_id` | string | yes |
| `order_id` | string | yes |
| `topic` | string | yes |
| `description` | string | yes |

### 3. `customer-public-kb`

| Setting | Value |
|---|---|
| Type | Knowledge Base / MCP |
| Target ID | `QH2SXF1L6V` |
| Path | `/customer-public-kb` |
| Status | READY |

Backed by public KB `RXPSJJFSN8` — see `infrastructure/bedrock/knowledge-bases.md`.

## Testing approach

Each target was smoke-tested **independently** as a direct MCP tool call before ever being exercised through the Harness — invoking `check-order-status` and `create-support-ticket` with hand-crafted `sessionAttributes` to confirm the identity-match logic in each Lambda behaved as expected, and separately confirming `customer-public-kb` retrieval returned grounded chunks before trusting the Harness's end-to-end answers. See `tests/test-scenarios.md` for the specific results.

## Known limitation: Inbound Auth is `AWS_IAM`, not OAuth

This is the single most consequential limitation in the AgentCore layer, and it's worth being precise about exactly what it breaks:

- With `AWS_IAM` inbound auth, the **principal** the Gateway sees on every request is the Harness's own IAM execution role ARN — not the Cognito identity of the end customer who's actually chatting with the assistant.
- Cedar policies in `CustomerPolicyEngine` reason about a `principal` (who's calling) and a `context` (what they're calling with). A policy like *"permit this action only if `context.input.user_id == principal.id`"* is exactly the kind of per-user check you'd want here — but it cannot work today, because `principal.id` under `AWS_IAM` auth resolves to the Harness's IAM role ARN, which is the same for every customer. There is no per-user principal for Cedar to compare against.
- Separately (documented in more depth in `infrastructure/agentcore/policy-engine.md`), the Lambda targets don't even expose `context.input.*` fields to Cedar at all today, which is a second, independent reason per-user Cedar policies aren't enforceable yet — but the `AWS_IAM` principal problem would remain even if that were fixed.

**Correct fix:** switch the Gateway's inbound auth to OAuth, so a customer's Cognito-issued JWT (or a token derived from it) flows through to the Gateway and gives Cedar a real per-user `principal` to evaluate against. **This was deferred, not solved**, given the 2-day scope of this build phase — it's the top item in the project roadmap (see main README) alongside moving `CustomerPolicyEngine` from `LOG_ONLY` to enforcing once there's an actual per-user principal to enforce against.

**What's compensating for this today:** the two Lambda targets do their own identity comparison in code, using `sessionAttributes.authenticated_user_id` versus the model-supplied `user_id` argument — see the Lambda source in `lambda/` and the audit-log fields documented in `tests/test-scenarios.md`. This is a real, tested mitigation for the two tools that have it, but it is Lambda-level defense-in-depth standing in for what should be a Gateway/Cedar-level control.
