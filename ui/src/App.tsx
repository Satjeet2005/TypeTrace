import { Navigate, Route, Routes } from "react-router-dom";
import { Analyse } from "./routes/Analyse";
import { Regions } from "./routes/Regions";
import { Result } from "./routes/Result";
import { Upload } from "./routes/Upload";

export function App() {
  return (
    <div className="h-screen w-screen">
      <Routes>
        <Route path="/upload" element={<Upload />} />
        <Route path="/regions" element={<Regions />} />
        <Route path="/analyse" element={<Analyse />} />
        <Route path="/result/:id" element={<Result />} />
        <Route path="*" element={<Navigate to="/upload" replace />} />
      </Routes>
    </div>
  );
}
