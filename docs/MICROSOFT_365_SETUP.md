# Microsoft Entra ID & Microsoft 365 Integration Guide

This guide explains how Glenmarie Properties IT enables live `@glenmarieproperties.com` Single Sign-On (OIDC + PKCE) and read-only Microsoft Graph Inbox/Calendar metadata in **KEYRA V3**.

---

## 1. Security & PDPA Guarantees

- **Zero Mail Body Exposure:** KEYRA only requests `User.Read`, `Mail.ReadBasic`, and `Calendars.Read` so it can display your corporate profile card (`jobTitle`, `officeLocation`, `businessPhones`), unread inbox count, and upcoming calendar event titles/times — never reading or storing email bodies.
- **Volatile RAM Token Policy:** Microsoft Graph access tokens are stored exclusively in volatile server memory keyed by session hash and cleared immediately on `/api/auth/logout`. They are never written to SQLite or audit logs.
- **Strict Company Domain Gate:** Only verified `@glenmarieproperties.com` identities pass `_clean_email()`. Unknown `@glenmarieproperties.com` staff signing in via Entra ID are auto-provisioned as `pending` (`front_desk`) until an Administrator approves their role and department.

---

## 2. Azure Portal App Registration Steps

1. Sign in to **Microsoft Entra Admin Center** -> **Identity** -> **Applications** -> **App registrations** -> **New registration**.
2. **Name:** `KEYRA V3 Glenmarie PropOS`
3. **Supported account types:** *Accounts in this organizational directory only (Single tenant — Glenmarie Properties)*.
4. **Redirect URI (Web):**
   - Local verification: `http://127.0.0.1:8030/api/auth/microsoft/callback`
   - Production HTTPS: `https://keyra.glenmarieproperties.com/api/auth/microsoft/callback`
5. Go to **Certificates & secrets** -> **New client secret** and copy the secret **Value** (never commit it to Git).
6. Under **API permissions** -> **Add a permission** -> **Microsoft Graph (Delegated)**:
   - `openid`
   - `profile`
   - `email`
   - `User.Read`
   - `Mail.ReadBasic`
   - `Calendars.Read`
7. Click **Grant admin consent** for the Glenmarie tenant.

---

## 3. Server Environment Variables

Set these variables on the KEYRA V3 host before starting Uvicorn:

```powershell
$env:KEYRA_AZURE_TENANT_ID = "<your-directory-tenant-guid>"
$env:KEYRA_AZURE_CLIENT_ID = "<your-application-client-guid>"
$env:KEYRA_AZURE_CLIENT_SECRET = "<your-client-secret-value>"
$env:KEYRA_AZURE_REDIRECT_URI = "http://127.0.0.1:8030/api/auth/microsoft/callback"
$env:KEYRA_ALLOWED_DOMAIN = "glenmarieproperties.com"
```

When all three (`KEYRA_AZURE_TENANT_ID`, `KEYRA_AZURE_CLIENT_ID`, `KEYRA_AZURE_CLIENT_SECRET`) are configured:
- `GET /api/auth/microsoft/status` reports `"configured": true` and `"mode": "entra_live"`.
- The `/login` screen displays the **Sign in with Microsoft 365 (@glenmarieproperties.com)** button.
- The `/profile` screen's **Outlook & Teams Calendar Sync** card automatically upgrades from `.ics Local Sync` to **Microsoft Graph Live**.
