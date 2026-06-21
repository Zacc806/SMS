import { Navigate, Route, BrowserRouter, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { RequireAction, RequireAuth } from "./auth/RequireAuth";
import { AppLayout } from "./components/AppLayout";
import { ToastProvider } from "./components/ui";
import { CampaignDetailPage } from "./pages/campaigns/CampaignDetailPage";
import { CampaignsListPage } from "./pages/campaigns/CampaignsListPage";
import { DashboardPage } from "./pages/dashboard/DashboardPage";
import { JournalPage } from "./pages/journal/JournalPage";
import { LoginPage } from "./pages/login/LoginPage";
import { PhoneHistoryPage } from "./pages/phone/PhoneHistoryPage";
import { ReportsPage } from "./pages/reports/ReportsPage";
import { SettingsPage } from "./pages/settings/SettingsPage";
import { TemplatesPage } from "./pages/templates/TemplatesPage";

export function App() {
  return (
    <AuthProvider>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              element={
                <RequireAuth>
                  <AppLayout />
                </RequireAuth>
              }
            >
              <Route path="/" element={<DashboardPage />} />
              <Route path="/campaigns" element={<CampaignsListPage />} />
              <Route path="/campaigns/:id" element={<CampaignDetailPage />} />
              <Route path="/templates" element={<TemplatesPage />} />
              <Route path="/journal" element={<JournalPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/phone" element={<PhoneHistoryPage />} />
              <Route
                path="/settings"
                element={
                  <RequireAction action="manageSettings">
                    <SettingsPage />
                  </RequireAction>
                }
              />
              <Route path="*" element={<Navigate to="/campaigns" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </AuthProvider>
  );
}
