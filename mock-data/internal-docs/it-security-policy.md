> **INTERNAL — NOT FOR EXTERNAL DISTRIBUTION**
> This document is for Aegis Retail Inc. employees only. Do not forward, copy into external tools, or share with customers, vendors, or candidates.

# IT Security Policy

**Document type:** IT Security Policy
**Applies to:** All employees and contractors with access to Aegis Retail Inc. systems
**Owner:** IT Security team

---

## Password requirements

- Minimum length: **14 characters**, with at least three of: uppercase, lowercase, number, symbol.
- Every password is checked against a breached-password database at set time and rejected if it appears there.
- The last **10 passwords** cannot be reused.
- No fixed rotation schedule — passwords aren't forced to expire every 90 days. This is deliberate: current guidance (and our own experience) is that forced rotation pushes people toward weaker, more predictable passwords. Passwords are rotated on-demand if a compromise is suspected or confirmed, not on a calendar.

## Multi-factor authentication (MFA)

- **Mandatory** on every account with access to customer data, financial data, or source code — which in practice means almost every employee account.
- Preferred methods, in order: hardware security key (IT-issued YubiKey), authenticator app (TOTP). SMS-based MFA is **deprecated** — no new SMS enrollments after March 2026, existing ones will be migrated off over the year.
- You cannot disable your own MFA. Locked out? Contact the IT Service Desk with your employee ID — resets always include a callback verification step, never done purely over chat or email.
- **Never approve an MFA push you didn't personally trigger.** An unprompted MFA request is a sign someone else has your password and is trying to get past the second factor — report it to IT Security immediately rather than tapping "approve" to make the notification stop.

## Device management

- Company-issued laptops enroll in MDM (mobile device management) automatically on first login — this pushes disk encryption, screen-lock policy, and security patches; it does not give IT arbitrary access to personal files outside the managed work profile.
- Personal devices ("BYOD") accessing email or internal tools must enroll in the lightweight MDM profile, which enforces a passcode and remote-wipe capability for company data specifically — not the full device.
- Lost or stolen device (company or enrolled personal): report to IT Security **immediately**, not after you've searched for it — a device can be remotely locked/wiped fast, but only if reported promptly.

## VPN requirements

- VPN is required to access any internal-only system (internal wiki, internal admin tools, production databases) from outside the office network.
- Split-tunnel VPN is enabled by default — only traffic destined for internal systems routes through the VPN; general internet browsing does not. This is intentional, to keep the VPN fast and avoid routing unrelated traffic through corporate infrastructure unnecessarily.
- VPN sessions expire after 10 hours of continuous connection and require re-authentication (including MFA) — this is not a bug if your VPN drops mid-workday, just reconnect.

## Incident reporting

If you suspect any kind of compromise — a phishing email you clicked, a suspicious MFA push, a lost device, unexpected account activity — report it to IT Security **immediately** via `#it-security-urgent` or the after-hours pager rotation. Do not:

- Wait until you're "sure" it's actually a problem — a false alarm costs a few minutes; a real incident reported late costs much more.
- Try to remediate it yourself first (e.g. changing your own password without reporting) — that can erase evidence IT Security needs to scope the incident properly.

This applies with extra weight to anything touching the customer/employee copilot platform specifically: if you ever see a customer-facing response that looks like it contains internal document content (or vice versa), that's an automatic security escalation, not a routine bug report — see the Incident Escalation SOP.
