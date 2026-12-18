import { spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { defineConfig } from "tsdown";

type DevServerState = {
  server?: ChildProcess;
  stopped: Promise<void>;
  exitHookAdded: boolean;
};

// tsdown re-evaluates this file when the config or package.json changes, so the running server is tracked on
// globalThis: a reloaded config must still be able to stop the server the previous one started.
const globalStore = globalThis as typeof globalThis & { __planeLiveDevServer?: DevServerState };
const state = (globalStore.__planeLiveDevServer ??= { stopped: Promise.resolve(), exitHookAdded: false });

// How long a server gets to shut down gracefully before it is killed. On SIGTERM the server waits up to
// SHUTDOWN_TIMEOUT_MS (25 s, src/server.ts) for pending document saves, then disconnects Redis; allow for both.
const STOP_TIMEOUT_MS = 30_000;

// Stop the server started by the previous build. The returned promise settles once it has exited,
// so the next server can bind the same port.
const stopServer = () => {
  const current = state.server;
  state.server = undefined;
  if (current && current.exitCode === null && current.signalCode === null) {
    state.stopped = new Promise((resolve) => {
      const forceKill = setTimeout(() => current.kill("SIGKILL"), STOP_TIMEOUT_MS);
      current.once("exit", () => {
        clearTimeout(forceKill);
        resolve();
      });
    });
    current.kill();
  }
  return state.stopped;
};

// If tsdown itself exits (Ctrl-C), do not leave the server running.
if (!state.exitHookAdded) {
  state.exitHookAdded = true;
  process.once("exit", () => state.server?.kill());
}

export default defineConfig({
  entry: ["src/start.ts"],
  outDir: "dist",
  format: ["esm"],
  dts: false,
  clean: true,
  sourcemap: false,
  exports: true,
  // In watch mode (`pnpm dev`), start the server after every successful build.
  // stdin is ignored on purpose: tsdown reads stdin for its watch shortcuts, and on Windows a child that shares
  // that piped stdin hangs as soon as anything imports `node:process` (https://github.com/nodejs/node/issues/56537).
  onSuccess: async (config, signal) => {
    if (!config.watch) return;
    await stopServer();
    state.server = spawn(process.execPath, ["--env-file=.env", "."], {
      cwd: config.cwd,
      stdio: ["ignore", "inherit", "inherit"],
    });
    signal.addEventListener("abort", () => void stopServer(), { once: true });
  },
});
