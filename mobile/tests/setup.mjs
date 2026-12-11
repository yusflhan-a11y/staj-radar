import fs from "node:fs";
import module from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

const MOBILE_ROOT = path.resolve(import.meta.dirname, "..");
const SRC_ROOT = path.join(MOBILE_ROOT, "src");

function resolveTsFile(basePath) {
  const candidates = [
    basePath,
    `${basePath}.ts`,
    `${basePath}.tsx`,
    path.join(basePath, "index.ts"),
    path.join(basePath, "index.tsx"),
  ];
  for (const c of candidates) {
    if (fs.existsSync(c) && fs.statSync(c).isFile()) {
      return pathToFileURL(c).href;
    }
  }
  return null;
}

module.registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === "react-native") {
      return {
        shortCircuit: true,
        url: "data:text/javascript,globalThis.__RN_MOCK_PLATFORM__ = globalThis.__RN_MOCK_PLATFORM__ || { OS: 'ios' }; export const Platform = globalThis.__RN_MOCK_PLATFORM__;",
      };
    }
    if (specifier.startsWith("@/")) {
      const target = path.join(SRC_ROOT, specifier.slice(2));
      const resolvedUrl = resolveTsFile(target);
      if (resolvedUrl) {
        return { shortCircuit: true, url: resolvedUrl };
      }
    }
    return nextResolve(specifier, context);
  },
});
