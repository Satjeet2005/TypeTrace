import { Navigate, Route, Routes } from "react-router-dom";
import { Result } from "./routes/Result";
import { Upload } from "./routes/Upload";

export function App() {
  return (
    <div className="h-screen w-screen">
      <Routes>
        <Route path="/upload" element={<Upload />} />
        <Route path="/result/:id" element={<Result />} />
        <Route path="*" element={<Navigate to="/upload" replace />} />
      </Routes>
    </div>
  );
}
