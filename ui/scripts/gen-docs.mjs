// Build-time data for the Developers page, all from the repo itself:
//   - endpoints, request/response types and the AnalyzeResult field table: ui/api/openapi.json (the live API's schema)
//   - MCP tool names and descriptions: typetrace/mcp_server.py
//   - default host/port: typetrace/cli.py (`serve`); package version: pyproject.toml
//   - example request/response: a real recorded analysis (ui/fixtures/hero), evidence images elided
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const ui = resolve(import.meta.dirname, "..");
const root = resolve(ui, "..");
const spec = JSON.parse(readFileSync(resolve(ui, "api/openapi.json"), "utf8"));
const S = spec.components.schemas;

function typeOf(s) {
  if (!s) return "any";
  if (s.$ref) return s.$ref.split("/").pop();
  if (s.anyOf) return s.anyOf.map(typeOf).join(" | ");
  if (s.enum) return s.enum.map((e) => JSON.stringify(e)).join(" | ");
  if (s.type === "array") return s.prefixItems ? `[${s.prefixItems.map(typeOf).join(", ")}]` : `${typeOf(s.items)}[]`;
  if (s.type === "object") return s.additionalProperties ? `Record<string, ${typeOf(s.additionalProperties)}>` : "object";
  return s.type ?? "any";
}

const endpoints = [];
for (const [path, ops] of Object.entries(spec.paths)) {
  for (const [method, op] of Object.entries(ops)) {
    const req = Object.keys(op.requestBody?.content ?? {})[0];
    const okRes = op.responses?.["200"] ?? op.responses?.["202"];
    const ok = okRes?.content;
    const first = ok ? Object.keys(ok)[0] : null;
    endpoints.push({
      method: method.toUpperCase(),
      path,
      purpose: (op.description ?? op.summary ?? "").replace(/\s+/g, " ").trim(),
      requestType: req ?? "—",
      responseType: first ?? "binary / stream",
      requestSchema: req ? (typeOf(op.requestBody.content[req].schema).startsWith("Body_") ? "form fields" : typeOf(op.requestBody.content[req].schema)) : null,
      responseSchema: first && ok[first].schema && Object.keys(ok[first].schema).length ? typeOf(ok[first].schema) : null,
    });
  }
}

const GROUPS = {
  verdict: ["verdict", "best", "text", "ocr", "region", "rendering_profile", "index_families"],
  params: ["size_px", "size_css_range", "tracking_em_range", "dpr", "dpr_guess", "assumed_dpr", "css", "metrics"],
  evidence: ["candidates", "disambiguating_chars", "warnings", "warning_items", "evidence", "timing_ms"],
};
const fields = Object.entries(S.RegionResult.properties).map(([name, s]) => ({
  name,
  type: typeOf(s),
  meaning: s.description ?? "",
  group: Object.entries(GROUPS).find(([, v]) => v.includes(name))?.[0] ?? "verdict",
}));

// MCP tools, parsed from the server source so the names can't drift
const mcpSrc = readFileSync(resolve(root, "typetrace/mcp_server.py"), "utf8");
const tools = [...mcpSrc.matchAll(/@mcp\.tool\(\)\s+def (\w+)\([\s\S]*?\)\s*->[^:]+:\s+"""([^\n"]+)/g)].map((m) => ({ name: m[1], doc: m[2].trim() }));

const cli = readFileSync(resolve(root, "typetrace/cli.py"), "utf8");
const port = /port: Annotated\[int[^\]]*\]\s*=\s*(\d+)/.exec(cli)?.[1] ?? "8765";
const host = /host: Annotated\[str[^\]]*\]\s*=\s*"([^"]+)"/.exec(cli)?.[1] ?? "127.0.0.1";
const version = /^version = "([^"]+)"/m.exec(readFileSync(resolve(root, "pyproject.toml"), "utf8"))?.[1] ?? spec.info.version;

// real example: the recorded hero analysis (request mirrors AnalyzeBody; response is the RegionResult, images elided)
const result = JSON.parse(readFileSync(resolve(ui, "fixtures/hero/region-00/result.json"), "utf8"));
const trim = {
  ...result,
  evidence: Object.fromEntries(Object.keys(result.evidence).map((k) => [k, "…"])),
  candidates: [...result.candidates.slice(0, 1), "…"],
  ocr: "…",
  metrics: "…",
  timing_ms: "…",
  best: { ...result.best, params: { ...result.best.params, axes: "…" } },
};
const example = {
  request: { upload_id: "<id from POST /v1/detect>", dpr: result.dpr, regions: [{ bbox_px: result.region, text: result.text }] },
  response: { id: "<run id>", upload_id: "<id from POST /v1/detect>", regions: [trim] },
};

// per-endpoint examples: curl for the request; a real recorded body where one exists, else a skeleton derived from the schema
const base = `http://${host}:${port}`;
const detect = JSON.parse(readFileSync(resolve(ui, "fixtures/hero/detect.json"), "utf8"));
const detectTrim = { upload_id: "<upload id>", ...detect, lines: [...detect.lines.slice(0, 1).map((l) => ({ ...l, ocr: l.ocr ? { ...l.ocr, chars: "…" } : l.ocr })), "…"] };
function skel(s, d = 0) {
  if (!s) return "…";
  if (s.$ref) { const t = S[s.$ref.split("/").pop()]; return d > 2 ? "…" : skel({ ...t }, d + 1); }
  if (s.anyOf) return skel(s.anyOf.find((x) => x.type !== "null") ?? s.anyOf[0], d);
  if (s.properties) return Object.fromEntries(Object.entries(s.properties).map(([k, v]) => [k, skel(v, d + 1)]));
  if (s.type === "array") return [s.prefixItems ? s.prefixItems.map((x) => skel(x, d + 1)) : skel(s.items, d + 1)].flat().slice(0, 1);
  return s.default !== undefined ? s.default : s.type === "string" ? "…" : s.type === "integer" || s.type === "number" ? 0 : s.type === "boolean" ? false : "…";
}
for (const e of endpoints) {
  const url = base + e.path.replace("{run_id}", "<run id>").replace("{region}", "0").replace("{name}", "overlay.png").replace("{font_id}", "Inter[opsz,wght].ttf");
  if (e.path === "/v1/detect") e.request = `curl -F image=@hero.png ${url}`;
  else if (e.path === "/v1/compare") e.request = `curl -F design=@design.png -F build=@build.png ${url}`;
  else if (e.method === "POST" && e.path === "/v1/analyze") e.request = `curl -X POST ${url} \\\n  -H 'content-type: application/json' \\\n  -d '${JSON.stringify(example.request)}'`;
  else e.request = `curl ${e.method === "POST" ? "-X POST " : ""}${url}`;
  const sch = e.responseSchema && S[e.responseSchema];
  e.response = JSON.stringify(
    e.path === "/v1/analyze" || e.path === "/v1/analyze/{run_id}" ? example.response
    : e.path === "/v1/detect" ? detectTrim
    : e.path === "/v1/health" ? { status: "ok", version, index_families: result.index_families }
    : e.path.endsWith("/cancel") ? { id: "<run id>", status: "cancelling" }
    : sch ? skel(sch) : e.path.endsWith("/trace") ? { event: "stage | candidate | region | done | error | cancelled", data: skel(S.TraceEvent) } : "binary file",
    null, 2);
}

mkdirSync(resolve(ui, "src/generated"), { recursive: true });
writeFileSync(resolve(ui, "src/generated/developers.json"), JSON.stringify({ version, host, port, endpoints, fields, tools, example }, null, 2) + "\n");
console.log(`developers.json: ${endpoints.length} endpoints, ${fields.length} fields, ${tools.length} tools, v${version}, ${host}:${port}`);

// verdict copy inputs (M7.3): thresholds from configs/default.toml, tier precision from the generated gate report
// (docs/reports/verdict-tiers.json, written by scripts/gate_report_m73.py; absent until a gate read exists)
const cfgToml = readFileSync(resolve(root, "configs/default.toml"), "utf8");
const num = (k) => Number(new RegExp(`^${k}\\s*=\\s*([0-9.]+)`, "m").exec(cfgToml.split("[verdict]")[1] ?? "")?.[1]);
let tiers = null;
try {
  tiers = JSON.parse(readFileSync(resolve(root, "docs/reports/verdict-tiers.json"), "utf8"));
} catch {
  tiers = null;
}
writeFileSync(
  resolve(ui, "src/generated/verdict.json"),
  JSON.stringify({ equivalent_delta: num("equivalent_delta"), match_max_d: num("match_max_d"), tiers }, null, 2) + "\n",
);
console.log(`verdict.json: delta ${num("equivalent_delta")}, cap ${num("match_max_d")}, tiers ${tiers ? "yes" : "none yet"}`);
