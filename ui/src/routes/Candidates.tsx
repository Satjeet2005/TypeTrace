import { useMemo } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError, api } from "../api/client";
import { useAnalysis } from "../api/hooks";
import { SetCompare } from "../components/candidates/SetCompare";
import { CandidateCompare } from "../components/candidates/CandidateCompare";
import { useToast } from "../components/chrome/Toast";
import { EngineOffline, ErrorDialog, ResultSkeleton } from "../components/system/SystemStates";
import { displayName, snapWeight } from "../lib/format";
import { fixtureResponse } from "../lib/fixtures";
import { FontUrlContext } from "../lib/useFontFace";
import { useSession } from "../state/session";

/**
 * `/compare-candidates/:id?r=<region>&rank=<n>`: Screen 5 for an analysis. Without an id it shows the
 * landing's real hero analysis (the "Proof sheet" footer link), so the page is reachable without an upload.
 */
export function Candidates() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const [sp, setSp] = useSearchParams();
  const { session, set } = useSession();
  const q = useAnalysis(id);
  const sample = useMemo(() => fixtureResponse("hero"), []);
  if (id && q.error instanceof ApiError && q.error.offline) return <EngineOffline />;
  if (id && q.error) return <ErrorDialog error={q.error} onRetry={() => void q.refetch()} onClose={() => nav("/upload")} />;
  const response = id ? q.data : sample;
  if (!response) return <ResultSkeleton />;
  const region = Math.min(Number(sp.get("r") ?? 0) || 0, response.regions.length - 1);
  const rank = Math.max(1, Number(sp.get("rank") ?? 1) || 1);
  const r = response.regions[region];
  if (!r) return null;
  const key = `${response.id}:${region}`;
  const back = id ? `/result/${id}?r=${region}` : "/";
  const isSet = r.verdict === "equivalent_set" && (r.best?.member_font_ids.length ?? 0) > 1;
  if (isSet) return <FontUrlContext.Provider value={api.fontUrl}><SetCompare result={r} backTo={back} /></FontUrlContext.Provider>;
  return (
    <FontUrlContext.Provider value={api.fontUrl}>
      <CandidateCompare
        result={r}
        rank={rank}
        onRank={(n) => setSp({ r: String(region), rank: String(n) }, { replace: true })}
        backTo={back}
        picked={session.picks[key]}
        onDecide={(c, kind) => {
          const name = displayName(c);
          const w = snapWeight(c.params.weight ?? r.css[0]?.font_weight ?? 400);
          const picks = { ...session.picks };
          if (kind === "keep") delete picks[key];
          else picks[key] = c.font_id;
          set({ picks });
          toast(kind === "keep" ? `Kept ${name} ${w} as the match` : `Switched to ${name} ${w} (user-selected)`);
          nav(back);
        }}
      />
    </FontUrlContext.Provider>
  );
}
