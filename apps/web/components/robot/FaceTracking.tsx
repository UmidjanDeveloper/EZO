import { useEffect, useState } from "react";
import type { Gaze } from "@ezo/avatar";
import type { LanguageCode } from "@ezo/shared";

const labels = {
  uz: ["Kamera orqali qarash", "Kamera ishlamadi. Ruxsatni tekshiring."],
  ru: ["Следить за лицом", "Камера недоступна. Проверьте разрешение."],
  en: ["Follow face", "Camera unavailable. Check permissions."],
};

export function FaceTracking({ language, look }: { language: LanguageCode; look: (gaze: Gaze | null) => void }) {
  const [enabled, setEnabled] = useState(false);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let closed = false,
      timer = 0;
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    let stream: MediaStream | undefined;
    let detector: import("@mediapipe/tasks-vision").FaceDetector | undefined;
    function stop() {
      closed = true;
      window.clearTimeout(timer);
      stream?.getTracks().forEach((track) => track.stop());
      video.srcObject = null;
      detector?.close();
      detector = undefined;
      look(null);
    }
    function fail() {
      if (!closed) {
        setFailed(true);
        setEnabled(false);
      }
    }
    let filtered: Gaze | null = null;
    let lastFace = 0;
    let previousFrame = -1;
    function detect() {
      if (closed || !detector) return;
      try {
        const now = performance.now();
        if (video.readyState >= 2 && video.videoWidth && video.videoHeight && previousFrame !== video.currentTime) {
          previousFrame = video.currentTime;
          const face = detector.detectForVideo(video, now).detections
            .map(d => d.boundingBox)
            .sort((a, b) => (b?.width ?? 0) - (a?.width ?? 0))[0];
          if (face) {
            const yaw = Math.max(-1, Math.min(1, 1 - (2 * face.originX + face.width) / video.videoWidth));
            const pitch = Math.max(-.6, Math.min(.6, .6 * (1 - (2 * face.originY + face.height) / video.videoHeight)));
            const weight = 1 - Math.exp(-(now - lastFace) / 210);
            filtered = filtered ? {
              yaw: filtered.yaw + weight * (yaw - filtered.yaw),
              pitch: filtered.pitch + weight * (pitch - filtered.pitch),
            } : { yaw, pitch };
            lastFace = now;
            look(filtered);
          }
        }
        // Allow a brief occlusion before releasing eye contact.
        if (filtered && now - lastFace > 480) {
          filtered = null;
          look(null);
        }
        timer = window.setTimeout(detect, 150);
      } catch {
        fail();
      }
    }
    async function start() {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 320, height: 240, facingMode: "user" },
        audio: false,
      });
      if (closed) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.getVideoTracks()[0].onended = fail;
      video.srcObject = stream;
      await video.play();
      const { FaceDetector, FilesetResolver } = await import("@mediapipe/tasks-vision");
      const files = await FilesetResolver.forVisionTasks("/humanoid/vision");
      if (closed) return;
      detector = await FaceDetector.createFromOptions(files, {
        baseOptions: { modelAssetPath: "/humanoid/face.tflite" },
        runningMode: "VIDEO",
      });
      if (closed) {
        detector.close();
        return;
      }
      detect();
    }
    void start().catch(fail);
    const hide = () => {
      if (document.hidden) setEnabled(false);
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      stop();
    };
  }, [enabled, look]);
  return (
    <label className="flex items-center justify-between gap-2 p-2 text-xs">
      {failed ? labels[language][1] : labels[language][0]}
      <input
        type="checkbox"
        checked={enabled}
        onChange={(e) => {
          setFailed(false);
          setEnabled(e.target.checked);
        }}
      />
    </label>
  );
}
