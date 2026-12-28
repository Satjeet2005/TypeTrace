import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../../api/client";
import data from "../../generated/developers.json";
import { useToast } from "../chrome/Toast";
import { WorkspaceHeader } from "../chrome/WorkspaceHeader";

/**
 * Developers (docs/ui/developers.html). The endpoint table, examples, MCP tools and the field table are
 * generated at build time from the real OpenAPI schema / MCP source / CLI (`npm run gen:docs`); the engine
 * version and family count are read live from /v1/health when the engine is running.
 */
const CODE = "font-mono-tab m-0 select-text overflow-x-auto p-4 text-[12px] leading-[1.65]";
const BOX = "overflow-hidden rounded-[6px] border border-hairline bg-panel";
const HEAD = "flex items-center justify-between gap-3 border-b border-hairline bg-white px-3.5 py-2";

const Syn = ({ c, children }: { c: "prop" | "str" | "punct" | "comment"; children: ReactNode }) => <span style={{ color: `var(--color-syn-${c})` }}>{children}</span>;

/** JSON with the design's syntax colours: keys blue, strings green, punctuation grey. */
function Json({ text }: { text: string }) {
  const parts = text.split(/("(?:[^"\\]|\\.)*"\s*:?)/g);
  return <>{parts.map((p, i) => (i % 2 === 0 ? <Syn key={i} c="punct">{p}</Syn> : p.endsWith(":") ? <Syn key={i} c="prop">{p}</Syn> : <Syn key={i} c="str">{p}</Syn>))}</>;
}

const Card = ({ title, copy, children, onCopy, tone = "text-ink-3" }: { title: ReactNode; copy?: string; children: ReactNode; onCopy: (t: string) => void; tone?: string }) => (
  <div className={`${BOX} flex flex-col`}>
    <div className={HEAD}>
      <span className={`font-mono-tab text-[10.5px] uppercase tracking-[0.08em] ${tone}`}>{title}</span>
      {copy != null && <button type="button" onClick={() => onCopy(copy)} className="font-mono-tab text-[11px] font-medium text-cobalt transition-colors hover:text-ink">Copy</button>}
    </div>
    <pre className={`${CODE} max-h-[380px] flex-1 overflow-y-auto`}><code>{children}</code></pre>
  </div>
);

const GROUPS = [["all", "All fields"], ["verdict", "Verdict & best"], ["params", "Parameters"], ["evidence", "Candidates & warnings"]] as const;
const SECTIONS = [["cli", "CLI"], ["rest-api", "REST API"], ["mcp", "MCP Server"], ["schema", "Result Schema"]] as const;

export function DevelopersView() {
  const toast = useToast();
  const [pm, setPm] = useState<"uv" | "pip">("uv");
  const [ep, setEp] = useState(0);
  const [group, setGroup] = useState<(typeof GROUPS)[number][0]>("all");
  const [live, setLive] = useState<{ version: string; index_families: number } | null>(null);
  useEffect(() => { api.health().then(setLive, () => setLive(null)); }, []);
  const copy = (t: string) => { void navigator.clipboard?.writeText(t); toast("Copied"); };

  const origin = `${data.host}:${data.port}`;
  const install = pm === "uv" ? "git clone <repository-url> typetrace && cd typetrace\nuv sync --extra api" : "git clone <repository-url> typetrace && cd typetrace\npip install -e \".[api]\"";
  const run = pm === "uv" ? "uv run typetrace" : "typetrace";
  const analyze = `${run} analyze hero.png --dpr 2`;
  const serve = `${run} serve`;
  const mcpAdd = `claude mcp add typetrace -- uv run --directory /path/to/typetrace typetrace mcp`;
  const cursor = JSON.stringify({ mcpServers: { typetrace: { command: "uv", args: ["run", "--directory", "/path/to/typetrace", "typetrace", "mcp"] } } }, null, 2);
  const e = data.endpoints[ep]!;
  const fields = useMemo(() => data.fields.filter((f) => group === "all" || f.group === group), [group]);
  const count = (g: string) => (g === "all" ? data.fields.length : data.fields.filter((f) => f.group === g).length);

  return (
    <div className="flex min-h-screen w-full flex-col bg-white text-ink" data-testid="developers">
      <div className="sticky top-0 z-30">
        <WorkspaceHeader stamp="DEVELOPERS / CLI · REST · MCP" />
      </div>
      <nav aria-label="Documentation sections" className="sticky top-12 z-20 w-full border-b border-hairline bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 overflow-x-auto px-5">
          <div className="flex items-center gap-6">
            {SECTIONS.map(([id, label], i) => (
              <a key={id} href={`#${id}`} className="hairline-tab"><span className={`font-mono-tab mr-1.5 text-[10px] ${i === 0 ? "text-cobalt" : "text-ink-3"}`}>{String(i + 1).padStart(2, "0")}</span>{label}</a>
            ))}
          </div>
          <span className="font-mono-tab hidden shrink-0 text-[10.5px] text-ink-3 md:inline" data-testid="engine-line">ENGINE V{live?.version ?? data.version} / {origin}</span>
        </div>
      </nav>

      <main className="mx-auto w-full max-w-6xl flex-1 space-y-16 px-5 py-10 sm:py-12">
        <section id="cli" className="scroll-mt-28">
          <div className="grid grid-cols-1 items-start gap-10 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <div className="font-mono-tab text-[10.5px] uppercase tracking-[0.08em] text-ink-3">01 / COMMAND LINE INTERFACE</div>
              <h1 className="mt-2 font-semibold text-ink" style={{ fontSize: "clamp(32px, 4vw, 44px)", lineHeight: 1.04, letterSpacing: "-0.03em" }}>
                Install and <em className="font-editorial text-[1.16em] font-normal italic">integrate</em> the optical solver.
              </h1>
              <p className="mt-3 text-[14.5px] leading-[1.55] text-ink-2">Run TypeTrace locally from your terminal, call the HTTP engine from scripts and CI, or expose font forensics to Claude Code and Cursor over MCP.</p>
              <div className="font-mono-tab mt-6 divide-y divide-subtle border-y border-hairline text-[11.5px]">
                {([["RUNTIME", "Local CPU · screenshots stay on this machine"], ["INDEX", live ? `${live.index_families} open-licence Latin families` : "open-licence Latin families (start the engine to count)"], ["DEFAULT PORT", `http://${origin}`]] as const).map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between gap-3 py-2"><span className="text-ink-3">{k}</span><span className="text-right text-ink">{v}</span></div>
                ))}
              </div>
            </div>
            <div className="space-y-4 lg:col-span-7">
              <div className={BOX}>
                <div className="flex items-center justify-between gap-3 border-b border-hairline bg-white px-3.5">
                  <div className="flex items-center gap-5" role="tablist" aria-label="Package manager">
                    {([["uv", "uv"], ["pip", "pip"]] as const).map(([k, l]) => (
                      <button key={k} type="button" role="tab" aria-selected={pm === k} onClick={() => setPm(k)} className={`hairline-tab ${pm === k ? "is-active" : ""}`}>{l}</button>
                    ))}
                  </div>
                  <button type="button" data-testid="copy-install" onClick={() => copy(install)} className="pill-glossy rounded-full px-3.5 py-1 text-[11.5px] font-semibold tracking-[-0.01em]">Copy</button>
                </div>
                <pre className={CODE}><code data-testid="install-code">{install.split("\n").map((l, i) => <Fragment key={i}>{i > 0 && "\n"}<Syn c="punct">$ </Syn>{l}</Fragment>)}{"\n"}<Syn c="comment">{"# CPU torch is installed separately: see the README"}</Syn></code></pre>
              </div>
              <div className={BOX}>
                <div className={HEAD}>
                  <span className="font-mono-tab text-[10.5px] uppercase tracking-[0.08em] text-ink-3">EXAMPLE RUN / ANALYZE + SERVE</span>
                  <button type="button" onClick={() => copy(`${analyze}\n${serve}`)} className="font-mono-tab text-[11px] font-medium text-cobalt transition-colors hover:text-ink">Copy</button>
                </div>
                <pre className={CODE}><code><Syn c="punct">$ </Syn><Syn c="prop">{analyze.split(" ")[0]}</Syn>{analyze.slice(analyze.indexOf(" "))}{"\n"}<Syn c="comment"># prints the result as JSON (the same model the API returns)</Syn>{"\n\n"}<Syn c="comment">{`# Start the local HTTP engine on :${data.port}`}</Syn>{"\n"}<Syn c="punct">$ </Syn><Syn c="prop">{serve.split(" ")[0]}</Syn>{serve.slice(serve.indexOf(" "))}</code></pre>
              </div>
            </div>
          </div>
        </section>

        <section id="rest-api" className="scroll-mt-28 border-t border-hairline pt-2">
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3 pt-6">
            <div>
              <span className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">02 / REST API</span>
              <h2 className="mt-0.5 text-[22px] font-semibold tracking-[-0.025em]">Local HTTP <em className="font-editorial text-[1.16em] font-normal italic">endpoints</em></h2>
            </div>
            <span className="font-mono-tab text-[11px] text-ink-3">Click any endpoint row to inspect its request &amp; response</span>
          </div>
          <div className="overflow-x-auto border-y border-hairline">
            <table className="w-full min-w-[640px] border-collapse text-left" data-testid="endpoints">
              <thead><tr className="font-mono-tab border-b border-hairline bg-panel text-[10px] uppercase tracking-[0.08em] text-ink-3">
                <th className="w-[92px] py-2.5 pl-3 pr-4 font-medium">Method</th><th className="w-[250px] px-4 py-2.5 font-medium">Endpoint</th><th className="px-4 py-2.5 font-medium">Purpose</th><th className="py-2.5 pl-4 pr-3 text-right font-medium">Content-Type</th>
              </tr></thead>
              <tbody className="divide-y divide-hairline text-[13px]">
                {data.endpoints.map((x, i) => (
                  <tr key={x.method + x.path} data-testid="endpoint-row" aria-selected={i === ep} onClick={() => setEp(i)} className={`cursor-pointer transition-colors ${i === ep ? "bg-[#F5F9FF]" : "bg-white hover:bg-panel"}`}>
                    <td className="py-3 pl-3 pr-4"><span className={`font-mono-tab inline-flex items-center justify-center rounded-[2px] border bg-white px-1.5 py-0.5 text-[10px] font-semibold ${x.method === "POST" ? "border-cobalt/35 text-cobalt" : "border-[#0E9F6E]/35 text-[#0E9F6E]"}`}>{x.method}</span></td>
                    <td className={`font-mono-tab px-4 py-3 text-[12.5px] text-ink ${i === ep ? "font-semibold" : ""}`}>{x.path}</td>
                    <td className="px-4 py-3 text-ink-2">{x.purpose}</td>
                    <td className="font-mono-tab py-3 pl-4 pr-3 text-right text-[11px] text-ink-3">{x.responseType}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card title={`REQUEST / ${e.method} ${e.path.toUpperCase()}`} copy={e.request} onCopy={copy}><span data-testid="req-code">{e.request}</span></Card>
            <Card title={`RESPONSE / ${e.responseType}`} copy={e.response} onCopy={copy} tone="text-[#0E9F6E]"><span data-testid="res-code">{e.response.startsWith("{") ? <Json text={e.response} /> : e.response}</span></Card>
          </div>
        </section>

        <section id="mcp" className="scroll-mt-28 border-t border-hairline pt-2">
          <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3 pt-6">
            <div>
              <span className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">03 / MODEL CONTEXT PROTOCOL</span>
              <h2 className="mt-0.5 text-[22px] font-semibold tracking-[-0.025em]">MCP setup for <em className="font-editorial text-[1.16em] font-normal italic">agents</em></h2>
            </div>
            <span className="font-mono-tab text-[11px] text-ink-2" data-testid="mcp-tools">Tools: {data.tools.map((t, i) => <Fragment key={t.name}>{i > 0 && " · "}<span className="text-ink" title={t.doc}>{t.name}</span></Fragment>)}</span>
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className={`${BOX} flex flex-col`}>
              <div className={HEAD}>
                <div className="flex items-center gap-2"><span className="font-mono-tab rounded-[2px] border border-strong px-1 py-0.5 text-[9.5px] font-semibold">01</span><span className="text-[13px] font-semibold">Claude Code</span><span className="font-mono-tab text-[10.5px] text-ink-3">CLI</span></div>
                <button type="button" onClick={() => copy(mcpAdd)} className="font-mono-tab text-[11px] font-medium text-cobalt transition-colors hover:text-ink">Copy</button>
              </div>
              <pre className={`${CODE} flex-1`}><code><Syn c="comment"># Register the server (stdio) with Claude Code</Syn>{"\n"}<Syn c="punct">$ </Syn><Syn c="prop">claude</Syn>{" mcp add typetrace -- uv run --directory /path/to/typetrace typetrace mcp\n\n"}<Syn c="comment"># Verify the tools are registered</Syn>{"\n"}<Syn c="punct">$ </Syn><Syn c="prop">claude</Syn> mcp list</code></pre>
            </div>
            <div className={`${BOX} flex flex-col`}>
              <div className={HEAD}>
                <div className="flex items-center gap-2"><span className="font-mono-tab rounded-[2px] border border-strong px-1 py-0.5 text-[9.5px] font-semibold">02</span><span className="text-[13px] font-semibold">Cursor</span><span className="font-mono-tab text-[10.5px] text-ink-3">.cursor/mcp.json</span></div>
                <button type="button" onClick={() => copy(cursor)} className="font-mono-tab text-[11px] font-medium text-cobalt transition-colors hover:text-ink">Copy</button>
              </div>
              <pre className={`${CODE} flex-1`}><code><Json text={cursor} /></code></pre>
            </div>
          </div>
        </section>

        <section id="schema" className="scroll-mt-28 border-t border-hairline pt-2">
          <div className="flex flex-wrap items-end justify-between gap-4 border-b border-hairline pt-6">
            <div className="pb-3">
              <span className="font-mono-tab text-[10px] uppercase tracking-[0.08em] text-ink-3">04 / RESULT JSON SCHEMA</span>
              <h2 className="mt-0.5 text-[22px] font-semibold tracking-[-0.025em]"><span className="font-mono-tab text-[19px] font-semibold">RegionResult</span> field reference</h2>
            </div>
            <div className="flex items-center gap-5 overflow-x-auto" role="tablist" aria-label="Filter schema fields">
              {GROUPS.map(([k, l]) => <button key={k} type="button" role="tab" aria-selected={group === k} onClick={() => setGroup(k)} className={`hairline-tab whitespace-nowrap ${group === k ? "is-active" : ""}`}>{l} ({count(k)})</button>)}
            </div>
          </div>
          <div className="overflow-x-auto border-b border-hairline">
            <table className="w-full min-w-[680px] border-collapse text-left" data-testid="schema">
              <thead><tr className="font-mono-tab border-b border-hairline bg-panel text-[10px] uppercase tracking-[0.08em] text-ink-3">
                <th className="w-[240px] py-2.5 pl-3 pr-4 font-medium">Field</th><th className="w-[300px] px-4 py-2.5 font-medium">Type</th><th className="py-2.5 pl-4 pr-3 font-medium">Meaning</th>
              </tr></thead>
              <tbody className="divide-y divide-hairline text-[13px]">
                {fields.map((f) => (
                  <tr key={f.name} data-testid="schema-row">
                    <td className="font-mono-tab py-2.5 pl-3 pr-4 text-[12.5px] font-semibold text-ink">{f.name}</td>
                    <td className="font-mono-tab px-4 py-2.5 text-[11.5px] text-cobalt">{f.type}</td>
                    <td className="py-2.5 pl-4 pr-3 text-ink-2">{f.meaning}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  );
}
