import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LayoutGrid, List, Plus, Trash2, Upload, X } from "lucide-react";
import { apiFetch, ApiError, formatRM, formatDateDMY } from "../../api/client";
import type { Owner, Property, Unit } from "../../types";
import { useAuth } from "../auth/AuthContext";
import { StatusBadge } from "../../components/StatusBadge";
import { StepUpModal } from "../../components/StepUpModal";
import { Unit360Drawer } from "./Unit360Drawer";
import { RentRollImportModal } from "./RentRollImportModal";

export function PropertiesPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canEdit = ["super_admin", "pmo_manager", "leasing_officer"].includes(user?.role ?? "");
  const canImport = user?.role === "super_admin";
  const isAdmin = user?.role === "super_admin";

  const [selectedPropertyId, setSelectedPropertyId] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [search, setSearch] = useState("");
  const [viewMode, setViewMode] = useState<"matrix" | "table">("matrix");
  const [selectedUnitId, setSelectedUnitId] = useState<number | null>(null);
  const [showImport, setShowImport] = useState(false);
  const [showAddProperty, setShowAddProperty] = useState(false);
  const [formError, setFormError] = useState("");
  const [pageMsg, setPageMsg] = useState("");
  const [pageError, setPageError] = useState("");
  const [confirmDelete, setConfirmDelete] = useState<{ kind: "property" | "unit"; id: number; label: string } | null>(null);
  const [pendingAction, setPendingAction] = useState<{ label: string; run: () => Promise<void> } | null>(null);

  // Combined Add Property & Unit state (new property, or unit under an existing property)
  const [propMode, setPropMode] = useState<"new" | "existing">("new");
  const [propCode, setPropCode] = useState("");
  const [propName, setPropName] = useState("");
  const [propType, setPropType] = useState("commercial");
  const [propCity, setPropCity] = useState("Shah Alam");
  const [unitPropId, setUnitPropId] = useState("");
  const [unitOwnerId, setUnitOwnerId] = useState("");
  const [unitCode, setUnitCode] = useState("");
  const [unitFloor, setUnitFloor] = useState("");
  const [unitSqft, setUnitSqft] = useState("1500");
  const [unitRent, setUnitRent] = useState("4500");
  const [unitSc, setUnitSc] = useState("650");

  const propsQ = useQuery({
    queryKey: ["properties"],
    queryFn: () => apiFetch<{ properties: Property[] }>("/api/properties"),
  });

  const ownersQ = useQuery({
    queryKey: ["owners"],
    queryFn: () => apiFetch<{ owners: Owner[] }>("/api/owners"),
  });

  const unitsQ = useQuery({
    queryKey: ["units", selectedPropertyId, statusFilter, search],
    queryFn: () => {
      const params = new URLSearchParams();
      if (selectedPropertyId) params.set("property_id", selectedPropertyId);
      if (statusFilter) params.set("occupancy_status", statusFilter);
      if (search.trim()) params.set("search", search.trim());
      return apiFetch<{ units: Unit[] }>(`/api/units?${params.toString()}`);
    },
  });

  async function runWithStepUp(label: string, fn: () => Promise<void>) {
    setPageError("");
    setPageMsg("");
    try {
      await fn();
      await qc.invalidateQueries({ queryKey: ["properties"] });
      await qc.invalidateQueries({ queryKey: ["units"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      await qc.invalidateQueries({ queryKey: ["bi-dataset"] });
    } catch (err) {
      if (err instanceof ApiError && err.code === "STEPUP_REQUIRED") {
        setPendingAction({ label, run: fn });
      } else {
        setPageError(err instanceof ApiError ? err.message : "Delete failed.");
      }
    }
  }

  async function executeDelete(target: { kind: "property" | "unit"; id: number; label: string }) {
    const path = target.kind === "property" ? `/api/properties/${target.id}` : `/api/units/${target.id}`;
    await runWithStepUp(`Delete ${target.label}`, async () => {
      await apiFetch(path, { method: "DELETE" });
      setPageMsg(`Deleted ${target.label}.`);
      setConfirmDelete(null);
      if (target.kind === "property" && String(target.id) === selectedPropertyId) {
        setSelectedPropertyId("");
      }
      if (target.kind === "unit" && target.id === selectedUnitId) {
        setSelectedUnitId(null);
      }
    });
  }

  async function submitAddProperty(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    try {
      let propertyId: number;
      if (propMode === "new") {
        const res = await apiFetch<{ property: Property }>("/api/properties", {
          method: "POST",
          body: JSON.stringify({
            code: propCode,
            name: propName,
            property_type: propType,
            city: propCity,
          }),
        });
        propertyId = res.property.id;
      } else {
        propertyId = Number(unitPropId || propsQ.data?.properties[0]?.id);
      }
      if (unitCode.trim()) {
        await apiFetch("/api/units", {
          method: "POST",
          body: JSON.stringify({
            property_id: propertyId,
            owner_id: unitOwnerId ? Number(unitOwnerId) : null,
            unit_code: unitCode.trim(),
            floor: unitFloor,
            sqft: Number(unitSqft),
            base_rent_rm: Number(unitRent),
            service_charge_rm: Number(unitSc),
          }),
        });
      }
      setPageMsg(
        unitCode.trim()
          ? `Property registered with unit ${unitCode.trim()}.`
          : "Property registered (no unit added)."
      );
      setPropCode("");
      setPropName("");
      setUnitCode("");
      setUnitFloor("");
      setShowAddProperty(false);
      await qc.invalidateQueries({ queryKey: ["properties"] });
      await qc.invalidateQueries({ queryKey: ["units"] });
      await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      await qc.invalidateQueries({ queryKey: ["bi-dataset"] });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to create property.");
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Portfolio & Assets · PAC</div>
          <h1 className="page-title">Portfolio & Unit Registry</h1>
          <p className="page-subtitle">Buildings, units, ownership, and live tenancy occupancy across PAC</p>
        </div>
        {canEdit && (
          <div className="row-actions">
            {canImport && (
              <button type="button" className="btn" onClick={() => setShowImport(true)}>
                <Upload size={15} /> Import Rent Roll
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                setFormError("");
                setPropMode("new");
                setUnitPropId(String(propsQ.data?.properties[0]?.id ?? ""));
                setShowAddProperty(true);
              }}
            >
              <Plus size={15} /> Add Property
            </button>
          </div>
        )}
      </div>

      {pageError && <div className="alert-banner" style={{ marginBottom: 16 }}>{pageError}</div>}
      {pageMsg && <div className="alert-banner alert-ok" style={{ marginBottom: 16 }}>{pageMsg}</div>}

      {confirmDelete && (
        <div className="alert-banner" style={{ marginBottom: 16 }}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
            <span>
              Delete <strong>{confirmDelete.label}</strong>? This permanently removes it
              {confirmDelete.kind === "property" ? " and all its units" : ""}. Records with leases cannot be deleted.
            </span>
            <button type="button" className="btn btn-danger btn-sm" onClick={() => void executeDelete(confirmDelete)}>
              <Trash2 size={13} /> Confirm Delete
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setConfirmDelete(null)}>
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="panel" style={{ marginBottom: 18 }}>
        <div className="row-actions">
          <input
            className="input"
            style={{ maxWidth: 280 }}
            placeholder="Search unit code, property, tenant..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            className="select"
            style={{ maxWidth: 220 }}
            value={selectedPropertyId}
            onChange={(e) => setSelectedPropertyId(e.target.value)}
            aria-label="Filter by property"
          >
            <option value="">All Properties</option>
            {propsQ.data?.properties.map((p) => (
              <option key={p.id} value={String(p.id)}>
                {p.code} — {p.name}
              </option>
            ))}
          </select>
          <select
            className="select"
            style={{ maxWidth: 190 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by occupancy status"
          >
            <option value="">All Statuses</option>
            <option value="occupied">Occupied</option>
            <option value="vacant">Vacant</option>
            <option value="expiring_90d">Expiring &lt;=90d</option>
            <option value="renovation">Renovation</option>
            <option value="maintenance">Maintenance</option>
          </select>
          <div className="segmented" style={{ marginLeft: "auto" }}>
            <button type="button" aria-pressed={viewMode === "matrix"} onClick={() => setViewMode("matrix")}>
              <LayoutGrid size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
              Floor Matrix
            </button>
            <button type="button" aria-pressed={viewMode === "table"} onClick={() => setViewMode("table")}>
              <List size={13} style={{ marginRight: "0.3rem", verticalAlign: "middle" }} />
              Table
            </button>
          </div>
        </div>
      </div>

      {isAdmin && (
        <section className="panel" style={{ marginBottom: 18 }} aria-label="Manage properties">
          <div className="kpi-label" style={{ marginBottom: 10 }}>
            All Properties ({propsQ.data?.properties.length ?? 0}) · Admin
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(propsQ.data?.properties ?? []).map((p) => (
              <div
                key={p.id}
                className="row-actions"
                style={{
                  justifyContent: "space-between",
                  padding: "0.55rem 0.7rem",
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--bg-elevated)",
                }}
              >
                <span>
                  <strong className="mono">{p.code}</strong> · {p.name}{" "}
                  <span className="kpi-sub tabular">
                    · {p.unit_count ?? 0} units · {p.city || "—"}
                  </span>
                </span>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={() =>
                    setConfirmDelete({ kind: "property", id: p.id, label: `property ${p.code} — ${p.name}` })
                  }
                >
                  <Trash2 size={13} /> Delete Property
                </button>
              </div>
            ))}
            {(propsQ.data?.properties ?? []).length === 0 && (
              <p style={{ margin: 0, color: "var(--muted)", fontSize: "0.85rem" }}>No properties registered.</p>
            )}
          </div>
        </section>
      )}

      {viewMode === "matrix" ? (
        <section className="panel">
          {unitsQ.isLoading ? (
            <p style={{ color: "var(--muted)", margin: 0 }}>Loading units...</p>
          ) : !unitsQ.data?.units.length ? (
            <p style={{ color: "var(--muted)", margin: 0 }}>No units match your filter.</p>
          ) : (
            <div className="floor-stack">
              {Object.entries(
                unitsQ.data.units.reduce<Record<string, Unit[]>>((acc, u) => {
                  const key = `${u.property_code} — ${u.property_name || "Property"}`;
                  (acc[key] ??= []).push(u);
                  return acc;
                }, {}),
              ).map(([propLabel, groupUnits]) => (
                <div key={propLabel}>
                  <div className="floor-group-title" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span>{propLabel} ({groupUnits.length} units)</span>
                    {isAdmin && groupUnits[0] && (
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        style={{ marginLeft: "auto" }}
                        onClick={() => {
                          const p = propsQ.data?.properties.find((x) => x.id === groupUnits[0].property_id);
                          if (p) setConfirmDelete({ kind: "property", id: p.id, label: `property ${p.code} — ${p.name}` });
                        }}
                      >
                        <Trash2 size={13} /> Delete Property
                      </button>
                    )}
                  </div>
                  <div className="unit-matrix">
                    {groupUnits.map((u) => (
                      <button
                        key={u.id}
                        type="button"
                        className="unit-tile"
                        data-status={u.occupancy_status}
                        onClick={() => setSelectedUnitId(u.id)}
                      >
                        <div className="row-actions" style={{ justifyContent: "space-between", width: "100%" }}>
                          <span className="mono" style={{ fontWeight: 700, fontSize: "0.95rem", color: "var(--text-strong)" }}>
                            {u.unit_code}
                          </span>
                          <StatusBadge status={u.occupancy_status} />
                        </div>
                        <div style={{ fontSize: "0.82rem", color: "var(--text)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                          {u.tenant_company || u.tenant_name || <span style={{ color: "var(--muted)" }}>Available for Lease</span>}
                        </div>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.76rem", color: "var(--muted)", borderTop: "1px solid var(--border)", paddingTop: "0.4rem", marginTop: "0.15rem" }}>
                          <span className="tabular">{u.floor || "—"} · {u.sqft} sqft</span>
                          <span className="tabular" style={{ color: "var(--primary)", fontWeight: 600 }}>
                            {formatRM(u.active_rent_rm ?? u.base_rent_rm)}
                          </span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      ) : (
        <section className="panel">
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Property</th>
                  <th>Unit</th>
                  <th>Floor</th>
                  <th>Sqft</th>
                  <th>Base Rent</th>
                  <th>Tenant / Lease</th>
                  <th>End Date</th>
                  <th>Status</th>
                  {isAdmin && <th>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {unitsQ.data?.units.length ? (
                  unitsQ.data.units.map((u) => (
                    <tr key={u.id} className="clickable" onClick={() => setSelectedUnitId(u.id)}>
                      <td className="mono">{u.property_code}</td>
                      <td className="mono" style={{ fontWeight: 600 }}>{u.unit_code}</td>
                      <td>{u.floor || "—"}</td>
                      <td className="tabular">{u.sqft}</td>
                      <td className="tabular">{formatRM(u.active_rent_rm ?? u.base_rent_rm)}</td>
                      <td>{u.tenant_company || u.tenant_name || <span style={{ color: "var(--muted)" }}>Vacant</span>}</td>
                      <td className="tabular">{formatDateDMY(u.lease_end_date)}</td>
                      <td><StatusBadge status={u.occupancy_status} /></td>
                      {isAdmin && (
                        <td>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={(e) => {
                              e.stopPropagation();
                              setConfirmDelete({ kind: "unit", id: u.id, label: `unit ${u.unit_code} (${u.property_code})` });
                            }}
                          >
                            <Trash2 size={13} /> Delete
                          </button>
                        </td>
                      )}
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={isAdmin ? 9 : 8} style={{ color: "var(--muted)" }}>
                      {unitsQ.isLoading ? "Loading units..." : "No units match your filter."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {showAddProperty && (
        <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Add Property">
          <div className="modal">
            <div className="modal-header">
              <h3 className="modal-title">Add Property &amp; Unit</h3>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowAddProperty(false)}>
                <X size={16} />
              </button>
            </div>
            {formError && <div className="alert-banner">{formError}</div>}
            <form onSubmit={submitAddProperty} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
              <div className="field">
                <label>Property</label>
                <select className="select" value={propMode} onChange={(e) => setPropMode(e.target.value as "new" | "existing")}>
                  <option value="new">Register new property</option>
                  <option value="existing">Add unit to existing property</option>
                </select>
              </div>

              {propMode === "new" ? (
                <div className="form-grid">
                  <div className="field">
                    <label>Property Code</label>
                    <input className="input" value={propCode} onChange={(e) => setPropCode(e.target.value)} placeholder="GPG-TOWER-B" required />
                  </div>
                  <div className="field">
                    <label>Type</label>
                    <select className="select" value={propType} onChange={(e) => setPropType(e.target.value)}>
                      <option value="commercial">Commercial</option>
                      <option value="retail">Retail</option>
                      <option value="residential">Residential</option>
                      <option value="mixed">Mixed</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Property Name</label>
                    <input className="input" value={propName} onChange={(e) => setPropName(e.target.value)} required />
                  </div>
                  <div className="field">
                    <label>City</label>
                    <input className="input" value={propCity} onChange={(e) => setPropCity(e.target.value)} />
                  </div>
                </div>
              ) : (
                <div className="field">
                  <label>Existing Property</label>
                  <select className="select" value={unitPropId} onChange={(e) => setUnitPropId(e.target.value)} required>
                    {propsQ.data?.properties.map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.code} — {p.name}</option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <div className="kpi-label" style={{ marginBottom: 8 }}>Unit (optional)</div>
                <div className="form-grid">
                  <div className="field">
                    <label>Owner</label>
                    <select className="select" value={unitOwnerId} onChange={(e) => setUnitOwnerId(e.target.value)}>
                      <option value="">Unassigned</option>
                      {ownersQ.data?.owners.map((o) => (
                        <option key={o.id} value={String(o.id)}>{o.full_name}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label>Unit Code</label>
                    <input className="input" value={unitCode} onChange={(e) => setUnitCode(e.target.value)} placeholder="A-12-08" />
                  </div>
                  <div className="field">
                    <label>Floor</label>
                    <input className="input" value={unitFloor} onChange={(e) => setUnitFloor(e.target.value)} placeholder="12" />
                  </div>
                  <div className="field">
                    <label>Area (sqft)</label>
                    <input type="number" step="0.01" min="0" className="input" value={unitSqft} onChange={(e) => setUnitSqft(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Base Rent (RM)</label>
                    <input type="number" step="0.01" min="0" className="input" value={unitRent} onChange={(e) => setUnitRent(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Service Charge (RM)</label>
                    <input type="number" step="0.01" min="0" className="input" value={unitSc} onChange={(e) => setUnitSc(e.target.value)} />
                  </div>
                </div>
                <p className="kpi-sub" style={{ margin: "6px 0 0" }}>Leave Unit Code blank to register the property only.</p>
              </div>

              <div className="row-actions" style={{ justifyContent: "flex-end" }}>
                <button type="button" className="btn" onClick={() => setShowAddProperty(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Create Property &amp; Unit</button>
              </div>
            </form>
          </div>
        </div>
      )}

      <Unit360Drawer unitId={selectedUnitId} onClose={() => setSelectedUnitId(null)} />
      <RentRollImportModal open={showImport} onClose={() => setShowImport(false)} />
      <StepUpModal
        open={pendingAction !== null}
        actionLabel={pendingAction?.label ?? ""}
        onClose={() => setPendingAction(null)}
        onVerified={async () => {
          const act = pendingAction;
          setPendingAction(null);
          if (act) await act.run();
        }}
      />
    </div>
  );
}
