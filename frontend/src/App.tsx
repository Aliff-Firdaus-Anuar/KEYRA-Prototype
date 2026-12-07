import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { LoginPage } from "./features/auth/LoginPage";
import { IntroPage } from "./features/intro/IntroPage";
import { OpeningVideoPage } from "./features/intro/OpeningVideoPage";
import { TenantPortalPage } from "./features/portal/TenantPortalPage";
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
import { VaultPage } from "./features/vault/VaultPage";
import { SystemOpsPage } from "./features/systemops/SystemOpsPage";
import { WorkspacesPage } from "./features/workspaces/WorkspacesPage";
import { AnalyticsPage } from "./features/analytics/AnalyticsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
    },
  },
});

function ProtectedApp({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="auth-stage" style={{ placeItems: "center", gridTemplateColumns: "1fr", color: "var(--muted)" }}>
        Loading KEYRA V3...
      </div>
    );
  }

  if (!user) {
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  }

  return <AppShell>{children}</AppShell>;
}

function AppRoutes() {
  const { user } = useAuth();
  const canSeeAdmin = user?.role === "super_admin" || user?.role === "pmo_manager";

  return (
    <Routes>
      {/* Public animated showcase, cinema video intro -> chat, tenant QR portal, and sign-in */}
      <Route path="/" element={<IntroPage />} />
      <Route path="/intro" element={<IntroPage />} />
      <Route path="/launch" element={<OpeningVideoPage />} />
      <Route path="/portal" element={<TenantPortalPage />} />
      <Route path="/portal/:unitCode" element={<TenantPortalPage />} />
      <Route path="/login" element={<LoginPage />} />

      {/* Protected Operational Workspaces */}
      <Route path="/dashboard" element={<ProtectedApp><DashboardPage /></ProtectedApp>} />
      <Route
        path="/analytics"
        element={
          <ProtectedApp>
            {user?.role !== "maintenance_tech" ? <AnalyticsPage /> : <Navigate to="/dashboard" replace />}
          </ProtectedApp>
        }
      />
      <Route path="/workspaces" element={<ProtectedApp><WorkspacesPage /></ProtectedApp>} />
      <Route path="/properties" element={<ProtectedApp><PropertiesPage /></ProtectedApp>} />
      <Route path="/tenancies" element={<ProtectedApp><TenanciesPage /></ProtectedApp>} />
      <Route path="/maintenance" element={<ProtectedApp><MaintenancePage /></ProtectedApp>} />
      <Route path="/operations" element={<ProtectedApp><OperationsPage /></ProtectedApp>} />
      <Route
        path="/finance"
        element={
          <ProtectedApp>
            {user?.role !== "maintenance_tech" ? <FinancePage /> : <Navigate to="/dashboard" replace />}
          </ProtectedApp>
        }
      />
      <Route path="/approvals" element={<ProtectedApp><ApprovalsPage /></ProtectedApp>} />
      <Route path="/vault" element={<ProtectedApp><VaultPage /></ProtectedApp>} />
      <Route path="/copilot" element={<ProtectedApp><CopilotPage /></ProtectedApp>} />
      <Route
        path="/system-ops"
        element={
          <ProtectedApp>
            {canSeeAdmin ? <SystemOpsPage /> : <Navigate to="/dashboard" replace />}
          </ProtectedApp>
        }
      />
      <Route
        path="/admin"
        element={
          <ProtectedApp>
            {canSeeAdmin ? <AdminPage /> : <Navigate to="/dashboard" replace />}
          </ProtectedApp>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
