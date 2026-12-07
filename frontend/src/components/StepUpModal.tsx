import { useState, type FormEvent } from "react";
import { ShieldCheck, X } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";

interface StepUpModalProps {
  open: boolean;
  actionLabel: string;
  onClose: () => void;
  onVerified: () => void;
}

export function StepUpModal({ open, actionLabel, onClose, onVerified }: StepUpModalProps) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!open) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await apiFetch("/api/auth/reauth", {
        method: "POST",
        body: JSON.stringify({ password }),
      });
      setPassword("");
      onVerified();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="overlay-center" role="dialog" aria-modal="true" aria-label="Step-up confirmation">
      <div className="modal">
        <div className="modal-header">
          <div>
            <div className="brand-eyebrow" style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <ShieldCheck size={14} /> Security Step-Up Required
            </div>
            <h3 className="modal-title" style={{ marginTop: 4 }}>Confirm Your Password</h3>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>
        <p style={{ margin: 0, color: "var(--muted)" }}>
          To proceed with <strong>{actionLabel}</strong>, re-enter your current KEYRA password. This verification lasts 15 minutes.
        </p>
        {error && <div className="alert-banner">{error}</div>}
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="field">
            <label htmlFor="stepup-password">Password</label>
            <input
              id="stepup-password"
              type="password"
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoFocus
              required
            />
          </div>
          <div className="row-actions" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Verifying..." : "Confirm & Continue"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
