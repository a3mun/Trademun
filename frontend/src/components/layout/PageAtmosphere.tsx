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
      <svg className="tm-atmosphere-chart" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="tm-atmosphere-line" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#d6ad60" stopOpacity="0.04" />
            <stop offset="48%" stopColor="#d6ad60" stopOpacity="0.42" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0.12" />
          </linearGradient>
          <linearGradient id="tm-atmosphere-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#d6ad60" stopOpacity="0.075" />
            <stop offset="100%" stopColor="#d6ad60" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          className="tm-atmosphere-chart-fill"
          d="M-40 680 C120 620 145 700 270 585 S430 640 545 500 S690 560 805 390 S970 460 1080 300 S1270 355 1480 145 L1480 920 L-40 920 Z"
          fill="url(#tm-atmosphere-fill)"
        />
        <path
          className="tm-atmosphere-chart-line"
          d="M-40 680 C120 620 145 700 270 585 S430 640 545 500 S690 560 805 390 S970 460 1080 300 S1270 355 1480 145"
          fill="none"
          stroke="url(#tm-atmosphere-line)"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <div className="tm-atmosphere-horizon" />
    </div>
  );
}
