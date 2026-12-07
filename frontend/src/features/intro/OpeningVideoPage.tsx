import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { SkipForward, Volume2, VolumeX } from "lucide-react";
import { useAuth } from "../auth/AuthContext";

export function OpeningVideoPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const doneRef = useRef(false);

  const [muted, setMuted] = useState(false);
  const [progress, setProgress] = useState(0);
  const [leaving, setLeaving] = useState(false);

  const goToChat = useCallback(() => {
    if (doneRef.current) return;
    doneRef.current = true;
    setLeaving(true);
    const destination = user ? "/copilot" : "/login?next=/copilot";
    window.setTimeout(() => {
      navigate(destination, { replace: true });
    }, 260);
  }, [navigate, user]);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;

    // Respect reduced motion toggle if user explicitly disabled animations
    if (document.documentElement.getAttribute("data-motion") === "off") {
      goToChat();
      return;
    }

    // Attempt unmuted playback first (user navigated via clicking KEYRA button); fallback to muted if policy blocks audio
    v.muted = false;
    v.play().catch(() => {
      v.muted = true;
      setMuted(true);
      v.play().catch(() => {
        goToChat();
      });
    });

    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        goToChat();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [goToChat]);

  function toggleMute() {
    const v = videoRef.current;
    if (!v) return;
    v.muted = !v.muted;
    setMuted(v.muted);
  }

  return (
    <div className={`cinema-stage ${leaving ? "is-leaving" : ""}`} role="region" aria-label="KEYRA Opening Animation">
      <video
        className="cinema-bg-video"
        src="/brand/background%20for%20KEYRA%20video.mp4"
        autoPlay
        muted
        loop
        playsInline
        preload="auto"
        aria-hidden="true"
      />
      <div className="cinema-bg-scrim" aria-hidden="true" />

      <div className="cinema-frame">
        <video
          ref={videoRef}
          className="cinema-video"
          src="/brand/KEYRA_opening_animation.mp4"
          playsInline
          preload="auto"
          onTimeUpdate={(e) => {
            const el = e.currentTarget;
            if (el.duration > 0) setProgress(el.currentTime / el.duration);
          }}
          onEnded={goToChat}
          onError={goToChat}
        />
      </div>

      <div className="cinema-hud-top">
        <div className="cinema-pill">
          <img src="/brand/logo-mark.png" alt="KEYRA Mark" style={{ width: "1.25rem", height: "1.25rem" }} />
          <span>KEYRA V3 · Entering Copilot Chat</span>
        </div>

        <button
          type="button"
          className="cinema-pill"
          style={{ cursor: "pointer" }}
          onClick={toggleMute}
          aria-label={muted ? "Unmute opening video" : "Mute opening video"}
        >
          {muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
          <span>{muted ? "Sound Off" : "Sound On"}</span>
        </button>
      </div>

      <div className="cinema-hud-bottom">
        <span style={{ fontSize: "0.78rem", color: "rgba(243, 241, 236, 0.7)" }}>
          Transitions automatically to KEYRA Chat when complete
        </span>
        <button type="button" className="btn btn-primary" onClick={goToChat}>
          <span>Skip to KEYRA Chat</span>
          <SkipForward size={15} />
        </button>
      </div>

      <div className="cinema-progress-track" aria-hidden="true">
        <div className="cinema-progress-fill" style={{ transform: `scaleX(${progress})` }} />
      </div>
    </div>
  );
}
