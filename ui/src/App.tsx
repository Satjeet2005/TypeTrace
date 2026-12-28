import { Navigate, Route, Routes } from "react-router-dom";
import { Analyse } from "./routes/Analyse";
import { Compare } from "./routes/Compare";
import { Regions } from "./routes/Regions";
import { Landing } from "./routes/Landing";
import { Result } from "./routes/Result";
import { Upload } from "./routes/Upload";

export function App() {
  return (
    <div className="h-screen w-screen">
      <Routes>
        {/* the landing page scrolls the window (sticky stage), so it sits outside the fixed-height shell */}
        <Route path="/" element={<div className="h-auto w-full"><Landing /></div>} />
        <Route path="/upload" element={<div className="h-auto w-full"><Upload /></div>} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/regions" element={<Regions />} />
        <Route path="/analyse" element={<Analyse />} />
        <Route path="/result/:id" element={<Result />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}
