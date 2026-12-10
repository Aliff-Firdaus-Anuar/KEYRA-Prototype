import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Clock, Copy, Download, Eye, FileText, FolderOpen, Lock, Search, ShieldCheck, Trash2, Upload, X } from "lucide-react";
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

interface PrivateCatalogDoc {
  id: number;
  filename: string;
  file_ext: string;
  department: string;
  doc_type: string;
  uploaded_by_name?: string | null;
  indexed_at: number;
  access_status: "locked" | "pending" | "granted";
}

interface DocGrantRow {
  id: number;
  document_id: number;
  filename: string;
  user_id: number;
  user_email: string;
  user_name: string;
  user_role: string;
  granted_by_name?: string | null;
  note: string;
  created_at: number;
}

interface IngestionJobRow {
  id: number;
  access_tier: string;
  department: string;
  doc_type: string;
  total_files: number;
  processed_files: number;
  indexed_files: number;
  skipped_duplicates: number;
  failed_files: number;
  status: "queued" | "running" | "completed" | "failed";
  created_by_name?: string | null;
  created_at: number;
  summary_json?: string;
}

/** Chunks stored without a vector (Ollama down or a failed batch) — retrieval falls back to keywords. */
function unembeddedChunks(job: IngestionJobRow): number {
  try {
    return Number(JSON.parse(job.summary_json || "{}").unembedded_chunks || 0);
  } catch {
    return 0;
  }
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

function tierDisplayLabel(tier: string): string {
  if (tier === "admin_confidential") return "Private";
  if (tier === "department") return "Department";
  return "Public";
}

export function VaultPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isSuperAdmin = user?.role === "super_admin";
  // Uploads and document removal are reserved for the Super Admin on PAC production hosts.
  const canManageDocs = isSuperAdmin;
  const canExportBoard = user?.role !== "maintenance_tech";

  const [deptFilter, setDeptFilter] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [uploadFiles, setUploadFiles] = useState<File[]>([]);
  const [uploadDept, setUploadDept] = useState("general");
  const [uploadTier, setUploadTier] = useState<"general" | "department" | "admin_confidential">("general");
  const [uploadType, setUploadType] = useState("sop");
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [pendingStepUp, setPendingStepUp] = useState<{ label: string; run: () => Promise<void> } | null>(null);

  const [previewDocId, setPreviewDocId] = useState<number | null>(null);
  const [copiedMd, setCopiedMd] = useState(false);
  const [requestDocId, setRequestDocId] = useState<number | null>(null);
  const [requestReason, setRequestReason] = useState("");
  const [requestBusy, setRequestBusy] = useState(false);
  const [visibleCount, setVisibleCount] = useState(150);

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

  const privateCatalogQ = useQuery({
    queryKey: ["vault-private-catalog"],
    queryFn: () => apiFetch<{ documents: PrivateCatalogDoc[] }>("/api/documents/private-catalog"),
    enabled: !isSuperAdmin,
  });

  const grantsQ = useQuery({
    queryKey: ["vault-doc-grants"],
    queryFn: () => apiFetch<{ grants: DocGrantRow[] }>("/api/documents/grants"),
    enabled: isSuperAdmin,
  });

  const jobsQ = useQuery({
    queryKey: ["vault-ingestion-jobs"],
    queryFn: () => apiFetch<{ jobs: IngestionJobRow[] }>("/api/documents/ingestion-jobs?limit=8"),
    enabled: canManageDocs,
    refetchInterval: (query) => {
      const jobs = query.state.data?.jobs ?? [];
      return jobs.some((j) => j.status === "running" || j.status === "queued") ? 3000 : false;
    },
  });

  const mdQ = useQuery({
    queryKey: ["vault-doc-md", previewDocId],
    queryFn: () => apiFetch<{ document: MarkdownDocDetail }>(`/api/documents/${previewDocId}/markdown`),
    enabled: previewDocId !== null,
  });

  // Private files need a fresh password before they open: prompt once per document.
  const stepUpPromptedForRef = useRef<string>("");
  useEffect(() => {
    if (mdQ.data) {
      stepUpPromptedForRef.current = "";
      return;
    }
    if (previewDocId === null) return;
    if (!(mdQ.error instanceof ApiError) || mdQ.error.code !== "STEPUP_REQUIRED") return;
    const promptKey = `preview-${previewDocId}`;
    if (stepUpPromptedForRef.current === promptKey) return;
    stepUpPromptedForRef.current = promptKey;
    const doc = (docsQ.data?.documents ?? []).find((d) => d.id === previewDocId);
    setPendingStepUp({
      label: `Open private file "${doc?.filename ?? "document"}"`,
      run: async () => {
        await mdQ.refetch();
      },
    });
  }, [mdQ.error, mdQ.data, previewDocId, docsQ.data]);

  async function downloadOriginal(doc: VaultDoc) {
    setErrorMsg("");
    setStatusMsg("");
    try {
      const res = await fetch(`/api/documents/${doc.id}/download`, { credentials: "same-origin" });
      if (!res.ok) {
        let code = "";
        try {
          code = String(((await res.json()) as { code?: string }).code || "");
        } catch {
          code = "";
        }
        if (code === "STEPUP_REQUIRED") {
          setPendingStepUp({ label: `Download private file "${doc.filename}"`, run: () => downloadOriginal(doc) });
          return;
        }
        throw new Error("Download failed. Please try again.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = doc.filename;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Download failed.");
    }
  }

  async function updateVisibility(doc: VaultDoc, nextTier: "general" | "department" | "admin_confidential") {
    setErrorMsg("");
    setStatusMsg("");
    const exec = async () => {
      await apiFetch(`/api/documents/${doc.id}/access`, {
        method: "PATCH",
        body: JSON.stringify({ access_tier: nextTier, department: doc.department }),
      });
      setStatusMsg(`Updated "${doc.filename}" visibility to ${tierDisplayLabel(nextTier)}.`);
      await qc.invalidateQueries({ queryKey: ["vault-docs"] });
      await qc.invalidateQueries({ queryKey: ["vault-private-catalog"] });
    };
    try {
      await exec();
    } catch (err) {
      if (err instanceof ApiError && err.code === "STEPUP_REQUIRED") {
        setPendingStepUp({ label: `Change "${doc.filename}" to Private`, run: exec });
      } else {
        setErrorMsg(err instanceof ApiError ? err.message : "Failed to update visibility.");
      }
    }
  }

  async function submitAccessRequest(docId: number) {
    setRequestBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      await apiFetch(`/api/documents/${docId}/request-access`, {
        method: "POST",
        body: JSON.stringify({ reason: requestReason.trim() || "Operational reference requested" }),
      });
      setStatusMsg("Access request sent to Admin Approvals Inbox.");
      setRequestDocId(null);
      setRequestReason("");
      await qc.invalidateQueries({ queryKey: ["vault-private-catalog"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to submit access request.");
    } finally {
      setRequestBusy(false);
    }
  }

  async function revokeGrant(grantId: number) {
    setErrorMsg("");
    setStatusMsg("");
    try {
      await apiFetch(`/api/documents/grants/${grantId}`, { method: "DELETE" });
      setStatusMsg("Revoked private document access grant.");
      await qc.invalidateQueries({ queryKey: ["vault-doc-grants"] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to revoke grant.");
    }
  }

  async function doUpload() {
    if (uploadFiles.length === 0) return;
    setUploading(true);
    setErrorMsg("");
    setStatusMsg("");
    const isBulk = uploadFiles.length > 1 || uploadFiles[0].name.toLowerCase().endsWith(".zip");
    try {
      if (isBulk) {
        const CHUNK = 200;
        if (uploadFiles.length > 2500) {
          setErrorMsg("A single batch is capped at 2,500 files. Please split the upload into smaller groups.");
          return;
        }
        const submitted: IngestionJobRow[] = [];
        for (let i = 0; i < uploadFiles.length; i += CHUNK) {
          const slice = uploadFiles.slice(i, i + CHUNK);
          const form = new FormData();
          slice.forEach((f) => form.append("files", f));
          form.append("department", uploadDept);
          form.append("access_tier", uploadTier);
          form.append("doc_type", uploadType);
          const res = await apiFetch<{ job: IngestionJobRow }>("/api/documents/bulk", {
            method: "POST",
            body: form,
          });
          submitted.push(res.job);
        }
        const totalFiles = submitted.reduce((n, j) => n + j.total_files, 0);
        const jobRefs = submitted.map((j) => `#${j.id}`).join(", ");
        setStatusMsg(
          `${totalFiles} file(s) accepted into batch job(s) ${jobRefs}. Ingestion is queued and runs in the background — progress appears in the job list below.`,
        );
        setUploadFiles([]);
        await qc.invalidateQueries({ queryKey: ["vault-ingestion-jobs"] });
        await qc.invalidateQueries({ queryKey: ["vault-docs"] });
      } else {
        const form = new FormData();
        form.append("file", uploadFiles[0]);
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
        setUploadFiles([]);
        await qc.invalidateQueries({ queryKey: ["vault-docs"] });
      }
    } catch (err) {
      if (err instanceof ApiError && err.code === "STEPUP_REQUIRED") {
        setPendingStepUp({
          label: `Upload Private document${uploadFiles.length > 1 ? ` batch (${uploadFiles.length} files)` : ` (${uploadFiles[0].name})`}`,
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
  const shownDocs = docs.slice(0, visibleCount);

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
              <h2 style={{ margin: 0, fontSize: "1rem" }}>Upload &amp; Bulk-Index up to 2,500 Files</h2>
              <span className="kpi-sub">
                Supports single files, multi-select batches, or .zip archives (PDF, DOCX, XLSX, PPTX, CSV, HTML, JSON, YAML, XML, MD, TXT) with SHA-256 deduplication. Batches are sent 200 files at a time, max 512 MB per request.
              </span>
            </div>
            <span className="badge badge-info">Auto-Markdown + 2,500-File Queue</span>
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
              <span className="field-label">
                Source File(s) or .zip {uploadFiles.length > 0 ? `(${uploadFiles.length} selected)` : ""}
              </span>
              <input
                type="file"
                multiple
                accept=".pdf,.docx,.xlsx,.pptx,.csv,.html,.htm,.md,.txt,.json,.xml,.yaml,.yml,.log,.zip"
                onChange={(e) => setUploadFiles(Array.from(e.target.files ?? []))}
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
              <span className="field-label">Visibility</span>
              <select
                value={uploadTier}
                onChange={(e) => setUploadTier(e.target.value as "general" | "department" | "admin_confidential")}
              >
                <option value="general">Public (All Staff)</option>
                <option value="department">Department Scoped</option>
                {user?.role === "super_admin" && <option value="admin_confidential">Private (Admin Approval)</option>}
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
              disabled={uploadFiles.length === 0 || uploading}
              onClick={doUpload}
            >
              <Upload size={15} />
              <span>
                {uploading
                  ? "Processing..."
                  : uploadFiles.length > 1 || uploadFiles[0]?.name.toLowerCase().endsWith(".zip")
                    ? "Run Batch Ingestion"
                    : "Index as Markdown"}
              </span>
            </button>
          </div>

          {jobsQ.data && jobsQ.data.jobs.length > 0 && (
            <div style={{ marginTop: "0.9rem", borderTop: "1px solid var(--border)", paddingTop: "0.75rem" }}>
              <div style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: "0.45rem", color: "var(--text-strong)" }}>
                Recent Batch Ingestion Jobs
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                {jobsQ.data.jobs.slice(0, 4).map((job) => (
                  <div
                    key={job.id}
                    style={{
                      padding: "0.45rem 0.72rem",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--surface-2)",
                      border: "1px solid var(--border)",
                      fontSize: "0.76rem",
                      display: "flex",
                      alignItems: "center",
                      gap: "0.45rem",
                    }}
                  >
                    <strong className="mono">#{job.id}</strong>
                    <span className={job.status === "completed" ? "badge badge-ok" : "badge badge-warn"}>{job.status}</span>
                    <span className="tabular">
                      {job.indexed_files}/{job.total_files} indexed · {job.skipped_duplicates} dupes · {job.failed_files} failed
                      {unembeddedChunks(job) > 0 && (
                        <span
                          style={{ color: "var(--brass, #d4a24c)" }}
                          title="These chunks were stored without embeddings because Ollama was unreachable or a batch failed. Keyword search still works; re-index once Ollama is healthy."
                        >
                          {" "}
                          · {unembeddedChunks(job)} not vectorised
                        </span>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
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
              aria-label="Filter by visibility"
              value={tierFilter}
              onChange={(e) => setTierFilter(e.target.value)}
              style={{ padding: "0.42rem 0.65rem", borderRadius: "var(--radius-sm)" }}
            >
              <option value="">All Visibility Levels</option>
              <option value="general">Public (All Staff)</option>
              <option value="department">Department</option>
              <option value="admin_confidential">Private (Admin Approval)</option>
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
              {shownDocs.map((doc) => (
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
                    {isSuperAdmin ? (
                      <select
                        aria-label={`Visibility for ${doc.filename}`}
                        value={doc.access_tier}
                        onChange={(e) => void updateVisibility(doc, e.target.value as "general" | "department" | "admin_confidential")}
                        style={{ padding: "0.26rem 0.45rem", fontSize: "0.78rem", borderRadius: "var(--radius-xs)" }}
                      >
                        <option value="general">Public</option>
                        <option value="department">Department</option>
                        <option value="admin_confidential">Private</option>
                      </select>
                    ) : (
                      <span className={tierBadgeClass(doc.access_tier)}>{tierDisplayLabel(doc.access_tier)}</span>
                    )}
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
                      {doc.access_tier === "admin_confidential" ? (
                        <button
                          type="button"
                          className="btn btn-ghost"
                          style={{ padding: "0.3rem 0.6rem", fontSize: "0.78rem" }}
                          onClick={() => void downloadOriginal(doc)}
                        >
                          <Download size={13} /> Original
                        </button>
                      ) : (
                        <a
                          className="btn btn-ghost"
                          style={{ padding: "0.3rem 0.6rem", fontSize: "0.78rem" }}
                          href={`/api/documents/${doc.id}/download`}
                          download
                        >
                          <Download size={13} /> Original
                        </a>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {docs.length > visibleCount && (
          <div className="row-actions" style={{ justifyContent: "center", marginTop: "0.75rem" }}>
            <span className="kpi-sub">
              Showing {visibleCount} of {docs.length} documents
            </span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setVisibleCount((n) => n + 150)}>
              Load 150 more
            </button>
          </div>
        )}
      </section>

      {!isSuperAdmin && (
        <section className="panel" style={{ marginTop: "1.1rem" }} aria-label="Private Documents Requiring Admin Permission">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <Lock size={17} style={{ color: "var(--primary)" }} />
              <div>
                <h2 style={{ margin: 0, fontSize: "1rem" }}>Private Documents (Admin Permission Required)</h2>
                <span className="kpi-sub">
                  Private files stay hidden from your Vault and Copilot RAG until an Admin approves your access request.
                </span>
              </div>
            </div>
          </div>

          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Partition</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Permission</th>
                </tr>
              </thead>
              <tbody>
                {(privateCatalogQ.data?.documents ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ color: "var(--muted)" }}>
                      No private files are currently listed.
                    </td>
                  </tr>
                ) : (
                  (privateCatalogQ.data?.documents ?? []).map((pdoc) => (
                    <tr key={pdoc.id}>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}>
                          <Lock size={14} style={{ color: pdoc.access_status === "granted" ? "var(--ok)" : "var(--danger)", flexShrink: 0 }} />
                          <span style={{ fontWeight: 600 }}>{pdoc.filename}</span>
                        </div>
                      </td>
                      <td className="mono">{pdoc.department}</td>
                      <td>{pdoc.doc_type}</td>
                      <td>
                        {pdoc.access_status === "granted" ? (
                          <span className="badge badge-ok"><Check size={11} /> Access Granted</span>
                        ) : pdoc.access_status === "pending" ? (
                          <span className="badge badge-warn"><Clock size={11} /> Pending Approval</span>
                        ) : (
                          <span className="badge badge-danger"><Lock size={11} /> Private · Locked</span>
                        )}
                      </td>
                      <td>
                        {pdoc.access_status === "locked" ? (
                          requestDocId === pdoc.id ? (
                            <div className="row-actions" style={{ gap: "0.35rem" }}>
                              <input
                                className="input"
                                style={{ minWidth: "12rem", padding: "0.28rem 0.55rem", fontSize: "0.78rem" }}
                                placeholder="Reason for access..."
                                value={requestReason}
                                onChange={(e) => setRequestReason(e.target.value)}
                              />
                              <button
                                type="button"
                                className="btn btn-primary btn-sm"
                                disabled={requestBusy}
                                onClick={() => void submitAccessRequest(pdoc.id)}
                              >
                                Send
                              </button>
                              <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                onClick={() => {
                                  setRequestDocId(null);
                                  setRequestReason("");
                                }}
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => {
                                setRequestDocId(pdoc.id);
                                setRequestReason("");
                              }}
                            >
                              Request Access
                            </button>
                          )
                        ) : pdoc.access_status === "granted" ? (
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => setPreviewDocId(pdoc.id)}
                          >
                            <Eye size={13} /> Open
                          </button>
                        ) : (
                          <span style={{ fontSize: "0.78rem", color: "var(--muted)" }}>Awaiting Admin</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {isSuperAdmin && (
        <section className="panel" style={{ marginTop: "1.1rem" }} aria-label="Private Document Access Grants">
          <div className="row-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <ShieldCheck size={17} style={{ color: "var(--primary)" }} />
              <div>
                <h2 style={{ margin: 0, fontSize: "1rem" }}>Private Document Access Grants</h2>
                <span className="kpi-sub">
                  Staff granted explicit access to Private documents via Approvals Inbox. Revoke access anytime.
                </span>
              </div>
            </div>
            <Link to="/approvals" className="btn btn-secondary btn-sm">
              Review Pending Requests
            </Link>
          </div>

          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Staff Member</th>
                  <th>Reason</th>
                  <th>Approved By</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {(grantsQ.data?.grants ?? []).length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ color: "var(--muted)" }}>
                      No active private document grants for non-admin staff.
                    </td>
                  </tr>
                ) : (
                  (grantsQ.data?.grants ?? []).map((g) => (
                    <tr key={g.id}>
                      <td className="mono">{g.filename}</td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{g.user_name}</div>
                        <div className="mono" style={{ fontSize: "0.75rem", color: "var(--muted)" }}>{g.user_email}</div>
                      </td>
                      <td>{g.note || "—"}</td>
                      <td>{g.granted_by_name || "Admin"}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => void revokeGrant(g.id)}
                        >
                          <Trash2 size={13} /> Revoke
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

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
              {mdQ.isError && (
                <p style={{ color: "var(--danger)" }}>
                  {mdQ.error instanceof ApiError && mdQ.error.code === "STEPUP_REQUIRED"
                    ? "Password confirmation required before this private file can open."
                    : "Unable to preview this document."}
                </p>
              )}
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
