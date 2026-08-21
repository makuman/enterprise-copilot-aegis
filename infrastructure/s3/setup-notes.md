# S3 Setup Notes

Two buckets, one per audience, each feeding exactly one Bedrock Knowledge Base. This is the storage-layer half of the "retrieval is bucket-scoped" guarantee described in the README — there is no shared prefix, no shared bucket-with-folders design here on purpose. Two audiences, two buckets, two KBs, full stop.

## Buckets

| Bucket | Audience | Contents | Encryption | Public access |
|---|---|---|---|---|
| `copilor-ai-internal-docs-2026` | Employee | 15 mock internal HR/IT/SOP markdown docs | SSE-KMS | Blocked |
| `copilot-ai-public-docs-2026` | Customer | 10 mock public FAQ markdown docs | SSE-KMS | Blocked |

### The typo is intentional (and left as-is)

`copilor-ai-internal-docs-2026` — note **"copilor"**, not "copilot" — was a typo made when creating the bucket, caught immediately after, and deliberately **left uncorrected** rather than deleted and recreated. Two reasons:

1. S3 bucket names are global and immutable once created; renaming means delete-and-recreate, which for a bucket already wired to a Knowledge Base ingestion job means re-doing that wiring for no functional benefit.
2. Leaving it in place is a small but honest reminder that this bucket is **not** meant to be guessed, typed from memory, or referenced by convention — it's referenced by exact name/ARN in IAM policies and KB data source config, same as any other bucket would be. The typo doesn't weaken anything; it's cosmetic. Documenting it here (rather than quietly hoping nobody notices) is the point.

The public bucket, `copilot-ai-public-docs-2026`, is spelled correctly.

## Encryption

Both buckets use **SSE-KMS** (server-side encryption with a KMS key), not SSE-S3. This was a deliberate choice over the DynamoDB tables (which use the default AWS-owned key — see `infrastructure/dynamodb/setup-notes.md`): document content is the thing actually being retrieved and surfaced to end users through RAG, so it gets the stronger key-management story (auditable key usage via CloudTrail, ability to revoke/rotate independently of the bucket).

## Public access block

Both buckets have **S3 Block Public Access** enabled at the bucket level (all four settings on: block public ACLs, block public policy, ignore public ACLs, restrict public buckets). "Public" in `copilot-ai-public-docs-2026` describes the *audience the documents are written for* (customers, via the customer-facing KB and agent), not that the bucket itself is internet-readable. Nothing in either bucket is reachable directly over the internet — all access is mediated through the Knowledge Base retrieval path, which itself is only reachable through an authenticated agent session.

## Document layout

Both buckets are flat — no subfolder structure, just markdown files directly at the bucket root, one file per document. This matches how Bedrock Knowledge Bases ingest a data source: each file becomes its own set of chunks/embeddings, and flat layout kept the ingestion config simple for a doc set this size (15 and 10 files respectively). If this were to grow past a few dozen docs per bucket, prefix-based organization (e.g. `hr/`, `it/`, `sop/`) would be worth adding — not needed yet.

### Internal docs (`copilor-ai-internal-docs-2026`) — 15 files

Mock HR, IT, and SOP documentation for a fictional company ("Aegis Retail Inc.," used consistently across the mock data set). Representative samples are checked into this repo at `mock-data/internal-docs/` (3 of the 15, chosen to cover HR, IT, and SOP categories):

- `pto-and-leave-policy.md`
- `it-password-and-access-policy.md`
- `incident-escalation-sop.md`

The remaining 12 files in the live bucket follow the same style/format but aren't duplicated into this repo to keep it focused — the three samples are representative of the full set's tone and structure.

### Public docs (`copilot-ai-public-docs-2026`) — 10 files

Mock customer-facing FAQ documentation for the same fictional company. Representative samples at `mock-data/public-docs/` (3 of the 10):

- `returns-and-refunds-faq.md` — this is the doc that answers demo scenario 1 ("What is your return policy for damaged electronic items?")
- `shipping-and-delivery-faq.md`
- `account-and-order-management-faq.md`

## IAM

Access to both buckets is scoped via IAM role, not bucket policy — the Knowledge Base service role for each KB (`QGDYVZIXL2` → internal bucket, `RXPSJJFSN8` → public bucket) has `s3:GetObject` / `s3:ListBucket` scoped to exactly its own bucket's ARN, and nothing else. Neither KB's service role has any permission on the other bucket. This is the same "structural, not policy-language" boundary philosophy as the Cognito pool split — worth confirming periodically that neither role's policy has drifted to include a wildcard bucket ARN.
