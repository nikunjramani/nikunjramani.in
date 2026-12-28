# 0025 · Deny clients all access to Firestore, reads included

**Status:** ✅ Accepted
**Date:** 2026-12-28
**Deciders:** owner

---

## Context

[ADR 0007](./0007-deny-all-client-writes.md) denied every client write but let browsers read
published documents, because the site read Firestore directly at the time.
[ADR 0022](./0022-backend-owns-all-data-access.md) moved every read behind the Python API, which
applies visibility and strips confidential fields (`ProjectService.to_public`). The public-read
rule stayed.

Firestore rules allow or deny whole documents; they can't hide a field. The Firebase web config is
public by design, so anyone could read a published project straight from Firestore and get what the
API removes: a confidential client's name and logo, and the admin's uid in `audit`.

## Decision

`infra/rules/firestore.rules` denies every read and write, for every client, on every document.
The file is static. The generator that wrote its public-read block (`gen-rules.py`) is deleted.

The Python API is unaffected: its Admin SDK is authorised by IAM and bypasses the rules. The
schemas' `x-firestore.publicRead` flag stays, and now means "served by the API's `/public`
routes": it still selects the collections that get an admin form and that the media library scans.

This completes ADR 0022. ADR 0007's rule on writes still stands.

## Consequences

### What this makes easier

- Confidentiality has one enforcement point. A rule added to the API can't be bypassed by reading
  the database.
- The rules are one line to audit, and a new collection needs no rules change.

### What this makes harder — the cost we're accepting

- No realtime listeners or offline reads from a browser. Nothing uses them; adding one would need
  an API endpoint or a new ADR.
- The rules no longer hide a published document that lacks a required field. The API does its own
  validation when it loads a document.

## Alternatives considered

### Move confidential fields to a separate private collection
Keeps client reads possible, but nothing needs them, and every future sensitive field would
depend on someone remembering to put it there.

### Keep the rule and drop only `projects` from it
Fixes today's leak and leaves `audit` readable on every other collection.

## Revisit if

- A feature needs live updates in the browser.
