# IT Password and Access Policy

**Document type:** IT Security Policy
**Applies to:** All employees and contractors with access to Aegis Retail Inc. systems
**Last reviewed:** February 2026
**Owner:** IT Security team

---

## Overview

This policy governs password requirements, multi-factor authentication (MFA), and access provisioning/deprovisioning for all internal systems, including but not limited to the corporate identity provider, the internal HR portal, the order management system, and the internal Aegis Copilot assistant.

## Password requirements

- Minimum length: **14 characters**.
- Must include at least three of: uppercase letter, lowercase letter, number, symbol.
- Passwords are checked against a breached-password database (updated weekly) at set time and rejected if found.
- Password reuse: the last **10 passwords** cannot be reused.
- Passwords do **not** expire on a fixed schedule (this policy moved away from mandatory 90-day rotation in 2024, in line with current NIST guidance — forced rotation was found to encourage weaker, more predictable passwords). Passwords are instead rotated on-demand if a compromise is suspected or confirmed.

## Multi-factor authentication (MFA)

- MFA is **mandatory** for all accounts with access to any system holding customer data, financial data, or source code.
- Supported MFA methods, in order of preference: hardware security key (YubiKey, IT-issued), authenticator app (TOTP), SMS (deprecated — being phased out, do not enroll new SMS MFA after March 2026).
- MFA cannot be disabled by the employee. If you're locked out, contact the IT Service Desk with your employee ID for identity verification and reset — MFA resets are never done over chat or email without a callback verification step.

## Account provisioning

- New employee accounts are created automatically from the HR system of record on the employee's confirmed start date, with a baseline access profile determined by department and role.
- Elevated access (e.g. production database read access, admin console access) requires a manager-approved access request through the IT Service Desk portal, citing a specific business justification. Standing elevated access is reviewed quarterly; access not re-justified is automatically revoked.
- Contractor and vendor accounts are provisioned with a hard expiration date matching the contract end date and do not auto-renew.

## Account deprovisioning

- On an employee's last day, all system access is revoked **same day**, triggered automatically from the HR offboarding workflow.
- Manager-requested emergency deprovisioning (e.g. involuntary termination) can be actioned immediately by IT Security upon request, ahead of the automated same-day process.
- Shared/service accounts are exempt from the standard offboarding trigger and must be reviewed manually by IT Security when a departing employee had credential access to one.

## Acceptable use, briefly

- Company credentials must never be reused on non-company systems, and vice versa.
- Do not share your MFA device or approve an MFA push you did not personally initiate — "MFA fatigue" push-bombing is a known attack pattern; a stray, unprompted MFA request should be reported to IT Security immediately, not approved to make it stop.
- Password managers are provided company-wide (see the IT onboarding checklist for the approved tool) — do not store credentials in plaintext notes, spreadsheets, or shared drives.

## Reporting a suspected compromise

Contact IT Security immediately via the `#it-security-urgent` channel or the after-hours pager rotation (see internal directory) — do not wait for a convenient time, and do not attempt to remediate a suspected compromise yourself before reporting it.
