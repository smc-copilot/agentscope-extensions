#!/usr/bin/env node
/**
 * governance:prepare — export locked native web host + apply exact patches.
 * Never writes into the native working tree.
 */
import { createHash } from "node:crypto";
import {
  copyFileSync,
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const __dirname = dirname(fileURLToPath(import.meta.url));
const CONSOLE_ROOT = resolve(__dirname, "../..");
const EXT_ROOT = resolve(CONSOLE_ROOT, "../..");
const LOCK_PATH = join(CONSOLE_ROOT, "native-host/lock.json");
const WORK_ROOT = join(CONSOLE_ROOT, ".work");
const HOST_ROOT = join(WORK_ROOT, "host");

function die(msg, code = 1) {
  console.error(`[governance:prepare] ${msg}`);
  process.exit(code);
}

function sha256(buf) {
  return createHash("sha256").update(buf).digest("hex");
}

function run(cmd, args, opts = {}) {
  const res = spawnSync(cmd, args, {
    encoding: "utf8",
    shell: false,
    ...opts,
  });
  if (res.status !== 0) {
    die(
      `${cmd} ${args.join(" ")} failed\n${res.stdout || ""}\n${res.stderr || ""}`,
    );
  }
  return res;
}

function findNativeRepo(lock) {
  const override = process.env.ASEXT_NATIVE_REPO || process.argv.find((a, i, arr) => arr[i - 1] === "--native-repo");
  const candidates = [
    override,
    resolve(EXT_ROOT, "../agentscope"),
    resolve(EXT_ROOT, "../../agentscope"),
    process.env.AGENTSCOPE_REPO,
  ].filter(Boolean);
  for (const c of candidates) {
    const gitDir = join(c, ".git");
    if (existsSync(gitDir) || existsSync(c)) {
      const head = spawnSync("git", ["-C", c, "rev-parse", lock.native_sha], {
        encoding: "utf8",
      });
      if (head.status === 0) return resolve(c);
    }
  }
  die(
    `native repo at ${lock.native_sha} not found. Pass --native-repo PATH or set ASEXT_NATIVE_REPO`,
  );
}

function assertFileHashes(nativeRepo, lock) {
  for (const [rel, expect] of Object.entries(lock.files)) {
    const gitPath = `${lock.web_root}/${rel}`.replace(/\\/g, "/");
    const data = spawnSync(
      "git",
      ["-C", nativeRepo, "show", `${lock.native_sha}:${gitPath}`],
      { encoding: "buffer", maxBuffer: 64 * 1024 * 1024 },
    );
    if (data.status !== 0) {
      die(`cannot read ${gitPath} at ${lock.native_sha}`);
    }
    const got = sha256(data.stdout);
    if (got !== expect) {
      die(`hash mismatch for ${rel}: expected ${expect}, got ${got}`);
    }
  }
}

function assertAnchors(hostFrontend, lock) {
  const report = [];
  for (const [id, anchor] of Object.entries(lock.anchors)) {
    const path = join(hostFrontend, anchor.file.replace(/^frontend\//, ""));
    // file paths in lock are relative to web_root; after extract they live under HOST_ROOT/frontend
    const full = join(HOST_ROOT, anchor.file);
    const text = normalizeNewlines(readFileSync(full, "utf8"));
    const hits = text.split(normalizeNewlines(anchor.needle)).length - 1;
    report.push({ id, file: anchor.file, hits, expect: anchor.expect_hits });
    if (hits !== anchor.expect_hits) {
      console.error(JSON.stringify(report, null, 2));
      die(
        `anchor ${id} in ${anchor.file}: expected ${anchor.expect_hits} hit(s), got ${hits}`,
      );
    }
  }
  return report;
}

function normalizeNewlines(text) {
  return text.replace(/\r\n/g, "\n");
}

function replaceOnce(text, needle, replacement, label) {
  const normalized = normalizeNewlines(text);
  const n = normalizeNewlines(needle);
  const r = normalizeNewlines(replacement);
  const hits = normalized.split(n).length - 1;
  if (hits !== 1) {
    die(`patch ${label}: expected 1 occurrence of needle, got ${hits}`);
  }
  return normalized.replace(n, r);
}

function patchAppTsx(path) {
  let text = readFileSync(path, "utf8");
  text = replaceOnce(
    text,
    "import { createBrowserRouter, Navigate, RouterProvider, useNavigate } from 'react-router-dom';\n",
    "import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom';\n",
    "App.tsx router imports",
  );
  text = replaceOnce(
    text,
    "import { useEffect, useMemo, useState } from 'react';\n",
    "import { useEffect, useMemo } from 'react';\n",
    "App.tsx react imports",
  );
  text = replaceOnce(
    text,
    "import { SetupPage } from '@/pages/setup';\n",
    "",
    "App.tsx drop SetupPage import",
  );
  text = replaceOnce(
    text,
    "import { VoiceProfilePage } from '@/pages/voice-profile';\n",
    "import { VoiceProfilePage } from '@/pages/voice-profile';\n" +
      "import { governanceRouteChildren } from '@/governance';\n",
    "App.tsx governance import",
  );
  text = replaceOnce(
    text,
    "function SetupPageRoute() {\n" +
      "\tconst navigate = useNavigate();\n" +
      "\treturn (\n" +
      "\t\t<>\n" +
      "\t\t\t<div className=\"h-screen\">\n" +
      "\t\t\t\t<SetupPage onComplete={() => navigate('/')} />\n" +
      "\t\t\t</div>\n" +
      "\t\t\t<Toaster richColors position=\"top-right\" />\n" +
      "\t\t</>\n" +
      "\t);\n" +
      "}\n\n",
    "",
    "App.tsx drop SetupPageRoute",
  );
  text = replaceOnce(
    text,
    "\t\t\t\t\t{ path: '/voice-profile', element: <VoiceProfilePage /> },\n",
    "\t\t\t\t\t{ path: '/voice-profile', element: <VoiceProfilePage /> },\n" +
      "\t\t\t\t\t...governanceRouteChildren,\n",
    "App.tsx routes",
  );
  text = replaceOnce(
    text,
    "{ path: '/setup', element: <SetupPageRoute />, errorElement: <RouteError /> },",
    "{ path: '/setup', element: <Navigate to=\"/experts\" replace />, errorElement: <RouteError /> },",
    "App.tsx setup route",
  );
  text = replaceOnce(
    text,
    "\tconst [setupComplete, setSetupComplete] = useState(() => !!localStorage.getItem('server_url'));\n" +
      "\tconst tours = useMemo(() => [buildChatTour(t)], [t]);\n" +
      "\tuseEffect(subscribeToVoiceProfileChanges, []);\n\n" +
      "\tif (!setupComplete) {\n" +
      "\t\treturn <SetupPage onComplete={() => setSetupComplete(true)} />;\n" +
      "\t}\n\n",
    "\tconst tours = useMemo(() => [buildChatTour(t)], [t]);\n" +
      "\tuseEffect(subscribeToVoiceProfileChanges, []);\n\n",
    "App.tsx setup gate removal",
  );
  writeFileSync(path, text);
}

function patchSidebar(path) {
  let text = readFileSync(path, "utf8");
  text = replaceOnce(
    text,
    "import { useTranslation } from '@/i18n/useI18n';\n",
    "import { useTranslation } from '@/i18n/useI18n';\n" +
      "import { ExpertGovernanceNavItem } from '@/governance';\n",
    "AppSidebar import",
  );
  // Insert after the channel menu item block — use a unique end marker
  const channelBlockEnd =
    "\t\t\t\t\t\t\t\t\t<Cable />\n" +
    "\t\t\t\t\t\t\t\t</SidebarMenuButton>\n" +
    "\t\t\t\t\t\t\t</SidebarMenuItem>\n" +
    "\t\t\t\t\t\t</SidebarMenu>\n" +
    "\t\t\t\t\t</SidebarGroupContent>\n" +
    "\t\t\t\t</SidebarGroup>\n" +
    "\t\t\t\t<SidebarGroup>";
  const replacement =
    "\t\t\t\t\t\t\t\t\t<Cable />\n" +
    "\t\t\t\t\t\t\t\t</SidebarMenuButton>\n" +
    "\t\t\t\t\t\t\t</SidebarMenuItem>\n" +
    "\t\t\t\t\t\t\t<ExpertGovernanceNavItem />\n" +
    "\t\t\t\t\t\t</SidebarMenu>\n" +
    "\t\t\t\t\t</SidebarGroupContent>\n" +
    "\t\t\t\t</SidebarGroup>\n" +
    "\t\t\t\t<SidebarGroup>";
  text = replaceOnce(text, channelBlockEnd, replacement, "AppSidebar nav");
  writeFileSync(path, text);
}

function patchClient(path) {
  let text = readFileSync(path, "utf8");
  text = replaceOnce(
    text,
    "export const getBaseUrl = () => localStorage.getItem('server_url') ?? '';\n",
    "/** Management build: same-origin native API proxy. Browser cannot retarget. */\n" +
      "export const getBaseUrl = () => '/native-api';\n" +
      "/** Join base + path without WHATWG dropping a leading-slash prefix. */\n" +
      "export function joinApiPath(base: string, path: string): string {\n" +
      "\tconst rawPath = path.startsWith('/') ? path : `/${path}`;\n" +
      "\tif (/^https?:\\/\\//i.test(base)) {\n" +
      "\t\tconst url = new URL(base);\n" +
      "\t\tconst prefix = url.pathname.replace(/\\/+$/, '');\n" +
      "\t\tif (prefix && (rawPath === prefix || rawPath.startsWith(`${prefix}/`))) {\n" +
      "\t\t\turl.pathname = rawPath;\n" +
      "\t\t} else {\n" +
      "\t\t\turl.pathname = `${prefix}${rawPath}`;\n" +
      "\t\t}\n" +
      "\t\turl.search = '';\n" +
      "\t\turl.hash = '';\n" +
      "\t\treturn url.pathname;\n" +
      "\t}\n" +
      "\tconst prefix = String(base || '').replace(/\\/+$/, '');\n" +
      "\tif (prefix && (rawPath === prefix || rawPath.startsWith(`${prefix}/`))) return rawPath;\n" +
      "\treturn `${prefix}${rawPath}`;\n" +
      "}\n",
    "client getBaseUrl",
  );
  text = replaceOnce(
    text,
    "export const getUserId = () => localStorage.getItem('username') ?? '';\n",
    "/** Management build: identity is injected by the controlled entry, not localStorage. */\n" +
      "export const getUserId = () => '';\n",
    "client getUserId",
  );
  text = replaceOnce(
    text,
    "\tconst headers: Record<string, string> = { 'X-User-ID': userId ?? getUserId() };\n",
    "\tconst headers: Record<string, string> = {};\n" +
      "\t// Do not send X-User-ID from the browser; the entry injects it.\n" +
      "\tvoid userId;\n" +
      "\tvoid getUserId;\n",
    "client buildHeaders",
  );
  text = replaceOnce(
    text,
    "\tconst url = new URL(path, baseUrl ?? getBaseUrl());\n",
    "\tconst joined = joinApiPath(baseUrl ?? getBaseUrl(), path);\n" +
      "\tconst absolute = /^https?:\\/\\//i.test(joined)\n" +
      "\t\t? joined\n" +
      "\t\t: `${typeof location !== 'undefined' ? location.origin : 'http://127.0.0.1'}${joined.startsWith('/') ? joined : `/${joined}`}`;\n" +
      "\tconst url = new URL(absolute);\n",
    "client url join",
  );
  writeFileSync(path, text);
}

function mergeLocale(hostPath, governancePath) {
  const host = JSON.parse(readFileSync(hostPath, "utf8"));
  const gov = JSON.parse(readFileSync(governancePath, "utf8"));
  if (gov.governance) {
    host.governance = gov.governance;
  } else {
    host.governance = gov;
  }
  writeFileSync(hostPath, `${JSON.stringify(host, null, "\t")}\n`);
}

function main() {
  const lock = JSON.parse(readFileSync(LOCK_PATH, "utf8"));
  const nativeRepo = findNativeRepo(lock);
  console.log(`[governance:prepare] native=${nativeRepo} sha=${lock.native_sha}`);

  assertFileHashes(nativeRepo, lock);

  mkdirSync(WORK_ROOT, { recursive: true });
  if (existsSync(HOST_ROOT)) {
    rmSync(HOST_ROOT, { recursive: true, force: true });
  }
  mkdirSync(HOST_ROOT, { recursive: true });

  const archiveTmp = join(mkdtempSync(join(tmpdir(), "asext-host-")), "web.tar");
  run("git", [
    "-C",
    nativeRepo,
    "archive",
    "-o",
    archiveTmp,
    lock.native_sha,
    lock.web_root,
  ]);

  // Extract only the web_root prefix into HOST_ROOT such that HOST_ROOT/frontend exists
  const extractDir = mkdtempSync(join(tmpdir(), "asext-extract-"));
  run("tar", ["-xf", archiveTmp, "-C", extractDir]);
  const extractedWeb = join(extractDir, lock.web_root);
  if (!existsSync(extractedWeb)) {
    die(`archive missing ${lock.web_root}`);
  }
  // Copy contents of web_root into HOST_ROOT (frontend/, pnpm-lock.yaml, …)
  cpSync(extractedWeb, HOST_ROOT, { recursive: true });
  rmSync(extractDir, { recursive: true, force: true });
  try {
    rmSync(dirname(archiveTmp), { recursive: true, force: true });
  } catch {
    /* ignore */
  }

  const anchorReport = assertAnchors(join(HOST_ROOT, "frontend"), lock);

  // Copy governance module
  const govSrc = join(CONSOLE_ROOT, "src/governance");
  const govDst = join(HOST_ROOT, "frontend/src/governance");
  if (!existsSync(govSrc)) die(`missing governance module at ${govSrc}`);
  cpSync(govSrc, govDst, { recursive: true });

  patchAppTsx(join(HOST_ROOT, "frontend/src/App.tsx"));
  patchSidebar(join(HOST_ROOT, "frontend/src/components/layout/AppSidebar.tsx"));
  patchClient(join(HOST_ROOT, "frontend/src/api/client.ts"));
  mergeLocale(
    join(HOST_ROOT, "frontend/src/i18n/locales/en.json"),
    join(govSrc, "i18n/governance.en.json"),
  );
  mergeLocale(
    join(HOST_ROOT, "frontend/src/i18n/locales/zh.json"),
    join(govSrc, "i18n/governance.zh.json"),
  );

  const patchReport = {
    native_sha: lock.native_sha,
    native_repo: nativeRepo,
    host_root: HOST_ROOT,
    anchors: anchorReport,
    patches: [
      "App.tsx: governance routes + setup bypass",
      "AppSidebar.tsx: ExpertGovernanceNavItem",
      "client.ts: joinApiPath keeps /native-api prefix, no X-User-ID",
      "i18n: merge governance.en/zh",
      "copy src/governance → frontend/src/governance",
    ],
    created_at: new Date().toISOString(),
  };
  writeFileSync(
    join(WORK_ROOT, "patch-report.json"),
    `${JSON.stringify(patchReport, null, 2)}\n`,
  );
  console.log(`[governance:prepare] host ready at ${HOST_ROOT}`);
  console.log(`[governance:prepare] patch-report → ${join(WORK_ROOT, "patch-report.json")}`);
}

main();
