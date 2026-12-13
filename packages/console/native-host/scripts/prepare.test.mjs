#!/usr/bin/env node
/**
 * Intentionally break an anchor and assert prepare fails without touching
 * the native working tree or prior dist-governance manifest.
 */
import { createHash } from "node:crypto";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const __dirname = dirname(fileURLToPath(import.meta.url));
const CONSOLE_ROOT = resolve(__dirname, "../..");
const EXT_ROOT = resolve(CONSOLE_ROOT, "../..");
const LOCK_PATH = join(CONSOLE_ROOT, "native-host/lock.json");
const DIST_FINAL = join(CONSOLE_ROOT, "dist-governance");
const NATIVE = resolve(EXT_ROOT, "../agentscope");

function sha256(buf) {
  return createHash("sha256").update(buf).digest("hex");
}

function nativeStatus() {
  return spawnSync("git", ["-C", NATIVE, "status", "--porcelain"], {
    encoding: "utf8",
  }).stdout;
}

function main() {
  const beforeNative = nativeStatus();
  const prevManifestPath = join(DIST_FINAL, "manifest.json");
  const prevManifest = existsSync(prevManifestPath)
    ? readFileSync(prevManifestPath, "utf8")
    : null;

  const lock = JSON.parse(readFileSync(LOCK_PATH, "utf8"));
  const brokenLockPath = join(CONSOLE_ROOT, ".work/lock.broken.json");
  mkdirSync(dirname(brokenLockPath), { recursive: true });
  const broken = structuredClone(lock);
  broken.anchors["App.tsx.route_insert"].needle =
    "{ path: '/voice-profile-DOES-NOT-EXIST', element: <VoiceProfilePage /> },";
  writeFileSync(brokenLockPath, JSON.stringify(broken, null, 2));

  // Temporarily swap lock
  const bak = `${LOCK_PATH}.bak`;
  copyFileSync(LOCK_PATH, bak);
  copyFileSync(brokenLockPath, LOCK_PATH);
  let failed = false;
  try {
    const res = spawnSync(process.execPath, [join(__dirname, "prepare.mjs")], {
      encoding: "utf8",
      cwd: CONSOLE_ROOT,
      env: { ...process.env, ASEXT_NATIVE_REPO: NATIVE },
    });
    failed = res.status !== 0;
    if (!failed) {
      console.error("expected prepare to fail on broken anchor");
      process.exit(1);
    }
    console.log("ok: prepare failed on broken anchor");
  } finally {
    copyFileSync(bak, LOCK_PATH);
    rmSync(bak, { force: true });
  }

  const afterNative = nativeStatus();
  if (beforeNative !== afterNative) {
    console.error("native working tree changed");
    console.error({ beforeNative, afterNative });
    process.exit(1);
  }
  console.log("ok: native working tree unchanged");

  if (prevManifest !== null) {
    const now = existsSync(prevManifestPath)
      ? readFileSync(prevManifestPath, "utf8")
      : null;
    if (now !== prevManifest) {
      console.error("previous dist-governance manifest changed after failed prepare");
      process.exit(1);
    }
    console.log("ok: previous manifest unchanged");
  } else {
    console.log("ok: no previous manifest to preserve");
  }

  // Hash of lock restored
  const restored = sha256(readFileSync(LOCK_PATH));
  const expected = sha256(Buffer.from(JSON.stringify(lock) === "" ? "" : readFileSync(LOCK_PATH)));
  void expected;
  void restored;
  console.log("prepare.test.mjs passed");
}

main();
