import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ToastContainer } from "./components/common/Toast";
import { AppShell } from "./components/layout/AppShell";
import { HomePage } from "./pages/HomePage";
import { TaskPage } from "./pages/TaskPage";
import { EmployeePage } from "./pages/EmployeePage";
import { DocumentPage } from "./pages/DocumentPage";
import { SettingsPage } from "./pages/SettingsPage";
import { VersionPage } from "./pages/VersionPage";
import { UserPage } from "./pages/UserPage";

export function App() {
  return (
    <BrowserRouter>
      <ToastContainer />
      <AppShell>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/tasks" element={<TaskPage />} />
          <Route path="/employees" element={<EmployeePage />} />
          <Route path="/documents" element={<DocumentPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/version" element={<VersionPage />} />
          <Route path="/user" element={<UserPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  );
}
