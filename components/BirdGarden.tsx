"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";

/*
  A few small Korean birds feeding along the bottom of every page (add ?birds to any URL
  for the species gallery). This wrapper is all that ships with the page: three.js and the
  models load once the browser is idle, so they never delay the content.
*/
export function BirdGarden() {
  const hostRef = useRef<HTMLDivElement>(null);
  const pathname = usePathname();
  const hidden = pathname?.startsWith("/admin") || pathname?.startsWith("/studio");

  useEffect(() => {
    const host = hostRef.current;
    if (!host || hidden) return;
    const stop = new AbortController();
    const start = async () => {
      if (new URLSearchParams(window.location.search).has("birds")) (await import("./birds/gallery")).startGallery(host, stop.signal).catch(console.error);
      else (await import("./birds/garden")).startGarden(host, stop.signal).catch(console.error);
    };
    const boot = () => { if (!stop.signal.aborted) void start(); };
    if ("requestIdleCallback" in window) { const id = window.requestIdleCallback(boot, { timeout: 2500 }); stop.signal.addEventListener("abort", () => window.cancelIdleCallback(id)); }
    else { const id = setTimeout(boot, 600); stop.signal.addEventListener("abort", () => clearTimeout(id)); }
    return () => stop.abort();
  }, [hidden]);

  if (hidden) return null;
  return <div ref={hostRef} className="bird-garden" aria-hidden="true" />;
}
