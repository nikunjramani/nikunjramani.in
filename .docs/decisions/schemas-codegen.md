# Schema and codegen decisions

Root: [architecture/](../../architecture/). Flow: [CODE_FLOW §10](../CODE_FLOW.md#10--schemas-and-codegen).
Entries SC-01…SC-07 were backfilled on 2026-10-16.

### SC-01 · JSON Schema is the only definition of a model

- **Where:** [architecture/schemas/](../../architecture/schemas/), [codegen/generate.sh](../../architecture/codegen/generate.sh) (`make gen`)
- **Decision:** Pydantic models, TS types, Zod validators, admin form schemas, Firestore indexes,
  and the ERD are all generated and committed; CI regenerates and fails
  on any diff.
- **Why:** two hand-maintained model sets (Python and TS) drift silently; a schema read by both can't.
- **Related:** ADR 0006

### SC-02 · `additionalProperties: false` everywhere — so no model has an `id`

- **Why:** an unknown field is a bug, not data. The id is the document's key, carried beside the
  model (BE-12, FE-06).

### SC-03 · Firestore behaviour is declared in the schema (`x-firestore`)

- **Where:** each schema's `x-firestore`: `collection`, `publicRead`, `indexes`, `ttlField`;
  [gen-indexes.py](../../architecture/codegen/gen-indexes.py) (`publicRead`: see SC-08)
- **Why:** the query, its index, its TTL and whether the public may read it belong next to the shape
  they describe. A collection without a schema that still needs a TTL (`_rate_limits`) is listed in
  `gen-indexes.py` itself.

### SC-04 · `architecture/api-routes.json` is the manifest of HTTP subdomains

- **Where:** [api-routes.json](../../architecture/api-routes.json) → `frontend/src/generated/api-routes.ts`
  (`API_ROUTES`, used by `admin/api-client/*`, `lib/data/*` and `site/lib/contact.ts`); checked by
  `tests/test_domain_registry.py` against the routers `backend/apps/api.py` mounts
- **Why:** the frontend's route names and the backend's mounted routers must agree; one manifest
  plus a test makes disagreement a failing test instead of a production 404. (Until ADR 0023 the
  same manifest also generated a rewrite per function and had to match Terraform's invoker list.)
- **Since:** 2026-10-13

### SC-05 · Every constraint has an invalid fixture

- **Where:** [architecture/examples/invalid/](../../architecture/examples/invalid/), `make validate`
- **Why:** a schema that accepts everything passes every valid example; only a must-fail fixture
  proves the constraint exists.

### SC-06 · Optional by default; required fields are a major version

- **Where:** [architecture/VERSIONING.md](../../architecture/VERSIONING.md)
- **Why:** content models are a small required core plus optional fields that render only when
  filled (ADR 0008); a new required field invalidates every existing document and needs a migration.

### SC-07 · Every publicly readable document carries `visibility`, required by the schema

- **Why:** the API's public reads filter on `visibility`; a document without it is never served and the page
  renders empty with no useful error — including the singletons `profile/main` and `site_config/main`.

### SC-08 · `publicRead` means "served by the API's `/public` routes"

- **Where:** `x-firestore.publicRead`; read by [gen-frontend.mjs](../../architecture/codegen/gen-frontend.mjs), [gen-docs.py](../../architecture/codegen/gen-docs.py) and `tests/test_domain_registry.py`
- **Decision:** the flag no longer produces Firestore rules; `gen-rules.py` is gone.
- **Why:** clients can't read Firestore at all (ADR 0025). The flag still marks content collections:
  those with an admin form, and those the media library scans.
- **Related:** ADR 0025 · IN-17 · amends SC-01, SC-03
- **Since:** 2026-12-28

### SC-09 · Every listed collection has `order`

- **Where:** [post.schema.json](../../architecture/schemas/post.schema.json)
- **Why:** the shared CRUD sorts by `order`, and Firestore drops documents without the field. Posts
  had none, so they never listed and couldn't be reordered.
- **Since:** 2026-12-28
