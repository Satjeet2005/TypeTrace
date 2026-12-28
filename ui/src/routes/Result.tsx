import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAnalysis } from "../api/hooks";
import { FontUrlContext } from "../lib/useFontFace";
import { api } from "../api/client";
import { useQueryClient } from "@tanstack/react-query";
import { useSession } from "../state/session";
import { ResultView } from "../components/result/ResultView";
import { SystemFrame, EngineOffline, ErrorDialog, ResultSkeleton } from "../components/system/SystemStates";

export function Result() {
  const { id } = useParams();
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const q = useAnalysis(id);
  const qc = useQueryClient();
  const { session } = useSession();
  if (q.error instanceof ApiError && q.error.offline) return <SystemFrame stamp="× ENGINE OFFLINE"><EngineOffline /></SystemFrame>;
  if (q.error) return <SystemFrame stamp="§ REQUEST FAILED"><ResultSkeleton /><ErrorDialog error={q.error} onRetry={() => void q.refetch()} onClose={() => nav("/upload")} /></SystemFrame>;
  if (!q.data) return <SystemFrame stamp="RESULT / LOADING —"><ResultSkeleton /></SystemFrame>;
  const region = Number(sp.get("r") ?? 0) || 0;
  return (
    <FontUrlContext.Provider value={api.fontUrl}>
      <ResultView
        response={q.data}
        region={region}
        onRegionChange={(i) => setSp({ r: String(i) }, { replace: true })}
        onEditText={() => nav("/upload")}
        onCompare={(i, rank) => nav(`/compare-candidates/${q.data.id}?r=${i}&rank=${rank}`)}
        picks={Object.fromEntries(q.data.regions.flatMap((_, i) => (session.picks[`${q.data.id}:${i}`] ? [[i, session.picks[`${q.data.id}:${i}`]!]] : [])))}
        onRefit={async (dpr) => {
          const res = await api.analyze({
            upload_id: q.data.upload_id,
            dpr,
            hinting_prior: "auto",
            regions: q.data.regions.map((r) => ({ bbox_px: r.region, text: r.ocr?.source === "user" ? r.text : null })),
          });
          qc.setQueryData(["analysis", res.id], res);
          nav(`/result/${res.id}?r=${region}`, { replace: true });
        }}
        backTo={{ to: "/upload", label: "← New image" }}
      />
    </FontUrlContext.Provider>
  );
}
