# Bedrock Knowledge Bases

Two Knowledge Bases, one per audience, each with its own S3 data source. No shared index, no shared prefix — this is the retrieval-layer half of the audience-partitioning story described in the main README.

## Internal KB

| Setting | Value |
|---|---|
| Knowledge Base ID | `QGDYVZIXL2` |
| Name | `employee-internal-kb` |
| S3 data source | `copilot-ai-internal-docs-2026` |
| Contents | 15 mock internal HR/IT/SOP markdown docs |
| Used by | `Employee_Internal_Harness` |
| Embedding model | Amazon Titan Text Embeddings |
| Vector store | OpenSearch Serverless (Quick-create) |

## Public KB

| Setting | Value |
|---|---|
| Knowledge Base ID | `RXPSJJFSN8` |
| Name | `customer-public-kb` |
| S3 data source | `copilot-ai-public-docs-2026` |
| Contents | 10 mock public FAQ markdown docs |
| Used by | `CustomerKbGateway`, as MCP target `customer-public-kb`, in turn used by `Customer_Support_Harness` |
| Embedding model | Amazon Titan Text Embeddings |
| Vector store | OpenSearch Serverless (Quick-create) |

Both KBs were created with the Bedrock console's "Quick-create" vector store flow, which provisions an OpenSearch Serverless collection automatically per KB rather than requiring a hand-built OpenSearch domain/collection first. Simpler to set up; see the cost note below for the tradeoff.

## Cost warning: OpenSearch Serverless minimum billing

**This is the single most important operational note in this document.** OpenSearch Serverless bills for provisioned OCUs (OpenSearch Compute Units) with a **minimum hourly charge that applies even when the collection is sitting near-idle** — there is no scale-to-zero for Serverless collections the way there is for, say, Lambda. Leaving both KBs' collections running continuously while not actively demoing or developing against them accrues cost for no benefit.

**Practical guidance:**

- **Delete the OpenSearch Serverless collections** (via the Bedrock console — deleting the KB's association or the underlying collection directly) when the project isn't being actively used, demoed, or developed against.
- **The S3 source documents are unaffected by this** — they live in `copilot-ai-internal-docs-2026` / `copilot-ai-public-docs-2026` independently of the vector store, so deleting the OpenSearch collection does not lose any document content, only the embeddings/index built from it.
- **Recreating a KB and re-syncing takes roughly 15 minutes** end to end (KB creation + OpenSearch Serverless collection provisioning + initial data source sync), since the source docs are already sitting in S3 and don't need to be re-uploaded. This is a deliberate, accepted tradeoff for this project: pay the ~15-minute recreation cost each time rather than the continuous per-hour Serverless minimum.
- If this were headed toward sustained production use rather than periodic demo/dev use, the right fix would be evaluating a provisioned OpenSearch domain with reserved capacity, or another vector store backend with a cheaper idle posture — not something pursued here given this project's usage pattern.

## Syncing a data source

After adding, editing, or removing a document in either S3 bucket, the corresponding KB will **not** pick up the change automatically — an explicit sync is required:

1. Bedrock console → **Knowledge Bases** → select the KB (`QGDYVZIXL2` or `RXPSJJFSN8`).
2. Under **Data source**, select the S3 data source and choose **Sync**.
3. Wait for the sync job to report **Complete** before testing — a sync in progress will serve stale/partial results if queried mid-sync.

## Testing a KB

Use the Bedrock console's built-in **test panel**, available directly on the Knowledge Base detail page:

1. Bedrock console → **Knowledge Bases** → select the KB → **Test Knowledge Base** panel (usually docked to the right side of the page).
2. Enter a natural-language query (e.g. "What is your return policy for damaged electronic items?" for the public KB) and inspect both the generated answer and the underlying retrieved source chunks — the panel shows which document(s) and chunk(s) fed the answer, which is useful for confirming grounding independent of however the Harness later phrases its response.
3. This is the same mechanism used to validate the public KB before trusting `Customer_Support_Harness`'s end-to-end tool-calling behavior — see `infrastructure/agentcore/gateway.md`.

Note that this console test panel is a more direct/lower-level way to exercise a KB than going through a Harness — it calls Retrieve/RetrieveAndGenerate against the KB directly, without any Gateway, Guardrail, or Harness system prompt in the loop. Useful for isolating "is the KB itself retrieving the right content" from "is the agent doing the right thing with what it retrieved."
