# Backend decisions

Python 3.13 · FastAPI · one Cloud Run service (ADR 0023; Cloud Functions for Firebase 2nd gen
until 2026-10-21). Root: [backend/](../../backend/). Flow: [CODE_FLOW §5–9](../CODE_FLOW.md#5--the-admin-edits-content).
Entries BE-01…BE-38 were backfilled on 2026-10-16 from the code and its history.

## Entry points and the HTTP adapter

### ~~BE-01~~ Superseded by [BE-41](#be-41--one-app-mounts-every-subdomain;-two-registrations) · The deployed function's `__name__` is set before decorating it

- **Where:** [kernel/http.py](../../backend/kernel/http.py) — `make_function`
- **Decision:** `_handler.__name__ = name` (and `__qualname__`) before `https_fn.on_request(...)` is applied.
- **Why:** the Firebase SDK derives the deployed function's name from the handler's `__name__` at
  decoration time. Without this every subdomain deployed as `handler` and collided.
- **Outcome:** one adapter serves every subdomain. Cost: a non-obvious ordering constraint, documented in the module docstring.
- **Related:** ADR 0011, ADR 0017

### ~~BE-02~~ Superseded by [BE-41](#be-41--one-app-mounts-every-subdomain;-two-registrations) · A hand-written ASGI→WSGI bridge instead of `a2wsgi.ASGIMiddleware`

- **Where:** [kernel/wsgi_bridge.py](../../backend/kernel/wsgi_bridge.py) — `wsgi_from_asgi`
- **Decision:** each WSGI call runs the FastAPI app in a fresh `asyncio.run()`; only a2wsgi's pure
  `build_scope` helper is reused.
- **Why:** `ASGIMiddleware` starts a background event-loop thread at construction. Werkzeug's
  reloader and the functions runtime fork; a forked child has no copy of that thread, so every
  request waited on it forever. Reproduced with a bare `os.fork()`.
- **Outcome:** no hang. Cost: a new event loop per request — irrelevant for a function serving
  one request at a time. Type-checked and unit-tested code hid this; only the emulator showed it.
- **Related:** ADR 0003 (implementation note), lessons-learned

### ~~BE-03~~ Superseded by [BE-41](#be-41--one-app-mounts-every-subdomain;-two-registrations) · The root `main.py` imports only the module `FUNCTION_TARGET` names

- **Where:** [main.py](../../backend/main.py)
- **Decision:** merge every domain's `FUNCTIONS` table; when `FUNCTION_TARGET` is set (inside a
  deployed instance) import only that function's subdomain module; when unset (deploy discovery,
  emulator, pytest) import all.
- **Why:** cold start time scales with imports. Without this, every function's cold start built
  every other subdomain's FastAPI app.
- **Outcome:** one subdomain's cold start loads one subdomain. Cost: functions must be registered
  in a table, not just defined — BE-04.
- **Related:** ADR 0017

### ~~BE-04~~ Superseded by [BE-41](#be-41--one-app-mounts-every-subdomain;-two-registrations) · Three levels of entry point, checked by tests

- **Where:** `main.py` → `src/<domain>/main.py` (`FUNCTIONS` dict, no imports) → `src/<domain>/<sub>/main.py`
- **Decision:** the subdomain defines its function; the domain lists it by name and module path;
  the root merges. `tests/test_main_entrypoint.py` imports the real `main.py` and cross-checks
  every function, secret and instance limit; `tests/test_domain_registry.py` checks the four
  registrations (FUNCTIONS, `api-routes.json`, import-linter contracts, Terraform `http_functions`).
- **Why:** each registration, when missed, fails *silently in production* — a function that never
  deploys, a 404 rewrite, a 403 at Cloud Run.
- **Outcome:** forgetting one fails `make test` instead.
- **Related:** ADR 0017, SC-04

### BE-05 · No `__init__.py`; mypy `explicit_package_bases`; pytest `importlib` mode

- **Where:** [pyproject.toml](../../backend/pyproject.toml)
- **Decision:** implicit namespace packages everywhere except `shared/generated` (whose generated
  `__init__.py` is the curated re-export).
- **Why:** the owner asked to drop boilerplate `__init__.py` files. With them gone, many files share
  names (`main.py`, `service.py`), so mypy needs module names from paths and pytest needs
  `--import-mode=importlib`.
- **Outcome:** less noise. Cost: two tool settings that look odd until you know why.
- **Related:** ADR 0017, lessons-learned (2026-10-13)

## Structure and layering

### ~~BE-06~~ Superseded by [BE-47](#be-47--media-subdomains-share-the-bucket-contract-from-srcmediabucketpy) · Subdomains own their slice — even when two slices look alike

- **Where:** `src/media/{upload,processing,library}/paths.py`; `tests/media/test_layout.py`
- **Decision:** no `common/` folder and no sibling imports. Where subdomains share a convention
  (the bucket layout), each spells out the part it uses, and a test pins all three to one contract.
- **Why:** a shared folder became the place every job's code went (the 2026-10-13 rewrite). Small
  duplication is cheaper than coupling three deployables.
- **Outcome:** subdomains deploy and change independently. Cost: a few duplicated lines, guarded by a test.
- **Related:** ADR 0017

### BE-07 · One-way layers; only repositories touch Firestore

- **Where:** import-linter `layers` contract; `tests/test_import_rules.py`
- **Decision:** `main → routes → schemas → service → repository`. Routes do HTTP only; services hold
  rules and know no HTTP; repositories are the only Firestore SDK users. The one exception is
  `inbox/contact/rate_limit.py`, whose check-and-increment must be a single transaction.
- **Why:** services stay unit-testable with a faked repository; HTTP and storage concerns can't leak.
- **Outcome:** enforced by `make lint`, not review. Cost: a thin repository class even for one call.
- **Related:** ADR 0016 (superseded structure), ADR 0017

### ~~BE-08~~ Superseded by [BE-49](#be-49--every-error-has-one-json-shape) · Services raise `kernel.errors`; one handler turns them into JSON

- **Where:** [kernel/errors.py](../../backend/kernel/errors.py), `make_app` in kernel/http.py
- **Decision:** `DomainError` subclasses carry `status_code` and `code`; the app's exception handler
  returns `{"error": {"code", "message"}}`.
- **Why:** services must not import HTTP concepts (BE-07), yet each failure needs a precise status.
- **Outcome:** one error shape the frontend parses (`admin/api-client/client.ts`).

### BE-09 · Generic content CRUD lives once in `kernel.crud`; routes stay written out

- **Where:** [kernel/crud/](../../backend/kernel/crud/) — `BaseRepository`, `CrudService`, `RecordOut`
- **Decision:** audit stamps, publish transitions, merge-patch and reorder are implemented once and
  subclassed per collection; each subdomain still writes its own `routes.py`.
- **Why:** the rules are identical for every visibility/order collection; a route factory (ADR 0016)
  hid the HTTP surface and was replaced. Written-out routes are greppable and individually changeable.
- **Outcome:** a new collection is ~40 lines. Cost: route files that look repetitive on purpose.
- **Related:** ADR 0012, ADR 0016, ADR 0017

### BE-10 · Updates are RFC 7386 merge patches; `slug` and `audit` are protected

- **Where:** `CrudService.patch`, `deep_merge` in [kernel/crud/service.py](../../backend/kernel/crud/service.py)
- **Decision:** `null` deletes a key, objects merge, lists replace. A client-sent `audit` is dropped
  (server-owned); changing `slug` is a 422.
- **Why:** a form sending its values can't clear a field (`undefined` disappears in JSON); merge
  patch can. The slug is the document id *and* the public URL — renaming it would orphan both.
- **Outcome:** partial saves that can clear fields. Pairs with FE-11 on the client.

### BE-11 · Publish/unpublish is derived from the visibility change

- **Where:** `_transition` and `CrudService.patch`/`upsert`
- **Decision:** the audit action is `publish` / `unpublish` / `update` depending on how `visibility`
  moved; the first publish stamps `publishedAt`, which survives later replaces.
- **Why:** the audit trail should say *what happened*, and a re-publish must not reset the original date.

### BE-12 · Repositories return `Record[T]` — the id travels beside the model

- **Where:** [kernel/records.py](../../backend/kernel/records.py)
- **Decision:** `Record(id, data)` rather than an `id` field on the model.
- **Why:** every schema sets `additionalProperties: false` and has no `id`; injecting one fails validation.
- **Related:** SC-02, FE-06 (`WithId` on the frontend)

### BE-13 · Timestamps cross the Firestore boundary in exactly one module, matched strictly

- **Where:** [kernel/timestamps.py](../../backend/kernel/timestamps.py)
- **Decision:** `to_firestore` / `from_firestore` walk the document; only strings matching a full
  date-*time* (`YYYY-MM-DDTHH:MM`) become datetimes.
- **Why:** schemas store ISO strings, Firestore stores Timestamps. A looser match corrupted valid
  content — the slug `20210601` and `2021-W01` both parse as dates.
- **Outcome:** nothing else knows Firestore's type exists.

### BE-14 · `list_all(order_by=None)` + a null-safe sort for the inbox

- **Where:** `BaseRepository.list_all`; `MessageService._sorted`
- **Decision:** contact messages are fetched unordered and sorted in Python with a null-safe key.
- **Why:** Firestore's `order_by(field)` silently drops documents missing that field; a message
  hidden from the inbox is worse than one sorted imperfectly.

## Auth and audit

### BE-15 · `ensure_app()` runs before verifying a token

- **Where:** `verify_token` in [kernel/security.py](../../backend/kernel/security.py); [kernel/firebase.py](../../backend/kernel/firebase.py)
- **Decision:** initialise the Admin SDK app explicitly before `verify_id_token`.
- **Why:** on a cold instance token verification is the first SDK call; without an app it raised
  "default app does not exist", caught by the broad `except` and reported as an invalid token —
  possibly forever. Every unit test mocked `verify_id_token`, so only the emulator found it.
- **Related:** lessons-learned

### ~~BE-16~~ Superseded by [BE-48](#be-48--admin-routes-hand-services-an-actor-not-token-claims) · Every admin route verifies the token *and* the `admin` claim, every request

- **Where:** `require_admin` / `AdminClaims` in kernel/security.py
- **Decision:** a missing or bad token is 401; a valid token without `admin: true` is 403. No session
  cache. The verified claims are passed on, so routes use them for the audit actor without re-verifying.
- **Why:** signing in with Google is open to anyone; the custom claim (settable only server-side)
  is the authorisation. The frontend's gates are convenience (FE-08).
- **Related:** ADR 0007, plan/03-security.md

### BE-17 · Audit entries keep explicit `null`s

- **Where:** [kernel/audit.py](../../backend/kernel/audit.py)
- **Decision:** `before` on a create and `after` on a delete are stored as `null`, not omitted.
- **Why:** an explicit null reads differently from a missing key to anyone inspecting the trail.

## Contact form (inbox)

### BE-18 · Every anti-abuse check fails silently; field validation stays honest

- **Where:** [src/inbox/contact/service.py](../../backend/src/inbox/contact/service.py)
- **Decision:** honeypot, App Check, rate limit — any trip returns the same 202 success. Malformed
  fields (too long, missing) still get a 422 from Pydantic.
- **Why:** telling a bot which check fired helps it tune; a real visitor benefits from field errors.
- **Outcome:** cost: a genuine sender who trips a false positive (a shared IP) is never told. Acceptable
  for a low-volume personal form, not for a support channel.

### BE-19 · App Check is verified before the rate limiter

- **Where:** `ContactService.submit`
- **Decision:** order is honeypot → App Check → rate limit → store.
- **Why:** counting unverified requests let anyone exhaust the 20/hour global window with a curl
  loop and silently block every real visitor (found in the 2026-10-13 review).
- **Related:** ADR 0020

### BE-20 · Rate limits are fixed windows in a Firestore transaction

- **Where:** [src/inbox/contact/rate_limit.py](../../backend/src/inbox/contact/rate_limit.py)
- **Decision:** a document per scope/identifier/window start; read-check-write in one transaction;
  `expiresAt` = two windows ahead, deleted by a TTL policy.
- **Why:** `Increment()` can't express "reject if over"; two concurrent requests at count 4 of 5 must
  not both pass. Window ids make new windows free; TTL keeps old ones from piling up.
- **Outcome:** 3/hour per IP, 20/hour global. Cost: the one sanctioned Firestore call outside a repository.

### BE-21 · The request model is narrower than the stored model

- **Where:** [src/inbox/contact/schemas.py](../../backend/src/inbox/contact/schemas.py) — `ContactRequest`
- **Decision:** the body accepts only name, email, subject, message, honeypot; ip, userAgent,
  spamScore, read flags and timestamps are set server-side.
- **Why:** accepting the full `ContactMessage` would let a POST forge its own metadata.

### BE-22 · Client IP is the first `X-Forwarded-For` hop, used only for a best-effort limit

- **Where:** `_client_ip` in contact/routes.py
- **Why:** behind Google's front end and the Next.js rewrite, that hop is the visitor — but a client
  can send its own header, so the per-IP limit is advisory. App Check is the real gate.

### BE-23 · Spam is scored, never blocked — three cheap signals

- **Where:** [src/inbox/contact/spam.py](../../backend/src/inbox/contact/spam.py)
- **Decision:** links, all-caps ratio, character runs → 0..1; the notification flags ≥ 0.5.
- **Why:** this form gets little traffic; a model tuned against traffic that doesn't exist is
  premature, and a false positive should still reach the inbox.

### BE-24 · The owner's email is sent by a Firestore trigger, not the request

- **Where:** [src/inbox/notifications/](../../backend/src/inbox/notifications/) — `events.py` (was the
  `on_contact_created` function; an Eventarc Firestore trigger since BE-44)
- **Decision:** the API only persists; the `document.created` event renders and sends via Resend,
  with two retries. Every visitor value is HTML-escaped.
- **Why:** the visitor's request stays fast and doesn't fail when the mail provider does; the email
  body is untrusted input landing in the owner's inbox.

### BE-25 · An empty or whitespace mail key means "not configured" — skip, don't fail

- **Where:** [src/inbox/notifications/settings.py](../../backend/src/inbox/notifications/settings.py) (`str_strip_whitespace=True`), `send_email`
- **Decision:** a blank `RESEND_API_KEY` logs a warning and skips sending.
- **Why:** a bound secret must have a version before deploy, and Secret Manager rejects empty
  versions — so an unconfigured key is a single newline, which stripping turns into "empty".
- **Outcome:** messages are still stored (and visible in the admin inbox) until email is set up.
- **Since:** 2026-10-16 · **Related:** lessons-learned, RUNBOOK "Contact form keys"

## Media

### BE-26 · Uploads go straight to Storage on a short-lived signed URL

- **Where:** [src/media/upload/](../../backend/src/media/upload/)
- **Decision:** the API validates type (webp/jpeg/png/gif) and size (≤ 20 MiB) and returns a v4
  signed PUT URL valid 15 minutes, signed through IAM `signBlob` as the runtime service account.
- **Why:** large files never pass through a 256 MB function; no key file exists to sign with.
- **Outcome:** signing only works for a deployed service account, so it's unit-tested with signing mocked.

### BE-27 · Raw uploads are private; derivatives are public; the trigger can't re-trigger itself

- **Where:** [src/media/bucket.py](../../backend/src/media/bucket.py), [processing/service.py](../../backend/src/media/processing/service.py)
- **Decision:** raw files land in `uploads/media/<id>/original.<ext>`; WebP derivatives in
  `public/media/<id>/`. The trigger acts only on paths matching `UPLOAD_PATTERN` and stops if
  `media_assets/<id>` already exists.
- **Why:** originals can carry EXIF/GPS; the trigger fires on its own writes too; Storage events
  are at-least-once.

### BE-28 · Images are EXIF-rotated, then re-encoded (which strips EXIF)

- **Where:** [processing/image.py](../../backend/src/media/processing/image.py)
- **Decision:** `exif_transpose`, convert to RGB(A), WebP q82, a 400 px thumbnail, a 4×3 blurhash from
  a 100 px sample. Pure functions over bytes.
- **Why:** phones store orientation in EXIF; the re-encoded WebP carries none, so rotate first.
  Pure functions test without any bucket.

### BE-29 · Deleting an asset removes its files best-effort, then the document

- **Where:** `LibraryService.delete`
- **Why:** an orphaned blob costs a few KB; a document pointing at nothing breaks pages.

### ~~BE-30~~ Superseded by [BE-39](#be-39--the-media-library-answers-where-is-this-image-used-and-delete-enforces-it) · "Where is this image used?" is answered by Next.js, not Python

- **Where:** `frontend/src/app/(admin)/api/admin/media/[id]/usage/route.ts`
- **Why:** it reads other domains' collections; reads belong in Next.js (ADR 0005) and the media
  domain must not import content (ADR 0017).

## Ops and identity

### BE-31 · Backups are per-document JSON, not GCP's native export

- **Where:** [src/ops/backup/service.py](../../backend/src/ops/backup/service.py)
- **Decision:** a daily job writes each collection in `BACKED_UP_COLLECTIONS` to the backups bucket.
  A test checks the list covers every collection the schemas declare.
- **Why:** a backup must be restorable into the *emulator* for verification first; the native
  format only imports into real Firestore. Rate-limit windows are deliberately excluded.

### BE-32 · Admin revocation refuses self-removal and removing the last admin

- **Where:** [src/identity/admins/service.py](../../backend/src/identity/admins/service.py)
- **Decision:** revoke also revokes the user's refresh tokens; grant takes effect at next sign-in.
- **Why:** locking the only owner out of their own panel has no recovery path short of a script;
  revoking sessions makes a removal immediate (the panel checks `checkRevoked`).

### BE-33 · CSV export neutralises spreadsheet formulas

- **Where:** `csv_safe` in [src/inbox/messages/service.py](../../backend/src/inbox/messages/service.py)
- **Why:** every text column comes from the public form; a cell starting `=`, `+`, `-`, `@` would run
  as a formula in Excel/Sheets.

## Configuration and runtime

### BE-34 · `/docs` is off in production; CORS is an allowlist

- **Where:** `make_app` in kernel/app.py; `ALLOWED_ORIGINS`
- **Why:** OpenAPI docs are a development aid and an information leak in production. The browser
  normally calls same-origin through the rewrite, so CORS is a backstop.

### ~~BE-35~~ Superseded by [BE-45](#be-45--the-services-shape-lives-in-the-makefile;-its-config-in-env<project>yaml) · Project id comes from `GCLOUD_PROJECT` as an alias

- **Where:** [kernel/config.py](../../backend/kernel/config.py)
- **Why:** a deployed function's dotenv can't set `FIREBASE_*` (reserved prefix); the CLI sets
  `GCLOUD_PROJECT` at discovery and runtime. Domain settings (buckets, mail) live in each
  subdomain's own `settings.py`, so the kernel knows no domain.

### ~~BE-36~~ Superseded by [BE-45](#be-45--the-services-shape-lives-in-the-makefile;-its-config-in-env<project>yaml) · One region, one runtime identity, three instances by default

- **Where:** `set_global_options` in main.py; `DEFAULT_REGION` in kernel/http.py
- **Decision:** `asia-south1` (Mumbai, next to Firestore), every function as `functions-runtime@`,
  `max_instances=3` (media processing: 2, 1 GiB).
- **Why:** latency to the owner and the database; least privilege; a cost ceiling on a personal site.

### ~~BE-37~~ Superseded by [BE-45](#be-45--the-services-shape-lives-in-the-makefile;-its-config-in-env<project>yaml) · Two Python environments

- **Where:** Makefile `setup-backend`
- **Decision:** uv's `.venv/` for lint/test, plus a stdlib `venv/` and an exported `requirements.txt`.
- **Why:** the Firebase CLI can't detect the runtime or load any function without the latter.

### BE-38 · Logs are single-line JSON

- **Where:** [kernel/logging.py](../../backend/kernel/logging.py)
- **Why:** Cloud Logging parses JSON lines into queryable fields (`severity`, extra fields); the
  monitoring module's error metric relies on it.

## Data access (ADR 0022)

### BE-39 · The media library answers "where is this image used?", and delete enforces it

- **Where:** `find_references` in [media/library/repository.py](../../backend/src/media/library/repository.py), `LibraryService.usage` / `.delete`
- **Decision:** `GET /{id}/usage` lists `collection/id` of every content document — drafts
  included — that mentions the asset's URL or thumbnail URL. `DELETE` raises 409 while that list
  is non-empty, unless `?force=true` (sent only after the admin has seen the list and confirmed).
  The content collections are scanned by name (`CONTENT_COLLECTIONS`), not by importing the
  content domain; a registry test keeps that list equal to the schemas' `publicRead` collections.
- **Why:** the check used to live in a Next.js route, so the API's delete didn't enforce it — any
  caller but the admin UI could delete an image a live page still showed. And ADR 0022 moves every
  read into the API.
- **Outcome:** the rule holds for every caller. Cost: a full scan of the content collections per
  check — fine at tens of documents.
- **Related:** ADR 0022 · ADR 0017 · supersedes BE-30
- **Since:** 2026-10-20

### BE-40 · Public reads live in `CrudService`, beside the admin routes

- **Where:** `list_public`, `get_public`, `to_public`, `reachable_by_url` in [kernel/crud/service.py](../../backend/kernel/crud/service.py); `GET /public` in each content subdomain's `routes.py`; `ProjectService`
- **Decision:** each content subdomain serves an unauthenticated `GET /public` (projects also
  `GET /public/{slug}`) from the same function as its admin routes. `list_public` returns only
  `public` documents in `order`; `get_public` 404s unless the visibility is in
  `reachable_by_url` (projects add `unlisted`). `to_public` drops `audit` (it names the admin's
  uid), and `ProjectService.to_public` strips a confidential client's name and logo. Responses
  omit nulls. Projects reserve the slugs `public` and `reorder` so a project can't shadow a route.
- **Why:** the visibility and confidentiality rules must apply to every public read, so they sit
  in the one service every read passes through — not in each route, and not in the frontend.
  Serving them from the existing functions adds no deploys and no extra cold starts.
- **Outcome:** the frontend gets exactly what a visitor may see. Cost: the routes are public; they
  serve only what the pages already show, and `max_instances` caps abuse.
- **Related:** ADR 0022 · FE-26
- **Since:** 2026-10-20

## One service on Cloud Run (ADR 0023)

### BE-41 · One app mounts every subdomain; two registrations

- **Where:** [apps/api.py](../../backend/apps/api.py) — `ROUTES`, `INTERNAL`, `create_app`; [tests/test_domain_registry.py](../../backend/tests/test_domain_registry.py)
- **Decision:** one FastAPI app mounts each subdomain's `routes.py` router at
  `/api/v1/<domain>/<sub>` and each `events.py` router under `/internal/…`. Registering a subdomain
  is its line here plus its route in `architecture/api-routes.json`; the registry test demands
  that both agree with `src/*/*/routes.py` and `events.py`, and with the import-linter contracts.
  An import-linter contract forbids anything importing `apps/`.
- **Why:** the 15 + 3 Firebase functions needed four registrations each (BE-04), a name-before-
  decorate trick (BE-01), a hand-written WSGI bridge (BE-02) and a `FUNCTION_TARGET` loader
  (BE-03) — all Functions machinery, none of it domain isolation, which import-linter already
  gave.
- **Outcome:** a new endpoint is a route; a new subdomain is a folder plus two lines. Cost: one
  process runs every domain, so a crash affects all of them (ADR 0023's accepted cost).
- **Related:** ADR 0017, ADR 0023 · supersedes BE-01, BE-02, BE-03, BE-04
- **Since:** 2026-10-21

### BE-42 · `/internal/*` accepts only Google-signed calls from the runtime account

- **Where:** [kernel/events.py](../../backend/kernel/events.py) — `InternalCaller`, `verify_internal_caller`
- **Decision:** every `events.py` router has `dependencies=[InternalCaller]`. It requires a Google ID
  token (`google.oauth2.id_token.verify_oauth2_token`: signature, expiry, issuer) whose audience
  is one of `SERVICE_URL`'s comma-separated URLs (bare, or with this request's path) and whose
  verified email is the runtime account
  `functions-runtime@` — the identity the Eventarc triggers and the scheduler job sign as. No
  `SERVICE_URL` → 403 rather than skipping the audience. `ENVIRONMENT=development` lets an
  unsigned call through for local replays; a token that is sent is always verified.
- **Why:** the service is public at the Cloud Run layer (admin routes authenticate in-process), so
  Cloud Run IAM can't protect a path. `SERVICE_URL` is a list because Cloud Run serves one
  service at more than one URL: Cloud Scheduler signs for the deterministic URL we give it, and
  Eventarc — observed on staging, 2026-10-21, in its push subscription's OIDC config — signs
  for the service's `status.url` (the hashed `*-el.a.run.app` one) **plus the destination
  path**. So each configured URL is accepted bare and with the path the request arrived on;
  a token minted for another route still fails.
- **Outcome:** the backup job and the event handlers can't be called by anyone else. Cost: the
  protection is our code — tested once like `require_admin` (`tests/kernel/test_events.py`).
- **Related:** ADR 0023 · BE-16
- **Since:** 2026-10-21

### BE-43 · Collection roots are served with or without the slash — never redirected

- **Where:** `TrailingSlashFallback` and `redirect_slashes=False` in [kernel/app.py](../../backend/kernel/app.py)
- **Decision:** a request that matches no route as sent but matches with a trailing slash is
  rewritten in place to the slashed path; nothing ever answers with a redirect.
- **Why:** collection roots are declared at `"/"` (`/api/v1/content/skills/`), and the browser
  reaches them through the Next.js rewrite, which drops the slash. Starlette's default 307 would
  point at the Cloud Run host, so the browser would leave the site and drop its Authorization
  header. Under Functions each subdomain was its own app, so the root was just `/`.
- **Outcome:** both forms work; routes keep their natural `"/"`. Cost: one middleware that tries a
  second match on a miss.
- **Related:** FE-28
- **Since:** 2026-10-21

### BE-44 · Events arrive over HTTP and are handled idempotently, off the event loop

- **Where:** `events.py` in [media/processing](../../backend/src/media/processing/events.py), [inbox/notifications](../../backend/src/inbox/notifications/events.py), [ops/backup](../../backend/src/ops/backup/events.py); `storage_object`, `firestore_document` in kernel/events.py
- **Decision:** Eventarc delivers the Storage `object.finalized` (JSON) and Firestore
  `document.created` (protobuf, decoded with `google-events`) events, and Cloud Scheduler calls the
  backup, as HTTP POSTs. Handlers return 204 for "handled or nothing to do" and raise for "retry";
  CPU-bound work runs in the threadpool (`run_in_threadpool`, or a plain `def` route). Firestore
  values arrive as plain Python, timestamps as ISO strings — the shape `from_firestore` gives.
- **Why:** delivery is at-least-once and any non-2xx is retried; with concurrency 80 an image
  encode on the event loop would stall every other request. The services were already
  idempotent (processing skips an existing asset), so only the entry point changed.
- **Outcome:** the services didn't change. Cost: `google-events`' last release is 2024-12; a
  failing decode is a 422 that Eventarc retries, and the fallback is `protobuf` + Google's `.proto`.
- **Related:** ADR 0023 · BE-24, BE-27
- **Since:** 2026-10-21

### BE-45 · The service's shape lives in the Makefile; its config in `deploy/<project>.yaml`

- **Where:** Makefile `deploy-api` and `api-registry`; [deploy/<project>.yaml](../../backend/deploy/); [Dockerfile](../../backend/Dockerfile); [deploy/cleanup-policy.json](../../backend/deploy/cleanup-policy.json)
- **Decision:** `make deploy-api PROJECT= IMAGE=` is the only `gcloud run deploy`: `asia-south1`, as
  `functions-runtime@`, 1 vCPU · 1 GiB · concurrency 80 · 0–3 instances · 600 s timeout, public,
  env from `backend/deploy/<project>.yaml` (incl. `GOOGLE_CLOUD_PROJECT` and `SERVICE_URL`), secrets
  `RESEND_API_KEY` and `CONTACT_EMAIL_TO` from Secret Manager. CI calls it; so does break-glass.
  The image is a two-stage build: uv resolves the locked deps (gcc for blurhash) into a venv
  that the slim runtime stage copies, non-root. One Python environment (uv's) remains.
- **Why:** the shape used to be spread over decorators (`max_instances`, memory) and the Firebase
  CLI's `.env.<project>` files, which also reserved the `FIREBASE_` prefix (BE-35). One target
  means CI and a laptop can't deploy different services; 1 GiB covers image processing, which
  is rare and admin-only.
- **Outcome:** one place to change sizing or config. The runtime account keeps its old id because
  service accounts can't be renamed.
- **Related:** ADR 0023 · supersedes BE-35, BE-36, BE-37 · IN-16 · CI-16
- **Since:** 2026-10-21

### ~~BE-46~~ Superseded by [BE-52](#be-52--owner-email-one-attempt-per-delivery-idempotent-across-redeliveries) · Owner email: retry what a retry can fix, drop what it can't

- **Where:** `send_email` / `_rejected_for_good` in [inbox/notifications/email.py](../../backend/src/inbox/notifications/email.py)
- **Decision:** a network error, a 5xx or a 429 from Resend raises `EmailDeliveryError` (the
  event answers 502 and Eventarc redelivers); any other 4xx is logged as an error and dropped.
- **Why:** under Firebase the trigger never retried; under Eventarc any non-2xx is redelivered
  for up to a day. Staging's placeholder key showed it: every contact message became a day of
  401s from Resend. A bad key or a rejected payload fails identically each time, and the
  message is already stored in `contact_messages` and visible in the admin inbox.
- **Outcome:** outages and rate limits still self-heal; configuration mistakes are one error
  line, not a retry storm. Cost: a dropped email isn't resent once the key is fixed — check the
  admin inbox after fixing it.
- **Related:** BE-24, BE-25, BE-44 · ADR 0023
- **Since:** 2026-10-21

## Review of 2026-10-21

### BE-47 · Media subdomains share the bucket contract from `src/media/bucket.py`

- **Where:** [src/media/bucket.py](../../backend/src/media/bucket.py); [tests/media/test_bucket.py](../../backend/tests/media/test_bucket.py)
- **Decision:** the media bucket's name, layout (`UPLOAD_PATTERN`, `new_upload_path`,
  `asset_id_of`, `processed_path`, `thumbnail_path`, `public_url`) and one cached Storage client
  live in a single domain-root module that upload, processing and library import. Each keeps its
  own `storage.py` for what it does with the bucket.
- **Why:** three `MediaSettings` classes and two copies of the derivative paths, held together
  only by a test. That bought independent deploys while each subdomain was a function; inside
  one service (ADR 0023) it was duplication with nothing gained.
- **Outcome:** a layout change is one edit. Cost: a subdomain is no longer readable entirely on its own.
- **Related:** ADR 0024 · ADR 0017 · supersedes BE-06
- **Since:** 2026-10-21

### BE-48 · Admin routes hand services an `Actor`, not token claims

- **Where:** `Actor`, `require_admin`, `Admin` in [kernel/security.py](../../backend/kernel/security.py)
- **Decision:** `require_admin` verifies the token and the `admin` claim on every request (as
  before), then returns `Actor(uid, email)`. Routes take `admin: Admin`; services take
  `actor: Actor`. `require_admin` is a plain `def`.
- **Why:** services passed around `dict[str, object]` claims only to pull a uid and email out
  with `actor_of()`, which tied every service to how Firebase spells a token. It's a plain `def`
  because verification can fetch Google's keys over the network, and an `async def` would block
  the event loop that all 80 concurrent requests share.
- **Outcome:** services are typed and identity-provider agnostic. Cost: none worth naming.
- **Related:** ADR 0007 · supersedes BE-16
- **Since:** 2026-10-21

### BE-49 · Every error has one JSON shape

- **Where:** `make_app` / `error_response` in [kernel/app.py](../../backend/kernel/app.py)
- **Decision:** `DomainError`, a request body FastAPI rejects (`RequestValidationError`, as
  `"<field.path>: <reason>"`), a path or method nothing serves (Starlette's `HTTPException`) and
  any unhandled exception all answer `{"error": {"code", "message"}}`. A 500 never carries details.
- **Why:** only `DomainError` had the shape; the rest answered FastAPI's `{"detail": …}`, and the
  admin client parsed both.
- **Outcome:** the admin client parses one shape. Cost: FastAPI's full list of validation errors
  is reduced to the first one, which is what the client showed anyway.
- **Related:** supersedes BE-08
- **Since:** 2026-10-21

### BE-50 · A change and its audit entry commit in one batch

- **Where:** `AuditEntry`, `stage` in [kernel/audit.py](../../backend/kernel/audit.py); the write
  methods of `BaseRepository`, `MessageRepository`, `LibraryRepository`
- **Decision:** a service builds an `AuditEntry` and passes it to the repository write; the
  repository commits the document and the entry in one Firestore batch. An auto-id is picked
  (`new_id()`) before the write so the entry can name it. `AuditWriter` remains only for
  identity/admins, whose change is in Firebase Auth.
- **Why:** they were two writes. If the second failed, the change landed with no trail.
- **Outcome:** no unaudited change and no orphan entry. It's also the shape a SQL move needs (one
  transaction). Cost: `after` in an entry is the validated model as written, not a re-read.
- **Related:** BE-17
- **Since:** 2026-10-21

### BE-51 · Production never falls back to a default setting

- **Where:** `ServiceSettings` in [kernel/config.py](../../backend/kernel/config.py); `SETTINGS`
  and the lifespan in [apps/api.py](../../backend/apps/api.py)
- **Decision:** every settings class subclasses `ServiceSettings` and lists its
  `required_in_production` fields: the project, `SERVICE_URL`, both buckets, `MAIL_FROM`. In
  production each must come from the environment. The app builds every settings class in its
  lifespan, so a missing value stops the revision at startup.
- **Why:** the defaults name production's project and buckets (they're for local development).
  A line missing from staging's `deploy/<project>.yaml` would have pointed staging at production,
  silently.
- **Outcome:** a bad config fails the deploy's revision before traffic moves (CI's smoke test
  and rollback). Cost: a new production setting must be added to both deploy files at once.
- **Related:** BE-45
- **Since:** 2026-10-21

### BE-52 · Owner email: one attempt per delivery, idempotent across redeliveries

- **Where:** `send_email` in [inbox/notifications/email.py](../../backend/src/inbox/notifications/email.py); `notify_owner`
- **Decision:** each delivery makes one request to Resend with `Idempotency-Key:
  contact-message/<id>`. A network error, a 5xx, a 429 or a 409 (Resend still handling the same
  key) raises and Eventarc redelivers. Any other 4xx is logged and dropped (as in BE-46).
- **Why:** Eventarc delivers at least once, and a redelivery used to send a second email. The
  in-process retries duplicated Eventarc's own (with no backoff). Resend keeps a key for 24
  hours, the same window Eventarc retries in.
- **Outcome:** one email per message. Cost: none.
- **Related:** BE-44 · supersedes BE-46
- **Since:** 2026-10-21

### BE-53 · Blocking work never runs on the event loop; log lines carry the request's trace

- **Where:** `submit_contact` in [inbox/contact/routes.py](../../backend/src/inbox/contact/routes.py),
  `require_internal_caller` in [kernel/events.py](../../backend/kernel/events.py), `TraceContext`
  in [kernel/app.py](../../backend/kernel/app.py), [kernel/logging.py](../../backend/kernel/logging.py)
- **Decision:** routes and dependencies that make blocking calls (App Check, a Firestore
  transaction, token verification) are plain `def`, which FastAPI runs in its threadpool. A
  middleware binds Cloud Run's `X-Cloud-Trace-Context` to the request, and every JSON log line
  carries it as `logging.googleapis.com/trace`.
- **Why:** these were `async def` with sync network calls inside. One slow call stalled every
  request on the instance. Without the trace, a request's log lines couldn't be found together.
- **Outcome:** Cloud Logging groups a request's lines under its request entry. Cost: none.
- **Related:** BE-44
- **Since:** 2026-10-21

### BE-54 · Every admin request checks that its token hasn't been revoked

- **Where:** `verify_token` in [kernel/security.py](../../backend/kernel/security.py); `--revoke` in [set_admin_claim.py](../../infra/scripts/set_admin_claim.py)
- **Decision:** `verify_id_token(..., check_revoked=True)`, and the script revokes the user's
  refresh tokens as the admin panel already did.
- **Why:** an ID token is valid for an hour and carries the `admin` claim it was issued with. A
  removed admin was locked out of the panel but could still call the API until it expired.
- **Outcome:** removal is immediate everywhere. Cost: one Firebase Auth lookup per admin request.
- **Related:** BE-32
- **Since:** 2026-12-28

### BE-55 · The audit log never holds what a visitor sent

- **Where:** `_AUDITED_FIELDS` in [inbox/messages/service.py](../../backend/src/inbox/messages/service.py)
- **Decision:** a contact message's audit entries keep only `read`, `replied`, `spamScore` and `createdAt`.
- **Why:** `audit_log` has no expiry. Copying the whole message there meant a deleted message, and
  one past its two-year retention, lived on with its name, email, text and IP.
- **Outcome:** deleting a message deletes it. Cost: the trail can't show what a deleted message said.
- **Related:** IN-14
- **Since:** 2026-12-28

### BE-56 · A bad image is dropped; a failed download is retried

- **Where:** `_BAD_IMAGE` in [media/processing/service.py](../../backend/src/media/processing/service.py); `process_image` in [image.py](../../backend/src/media/processing/image.py)
- **Decision:** the download sits outside the `try`. Everything Pillow raises for unusable bytes is
  logged and ends the event. Images with any kind of transparency are converted to RGBA, others to RGB.
- **Why:** only `UnidentifiedImageError` was caught, so a truncated JPEG was retried by Eventarc for a
  day. Palette PNGs and GIFs keep transparency outside RGBA mode and came out black.
- **Related:** BE-52
- **Since:** 2026-12-28

### BE-57 · Values the user can't correct are cut to the schema's limit

- **Where:** `submit` in [inbox/contact/service.py](../../backend/src/inbox/contact/service.py); `duplicate` in [content/projects/service.py](../../backend/src/content/projects/service.py)
- **Decision:** the IP and user agent of a contact message, and the generated slug and title of a
  duplicated project, are truncated before the model is built.
- **Why:** they come from request headers or from the code itself. Over the limit they failed the
  model's validation inside the service, which is a 500.
- **Since:** 2026-12-28
