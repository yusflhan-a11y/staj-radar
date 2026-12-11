import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const ts = require("typescript");

const ROOT = path.resolve(import.meta.dirname, "..");

const errors = [];

function addError(file, msg) {
  errors.push(`${path.relative(ROOT, file)}: ${msg}`);
}

// 1. Validate app.json & required PNG assets
const appJsonPath = path.join(ROOT, "app.json");
const appJson = JSON.parse(fs.readFileSync(appJsonPath, "utf8"));
const expoCfg = appJson.expo || {};
const assetRefs = [
  ["expo.icon", expoCfg.icon],
  ["expo.splash.image", expoCfg.splash?.image],
  ["expo.android.adaptiveIcon.foregroundImage", expoCfg.android?.adaptiveIcon?.foregroundImage],
  ["expo.web.favicon", expoCfg.web?.favicon],
];

const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
for (const [label, relPath] of assetRefs) {
  if (!relPath || typeof relPath !== "string") {
    addError(appJsonPath, `Missing asset reference for ${label}`);
    continue;
  }
  const absAsset = path.resolve(ROOT, relPath);
  if (!fs.existsSync(absAsset)) {
    addError(appJsonPath, `Asset file does not exist for ${label}: ${relPath}`);
    continue;
  }
  const header = fs.readFileSync(absAsset).subarray(0, 8);
  if (!header.equals(PNG_SIG)) {
    addError(appJsonPath, `Asset is not a valid PNG for ${label}: ${relPath}`);
  }
}

// 2. Validate package.json peer requirements for expo-router
const pkgPath = path.join(ROOT, "package.json");
const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
for (const requiredDep of ["expo-constants", "expo-linking"]) {
  if (!pkg.dependencies?.[requiredDep]) {
    addError(pkgPath, `Missing required expo-router peer dependency: ${requiredDep}`);
  }
}

// 3. TypeScript strict lint diagnostics (unused locals/params, implicit returns, switch fallthrough)
const configPath = ts.findConfigFile(ROOT, ts.sys.fileExists, "tsconfig.json");
if (!configPath) {
  addError(ROOT, "tsconfig.json not found");
} else {
  const configFile = ts.readConfigFile(configPath, ts.sys.readFile);
  if (configFile.error) {
    errors.push(ts.flattenDiagnosticMessageText(configFile.error.messageText, "\n"));
  } else {
    const parsed = ts.parseJsonConfigFileContent(configFile.config, ts.sys, ROOT);
    const program = ts.createProgram({
      rootNames: parsed.fileNames,
      options: {
        ...parsed.options,
        noEmit: true,
        noUnusedLocals: true,
        noUnusedParameters: true,
        noImplicitReturns: true,
        noFallthroughCasesInSwitch: true,
      },
    });
    const diagnostics = ts.getPreEmitDiagnostics(program);
    for (const d of diagnostics) {
      const msg = ts.flattenDiagnosticMessageText(d.messageText, "\n");
      if (d.file && typeof d.start === "number") {
        const { line, character } = d.file.getLineAndCharacterOfPosition(d.start);
        errors.push(
          `${path.relative(ROOT, d.file.fileName)}:${line + 1}:${character + 1}: TS${d.code} ${msg}`
        );
      } else {
        errors.push(`TS${d.code} ${msg}`);
      }
    }
  }
}

// 4. AST hygiene checks across app/, src/, tests/
function collectTsFiles(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      collectTsFiles(full, out);
    } else if (entry.isFile() && /\.(ts|tsx)$/.test(entry.name)) {
      out.push(full);
    }
  }
  return out;
}

const sourceFiles = [
  ...collectTsFiles(path.join(ROOT, "app")),
  ...collectTsFiles(path.join(ROOT, "src")),
  ...collectTsFiles(path.join(ROOT, "tests")),
];

for (const file of sourceFiles) {
  const text = fs.readFileSync(file, "utf8");
  const isAppOrSrc =
    file.startsWith(path.join(ROOT, "app") + path.sep) ||
    file.startsWith(path.join(ROOT, "src") + path.sep);
  const sf = ts.createSourceFile(
    file,
    text,
    ts.ScriptTarget.Latest,
    true,
    file.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS
  );

  function visit(node) {
    if (ts.isDebuggerStatement(node)) {
      const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
      addError(file, `line ${line + 1}: unexpected 'debugger' statement`);
    }
    if (ts.isCallExpression(node)) {
      const exprText = node.expression.getText(sf);
      if (exprText === "eval") {
        const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
        addError(file, `line ${line + 1}: unsafe eval() call`);
      }
      if (isAppOrSrc && (exprText === "console.log" || exprText === "console.debug")) {
        const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
        addError(file, `line ${line + 1}: avoid ${exprText} in app/src code`);
      }
      if (isAppOrSrc && exprText === "Linking.openURL" && !text.includes("isSafeHttpUrl")) {
        const { line } = sf.getLineAndCharacterOfPosition(node.getStart(sf));
        addError(file, `line ${line + 1}: Linking.openURL must be guarded with isSafeHttpUrl`);
      }
    }
    ts.forEachChild(node, visit);
  }
  visit(sf);
}

if (errors.length > 0) {
  console.error(`Mobile lint failed with ${errors.length} issue(s):`);
  for (const err of errors) {
    console.error(`  - ${err}`);
  }
  process.exit(1);
}

console.log(`Mobile lint passed (${sourceFiles.length} TypeScript files + assets/config verified).`);
