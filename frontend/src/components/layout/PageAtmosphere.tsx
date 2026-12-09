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
  return "default";
}

export function PageAtmosphere() {
  const pathname = usePathname() || "/";
  const isLogin = pathname.startsWith("/login");
  const scene = getScene(pathname);

  useEffect(() => {
    if (isLogin) {
      delete document.body.dataset.trademunScene;
      return;
    }

    document.body.dataset.trademunScene = scene;
    return () => {
      if (document.body.dataset.trademunScene === scene) {
        delete document.body.dataset.trademunScene;
      }
    };
  }, [isLogin, scene]);

  if (isLogin) return null;

  return (
    <div className="tm-page-atmosphere" data-scene={scene} aria-hidden="true">
      <div className="tm-atmosphere-glow tm-atmosphere-glow-primary" />
      <div className="tm-atmosphere-glow tm-atmosphere-glow-secondary" />
      <div className="tm-atmosphere-grid" />
      <div className="tm-atmosphere-depth" />
      <div className="tm-atmosphere-vignette" />
    </div>
  );
}
