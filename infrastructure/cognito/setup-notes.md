# Cognito Setup Notes

Two fully separate user pools — one per audience. This is the root of the "model is not the security boundary" story: everything downstream (API Gateway authorizers, AgentCore session identity, Lambda identity checks) traces back to which pool issued the token, and the two pools don't share a signing key, a domain, or a user directory.

## Pools

### Employee Pool

| Setting | Value |
|---|---|
| Pool ID | `ap-southeast-2_8CefOw05C` |
| App client name | `employee-app` |
| App Client ID | `38im0oslps9u72eudre997uumj` |
| Hosted UI Domain | `https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com` |
| Region | `ap-southeast-2` |

### Customer Pool

| Setting | Value |
|---|---|
| Pool ID | *(separate pool, not directly referenced elsewhere in this project — only its client/domain are used)* |
| App client name | `customer-app` |
| App Client ID | `1jfv8rac5j17lsflolqbl1amag` |
| Hosted UI Domain | `https://ap-southeast-2q0u3x7qtw.auth.ap-southeast-2.amazoncognito.com` |
| Region | `ap-southeast-2` |

Both app clients are configured with:

- OAuth flow: **Authorization code grant**
- Allowed OAuth scopes: `openid`, `email`
- Callback URL used for manual testing: `https://localhost` (intentionally a dead endpoint — the goal is to grab the `code` param off the URL bar after redirect, not to actually load a page; see the token flow below)
- No client secret (public client, appropriate for a code-grant flow used from a browser / curl rather than a confidential backend)

## Why two pools instead of one pool with a `role` attribute

This was a deliberate design choice, not a default. A single pool with a custom `role: employee | customer` attribute would have been less AWS console clicking, but it would mean the *only* thing stopping a customer JWT from being accepted at the employee API is an authorizer-side claim check — a config mistake away from a real breach, and something a bug in the authorizer Lambda/JWT config could silently break.

With two pools:

- Each pool has its own signing key (JWKS endpoint). A customer-pool token presented to an authorizer configured for the employee pool fails **signature verification**, not a claims check. That's a structurally stronger guarantee — see the cross-pool test matrix in `infrastructure/api-gateway/setup-notes.md`.
- The two user directories can never accidentally merge (e.g. via a bad migration script or an admin fat-fingering a user into the wrong pool's console view) because they're different resources with different ARNs.

## Bug found and fixed: authorizer audience was the Pool ID, not the Client ID

When first wiring up the JWT authorizers on both API Gateway APIs, the `audience` field was set to the **Cognito Pool ID** (e.g. `ap-southeast-2_8CefOw05C`). This is wrong — a Cognito-issued ID token's `aud` claim is the **App Client ID**, not the pool ID. With the pool ID configured as the expected audience, every request — including ones with a perfectly valid, correctly-signed token from the right pool — was rejected with 401, because the authorizer's audience check never matched the token's actual `aud` claim.

The authorizer's rejection at the time surfaced as `unable to find appropriate key in JWKS` — worth searching for verbatim if this bug recurs, since the error text points at JWKS/key lookup rather than obviously pointing at the audience field being wrong.

Fix: set the authorizer's audience to the App Client ID (`38im0oslps9u72eudre997uumj` for employee, `1jfv8rac5j17lsflolqbl1amag` for customer). Confirmed fixed by re-running the token flow below and seeing 200s on same-pool requests.

Lesson worth keeping in mind for anyone repeating this setup: always decode a real token (`jwt.io` or `echo $TOKEN | cut -d. -f2 | base64 -d`) and check the `aud` claim directly rather than assuming which Cognito identifier it will be.

## Manual test token flow

Used throughout local testing and in the demo walkthrough. Employee pool shown; swap in the customer domain/client ID for a customer-pool token.

**1. Get an authorization code** — open in a browser:

```
https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com/login?client_id=38im0oslps9u72eudre997uumj&response_type=code&scope=openid+email&redirect_uri=https://localhost
```

Log in with a test user provisioned in the pool. You'll land on `https://localhost/?code=<CODE>` — the page fails to load (expected, nothing is listening on localhost), but the `code` is right there in the address bar.

**2. Exchange the code for tokens:**

```bash
curl -X POST "https://ap-southeast-28cef0w05c.auth.ap-southeast-2.amazoncognito.com/oauth2/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=authorization_code" \
  -d "client_id=38im0oslps9u72eudre997uumj" \
  -d "code=<PASTE_CODE_HERE>" \
  -d "redirect_uri=https://localhost"
```

Response is a standard OAuth token payload: `id_token`, `access_token`, `refresh_token`, `expires_in`, `token_type`.

**3. Use the `id_token`** as the Bearer token against the corresponding API Gateway (see `infrastructure/api-gateway/setup-notes.md`). The JWT authorizers here validate the ID token, not the access token.

**4. (Optional) sanity-check the token's claims:**

```bash
echo "<id_token>" | cut -d. -f2 | base64 -d 2>/dev/null | python3 -m json.tool
```

Confirm `aud` matches the App Client ID and `iss` matches `https://cognito-idp.ap-southeast-2.amazonaws.com/<pool_id>`.

## Notes for repeating this setup

- Codes from the `/login` endpoint are single-use and short-lived — if the token exchange 400s with `invalid_grant`, get a fresh code rather than retrying the same one.
- The `redirect_uri` passed to `/oauth2/token` must match the one used in the original `/login` request **exactly**, including scheme — this tripped things up once (`localhost` vs `https://localhost`) before settling on always using `https://localhost` end to end.
- No production-style user self-signup flow was built — test users in both pools were created directly via the Cognito console for this project.
- **`$ID_TOKEN` does not persist across a CloudShell session reset.** CloudShell's home directory (and hence `token_response.json`, if you saved it there) can survive a reset, but any exported shell variable does not — if you come back to a CloudShell session and `$ID_TOKEN` is unexpectedly empty, that's why. Re-extract it from `token_response.json` if the file is still there, but re-verify the token hasn't expired (ID tokens are short-lived) rather than assuming a stale file is still good.
