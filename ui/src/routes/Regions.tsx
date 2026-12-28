import { useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { RegionsView, draftsFrom, type RegionDraft } from "../components/regions/RegionsView";
import { useSession } from "../state/session";

export function Regions() {
  const nav = useNavigate();
  const { session, set } = useSession();
  const [drafts, setDrafts] = useState<RegionDraft[]>(() => (session.detect ? draftsFrom(session.detect) : []));
  useEffect(() => { if (session.detect) setDrafts(draftsFrom(session.detect)); }, [session.detect]);
  if (!session.detect || !session.imageUrl) return <Navigate to="/upload" replace />;
  const d = session.detect;
  const go = () => {
    const picked = drafts.filter((r) => r.included);
    set({
      body: {
        upload_id: d.upload_id,
        dpr: session.dpr ? Number(session.dpr) : null,
        hinting_prior: session.prior,
        regions: picked.map((r) => ({ bbox_px: r.bbox, text: r.edited && r.text.trim() ? r.text.trim() : null })),
      },
    });
    nav("/analyse");
  };
  return <RegionsView imageUrl={session.imageUrl} detect={d} drafts={drafts} onChange={setDrafts} onAnalyse={go} onBack={() => nav("/upload")} />;
}
