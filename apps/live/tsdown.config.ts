import { spawn } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { defineConfig } from "tsdown";

let server: ChildProcess | undefined;
let serverStopped: Promise<void> = Promise.resolve();

// Stop the server started by the previous build. The returned promise settles once it has exited,
// so the next server can bind the same port.
const stopServer = () => {
  const current = server;
  server = undefined;
  if (current && current.exitCode === null && current.signalCode === null) {
    serverStopped = new Promise((resolve) => current.once("exit", () => resolve()));
    current.kill();
  }
  return serverStopped;
};

// If tsdown itself exits (Ctrl-C), do not leave the server running.
process.once("exit", () => server?.kill());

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
    server = spawn(process.execPath, ["--env-file=.env", "."], {
      cwd: config.cwd,
      stdio: ["ignore", "inherit", "inherit"],
    });
    signal.addEventListener("abort", () => void stopServer(), { once: true });
  },
});
