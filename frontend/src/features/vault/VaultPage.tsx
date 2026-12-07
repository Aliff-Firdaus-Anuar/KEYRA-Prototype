import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, Eye, FileText, FolderOpen, Search, Upload, X } from "lucide-react";
import { apiFetch, ApiError } from "../../api/client";
import { useAuth } from "../auth/AuthContext";
import { StepUpModal } from "../../components/StepUpModal";

interface VaultDoc {
  id: number;
  filename: string;
  file_ext: string;
  access_tier: "general" | "department" | "admin_confidential";
  department: string;
  doc_type: string;
  uploaded_by_name?: string | null;
  indexed_at: number;
  chunk_count: number;
}

interface MarkdownDocDetail extends VaultDoc {
  markdown: string;
}

const DEPARTMENTS = [
  { key: "", label: "All Partitions" },
  { key: "general", label: "General" },
  { key: "pmo", label: "PMO" },
  { key: "finance", label: "Finance" },
  { key: "leasing", label: "Leasing" },
  { key: "maintenance", label: "Maintenance" },
  { key: "hr", label: "HR" },
  { key: "sales", label: "Sales" },
  { key: "it", label: "IT" },
  { key: "project", label: "Project" },
];

function tierBadgeClass(tier: string): string {
  if (tier === "admin_confidential") return "badge badge-danger";
  if (tier === "department") return "badge badge-warn";
  return "badge badge-ok";
}

export function VaultPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canManageDocs = user?.role === "super_admin" || user?.role === "pmo_manager";
  const canExportBoard = user?.role !== "maintenance_tech";

  const [deptFilter, setDeptFilter] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadDept, setUploadDept] = useState("general");
  const [uploadTier, setUploadTier] = useState<"general" | "department" | "admin_confidential">("general");
  const [uploadType, setUploadType] = useState("sop");
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [pendingStepUp, setPendingStepUp] = useState<{ label: string; run: () => Promise<void> } | null>(null);

  const [previewDocId, setPreviewDocId] = useState<number | null>(null);
  const [copiedMd, setCopiedMd] = useState(false);

  const docsQ = useQuery({
    queryKey: ["vault-docs", deptFilter, tierFilter, searchQuery],
    queryFn: () => {
      const sp = new URLSearchParams();
      if (deptFilter) sp.set("department", deptFilter);
      if (tierFilter) sp.set("access_tier", tierFilter);
      if (searchQuery.trim()) sp.set("q", searchQuery.trim());
      const qs = sp.toString();
      return apiFetch<{ documents: VaultDoc[] }>(`/api/documents${qs ? `?${qs}` : ""}`);
    },
  });

  const mdQ = useQuery({
    queryKey: ["vault-doc-md", previewDocId],
    queryFn: () => apiFetch<{ document: MarkdownDocDetail }>(`/api/documents/${previewDocId}/markdown`),
    enabled: previewDocId !== null,
  });

  async function doUpload() {
    if (!uploadFile) return;
    setUploading(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const form = new FormData();
      form.append("file", uploadFile);
      form.append("department", uploadDept);
      form.append("access_tier", uploadTier);
      form.append("doc_type", uploadType);
      const res = await apiFetch<{ document: VaultDoc }>("/api/documents", {
        method: "POST",
        body: form,
      });
      setStatusMsg(
        `Indexed "${res.document.filename}" into ${res.document.department} (${res.document.chunk_count} Markdown chunks).`,
      );
      setUploadFile(null);
      await qc.invalidateQueries({ queryKey: ["vault-docs"] });
    } catch (err) {
      if (err instanceof ApiError && err.code === "STEPUP_REQUIRED") {
        setPendingStepUp({
          label: `Upload confidential document (${uploadFile.name})`,
          run: doUpload,
        });
      } else {
        setErrorMsg(err instanceof ApiError ? err.message : "Upload failed.");
      }
    } finally {
      setUploading(false);
    }
  }

  async function copyMarkdown(md: string) {
    try {
      await navigator.clipboard.writeText(md);
      setCopiedMd(true);
      window.setTimeout(() => setCopiedMd(false), 1800);
    } catch {
      /* ignore clipboard refusal */
    }
  }

  const docs = docsQ.data?.documents ?? [];

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-kicker">Partitioned Knowledge & Document Export Studio</div>
          <h1 className="page-title">Document Vault & Export Studio</h1>
          <p className="page-subtitle">
            Department-partitioned files auto-converted to clean Markdown for grounded KEYRA AI answers, paired with
            formula-safe Excel, Word, and PDF exports.
          </p>
        </div>

        {canExportBoard && (
          <div className="row-actions">
            <a className="btn btn-primary" href="/api/reports/board-pack.xlsx" download>
              <Download size={15} /> Board Pack (.xlsx)
            </a>
            <a className="btn" href="/api/reports/board-pack.docx?lang=en" download>
              <Download size={15} /> Executive Brief (.docx EN)
            </a>
            <a className="btn" href="/api/reports/board-pack.docx?lang=ms" download>
              <Download size={15} /> Ringkasan (.docx BM)
            </a>
            <a className="btn" href="/api/reports/board-pack.pdf" download>
              <Download size={15} /> Board Pack (.pdf)
            </a>
          </div>
        )}
      </div>

      {statusMsg && (
        <div className="panel" style={{ marginBottom: "1rem", borderColor: "var(--ok-border)", color: "var(--ok)" }}>
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div
          className="panel"
          role="alert"
          style={{ marginBottom: "1rem", borderColor: "var(--danger-border)", color: "var(--danger)" }}
        >
          {errorMsg}
        </div>
      )}

      {canManageDocs && (
        <section className="panel" style={{ marginBottom: "1.1rem" }} aria-label="Upload and Convert to Markdown">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <div>
              <h2 style={{ margin: 0, fontSize: "1rem" }}>Upload & Auto-Convert to Markdown</h2>
              <span className="kpi-sub">
                Supports PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), CSV, HTML, Markdown & Text
              </span>
            </div>
            <span className="badge badge-info">Auto-Markdown Active</span>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(220px, 1.5fr) repeat(3, minmax(130px, 0.8fr)) auto",
              gap: "0.65rem",
              alignItems: "end",
            }}
          >
            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Source File</span>
              <input
                type="file"
                accept=".pdf,.docx,.xlsx,.pptx,.csv,.html,.htm,.md,.txt"
                onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
              />
            </label>

            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Department Partition</span>
              <select value={uploadDept} onChange={(e) => setUploadDept(e.target.value)}>
                {DEPARTMENTS.filter((d) => d.key).map((d) => (
                  <option key={d.key} value={d.key}>
                    {d.label}
                  </option>
                ))}
                <option value="management">Management</option>
              </select>
            </label>

            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Access Tier</span>
              <select
                value={uploadTier}
                onChange={(e) => setUploadTier(e.target.value as "general" | "department" | "admin_confidential")}
              >
                <option value="general">General (All Staff)</option>
                <option value="department">Department Scoped</option>
                {user?.role === "super_admin" && <option value="admin_confidential">Admin Confidential</option>}
              </select>
            </label>

            <label className="field" style={{ margin: 0 }}>
              <span className="field-label">Category</span>
              <select value={uploadType} onChange={(e) => setUploadType(e.target.value)}>
                <option value="sop">SOP / Manual</option>
                <option value="policy">Company Policy</option>
                <option value="finance">Financial Ledger</option>
                <option value="lease">Tenancy / Contract</option>
                <option value="report">Report / Brief</option>
              </select>
            </label>

            <button
              type="button"
              className="btn btn-primary"
              disabled={!uploadFile || uploading}
              onClick={doUpload}
            >
              <Upload size={15} />
              <span>{uploading ? "Converting..." : "Index as Markdown"}</span>
            </button>
          </div>
        </section>
      )}

      <section className="panel" aria-label="Partitioned Document Library">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.45rem",
            marginBottom: "0.9rem",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
            {DEPARTMENTS.map((d) => {
              const active = deptFilter === d.key;
              return (
                <button
                  key={d.key || "all"}
                  type="button"
                  className={active ? "btn btn-primary" : "btn btn-ghost"}
                  style={{ padding: "0.35rem 0.72rem", fontSize: "0.8rem" }}
                  onClick={() => setDeptFilter(d.key)}
                >
                  {d.label}
                </button>
              );
            })}
          </div>

          <div className="row-actions">
            <select
              aria-label="Filter by access tier"
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
              style={{ padding: "0.42rem 0.65rem", borderRadius: "var(--radius-sm)" }}
            >
              <option value="">All Access Tiers</option>
              <option value="general">General</option>
              <option value="department">Department</option>
              <option value="admin_confidential">Admin Confidential</option>
            </select>

            <div style={{ position: "relative" }}>
              <Search
                size={14}
                style={{
                  position: "absolute",
                  left: "0.65rem",
                  top: "50%",
                  transform: "translateY(-50%)",
                  color: "var(--muted)",
                }}
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search file or partition..."
                style={{ paddingLeft: "2rem", minWidth: "14rem" }}
              />
            </div>
          </div>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Document</th>
                <th>Partition</th>
                <th>Tier</th>
                <th>Type</th>
                <th className="tabular">Chunks</th>
                <th>Uploaded By</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {docsQ.isLoading && (
                <tr>
                  <td colSpan={7} style={{ color: "var(--muted)" }}>
                    Loading partitioned vault...
                  </td>
                </tr>
              )}
              {!docsQ.isLoading && docs.length === 0 && (
                <tr>
                  <td colSpan={7} style={{ color: "var(--muted)" }}>
                    <FolderOpen size={15} style={{ verticalAlign: "middle", marginRight: "0.4rem" }} />
                    No documents match the current department filter and role scope.
                  </td>
                </tr>
              )}
              {docs.map((doc) => (
                <tr key={doc.id}>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", maxWidth: "16.5rem" }}>
                      <FileText size={15} style={{ color: "var(--primary)", flexShrink: 0 }} />
                      <span style={{ fontWeight: 600, overflowWrap: "anywhere", wordBreak: "break-word" }}>
                        {doc.filename}
                      </span>
                    </div>
                  </td>
                  <td className="mono">{doc.department}</td>
                  <td>
                    <span className={tierBadgeClass(doc.access_tier)}>{doc.access_tier}</span>
                  </td>
                  <td>{doc.doc_type}</td>
                  <td className="mono tabular">{doc.chunk_count}</td>
                  <td style={{ color: "var(--muted)" }}>{doc.uploaded_by_name || "System Seed"}</td>
                  <td>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn btn-secondary"
                        style={{ padding: "0.3rem 0.6rem", fontSize: "0.78rem" }}
                        onClick={() => setPreviewDocId(doc.id)}
                      >
                        <Eye size={13} /> Markdown
                      </button>
                      <a
                        className="btn btn-ghost"
                        style={{ padding: "0.3rem 0.6rem", fontSize: "0.78rem" }}
                        href={`/api/documents/${doc.id}/download`}
                        download
                      >
                        <Download size={13} /> Original
                      </a>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {previewDocId !== null && (
        <div className="drawer-backdrop" role="dialog" aria-modal="true" aria-label="Markdown Preview">
          <div className="drawer" style={{ width: "min(94vw, 48rem)" }}>
            <div className="drawer-header">
              <div>
                <div className="page-kicker">AI-Ready Markdown Extraction</div>
                <h2 style={{ margin: 0, fontSize: "1.08rem" }}>
                  {mdQ.data?.document.filename ?? "Loading document..."}
                </h2>
              </div>
              <div className="row-actions">
                {mdQ.data?.document.markdown && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => copyMarkdown(mdQ.data!.document.markdown)}
                  >
                    <Copy size={14} />
                    <span>{copiedMd ? "Copied" : "Copy Markdown"}</span>
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-ghost"
                  aria-label="Close preview"
                  onClick={() => setPreviewDocId(null)}
                >
                  <X size={16} />
                </button>
              </div>
            </div>

            <div className="drawer-body">
              {mdQ.isLoading && <p style={{ color: "var(--muted)" }}>Extracting clean Markdown...</p>}
              {mdQ.isError && <p style={{ color: "var(--danger)" }}>Unable to preview this document.</p>}
              {mdQ.data && (
                <pre
                  style={{
                    margin: 0,
                    padding: "1rem",
                    borderRadius: "var(--radius-md)",
                    border: "1px solid var(--border)",
                    background: "var(--bg-elevated)",
                    fontFamily: "var(--font-mono)",
                    fontSize: "0.82rem",
                    lineHeight: 1.55,
                    whiteSpace: "pre-wrap",
                    wordBreak: "break-word",
                  }}
                >
                  {mdQ.data.document.markdown}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}

      {pendingStepUp && (
        <StepUpModal
          open={true}
          actionLabel={pendingStepUp.label}
          onClose={() => setPendingStepUp(null)}
          onVerified={async () => {
            const run = pendingStepUp.run;
            setPendingStepUp(null);
            await run();
          }}
        />
      )}
    </div>
  );
}
