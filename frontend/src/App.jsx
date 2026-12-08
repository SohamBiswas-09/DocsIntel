import { Routes, Route } from "react-router-dom";
import DashboardPlaceholder from "./pages/DashboardPlaceholder.jsx";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<DashboardPlaceholder />} />
    </Routes>
  );
}
