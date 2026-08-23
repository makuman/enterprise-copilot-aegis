# AgentCore Harnesses

Two Harnesses, one per audience. `Customer_Support_Harness` is the more fully built out of the two — it's the one connected to a Gateway with real tools; `Employee_Internal_Harness` currently only has Knowledge Base access.

## `Customer_Support_Harness`

| Setting | Value |
|---|---|
| Runtime ID | `harness_Customer_Support_Harness-0Xz0RMFlmf` |
| Runtime ARN | `arn:aws:bedrock-agentcore:ap-southeast-2:<ACCOUNT_ID>:runtime/harness_Customer_Support_Harness-0Xz0RMFlmf` |
| Version | 10 |
| Status | READY |
| Model | Amazon Nova 2 Lite (Harness playground default) / `global.anthropic.claude-sonnet-4-6` (via Edit Harness config) |
| IAM role | `AmazonBedrockAgentCoreHarnessDefaultServiceRole-i3nzy` |
| Container | `public.ecr.aws/y5n7p0r5/harness-ap-southeast-2:latest` |
| Network | PUBLIC |
| Gateway connected | `CustomerKbGateway` — IAM outbound auth (see `infrastructure/agentcore/gateway.md`) |
| Session timeout | 900s |
| Max session lifetime | 28800s |

Version 10 reflects several iterations on the system prompt and Gateway wiring during development — not a concerning number on its own, just worth knowing the runtime has been revised repeatedly rather than deployed once and left alone.

### Model note: playground default vs. configured model

The Harness **playground** in the AgentCore console defaults to **Amazon Nova 2 Lite** regardless of what's configured on the Harness itself — this is a playground UI default, not necessarily what a real invocation uses. The Harness's actual configured model, set via **Edit Harness**, is **Claude Sonnet 4.6**. When reviewing playground test transcripts, keep in mind you may be looking at Nova 2 Lite's behavior unless the playground's model selector was explicitly changed to match the configured model before testing.

### System prompt

```
You are an AI customer support assistant. Your job is to help customers
answer questions using the knowledge base, check their order status, or
create support tickets if they need assistance.

Rules:
1. Only answer based on information provided in the knowledge base or
   retrieved via tools.
2. If a user asks for an order status, ask for their user_id if not
   provided, and call the check_order_status tool.
```

This is intentionally short. It establishes grounding discipline (rule 1 — don't answer from parametric knowledge) and one concrete procedural rule (rule 2 — get a `user_id` before calling the order tool) rather than trying to enumerate every edge case in the prompt itself. Consistent with the project's core principle: the prompt shapes *behavior and UX*, it is not what prevents a customer from accessing another customer's data — that's enforced in the Lambda tools themselves (see `infrastructure/agentcore/gateway.md` and the Lambda source in `lambda/`), not by rule-following here.

### Session configuration

- **Session timeout: 900s (15 minutes)** — an idle session is torn down after 15 minutes of inactivity.
- **Max session lifetime: 28800s (8 hours)** — even an actively-used session is hard-capped at 8 hours before requiring a fresh session, regardless of activity. This is a reasonable ceiling for a support conversation; nothing about this project's use case needs a session to persist longer than a working day.

## `Employee_Internal_Harness`

| Setting | Value |
|---|---|
| Runtime ID | `harness_Employee_Internal_Harness-lx37urGz0T` |
| Gateway connected | `EmployeeKbGateway` (`employee-internal-kb` target) |

This Harness is intentionally the thinner of the two builds. It has Knowledge Base retrieval (via `EmployeeKbGateway`'s `employee-internal-kb` target, backed by KB `QGDYVZIXL2`) but no Lambda-backed action tools — there is no employee-side equivalent of `check-order-status` or `create-support-ticket` today. That reflects where development time went (customer support demo first), not a deliberate architectural decision to keep the employee side read-only forever; it just hasn't been built out yet.

Detailed Gateway/target configuration for `EmployeeKbGateway` is not separately documented at the same depth as `CustomerKbGateway` in `infrastructure/agentcore/gateway.md`, since it currently exposes a single KB target and has no Lambda targets, Policy Engine, or identity-propagation concerns to write up yet.

## How to invoke

**Harness playground (what all testing in this project uses today):** Bedrock AgentCore console → Harness → `Customer_Support_Harness` → **Test Harness**. This is a direct console-driven conversation with the Harness, bypassing API Gateway entirely — see Known Limitation #1 in the main README for why.

**Via API, once wired:** the intended production path is browser → API Gateway (JWT-verified) → AgentCore Harness invoke endpoint, with the verified Cognito identity forwarded as part of the invocation. This is not built yet. The Gateway's own invocation URL (for the tools/KB behind `Customer_Support_Harness`, once a client is authenticated to call it directly) is documented in `infrastructure/agentcore/gateway.md`.
