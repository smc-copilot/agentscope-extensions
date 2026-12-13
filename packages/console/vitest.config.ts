import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

/**
 * The governance module is compiled inside the composed native host, where
 * `@/*` resolves to the host's `src/`. Tests run outside that host, so the
 * alias points at the native frontend checkout when one is available —
 * override with `AS_NATIVE_FRONTEND_SRC` for a non-default layout.
 *
 * Unit tests under `src/governance/__tests__` deliberately import only the
 * host-free modules (`api/`, `lib/`), so they pass without a native checkout.
 */
const nativeSrc =
  process.env.AS_NATIVE_FRONTEND_SRC ??
  fileURLToPath(
    new URL("../../../agentscope/examples/web_ui/frontend/src", import.meta.url),
  );

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": nativeSrc },
  },
  test: {
    environment: "jsdom",
    globals: true,
    include: ["src/governance/**/*.test.{ts,tsx}"],
  },
});
