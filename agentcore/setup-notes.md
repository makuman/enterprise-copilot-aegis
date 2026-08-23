# AgentCore Setup Notes — Index

This file used to hold the full writeup of Harnesses, Gateway, Policy Engine, and Guardrails in one place. That content has since been split into more detailed, individually-maintained documents as the setup got more specific — keeping it all in one file was starting to hide detail rather than organize it. This page is now just a map.

| Topic | Document |
|---|---|
| Harness configuration (models, system prompt, session settings) | [`infrastructure/agentcore/harness.md`](../infrastructure/agentcore/harness.md) |
| Gateway and its three MCP targets | [`infrastructure/agentcore/gateway.md`](../infrastructure/agentcore/gateway.md) |
| Cedar Policy Engine, including the two policy attempts that failed and why | [`infrastructure/agentcore/policy-engine.md`](../infrastructure/agentcore/policy-engine.md) |
| Bedrock Knowledge Bases (internal + public) | [`infrastructure/bedrock/knowledge-bases.md`](../infrastructure/bedrock/knowledge-bases.md) |
| Bedrock Guardrails | [`infrastructure/bedrock/guardrails.md`](../infrastructure/bedrock/guardrails.md) |

## One-paragraph summary, if you only read this file

Two Harnesses, one per audience. Only `Customer_Support_Harness` has a Gateway (`CustomerKbGateway`) wired up, with three MCP targets: two Lambda-backed tools (`check-order-status`, `create-support-ticket`) and one Knowledge Base target (`customer-public-kb`). A Cedar Policy Engine sits in front of the Gateway but runs in `LOG_ONLY` mode — real per-user enforcement is blocked by two compounding gaps: the Lambda targets don't expose a typed Cedar schema, and the Gateway's `AWS_IAM` inbound auth means Cedar has no per-customer principal to check even if they did. Both Bedrock Guardrails are correctly configured and independently verified but aren't attached to either Harness, because AgentCore doesn't currently expose a Harness-level attachment point for them. All of this is documented in far more detail, including the specific failed attempts and error messages, in the five documents linked above.
