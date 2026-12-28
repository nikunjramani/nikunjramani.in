# 03 · Security

Three independent layers. Any one of them failing shouldn't be enough to let a write through.

---

## The layers

| # | Layer | Protects against | If it fails alone |
|---|---|---|---|
| 1 | **Firestore rules** | Direct SDK writes from any browser | Layers 2–3 still hold |
| 2 | **API auth** — Firebase ID token + `admin` claim | Anyone hitting the API directly | Layer 1 still denies client writes |
| 3 | **Next.js middleware** on `/admin/*` | Casual snooping at the UI | Convenience only, never the real gate |

The important asymmetry: **layer 3 is not security.** It stops the admin UI rendering for a logged-out
visitor, nothing more. Every actual mutation is authorised server-side in layer 2.

---

## 1 · Firestore rules

**No client reads or writes Firestore, including yours.** Everything goes through the Python API
([ADR 0025](../adr/0025-no-client-access-to-firestore.md)).

```js
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /{document=**} {
      allow read, write: if false;
    }
  }
}
```

> Until 2026-12-28 published documents were readable by any client. Rules can't hide a field, so
> that exposed what the API strips: a confidential client's name and the `audit` block.

**Every publicly served document must carry `visibility`**, including the singletons `profile/main`
and `site_config/main`. The API's public reads filter on it, so a document without it is never
served and the page renders empty. The schemas make the field required for exactly this reason.

**Why deny writes even for the admin?** Because a client-side write path means the browser holds
credentials capable of mutating the database, and every XSS bug then becomes a data-integrity bug.
Routing writes through the API means validation, rate limits, audit logging and business rules run
on *every* mutation with no way around them. The cost is one extra hop on a form submit — invisible
behind a spinner.

## Storage rules

```js
match /public/{allPaths=**} {
  allow read:  if true;
  allow write: if false;      // uploads happen via signed URLs the API issues
}
match /{allPaths=**} {
  allow read, write: if false;
}
```

> **Not deployed.** The media bucket is a plain Cloud Storage bucket from Terraform, not a Firebase
> Storage bucket, so these rules never apply in a real project — they run only in the emulator.
> The same policy is enforced by IAM: a managed folder makes `public/` world-readable, and
> nothing else is granted.

Uploads: the admin panel asks the API for a signed URL, the API checks the admin claim and the
content type, then the browser PUTs directly to Storage. Large files never pass through the function.

---

## 2 · API auth

```
Browser ──[Firebase ID token]──▶ FastAPI dependency
                                   │
                                   ├─ verify_id_token()      ← Admin SDK, checks signature, expiry + revocation
                                   ├─ claims["admin"] == True ← the actual gate
                                   └─ else 403
```

Signing in with Google is **not** enough — anyone can do that. Authorisation is the custom
`admin: true` claim, set once on your UID by `infra/scripts/set_admin_claim.py` and verifiable only
server-side.

- Public routes: `/health`, `/contact`, and each content function's read-only `GET /public`
  (visibility applied, `audit` and confidential clients stripped —
  [ADR 0022](../adr/0022-backend-owns-all-data-access.md)). `/sitemap.xml` is Next.js's
  `app/sitemap.ts`, built from those reads.
- Everything under `/api/v1/admin/*` requires the claim
- Tokens are verified on every request — no session cache, no "trust the cookie"
- Every admin mutation writes `{ actor, action, collection, docId, before, after, at }` to `audit_log`

---

## 3 · Secrets

| Secret | Where it lives |
|---|---|
| Resend API key | Secret Manager → injected into the function by Terraform |
| Contact-form abuse check | none — Firebase App Check needs no secret (ADR 0020) |
| Firebase Admin credentials | Ambient — the runtime service account, no key file |
| Public Firebase config | `NEXT_PUBLIC_*`, in the client bundle by design (it's not a secret) |

**No `.env` file is ever committed** — `.gitignore` blocks `.env*`, `service-account*.json` and
`*.tfvars` up front.

The Firebase web config being public is fine and intended; it identifies the project, it doesn't
authorise anything. The security is in the rules, not in hiding that config.

### Service accounts — least privilege

| Identity | Gets | Doesn't get |
|---|---|---|
| Functions runtime SA | Firestore user, Storage object admin, Secret accessor | Project editor, IAM admin |
| App Hosting SA | Firestore **read**, Secret accessor | Any write role |
| GitHub Actions (WIF) | Deploy functions, apply Terraform | Long-lived key — there isn't one |

---

## 4 · Contact form defence

A public form that writes to your database is the one genuinely exposed surface on the site.
Five stacked defences:

1. **Honeypot field** — hidden input; if filled, accept the request and silently discard it
2. **Firebase App Check** (reCAPTCHA Enterprise, score-based) — token verified server-side
   before the rate limiter, so unverified requests can't exhaust it (ADR 0020; replaced
   Cloudflare Turnstile)
3. **Rate limit** — 3/hour per IP, 20/hour globally, in Firestore
4. **Body size cap** — 5 KB, rejected before parsing
5. **Spam scoring** — the Firestore trigger scores links, keywords and entropy, flags rather than deletes

Failures return a generic success message. Telling a bot *why* it was rejected just helps it tune.

---

## 5 · Headers & transport

Set in `next.config.ts`:

```
Content-Security-Policy       # scripts limited to self + Firebase + reCAPTCHA (not yet set)
Strict-Transport-Security     # max-age 63072000, includeSubDomains, preload
X-Content-Type-Options        # nosniff
Referrer-Policy               # strict-origin-when-cross-origin
Permissions-Policy            # camera, mic, geolocation all denied
X-Frame-Options               # DENY
```

CORS on the API: `nikunjramani.in`, `www.nikunjramani.in` and `localhost:3000` only — not `*`.

---

## 6 · Backups

Nightly scheduled function exports every Firestore collection to Storage as JSON, retained 30 days
with a lifecycle rule. Verified weekly by a CI job that checks the export actually landed — an
unverified backup isn't a backup.

---

**Next:** [04 · Infrastructure](./04-infrastructure.md)
