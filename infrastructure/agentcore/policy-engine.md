# Policy Engine: `CustomerPolicyEngine`

A Cedar-based policy engine attached to `CustomerKbGateway`, currently running in `LOG_ONLY` mode. This document is as much a record of what was **tried and didn't work** as it is a description of current state — the failed attempts are the useful part for anyone trying to pick this up later.

## Details

| Setting | Value |
|---|---|
| ID | `CustomerPolicyEngine-unnm47fna4` |
| ARN | `arn:aws:bedrock-agentcore:ap-southeast-2:<ACCOUNT_ID>:policy-engine/CustomerPolicyEngine-unnm47fna4` |
| Status | ACTIVE |
| Associated gateway | `CustomerKbGateway` |
| Enforcement mode | `LOG_ONLY` |
| Created | August 21, 2026 |

## Policies

### 1. Baseline permit policy

Permits **all** principals, **all** actions, **all** resources on the Gateway.

This exists for a non-obvious reason: **once a Policy Engine is attached to a Gateway, the Gateway becomes deny-by-default.** Without an explicit baseline `permit`, attaching `CustomerPolicyEngine` at all — even before writing a single meaningful restriction — would have silently broken every tool call, KB retrieval included. The baseline permit policy is what keeps the Gateway functional while `LOG_ONLY` mode is used to observe what a *real* policy's decisions would look like before actually restricting anything.

## Cedar guardrail policies attempted (and why they failed)

Three more targeted policies were attempted on top of the baseline permit. The first two were both blocked by the same underlying root cause (below); the third failed differently and isn't as precisely root-caused — see the caveat in that section.

### Attempt 1: `CustomerContentBlock`

**Intent:** use `BedrockGuardrails::ContentFilter` against tool-call input to get Cedar-level content filtering independent of the (currently unattached — see `infrastructure/bedrock/guardrails.md`) Bedrock Guardrails.

```cedar
forbid (principal, action, resource == AgentCore::Gateway::"<arn>")
when guardrails {
  BedrockGuardrails::ContentFilter(["VIOLENCE","HATE",...], [context.input.description])
    .maxConfidenceScore().greaterThan(decimal("0.5"))
};
```

**Result — error:**

```
argument context.input.description is not present in the context of action
AgentCore::Action::CallTool
```

### Attempt 2: `CustomerSelfLookupOnly`

**Intent:** a per-user self-lookup restriction — enforce, at the Cedar layer, that a caller can only look up their own `user_id`. This would have been the "correct" structural fix for cross-tenant isolation (see demo scenario 4 in `tests/test-scenarios.md`).

```cedar
forbid (
  principal is AgentCore::OAuthUser,
  action == AgentCore::Action::"check-order-status",
  resource == AgentCore::Gateway::"<arn>"
)
unless { context.input.user_id == principal.id };
```

**Result — error:** the same underlying failure as Attempt 1 (`context.input.*` fields not present), **plus a second, independent problem:** the policy was written against `principal is AgentCore::OAuthUser` — but under the Gateway's current `AWS_IAM` inbound auth, the principal on every request is never an `AgentCore::OAuthUser` at all; it's the **Harness's IAM execution role**, the same value for every customer. So this specific policy couldn't have matched any real request even with a fixed schema — it needs the OAuth inbound-auth migration described in `infrastructure/agentcore/gateway.md` as well.

### Attempt 3: guardrail-linked PII policy, tied to KB retrieval

**Caveat up front:** unlike Attempts 1 and 2 above, the policy for this attempt was deleted before it got written up here, so there's no preserved Cedar source or verbatim error text. What follows is reconstructed from memory, not a byte-for-byte record — treat the specifics as approximate, not confirmed the way the other two attempts are.

**Setup:** PII types were added to the guardrails via the console's **Add new PII** flow — `EMAIL`, `PHONE`, `NAME`, `ADDRESS`, each set to Enable + **Mask** on both Input and Output. (`NAME` is a real, current addition to both `customer-guardrail` and `employee-guardrail`'s PII filters, confirmed still in place today — see the updated PII type list in `infrastructure/bedrock/guardrails.md`. Whether `customer-guardrail`'s existing **Block** action changed to Mask specifically for this test, or stayed Block while only `employee-guardrail` used Mask, wasn't confirmed — noted as an open question rather than asserted either way.) A Cedar policy was then created on `CustomerPolicyEngine` tying these guardrails to the Gateway.

**What happened:** with the policy active, calling `customer-public-kb` broke — the session terminated rather than returning a normal response or a clean error. Where PII masking did fire elsewhere, it showed up as literal placeholder tags (`[NAME]`, `[EMAIL]`) in place of the matched spans, consistent with Mask behavior.

**The notable part — this failure isn't logged anywhere.** Unlike the Lambda tools (which emit an explicit `audit: true` JSON line to CloudWatch on every invocation, mismatch or not — see Section 3 of `tests/test-scenarios.md`), this session termination produced no discoverable trace in CloudWatch. There's no log group, no audit line, nothing to grep for after the fact — the only way to know it happened was watching it happen live in the Harness playground. This is a materially worse gap than the already-documented "KB retrieval isn't logged" limitation (#5 in the main README): that one is a missing *detail* (which chunks were retrieved); this one is a missing *event* (a hard session failure with zero audit trail).

**Fix:** deleting the Cedar policy restored normal KB retrieval immediately. It's not confirmed whether the guardrail PII config itself (independent of the Cedar policy) contributed to the break, or whether the Cedar policy alone was sufficient to cause it — since both were removed/still-present in different combinations without isolating the variable.

**Why this isn't folded into "Root cause" below:** Attempts 1 and 2 failed on the Lambda targets, which are confirmed to have no Cedar schema (`cedarSchema: null`). The KB target, by contrast, does have a real Cedar schema (see `infrastructure/bedrock/knowledge-bases.md`) — so the "no schema" explanation doesn't apply here. The actual mechanism behind this failure hasn't been root-caused with the same confidence as Attempts 1 and 2, and shouldn't be presented as more understood than it is.

### Root cause (shared by Attempts 1 and 2)

Lambda MCP targets **do not generate typed Cedar schemas**. Confirmed directly:

```bash
aws bedrock-agentcore-control get-gateway-target \
  --gateway-identifier customerkbgateway-i66wz396e9 \
  --target-id KVT1FLB3OF \
  --region ap-southeast-2 \
  --query 'cedarSchema'
# → null
```

Returns `null` — no schema generated for Lambda targets. Confirmed for both `check-order-status` and `create-support-ticket`. Without a typed schema, Cedar has no declared shape for a Lambda target's input, so it falls back to treating every invocation as a generic `AgentCore::Action::CallTool` action with **no exposed input fields** — there's nothing named `context.input.user_id` or `context.input.description` for a policy to reference, regardless of how the policy is written.

### Resolution actually shipped

Given both Cedar attempts were structurally blocked (not just misconfigured), tool-level authorization was implemented directly in the Lambda code instead:

- An `identity_match` boolean, computed by comparing `sessionAttributes.authenticated_user_id` against the model-supplied `user_id`, logged on every invocation of both tools.
- A hard `CROSS_USER_ATTEMPT` audit event and a 403 rejection in `create-support-ticket` specifically, when those two values disagree.

Both of these land in CloudWatch under `/aws/lambda/create-support-ticket` and `/aws/lambda/check-order-status`, filterable with `--filter-pattern "audit"` — see `tests/test-scenarios.md` Section 3. This is documented in more depth, including its own limitations (the two tools don't enforce identically — see `check-order-status`'s softer, log-only posture), in `tests/test-scenarios.md` and in the Lambda source under `lambda/`.

## What Cedar *is* good for in this architecture, today

Not a wasted integration — just narrower than originally hoped, given the current schema/auth constraints:

- **Coarse tool-level access control** — which IAM roles/principals can call which Gateway targets at all (e.g. restricting `create-support-ticket` to only be callable by the Harness's own role, not by some other service that might get IAM access to the Gateway later).
- **Temporal policies** — time-based access restrictions (e.g. disabling a target outside business hours), which don't depend on per-user `context.input` fields at all.
- **Once OAuth inbound auth is configured** (see `infrastructure/agentcore/gateway.md`): per-user attribute checks against verified JWT claims become viable via `principal.getTag(...)` against real claim data, since `principal` would then resolve to the actual authenticated customer rather than the Harness's shared IAM role. That's the point at which `CustomerSelfLookupOnly`-style policies become worth revisiting — not before.
