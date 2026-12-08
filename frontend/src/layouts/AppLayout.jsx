import { Link, NavLink, Outlet } from "react-router-dom";
import { FileSearch, Upload, LayoutDashboard, History } from "lucide-react";

export default function AppLayout() {
  const linkClass = ({ isActive }) =>
    `inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
      isActive
        ? "bg-indigo-50 text-indigo-700"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <FileSearch className="h-6 w-6 text-indigo-600" />
            <span className="text-lg font-semibold text-slate-900">
              DocIntel
            </span>
          </Link>
          <nav className="flex items-center gap-2">
            <NavLink to="/" end className={linkClass}>
              <LayoutDashboard className="h-4 w-4" />
              Dashboard
            </NavLink>
            <NavLink to="/upload" className={linkClass}>
              <Upload className="h-4 w-4" />
              Upload
            </NavLink>
            <NavLink to="/history" className={linkClass}>
              <History className="h-4 w-4" />
              History
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="max-w-7xl mx-auto px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
