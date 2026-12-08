import type { MetadataRoute } from "next";

/** Makes Optimus installable: "Add to Home Screen" on iPhone, "Install" in Chrome/Edge. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Optimus",
    short_name: "Optimus",
    description: "Optimus — Sen bilan o‘sadigan shaxsiy sun’iy intellekt.",
    lang: "uz",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "any",
    background_color: "#030814",
    theme_color: "#0a0b0f",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512-maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
