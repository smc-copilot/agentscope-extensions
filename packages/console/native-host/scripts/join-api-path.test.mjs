import assert from "node:assert/strict";
import test from "node:test";

import { joinApiPath } from "./join-api-path.mjs";

test("relative /native-api keeps leading-slash paths and query-ready path", () => {
  assert.equal(joinApiPath("/native-api", "/agent/"), "/native-api/agent/");
  assert.equal(
    joinApiPath("/native-api", "/agent/schema/v2"),
    "/native-api/agent/schema/v2",
  );
});

test("does not double the prefix", () => {
  assert.equal(
    joinApiPath("/native-api", "/native-api/agent/"),
    "/native-api/agent/",
  );
  assert.equal(
    joinApiPath("https://host.example/native-api", "/native-api/agent/"),
    "/native-api/agent/",
  );
});

test("absolute base keeps prefix instead of dropping it", () => {
  assert.equal(
    joinApiPath("https://host.example/native-api", "/agent/"),
    "/native-api/agent/",
  );
  assert.equal(
    joinApiPath("https://host.example/native-api/", "/agent/schema/v2"),
    "/native-api/agent/schema/v2",
  );
});
