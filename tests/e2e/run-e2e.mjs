#!/usr/bin/env node
/**
 * governance:e2e — preflight, then hand the stack over to run_harness.py.
 *
 * The two things that make an E2E run meaningless are a missing composed dist
 * and a missing Playwright install, and both look like a test failure if we
 * let the run start anyway. They are checked here and reported as what they
 * are, with the command that fixes them.
 */
import { existsSync } from "node:fs";
import { spawn } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const E2E_DIR = __dirname;
const REPO_ROOT = resolve(E2E_DIR, "../..");
const DEFAULT_DIST = join(REPO_ROOT, "packages/console/dist-governance");

function fail(lines) {
  for (const line of lines) console.error(`[governance:e2e] ${line}`);
  process.exit(1);
}

const dist = resolve(process.env.ASEXT_GOVERNANCE_DIST || DEFAULT_DIST);
if (!existsSync(join(dist, "index.html"))) {
  fail([
    `composed dist not found at ${dist}`,
    "The governance UI is built by composing the locked native web host; there",
    "is no dev-server fallback to run the suite against.",
    "",
    "  cd packages/console && npm run governance:build",
    "",
    "Set ASEXT_GOVERNANCE_DIST to use a dist from somewhere else.",
    "This is a build gap, not a failing test.",
  ]);
}

if (!existsSync(join(E2E_DIR, "node_modules/@playwright/test"))) {
  fail([
    `@playwright/test is not installed in ${E2E_DIR}`,
    "",
    "  cd tests/e2e && npm install && npx playwright install chromium",
  ]);
}

const python =
  process.env.PYTHON ||
  process.env.ASEXT_PYTHON ||
  (process.platform === "win32" ? "python" : "python3");

const argv = [
  join(E2E_DIR, "harness/run_harness.py"),
  "--dist",
  dist,
  ...process.argv.slice(2),
];

const child = spawn(python, argv, {
  cwd: E2E_DIR,
  stdio: "inherit",
  env: process.env,
});

child.on("error", (err) => {
  fail([
    `could not start ${python}: ${err.message}`,
    "Set PYTHON to the interpreter that has the project installed",
    '(python -m pip install -e ".[dev]").',
  ]);
});

child.on("exit", (code, signal) => {
  process.exit(signal ? 1 : (code ?? 1));
});
