import { execFileSync, spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const webRoot = process.cwd();
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), "staj-radar-web-test-"));

try {
  const tscBin = path.join(webRoot, "node_modules", ".bin", "tsc");
  execFileSync(tscBin, ["-p", "tsconfig.test.json", "--outDir", outDir], {
    cwd: webRoot,
    stdio: "inherit",
  });

  const testFile = path.join(outDir, "tests", "web.test.js");
  const res = spawnSync(process.execPath, ["--test", testFile], {
    cwd: webRoot,
    stdio: "inherit",
  });
  process.exitCode = res.status ?? 1;
} finally {
  fs.rmSync(outDir, { recursive: true, force: true });
}
