import { Navigate, Route, Routes } from "react-router-dom";
import { Analyse } from "./routes/Analyse";
import { FixtureRegions, FixtureResult } from "./routes/FixtureResult";
import { Candidates } from "./routes/Candidates";
import { Compare } from "./routes/Compare";
import { Regions } from "./routes/Regions";
import { Landing } from "./routes/Landing";
import { Result } from "./routes/Result";
import { BackgroundJob } from "./components/system/BackgroundJob";
import { Benchmark } from "./routes/Benchmark";
import { Developers } from "./routes/Developers";
import { Upload } from "./routes/Upload";
import { FixtureGallery } from "./routes/FixtureGallery";
import { FIXTURE_MODE } from "./fixtureMode";

export function App() {
  return (
    <div className="h-screen w-screen">
      <BackgroundJob />
      <Routes>
        {/* the landing page scrolls the window (sticky stage), so it sits outside the fixed-height shell */}
        <Route path="/" element={<div className="h-auto w-full"><Landing /></div>} />
        <Route path="/upload" element={<div className="h-auto w-full">{FIXTURE_MODE ? <FixtureGallery /> : <Upload />}</div>} />
        {(import.meta.env.DEV || FIXTURE_MODE) && <Route path="/fixture/:name" element={<FixtureResult />} />}
        {import.meta.env.DEV && <Route path="/fixture-regions/:name" element={<FixtureRegions />} />}
        <Route path="/developers" element={<div className="h-auto w-full"><Developers /></div>} />
        <Route path="/benchmark" element={<div className="h-auto w-full"><Benchmark /></div>} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/compare-candidates" element={<div className="h-auto w-full"><Candidates /></div>} />
        <Route path="/compare-candidates/:id" element={<div className="h-auto w-full"><Candidates /></div>} />
        <Route path="/regions" element={<Regions />} />
        <Route path="/analyse" element={<Analyse />} />
        <Route path="/result/:id" element={<Result />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
