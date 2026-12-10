"use client";

import { useEffect } from "react";

export function PWAServiceWorker() {
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;

    let timer: ReturnType<typeof setTimeout> | undefined;
    const registerWhenIdle = () => {
      timer = setTimeout(() => {
        void navigator.serviceWorker
          .register("/sw.js", { scope: "/" })
          .catch(() => undefined);
      }, 1200);
    };

    if (document.readyState === "complete") {
      registerWhenIdle();
    } else {
      window.addEventListener("load", registerWhenIdle, { once: true });
    }

    return () => {
      window.removeEventListener("load", registerWhenIdle);
      if (timer) clearTimeout(timer);
    };
  }, []);

  return null;
}
