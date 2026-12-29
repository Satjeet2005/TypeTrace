// Aliases of the generated OpenAPI types (src/api/schema.d.ts, `npm run gen:api`).
// The engine's models.py is the contract: nothing here is hand-written data.
import type { components } from "./schema";

type S = components["schemas"];
export type RegionResult = S["RegionResult"];
export type Candidate = S["Candidate"];
export type BBox = S["BBox"];
export type Evidence = S["Evidence"];
export type CssResult = S["CssResult"];
export type WarningItem = S["WarningItem"];
export type OcrLine = S["OcrLine"];
export type OcrChar = S["OcrChar"];
export type LineMetrics = S["LineMetrics"];
export type GlyphBox = S["GlyphBox"];
export type GlyphError = S["GlyphError"];
export type DetectResponse = S["DetectResponse"];
export type DetectedLine = S["DetectedLine"];
export type AnalyzeBody = S["AnalyzeBody"];
export type AnalyzeResponse = S["AnalyzeResponse"];
export type CompareResponse = S["CompareResponse"];
export type TraceEvent = S["TraceEvent"];
export type ErrorBody = S["ErrorBody"];
export type Verdict = RegionResult["verdict"];
export type WarningCode = WarningItem["code"];
export type ComparePair = S["ComparePair"];
export type Fix = S["Fix"];
export type CompareStatus = S["ComparePair"]["status"];
