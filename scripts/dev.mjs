import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = fileURLToPath(new URL("../", import.meta.url));
const python = path.join(root, ".venv/bin/python");
if (!existsSync(python)) {
  console.error("Falta .venv/. Sigue la preparación del README antes de arrancar.");
  process.exit(1);
}

const environment = { ...process.env, NEXT_TELEMETRY_DISABLED: "1" };
const children = [
  spawn(python, ["-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000", "--workers", "1"], { cwd: root, env: environment, stdio: "inherit" }),
  spawn("npm", ["run", "dev:frontend"], { cwd: root, env: environment, stdio: "inherit", detached: true }),
];

let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  process.exitCode = code;
  for (const [index, child] of children.entries()) {
    if (!child.pid) continue;
    try {
      if (index === 1) process.kill(-child.pid, "SIGTERM");
      else child.kill("SIGTERM");
    } catch (error) {
      if (error.code !== "ESRCH") console.error(error.message);
    }
  }
}
for (const child of children) {
  child.on("error", (error) => { console.error(error.message); stop(1); });
  child.on("exit", (code, signal) => { if (!stopping) stop(code ?? (signal ? 1 : 0)); });
}
process.on("SIGINT", () => stop());
process.on("SIGTERM", () => stop());
