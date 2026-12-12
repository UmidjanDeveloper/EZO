/**
 * Browser security policy for the Hamroh web app.
 *
 * The owner's API token lives in this origin's storage, so the policy limits what an
 * injected script could do: scripts run only with this request's nonce (Next.js adds it
 * to its own scripts), the page talks only to itself, the Hamroh API and the live-voice
 * providers, loads no third-party resources and cannot be framed.
 */
const ELEVENLABS_ORIGINS = [
  "https://api.elevenlabs.io",
  "wss://api.elevenlabs.io",
  "https://livekit.rtc.elevenlabs.io",
  "wss://livekit.rtc.elevenlabs.io",
].join(" ");

export function contentSecurityPolicy(nonce: string, apiOrigin: string, dev = false): string {
  const api = apiOrigin ? ` ${apiOrigin}` : "";
  const directives = [
    "default-src 'self'",
    // blob: lets the clap AudioWorklet load its module (made by the page itself, never fetched).
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic' blob: 'wasm-unsafe-eval'${dev ? " 'unsafe-eval'" : ""}`,
    // React sets style attributes (animations, sizes); styles cannot run code.
    "style-src 'self' 'unsafe-inline'",
    `img-src 'self' blob: data:${api}`,
    `media-src 'self' blob:${api}`,
    // Live voice: Gemini Live's socket (single-use token from the API) and the owner's
    // ElevenLabs agent (its API and LiveKit WebRTC signalling, conversation token from the API).
    `connect-src 'self'${api} wss://generativelanguage.googleapis.com ${ELEVENLABS_ORIGINS}${dev ? " ws: wss:" : ""}`,
    "font-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  if (apiOrigin.startsWith("https://")) directives.push("upgrade-insecure-requests");
  return directives.join("; ");
}

export const STATIC_SECURITY_HEADERS: Readonly<Record<string, string>> = {
  "X-Frame-Options": "DENY",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  // The microphone (voice mode, clap) is used on this origin only; camera access is opt-in for local gaze tracking.
  "Permissions-Policy": "camera=(self), geolocation=(), payment=(), usb=(), microphone=(self)",
};
