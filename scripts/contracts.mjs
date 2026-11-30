import { spawnSync } from "node:child_process";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import openapiTS, { astToString } from "openapi-typescript";

const root = fileURLToPath(new URL("../", import.meta.url));
const result = spawnSync(path.join(root, ".venv/bin/python"), ["scripts/export_openapi.py"], { cwd: root, encoding: "utf8" });
if (result.error) throw result.error;
if (result.status !== 0) throw new Error(result.stderr || "No se pudo exportar OpenAPI.");
const schema = JSON.parse(result.stdout);
const generated = astToString(await openapiTS(schema));
const files = new Map([
  ["contracts/openapi.json", JSON.stringify(schema, null, 2) + "\n"],
  ["frontend/types/api.generated.ts", generated],
]);
for (const [relative, expected] of files) {
  const destination = path.join(root, relative);
  if (process.argv.includes("--check")) {
    const actual = await readFile(destination, "utf8").catch(() => null);
    if (actual !== expected) throw new Error(`${relative} no está sincronizado. Ejecuta npm run contracts:generate.`);
  } else {
    await mkdir(path.dirname(destination), { recursive: true });
    await writeFile(destination, expected);
  }
}
console.log(process.argv.includes("--check") ? "Contratos sincronizados." : "OpenAPI y tipos TypeScript generados.");
