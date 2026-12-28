import { useParams, useSearchParams } from "react-router-dom";
import { ResultView } from "../components/result/ResultView";
import { fixtureResponse } from "../lib/fixtures";
import { api } from "../api/client";
import { FontUrlContext } from "../lib/useFontFace";

/** Dev-only (`/fixture/:name?r=`): a real engine result from ui/fixtures rendered by the Result screen, for parity captures. */
export function FixtureResult() {
  const { name = "hero" } = useParams();
  const [sp, setSp] = useSearchParams();
  return (
    <FontUrlContext.Provider value={api.fontUrl}>
      <ResultView response={fixtureResponse(name)} region={Number(sp.get("r") ?? 0)} onRegionChange={(i) => setSp({ r: String(i) }, { replace: true })} backTo={{ to: "/upload", label: "← Regions" }} />
    </FontUrlContext.Provider>
  );
}
