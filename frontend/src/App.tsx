import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { LoginPage } from "./features/auth/LoginPage";
import { AppShell } from "./components/AppShell";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { PropertiesPage } from "./features/properties/PropertiesPage";
import { TenanciesPage } from "./features/tenancies/TenanciesPage";
import { MaintenancePage } from "./features/maintenance/MaintenancePage";
import { OperationsPage } from "./features/operations/OperationsPage";
import { FinancePage } from "./features/finance/FinancePage";
import { ApprovalsPage } from "./features/approvals/ApprovalsPage";
import { CopilotPage } from "./features/copilot/CopilotPage";
import { AdminPage } from "./features/admin/AdminPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
    },
  },
});

function ProtectedRoutes() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="auth-page" style={{ color: "var(--muted)" }}>
        Loading KEYRA V3...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  const canSeeAdmin = user.role === "super_admin" || user.role === "pmo_manager";

  return (
    <AppShell>
      <Routes>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/properties" element={<PropertiesPage />} />
        <Route path="/tenancies" element={<TenanciesPage />} />
        <Route path="/maintenance" element={<MaintenancePage />} />
        <Route path="/operations" element={<OperationsPage />} />
        <Route
          path="/finance"
          element={user.role !== "maintenance_tech" ? <FinancePage /> : <Navigate to="/dashboard" replace />}
        />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/copilot" element={<CopilotPage />} />
        <Route
          path="/admin"
          element={canSeeAdmin ? <AdminPage /> : <Navigate to="/dashboard" replace />}
        />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </AppShell>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <ProtectedRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
