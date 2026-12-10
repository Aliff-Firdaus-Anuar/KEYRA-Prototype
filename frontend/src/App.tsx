import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./features/auth/AuthContext";
import { LoginPage } from "./features/auth/LoginPage";
import { IntroPage } from "./features/intro/IntroPage";
import { AppShell } from "./components/AppShell";

const DashboardPage = lazy(() => import("./features/dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const PropertiesPage = lazy(() => import("./features/properties/PropertiesPage").then((m) => ({ default: m.PropertiesPage })));
const TenanciesPage = lazy(() => import("./features/tenancies/TenanciesPage").then((m) => ({ default: m.TenanciesPage })));
const MaintenancePage = lazy(() => import("./features/maintenance/MaintenancePage").then((m) => ({ default: m.MaintenancePage })));
const OperationsPage = lazy(() => import("./features/operations/OperationsPage").then((m) => ({ default: m.OperationsPage })));
const FinancePage = lazy(() => import("./features/finance/FinancePage").then((m) => ({ default: m.FinancePage })));
const ApprovalsPage = lazy(() => import("./features/approvals/ApprovalsPage").then((m) => ({ default: m.ApprovalsPage })));
const CopilotPage = lazy(() => import("./features/copilot/CopilotPage").then((m) => ({ default: m.CopilotPage })));
const AdminPage = lazy(() => import("./features/admin/AdminPage").then((m) => ({ default: m.AdminPage })));
const VaultPage = lazy(() => import("./features/vault/VaultPage").then((m) => ({ default: m.VaultPage })));
const SystemOpsPage = lazy(() => import("./features/systemops/SystemOpsPage").then((m) => ({ default: m.SystemOpsPage })));
const WorkspacesPage = lazy(() => import("./features/workspaces/WorkspacesPage").then((m) => ({ default: m.WorkspacesPage })));
const AnalyticsPage = lazy(() => import("./features/analytics/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage })));
const WarRoomPage = lazy(() => import("./features/warroom/WarRoomPage").then((m) => ({ default: m.WarRoomPage })));
const TrainingStudioPage = lazy(() => import("./features/training/TrainingStudioPage").then((m) => ({ default: m.TrainingStudioPage })));
const TasksPage = lazy(() => import("./features/tasks/TasksPage").then((m) => ({ default: m.TasksPage })));
const ProfilePage = lazy(() => import("./features/profile/ProfilePage").then((m) => ({ default: m.ProfilePage })));
const TenantPortalPage = lazy(() => import("./features/portal/TenantPortalPage").then((m) => ({ default: m.TenantPortalPage })));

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
        Loading PAC · KEYRA...
      </div>
    );
  }

  if (!user) {
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  }

  return (
    <AppShell>
      <Suspense fallback={<div style={{ padding: "2rem", color: "var(--muted)" }}>Loading module...</div>}>
        {children}
      </Suspense>
    </AppShell>
  );
}

function ProtectedFullscreen({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="auth-stage" style={{ placeItems: "center", gridTemplateColumns: "1fr", color: "var(--muted)" }}>
        Loading PAC · KEYRA...
      </div>
    );
  }

  if (!user) {
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  }

  return (
    <Suspense fallback={<div className="auth-stage" style={{ placeItems: "center", gridTemplateColumns: "1fr", color: "var(--muted)" }}>Loading KEYRA Studio...</div>}>
      {children}
    </Suspense>
  );
}

function AppRoutes() {
  const { user } = useAuth();
  const canSeeAdmin = user?.role === "super_admin" || user?.role === "pmo_manager";

  return (
    <Routes>
      {/* Public animated showcase, direct chat shortcut, and sign-in */}
      <Route path="/" element={<IntroPage />} />
      <Route path="/intro" element={<IntroPage />} />
      <Route path="/launch" element={<Navigate to="/copilot" replace />} />
      <Route path="/login" element={<LoginPage />} />

      {/* Public tenant QR portal: defect reports + visitor pre-registration (no staff login) */}
      <Route
        path="/portal/:unitCode?"
        element={
          <Suspense fallback={<div style={{ padding: "2rem", color: "var(--muted)" }}>Loading tenant portal...</div>}>
            <TenantPortalPage />
          </Suspense>
        }
      />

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
      <Route path="/tasks" element={<ProtectedApp><TasksPage /></ProtectedApp>} />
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
      <Route path="/copilot" element={<ProtectedFullscreen><CopilotPage /></ProtectedFullscreen>} />
      <Route path="/training" element={<ProtectedApp><TrainingStudioPage /></ProtectedApp>} />
      <Route path="/profile" element={<ProtectedApp><ProfilePage /></ProtectedApp>} />
      <Route
        path="/war-room"
        element={
          <ProtectedApp>
            {canSeeAdmin ? <WarRoomPage /> : <Navigate to="/dashboard" replace />}
          </ProtectedApp>
        }
      />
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
