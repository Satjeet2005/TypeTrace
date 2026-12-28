import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAnalysis } from "../api/hooks";
import { FontUrlContext } from "../lib/useFontFace";
import { api } from "../api/client";
import { ResultView } from "../components/result/ResultView";
import { EngineOffline, ErrorDialog, ResultSkeleton } from "../components/system/SystemStates";

export function Result() {
  const { id } = useParams();
  const nav = useNavigate();
  const [sp, setSp] = useSearchParams();
  const q = useAnalysis(id);
  if (q.error instanceof ApiError && q.error.offline) return <EngineOffline />;
  if (q.error) return <ErrorDialog error={q.error} onRetry={() => void q.refetch()} onClose={() => nav("/upload")} />;
  if (!q.data) return <ResultSkeleton />;
  const region = Number(sp.get("r") ?? 0) || 0;
  return (
    <FontUrlContext.Provider value={api.fontUrl}>
      <ResultView
        response={q.data}
        region={region}
        onRegionChange={(i) => setSp({ r: String(i) }, { replace: true })}
        onEditText={() => nav("/upload")}
        backTo={{ to: "/upload", label: "← New image" }}
      />
    </FontUrlContext.Provider>
  );
}
