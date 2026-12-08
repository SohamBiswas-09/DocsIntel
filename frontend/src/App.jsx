import { Routes, Route } from "react-router-dom";
import AppLayout from "./layouts/AppLayout.jsx";
import DashboardPlaceholder from "./pages/DashboardPlaceholder.jsx";
import UploadPage from "./pages/UploadPage.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<DashboardPlaceholder />} />
        <Route path="/upload" element={<UploadPage />} />
      </Route>
    </Routes>
  );
}
