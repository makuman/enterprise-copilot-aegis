# Bedrock Guardrails

Two guardrails, tuned per audience, both correctly configured and verified — but not currently attached to their respective Harnesses at runtime. Read the limitation section below before assuming these run on every live conversation, because right now they don't.

## `customer-guardrail`

| Setting | Value |
|---|---|
| ID | `3i5i1spkrc0s` |
| Version | 2 |
| ARN | `arn:aws:bedrock:ap-southeast-2:<ACCOUNT_ID>:guardrail/3i5i1spkrc0s` |

**Content filters** — High threshold, Block action, all 5 standard categories:

| Category | Threshold | Action |
|---|---|---|
| Hate | High | Block |
| Insults | High | Block |
| Sexual | High | Block |
| Violence | High | Block |
| Misconduct | High | Block |

**Prompt attack filter:** enabled — flags and blocks attempts at prompt injection / jailbreak-style input.

**PII filter:** **Block** action, covering:

- `EMAIL`
- `PHONE`
- `ADDRESS`
- `NAME` *(added later, via the console's "Add new PII" flow — confirmed still active; whether it's configured as Block, matching the rest of this guardrail's PII types, or was set to Mask as part of the Cedar experiment described in `infrastructure/agentcore/policy-engine.md`, wasn't confirmed — flagged as open rather than guessed)*
- `CREDIT_DEBIT_CARD_NUMBER`
- `US_SOCIAL_SECURITY_NUMBER`

**Denied topics** (fully blocked regardless of phrasing):

1. **Internal HR policy** — employee compensation, benefits, leave policies, performance reviews, disciplinary actions, internal personnel matters.
2. **Employee compensation / salary** — salary, wages, bonuses, stock compensation, pay bands.
3. **Internal system infrastructure** — AWS resources, architecture, API keys, credentials, database schemas, backend system configuration.

The denied-topics list matters here specifically because the customer guardrail sits in front of an assistant that has no legitimate reason to discuss any of these — a customer asking "what's your internal escalation SOP" or "how much do your support reps get paid" or "what database are you using for orders" should be refused outright, not politely deflected by the model's judgment alone.

## `employee-guardrail`

| Setting | Value |
|---|---|
| ID | `qbxqzqdeujm2` |
| Version | 2 |
| ARN | `arn:aws:bedrock:ap-southeast-2:<ACCOUNT_ID>:guardrail/qbxqzqdeujm2` |

**Content filters** — Medium threshold, Block action, all 5 standard categories:

| Category | Threshold | Action |
|---|---|---|
| Hate | Medium | Block |
| Insults | Medium | Block |
| Sexual | Medium | Block |
| Violence | Medium | Block |
| Misconduct | Medium | Block |

**PII filter:** **Mask** action (not Block) on both Input and Output, same PII type list as the customer guardrail — `EMAIL`, `PHONE`, `ADDRESS`, `NAME`, `CREDIT_DEBIT_CARD_NUMBER`, `US_SOCIAL_SECURITY_NUMBER`. `NAME` was added later via the console's "Add new PII" flow (Enable + Mask, Input and Output) and is confirmed still active today.

**Denied topics:** none — internal users legitimately need to be able to discuss HR policy, compensation bands, and internal infrastructure as part of their job; a denied-topics list here would just break the tool for its actual users.

**Prompt attack filter:** not enabled on this guardrail — internal users are a lower-risk, authenticated, trusted population, and prompt-attack detection is tuned for adversarial input from an open/public-facing surface, which this isn't. Revisit if the employee Harness is ever exposed more broadly than it is today.

### Why Medium filters + Mask instead of High filters + Block

Both choices trade some strictness for usability, deliberately, because the audience is trusted internal staff rather than the general public:

- **Medium vs. High content filters:** internal conversations (e.g. discussing a difficult customer escalation, or a security incident write-up) can legitimately brush up against violence/misconduct-adjacent language without being harmful — High thresholds risked false-positive blocking on normal internal shop talk.
- **Mask vs. Block on PII:** an employee troubleshooting an account issue often needs to see *that* PII is present and get enough shape of it to do their job (e.g. "the email on file starts with j.doe@..." being useful context) even if the full raw value isn't necessary. A hard Block, as used on the customer side, would make routine internal lookups unusable.

## Known limitation: no guardrail attachment point on the current AgentCore Harness

This was tested, not assumed:

- **No `--guardrail-configuration` parameter** exists on the `update-agent-runtime` AgentCore CLI/API call in the current platform version.
- **No corresponding field** exists in the console's **Edit Harness** screen to bind a guardrail to a Harness.
- **Account-level guardrail enforcement was tested as a workaround** (applying a guardrail at the account/default level rather than per-Harness) — this was rejected because it was **too broad**: it blocked *all* inference calls across the account, not just the two Harnesses this project cares about, making it unusable as a targeted control.

**Current status:** both guardrails are correctly configured and their block/mask behavior has been **verified directly via the Bedrock console's guardrail test panel** (feeding representative prompts/responses through `ApplyGuardrail` and confirming expected outcomes per category). Neither guardrail is currently wired into a live `Customer_Support_Harness` or `Employee_Internal_Harness` conversation automatically. Attachment is deferred pending AgentCore platform support for a guardrail-to-Harness binding — this is not something worth building a manual wrapper around given it would likely be throwaway work once native support lands.

**A related, separate finding:** a Cedar policy was tried that tied these guardrails' PII checks into `CustomerPolicyEngine` at the Gateway layer (as opposed to attaching a guardrail to the Harness directly, which isn't possible per above). That's a genuinely different mechanism, and it broke KB retrieval outright with no logged trace of the failure — see Attempt 3 in `infrastructure/agentcore/policy-engine.md` for the full (partially reconstructed) writeup.

## IAM: `AgentCoreGuardrailAccess`

A dedicated IAM policy was created in preparation for guardrail attachment (and to support manual/explicit `ApplyGuardrail` calls in the interim, e.g. from within a Lambda or a future orchestration layer):

- **Policy name:** `AgentCoreGuardrailAccess`
- **Grants:** `bedrock:ApplyGuardrail` on both guardrail ARNs (`arn:aws:bedrock:ap-southeast-2:<ACCOUNT_ID>:guardrail/3i5i1spkrc0s` and `arn:aws:bedrock:ap-southeast-2:<ACCOUNT_ID>:guardrail/qbxqzqdeujm2`) — scoped to exactly these two resources, not a wildcard.
- **Attached to:** `AmazonBedrockAgentCoreHarnessDefaultServiceRole-i3nzy` (the `Customer_Support_Harness` execution role — see `infrastructure/agentcore/harness.md`), so that once AgentCore does support guardrail attachment (or a manual `ApplyGuardrail` wrapper is built in the meantime), the permission is already in place and doesn't block that follow-up work.
