#!/usr/bin/env node
/**
 * governance:build — native independent build + composed typecheck/build.
 * Writes dist-governance/ atomically with manifest.json.
 */
import { createHash } from "node:crypto";
import {
  cpSync,
  existsSync,
  mkdirSync,
  readFileSync,
  renameSync,
  rmSync,
  writeFileSync,
  readdirSync,
  statSync,
} from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const __dirname = dirname(fileURLToPath(import.meta.url));
const CONSOLE_ROOT = resolve(__dirname, "../..");
const WORK_ROOT = join(CONSOLE_ROOT, ".work");
const HOST_ROOT = join(WORK_ROOT, "host");
const FRONTEND = join(HOST_ROOT, "frontend");
const DIST_FINAL = join(CONSOLE_ROOT, "dist-governance");
const DIST_STAGING = join(CONSOLE_ROOT, ".work/dist-staging");
const LOCK_PATH = join(CONSOLE_ROOT, "native-host/lock.json");

function die(msg, code = 1) {
  console.error(`[governance:build] ${msg}`);
  process.exit(code);
}

function run(cmd, args, opts = {}) {
  console.log(`[governance:build] $ ${cmd} ${args.join(" ")}`);
  const res = spawnSync(cmd, args, {
    encoding: "utf8",
    shell: process.platform === "win32",
    ...opts,
  });
  if (res.status !== 0) {
    die(
      `${cmd} ${args.join(" ")} failed (exit ${res.status})\n${res.stdout || ""}\n${res.stderr || ""}`,
    );
  }
  return res;
}

function sha256File(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

function hashTree(root) {
  const h = createHash("sha256");
  function walk(dir, prefix = "") {
    for (const name of readdirSync(dir).sort()) {
      const full = join(dir, name);
      const rel = prefix ? `${prefix}/${name}` : name;
      const st = statSync(full);
      if (st.isDirectory()) walk(full, rel);
      else {
        h.update(rel);
        h.update(readFileSync(full));
      }
    }
  }
  if (existsSync(root)) walk(root);
  return h.digest("hex");
}

function whichPnpm() {
  const r = spawnSync(process.platform === "win32" ? "where" : "which", ["pnpm"], {
    encoding: "utf8",
    shell: true,
  });
  if (r.status === 0) return "pnpm";
  return null;
}

function ensurePnpm() {
  if (whichPnpm()) return "pnpm";
  // Corepack
  run("corepack", ["enable"]);
  run("corepack", ["prepare", "pnpm@9.15.0", "--activate"]);
  return "pnpm";
}

function checkNoLegacyMarkers(distDir) {
  const banned = ["LoginPage", "VITE_MOCK_TOKEN", "asext.console.token"];
  const hits = [];
  function walk(dir) {
    for (const name of readdirSync(dir)) {
      const full = join(dir, name);
      if (statSync(full).isDirectory()) walk(full);
      else if (/\.(js|css|html|map)$/.test(name)) {
        const text = readFileSync(full, "utf8");
        for (const b of banned) {
          if (text.includes(b)) hits.push({ file: full, marker: b });
        }
      }
    }
  }
  walk(distDir);
  if (hits.length) {
    die(`legacy markers found in composed dist:\n${JSON.stringify(hits, null, 2)}`);
  }
}

function main() {
  const lock = JSON.parse(readFileSync(LOCK_PATH, "utf8"));
  // Always prepare first for a clean host
  run(process.execPath, [join(__dirname, "prepare.mjs")], {
    cwd: CONSOLE_ROOT,
    env: process.env,
  });

  if (!existsSync(FRONTEND)) die(`missing composed frontend at ${FRONTEND}`);

  const pnpm = ensurePnpm();
  // Install at web_ui workspace root (HOST_ROOT has pnpm-workspace + lock)
  run(pnpm, ["install", "--frozen-lockfile"], {
    cwd: HOST_ROOT,
    env: process.env,
  });

  // Native independent build (sanity)
  console.log("[governance:build] native independent build…");
  run(pnpm, ["--filter", "frontend", "build"], {
    cwd: HOST_ROOT,
    env: process.env,
  });

  // Re-prepare after native build dirty? Native build writes to frontend/dist —
  // that's fine. Re-run typecheck+build is the composed output.
  // Composed already has governance patches from prepare.

  console.log("[governance:build] composed build…");
  run(pnpm, ["exec", "tsc", "-b"], { cwd: FRONTEND, env: process.env });
  run(pnpm, ["exec", "vite", "build"], { cwd: FRONTEND, env: process.env });

  const composedDist = join(FRONTEND, "dist");
  if (!existsSync(composedDist)) die("vite build produced no dist/");

  checkNoLegacyMarkers(composedDist);

  if (existsSync(DIST_STAGING)) rmSync(DIST_STAGING, { recursive: true, force: true });
  mkdirSync(DIST_STAGING, { recursive: true });
  cpSync(composedDist, DIST_STAGING, { recursive: true });

  const patchReportPath = join(WORK_ROOT, "patch-report.json");
  const patchReport = existsSync(patchReportPath)
    ? JSON.parse(readFileSync(patchReportPath, "utf8"))
    : {};

  const manifest = {
    native_sha: lock.native_sha,
    lockfile_sha256: lock.lockfile_sha256,
    patch_report_sha256: existsSync(patchReportPath)
      ? sha256File(patchReportPath)
      : null,
    artifact_sha256: hashTree(DIST_STAGING),
    built_at: new Date().toISOString(),
    entry: "index.html",
    patches: patchReport.patches || [],
  };
  writeFileSync(join(DIST_STAGING, "manifest.json"), `${JSON.stringify(manifest, null, 2)}\n`);

  // Atomic replace of previous dist-governance
  const previousManifest = join(DIST_FINAL, "manifest.json");
  const previous = existsSync(previousManifest)
    ? readFileSync(previousManifest, "utf8")
    : null;

  const backup = join(WORK_ROOT, "dist-governance.prev");
  if (existsSync(DIST_FINAL)) {
    if (existsSync(backup)) rmSync(backup, { recursive: true, force: true });
    renameSync(DIST_FINAL, backup);
  }
  try {
    renameSync(DIST_STAGING, DIST_FINAL);
  } catch (err) {
    if (existsSync(backup)) renameSync(backup, DIST_FINAL);
    die(`failed to publish dist-governance: ${err}`);
  }
  if (existsSync(backup)) rmSync(backup, { recursive: true, force: true });

  console.log(`[governance:build] published ${DIST_FINAL}`);
  console.log(`[governance:build] artifact_sha256=${manifest.artifact_sha256}`);
  if (previous) {
    console.log("[governance:build] previous manifest retained in git history / CI artifacts only");
  }
}

main();
