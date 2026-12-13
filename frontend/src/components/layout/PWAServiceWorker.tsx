"use client";

import { useEffect } from "react";

export function PWAServiceWorker() {
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;

    // A service worker must never cache Turbopack/Webpack development chunks.
    // Remove any registration and only this app's static cache on localhost.
    if (process.env.NODE_ENV !== "production") {
      void navigator.serviceWorker
        .getRegistrations()
        .then((registrations) =>
          Promise.all(registrations.map((registration) => registration.unregister())),
        )
        .catch(() => undefined);

      if (typeof caches !== "undefined") {
        void caches
          .keys()
          .then((keys) =>
            Promise.all(
              keys
                .filter((key) => key.startsWith("trademun-static-"))
                .map((key) => caches.delete(key)),
            ),
          )
          .catch(() => undefined);
      }

      return;
    }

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
