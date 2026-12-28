import type { AnalyzeBody, AnalyzeResponse, CompareResponse, DetectResponse, ErrorBody } from "./types";

/** An API failure. ``errorId`` is the server's id to quote in bug reports. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public errorId: string | null,
    /** `METHOD /path` of the failed request, when known. */
    public endpoint: string | null = null,
  ) {
    super(message);
  }
  /** The engine is not reachable at all (server not running). */
  get offline(): boolean {
    return this.status === 0;
  }
}

async function parse<T>(res: Response, endpoint: string | null = null): Promise<T> {
  if (res.ok) return (await res.json()) as T;
  let body: Partial<ErrorBody> = {};
  try {
    body = (await res.json()) as ErrorBody;
  } catch {
    /* not JSON */
  }
  throw new ApiError(res.status, body.code ?? "http_error", body.message ?? res.statusText, body.error_id ?? null, endpoint);
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw new ApiError(0, "offline", "TypeTrace engine isn't running.", null);
  }
  return parse<T>(res, `${init?.method ?? "GET"} ${url.split("?")[0]}`);
}

export const api = {
  health: () => request<{ status: string; version: string; index_families: number }>("/v1/health"),
  /**
   * ``onProgress`` (0..1) reports the real upload progress (XHR; fetch cannot); the call resolves when
   * the engine has answered, so the caller shows "detecting" once progress reaches 1.
   */
  detect: (file: Blob, name = "screenshot", onProgress?: (fraction: number) => void) => {
    const form = new FormData();
    form.append("image", file, name);
    if (!onProgress) return request<DetectResponse>("/v1/detect", { method: "POST", body: form });
    return new Promise<DetectResponse>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/v1/detect");
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.upload.onload = () => onProgress(1); // small bodies may finish without a progress event
      xhr.onerror = () => reject(new ApiError(0, "offline", "TypeTrace engine isn't running.", null));
      xhr.onload = () => {
        const res = new Response(xhr.responseText, { status: xhr.status, statusText: xhr.statusText });
        parse<DetectResponse>(res, "POST /v1/detect").then(resolve, reject);
      };
      xhr.send(form);
    });
  },
  analyze: (body: AnalyzeBody) =>
    request<AnalyzeResponse>("/v1/analyze", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    }),
  /** Start without waiting (202 + id); follow progress with ``traceUrl``. */
  analyzeStart: (body: AnalyzeBody) =>
    request<{ id: string }>("/v1/analyze?wait=false", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    }),
  cancel: (id: string) => request<{ id: string; status: string }>(`/v1/analyze/${id}/cancel`, { method: "POST" }),
  compare: (design: Blob, build: Blob, dprDesign?: number, dprBuild?: number) => {
    const form = new FormData();
    form.append("design", design, "design");
    form.append("build", build, "build");
    if (dprDesign) form.append("dpr_design", String(dprDesign));
    if (dprBuild) form.append("dpr_build", String(dprBuild));
    return request<CompareResponse>("/v1/compare", { method: "POST", body: form });
  },
  traceUrl: (id: string) => `/v1/analyze/${id}/trace`,
  analysis: (id: string) => request<AnalyzeResponse>(`/v1/analyze/${id}`),
  fontUrl: (fontId: string) => `/v1/fonts/${encodeURIComponent(fontId)}/file`,
};
