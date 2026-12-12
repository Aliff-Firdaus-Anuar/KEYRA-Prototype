import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Upload, X } from "lucide-react";
import { apiFetch, ApiError, formatRM } from "../../api/client";

interface ImportPreviewRow {
  row: number;
  property_code: string;
  unit_code: string;
  floor: string;
  category: string;
  sqft: number;
  base_rent_rm: number;
  owner_name: string;
}

interface ImportResult {
  dry_run: boolean;
  committed: boolean;
  total_rows: number;
  valid_count: number;
  error_count: number;
  errors: Array<{ row: number; error: string }>;
  preview?: ImportPreviewRow[];
  created_units?: number;
  updated_units?: number;
}

export function RentRollImportModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  async function runImport(dryRun: boolean) {
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("dry_run", dryRun ? "true" : "false");
      const res = await apiFetch<ImportResult>("/api/properties/import", {
        method: "POST",
        body: form,
      });
      setResult(res);
      if (res.committed) {
        await qc.invalidateQueries({ queryKey: ["properties"] });
        await qc.invalidateQueries({ queryKey: ["units"] });
        await qc.invalidateQueries({ queryKey: ["owners"] });
        await qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Import failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Rent Roll Import">
      <div className="modal" style={{ width: "min(720px, 100%)" }}>
        <div className="modal-header">
          <div>
            <h3 className="modal-title">Import Rent Roll (.xlsx / .csv)</h3>
            <p className="page-subtitle">
              Required columns: <code>property_code</code>, <code>unit_code</code>. Optional: <code>property_name</code>, <code>floor</code>, <code>zone</code>, <code>category</code>, <code>sqft</code>, <code>base_rent_rm</code>, <code>service_charge_rm</code>, <code>owner_name</code>, <code>owner_email</code>, <code>owner_phone</code>. Template: <code>docs/templates/rent_roll_template.xlsx</code>.
            </p>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        {error && <div className="alert-banner">{error}</div>}

        <div className="field">
          <label htmlFor="rentroll-file">Select Spreadsheet</label>
          <input
            id="rentroll-file"
            type="file"
            accept=".xlsx,.csv"
            className="input"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setResult(null);
              setError("");
            }}
          />
        </div>

        {result && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div className={`alert-banner ${result.error_count === 0 ? "alert-ok" : ""}`}>
              {result.committed
                ? `Imported ${result.valid_count} rows (${result.created_units ?? 0} new units, ${result.updated_units ?? 0} updated).`
                : `Preview: ${result.valid_count} valid rows, ${result.error_count} errors out of ${result.total_rows} rows.`}
            </div>

            {result.errors.length > 0 && (
              <div className="table-wrap" style={{ maxHeight: 160 }}>
                <table className="data-table">
                  <thead>
                    <tr><th>Row</th><th>Error</th></tr>
                  </thead>
                  <tbody>
                    {result.errors.map((e, idx) => (
                      <tr key={idx}>
                        <td className="tabular">{e.row}</td>
                        <td>{e.error}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {result.preview && result.preview.length > 0 && (
              <div className="table-wrap" style={{ maxHeight: 220 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Property</th>
                      <th>Unit</th>
                      <th>Floor</th>
                      <th>Sqft</th>
                      <th>Base Rent</th>
                      <th>Owner</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.preview.slice(0, 10).map((row) => (
                      <tr key={`${row.row}-${row.unit_code}`}>
                        <td className="mono">{row.property_code}</td>
                        <td className="mono">{row.unit_code}</td>
                        <td>{row.floor || "—"}</td>
                        <td className="tabular">{row.sqft}</td>
                        <td className="tabular">{formatRM(row.base_rent_rm)}</td>
                        <td>{row.owner_name || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        <div className="row-actions" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
          <button
            type="button"
            className="btn"
            disabled={!file || busy}
            onClick={() => void runImport(true)}
          >
            <Upload size={15} /> Preview (Dry Run)
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!file || busy || !result || result.error_count > 0 || result.committed}
            onClick={() => void runImport(false)}
          >
            Commit Import
          </button>
        </div>
      </div>
    </div>
  );
}
