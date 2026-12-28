/**
 * Firestore rules tests.
 *
 * The emulator alone does not prove the rules are right — you have to assert against them.
 * One claim: no client reads or writes anything (ADR 0025).
 */
import { readFileSync } from "node:fs";
import { after, describe, test } from "node:test";
import { initializeTestEnvironment, assertFails } from "@firebase/rules-unit-testing";
import { collection, doc, getDoc, getDocs, query, setDoc, where } from "firebase/firestore";

const env = await initializeTestEnvironment({
  projectId: "demo-rules",
  firestore: {
    rules: readFileSync(new URL("../firestore.rules", import.meta.url), "utf8"),
    host: "127.0.0.1",
    port: 8080,
  },
});

// Seeded with rules off — the way the Python API's Admin SDK writes. A complete, published
// project with a confidential client: the document the old public-read rule exposed.
await env.withSecurityRulesDisabled(async (ctx) => {
  const db = ctx.firestore();
  await setDoc(doc(db, "projects/published"), {
    slug: "published",
    title: "Live",
    summary: "S",
    kind: "professional",
    status: "shipped",
    visibility: "public",
    client: { name: "Example Client", confidential: true },
  });
  await setDoc(doc(db, "profile/main"), { name: "N", headline: "H", visibility: "public" });
  await setDoc(doc(db, "contact_messages/m1"), { email: "a@example.com" });
  await setDoc(doc(db, "audit_log/a1"), { action: "update" });
});

const clients = {
  anonymous: env.unauthenticatedContext().firestore(),
  "an admin": env.authenticatedContext("uid-1", { admin: true }).firestore(),
};

after(() => env.cleanup());

for (const [who, db] of Object.entries(clients)) {
  describe(`${who} client`, () => {
    for (const path of [
      "projects/published",
      "profile/main",
      "contact_messages/m1",
      "audit_log/a1",
      "some_future_collection/x",
      "projects/published/nested/x",
    ]) {
      test(`cannot read ${path}`, () => assertFails(getDoc(doc(db, path))));
      test(`cannot write ${path}`, () => assertFails(setDoc(doc(db, path), { title: "x" })));
    }

    test("cannot list published projects", () =>
      assertFails(getDocs(query(collection(db, "projects"), where("visibility", "==", "public")))));
  });
}
