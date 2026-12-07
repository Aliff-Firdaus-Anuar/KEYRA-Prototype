import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "../../api/client";
import type { AuditEvent, BackupEntry, Role, User } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { StepUpModal } from "../../components/StepUpModal";

const ALL_ROLES: Array<{ role: Role; dept: string; label: string }> = [
  { role: "super_admin", dept: "management", label: "Super Admin (Management)" },
  { role: "pmo_manager", dept: "pmo", label: "PMO Manager (PMO)" },
  { role: "leasing_officer", dept: "leasing", label: "Leasing Officer (Leasing)" },
  { role: "maintenance_tech", dept: "maintenance", label: "Maintenance Tech (Maintenance)" },
  { role: "finance_officer", dept: "finance", label: "Finance Officer (Finance)" },
  { role: "front_desk", dept: "front_desk", label: "Front Desk (Front Desk)" },
];

export function AdminPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isSuper = user?.role === "super_admin";

  const [roleSelections, setRoleSelections] = useState<Record<number, Role>>({});
  const [error, setError] = useState("");
  const [backupMsg, setBackupMsg] = useState("");
  const [pendingAction, setPendingAction] = useState<{ label: string; run: () => Promise<void> } | null>(null);

  const usersQ = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => apiFetch<{ users: User[] }>("/api/admin/users"),
  });

  const auditQ = useQuery({
    queryKey: ["admin-audit"],
    queryFn: () => apiFetch<{ events: AuditEvent[] }>("/api/admin/audit?limit=50"),
    enabled: isSuper,
  });

  const backupsQ = useQuery({
    queryKey: ["admin-backups"],
    queryFn: () => apiFetch<{ backups: BackupEntry[] }>("/api/admin/backups"),
    enabled: isSuper,
  });

  async function createBackup() {
    setBackupMsg("");
    try {
      const res = await apiFetch<{ backup: { filename: string; sha256: string } }>("/api/admin/backups", { method: "POST" });
      setBackupMsg(`Created ${res.backup.filename} (SHA-256: ${res.backup.sha256.slice(0, 16)}...)`);
      await qc.invalidateQueries({ queryKey: ["admin-backups"] });
      await qc.invalidateQueries({ queryKey: ["admin-audit"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Backup failed.");
    }
  }

  async function verifyBackup(filename: string) {
    setBackupMsg("");
    try {
      const res = await apiFetch<{ valid: boolean; actual_sha256?: string }>(`/api/admin/backups/${filename}/verify`, {
        method: "POST",
      });
      setBackupMsg(
        res.valid
          ? `Verified ${filename}: SHA-256 integrity OK (${res.actual_sha256?.slice(0, 16)}...).`
          : `Integrity check FAILED for ${filename}.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed.");
    }
  }

  async function runWithStepUp(label: string, fn: () => Promise<void>) {
    setError("");
    try {
      await fn();
      await qc.invalidateQueries({ queryKey: ["admin-users"] });
      await qc.invalidateQueries({ queryKey: ["admin-audit"] });
    } catch (err) {
      if (err instanceof ApiError && err.code === "STEPUP_REQUIRED") {
        setPendingAction({ label, run: fn });
      } else {
        setError(err instanceof ApiError ? err.message : "Action failed.");
      }
    }
  }

  async function approveUser(target: User) {
    const chosenRole = roleSelections[target.id] ?? target.role;
    const dept = ALL_ROLES.find((r) => r.role === chosenRole)?.dept ?? "front_desk";
    await runWithStepUp(`Approve ${target.email}`, () =>
      apiFetch(`/api/admin/users/${target.id}/approve`, {
        method: "POST",
        body: JSON.stringify({ role: chosenRole, department: dept }),
      }),
    );
  }

  async function changeRole(target: User, newRole: Role) {
    const dept = ALL_ROLES.find((r) => r.role === newRole)?.dept ?? "front_desk";
    await runWithStepUp(`Change role for ${target.email} to ${newRole}`, () =>
      apiFetch(`/api/admin/users/${target.id}/role`, {
        method: "PATCH",
        body: JSON.stringify({ role: newRole, department: dept }),
      }),
    );
  }

  async function toggleStatus(target: User) {
    const nextStatus = target.status === "active" ? "disabled" : "active";
    await runWithStepUp(`${nextStatus === "disabled" ? "Disable" : "Re-enable"} ${target.email}`, () =>
      apiFetch(`/api/admin/users/${target.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      }),
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">System Administration · Security & Audit</div>
          <h1 className="page-title">Admin & RBAC Console</h1>
          <p className="page-subtitle">Staff onboarding approvals, 6-role permissions, and redacted audit trail</p>
        </div>
      </div>

      {error && <div className="alert-banner" style={{ marginBottom: 16 }}>{error}</div>}

      <section className="panel" style={{ marginBottom: 20 }}>
        <h2 style={{ margin: "0 0 12px", fontSize: 16 }}>Staff Directory & Access Control</h2>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Staff</th>
                <th>Email</th>
                <th>Role / Department</th>
                <th>Status</th>
                {isSuper && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {usersQ.data?.users.map((u) => {
                const selectedRole = roleSelections[u.id] ?? u.role;
                return (
                  <tr key={u.id}>
                    <td style={{ fontWeight: 500 }}>{u.name}</td>
                    <td className="mono">{u.email}</td>
                    <td>
                      {isSuper && u.id !== user?.id ? (
                        <select
                          className="select"
                          style={{ minHeight: 34, maxWidth: 240 }}
                          value={selectedRole}
                          onChange={(e) => {
                            const r = e.target.value as Role;
                            setRoleSelections((prev) => ({ ...prev, [u.id]: r }));
                            if (u.status !== "pending") {
                              void changeRole(u, r);
                            }
                          }}
                        >
                          {ALL_ROLES.map((r) => (
                            <option key={r.role} value={r.role}>{r.label}</option>
                          ))}
                        </select>
                      ) : (
                        <span>{u.role.replace("_", " ")} ({u.department})</span>
                      )}
                    </td>
                    <td><StatusBadge status={u.status} /></td>
                    {isSuper && (
                      <td>
                        <div className="row-actions">
                          {u.status === "pending" && (
                            <button type="button" className="btn btn-primary btn-sm" onClick={() => void approveUser(u)}>
                              Approve
                            </button>
                          )}
                          {u.status !== "pending" && u.id !== user?.id && (
                            <button
                              type="button"
                              className={`btn btn-sm ${u.status === "active" ? "btn-danger" : ""}`}
                              onClick={() => void toggleStatus(u)}
                            >
                              {u.status === "active" ? "Disable" : "Activate"}
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {isSuper && (
        <section className="panel" style={{ marginBottom: 20 }}>
          <div className="modal-header" style={{ marginBottom: 12 }}>
            <div>
              <h2 style={{ margin: 0, fontSize: 16 }}>SHA-256 Verified Backups</h2>
              <p className="page-subtitle">Snapshots stored outside git in GlenmarieV3Data/backups</p>
            </div>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => void createBackup()}>
              Create Backup Now
            </button>
          </div>
          {backupMsg && <div className="alert-banner alert-ok" style={{ marginBottom: 12 }}>{backupMsg}</div>}
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Archive</th><th>Size</th><th>Created</th><th>Integrity</th></tr></thead>
              <tbody>
                {backupsQ.data?.backups.length ? (
                  backupsQ.data.backups.map((b) => (
                    <tr key={b.filename}>
                      <td className="mono">{b.filename}</td>
                      <td className="tabular">{(b.zip_size_bytes / 1024).toFixed(1)} KB</td>
                      <td className="tabular">{new Date(b.created_at * 1000).toLocaleString()}</td>
                      <td>
                        <button type="button" className="btn btn-sm" onClick={() => void verifyBackup(b.filename)}>
                          Verify SHA-256
                        </button>
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr><td colSpan={4} style={{ color: "var(--muted)" }}>No backups yet. Create your first snapshot.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {isSuper && (
        <section className="panel">
          <h2 style={{ margin: "0 0 12px", fontSize: 16 }}>Security & Activity Audit Log (Redacted)</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr><th>Time</th><th>Actor</th><th>Action</th><th>Resource</th><th>Detail</th><th>Result</th></tr>
              </thead>
              <tbody>
                {auditQ.data?.events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="tabular">{new Date(ev.ts * 1000).toLocaleString()}</td>
                    <td className="mono">{ev.actor_email || "—"}</td>
                    <td className="mono">{ev.action}</td>
                    <td className="mono">{ev.resource_type} {ev.resource_id}</td>
                    <td style={{ color: "var(--muted)" }}>{ev.detail_redacted || "—"}</td>
                    <td><span className={`badge ${ev.result === "ok" ? "badge-ok" : "badge-danger"}`}>{ev.result}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <StepUpModal
        open={pendingAction !== null}
        actionLabel={pendingAction?.label ?? ""}
        onClose={() => setPendingAction(null)}
        onVerified={async () => {
          const act = pendingAction;
          setPendingAction(null);
          if (act) {
            await act.run();
            await qc.invalidateQueries({ queryKey: ["admin-users"] });
            await qc.invalidateQueries({ queryKey: ["admin-audit"] });
          }
        }}
      />
    </div>
  );
}
