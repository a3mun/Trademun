"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";

function getScene(pathname: string) {
  if (pathname === "/") return "market";
  if (pathname.startsWith("/dashboard")) return "dashboard";
  if (pathname.startsWith("/admin")) return "admin";
  if (pathname.startsWith("/subscription") || pathname.startsWith("/payment-result")) return "subscription";
  if (pathname.startsWith("/about")) return "editorial";
  if (pathname.startsWith("/faq")) return "knowledge";
  if (pathname.startsWith("/contact")) return "support";
  if (pathname.startsWith("/extension")) return "extension";
  if (pathname.startsWith("/maintenance")) return "maintenance";
  if (pathname.startsWith("/login")) return "login";
  return "default";
}

/** Static CSS-only atmosphere: no SVG scene tree, animation, or scroll listener. */
export function PageAtmosphere() {
  const pathname = usePathname() || "/";
  const scene = getScene(pathname);

  useEffect(() => {
    document.body.dataset.trademunScene = scene;
    return () => {
      if (document.body.dataset.trademunScene === scene) {
        delete document.body.dataset.trademunScene;
      }
    };
  }, [scene]);

  return <div className="tm-page-atmosphere" data-scene={scene} aria-hidden="true" />;
}
