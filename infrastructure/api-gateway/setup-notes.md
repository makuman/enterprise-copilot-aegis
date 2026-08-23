# API Gateway Setup Notes

Two HTTP APIs, one per audience, each fronted by its own JWT authorizer bound to its own Cognito pool. This is the layer that turns "two separate identity pools" into "two separate, independently reachable APIs."

## APIs

| API | API ID | Invoke URL |
|---|---|---|
| Employee API | `aqjfivkx57` | `https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com` |
| Customer API | `iyovzy9eb7` | `https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com` |

Both are **HTTP APIs** (not REST APIs / API Gateway v1) — chosen for the built-in JWT authorizer type, which validates Cognito-issued JWTs natively without a custom Lambda authorizer.

## Routes

Currently, both APIs expose exactly one route:

```
GET /hello
```

This is a **placeholder route**, used only to prove the authorizer chain works (token → signature/audience validation → 200/401). It returns a static "hello" response from a trivial backing integration — it does **not** currently forward the request into AgentCore. See [Known Limitation #1](../../README.md#known-limitations) in the main README: wiring `/hello` (or a real route replacing it, e.g. `POST /chat`) through to the corresponding AgentCore Harness is the top item on the roadmap.

## Authorizers

| Authorizer | Attached to | Type | Identity source |
|---|---|---|---|
| `employee-jwt-authorizer` | Employee API | JWT | Employee Cognito pool (`ap-southeast-2_8CefOw05C`) |
| `customer-jwt-authorizer` | Customer API | JWT | Customer Cognito pool |

Each authorizer's issuer URL points at its own pool's `.well-known/openid-configuration` (i.e. `https://cognito-idp.ap-southeast-2.amazonaws.com/<pool_id>`), and each API's route is configured to require its own authorizer. There is no cross-wiring — the employee API only ever references `employee-jwt-authorizer`, and vice versa.

### The audience bug (found here, fixed in Cognito config)

Both authorizers were initially configured with `audience` set to the Cognito **Pool ID** instead of the **App Client ID**. Since a Cognito ID token's `aud` claim is always the client ID, this meant every request — valid token or not — was rejected with 401. Full root-cause writeup is in `infrastructure/cognito/setup-notes.md`; the fix was purely a config change on the authorizer (`audience: [<client_id>]`), no code changes needed. Worth calling out here too because it's the kind of bug that looks like "the whole auth system is broken" when it's actually one misconfigured field.

## Cross-pool authentication test matrix

This is the evidence that the two-pool design actually holds under test — not just "should work in theory."

| Request | Token used | Target API | Result |
|---|---|---|---|
| 1 | *(none)* | employee-api | **401** |
| 2 | *(none)* | customer-api | **401** |
| 3 | Valid employee token | employee-api | **200** |
| 4 | Valid customer token | customer-api | **200** |
| 5 | Valid employee token | customer-api | **401** (wrong signing key — JWKS rejection) |
| 6 | Valid customer token | employee-api | **401** (wrong signing key — JWKS rejection) |

Rows 5 and 6 are the interesting ones: these aren't tokens with the wrong `role` claim being rejected by a claims check — they're tokens **signed by the wrong pool's key entirely**, so JWT signature verification fails before any claim is even inspected. That's the structural guarantee described in the README: swapping audiences isn't a matter of an attacker crafting a clever payload, it's cryptographically not possible without the other pool's private signing key.

Reproduction commands (see `infrastructure/cognito/setup-notes.md` for how to obtain tokens):

```bash
# Row 5
curl -i "https://iyovzy9eb7.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <employee_id_token>"

# Row 6
curl -i "https://aqjfivkx57.execute-api.ap-southeast-2.amazonaws.com/hello" \
  -H "Authorization: Bearer <customer_id_token>"
```

Full scenario list (including these) lives in `tests/test-scenarios.md`.

## Known gap

`GET /hello` on both APIs is not wired to AgentCore — see the main README's Known Limitations #1. All AgentCore Harness testing for this project was done directly against the Harness in the AgentCore console playground, and the Gateway (`CustomerKbGateway`) was tested independently via direct MCP tool invocation. The full browser → API Gateway → AgentCore → Gateway → tool chain has not yet been exercised as a single request path.

### How this route got here — and where it was actually headed

The original plan for `/hello` (or whatever route eventually replaces it, e.g. `POST /chat`) was to have its Lambda integration call the Bedrock **`RetrieveAndGenerate`** API directly against the relevant Knowledge Base — a simpler, one-hop RAG path with no AgentCore in between. That plan changed once AgentCore Harnesses entered the picture: a Harness already handles retrieval-plus-tool orchestration internally (Knowledge Base retrieval, `check-order-status`, `create-support-ticket`, all behind one invocation), so re-implementing that orchestration by hand inside a Lambda would have been duplicate work. The route was left as a hello-world placeholder rather than half-built toward a design that was about to be replaced.

**Intended production wiring, once built:** API Gateway verifies the JWT (as it does today) → the route's integration calls the AgentCore Harness's invoke endpoint, forwarding the verified Cognito identity along with the request (so the Harness/Gateway/Lambda chain has a real authenticated identity to work with, closing the `authenticated_identity: UNKNOWN` gap described in `infrastructure/agentcore/gateway.md`). This is Known Limitation #1 and the top item on the project roadmap — not yet built.
