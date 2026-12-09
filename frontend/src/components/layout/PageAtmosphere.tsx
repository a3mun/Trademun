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

function SceneDrawing({ scene }: { scene: string }) {
  const common = {
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.15,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    vectorEffect: "non-scaling-stroke" as const,
  };

  switch (scene) {
    case "market":
      return <g {...common}>
        <path d="M22 340 L100 292 L164 314 L232 220 L292 246 L365 166 L424 190 L510 92" />
        <path d="M22 382 H540 M22 422 H540 M22 462 H540" strokeDasharray="2 8" />
        {[["86", "286", "28"], ["174", "270", "46"], ["278", "218", "38"], ["390", "154", "52"], ["478", "112", "42"]].map(([x,y,h]) => <g key={x}><path d={`M${x} ${Number(y)-Number(h)/2} V${Number(y)+Number(h)/2}`} /><rect x={Number(x)-6} y={Number(y)-Number(h)/3} width="12" height={Number(h)*.66} rx="1" /></g>)}
      </g>;
    case "dashboard":
      return <g {...common}>
        <rect x="76" y="106" width="370" height="250" rx="8" />
        <path d="M76 164 H446 M76 222 H446 M76 280 H446 M198 106 V356 M322 106 V356" strokeDasharray="2 7" />
        <path d="M112 312 L166 276 L220 294 L274 226 L328 246 L388 182" />
        <circle cx="388" cy="182" r="5" />
      </g>;
    case "admin":
      return <g {...common}>
        <path d="M270 92 L392 140 V246 C392 320 340 374 270 408 C200 374 148 320 148 246 V140 Z" />
        <path d="M224 248 L258 282 L322 210" />
        <path d="M112 438 H428 M150 462 H390" strokeDasharray="2 8" />
      </g>;
    case "subscription":
      return <g {...common}>
        <rect x="104" y="148" width="350" height="230" rx="18" />
        <path d="M104 208 H454 M340 264 H454 V328 H340 Q318 328 318 306 V286 Q318 264 340 264 Z" />
        <circle cx="356" cy="296" r="6" />
        <path d="M154 260 H258 M154 292 H232 M154 324 H210" />
      </g>;
    case "editorial":
      return <g {...common}>
        <path d="M270 154 C220 116 156 112 92 134 V366 C160 344 220 348 270 386 C320 348 380 344 448 366 V134 C384 112 320 116 270 154 Z" />
        <path d="M270 154 V386 M130 184 C172 174 214 180 238 196 M130 222 C172 212 214 218 238 234 M310 196 C338 180 380 174 410 184 M310 234 C338 218 380 212 410 222" />
      </g>;
    case "knowledge":
      return <g {...common}>
        <circle cx="270" cy="264" r="144" />
        <path d="M214 216 C220 164 294 148 330 184 C370 224 344 266 300 292 C280 304 270 318 270 338" />
        <circle cx="270" cy="382" r="6" />
        <path d="M100 104 H184 M356 104 H440 M100 424 H184 M356 424 H440" strokeDasharray="2 8" />
      </g>;
    case "support":
      return <g {...common}>
        <path d="M120 268 V242 C120 158 184 96 270 96 C356 96 420 158 420 242 V268" />
        <path d="M120 252 H160 V342 H140 Q120 342 120 322 Z M420 252 H380 V342 H400 Q420 342 420 322 Z" />
        <path d="M380 340 C370 390 330 408 270 408 H236" />
        <rect x="194" y="388" width="48" height="28" rx="8" />
      </g>;
    case "extension":
      return <g {...common}>
        <path d="M132 132 H244 V184 C244 210 284 210 284 184 V132 H396 V244 H344 C318 244 318 284 344 284 H396 V396 H284 V344 C284 318 244 318 244 344 V396 H132 V284 H184 C210 284 210 244 184 244 H132 Z" />
        <path d="M164 164 H210 M318 164 H364 M164 364 H210 M318 364 H364" strokeDasharray="2 8" />
      </g>;
    case "maintenance":
      return <g {...common}>
        <path d="M334 116 C390 132 416 196 390 246 L286 350 L236 300 L340 196 C324 176 320 152 334 116 Z" />
        <path d="M236 300 L180 356 C164 372 164 398 180 414 C196 430 222 430 238 414 L294 358" />
        <circle cx="366" cy="174" r="22" />
      </g>;
    default:
      return <g {...common}>
        <circle cx="270" cy="250" r="112" />
        <circle cx="270" cy="250" r="62" />
        <path d="M270 78 V138 M270 362 V422 M98 250 H158 M382 250 H442 M148 128 L190 170 M350 330 L392 372 M392 128 L350 170 M190 330 L148 372" />
      </g>;
  }
}

export function PageAtmosphere() {
  const pathname = usePathname() || "/";
  const scene = getScene(pathname);

  useEffect(() => {
    document.body.dataset.trademunScene = scene;

    const root = document.documentElement;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const finePointer = window.matchMedia("(pointer: fine)");
    let frame = 0;
    let pointerX = 0;
    let pointerY = 0;
    let latestScroll = window.scrollY;

    const paintDepth = () => {
      frame = 0;
      const progress = Math.min(latestScroll / 900, 1);
      root.style.setProperty("--tm-scroll-shift", `${-progress * 112}px`);
      root.style.setProperty("--tm-scroll-fade", `${progress * 0.12}`);
      root.style.setProperty("--tm-depth-parallax", `${-progress * 58}px`);
      if (finePointer.matches && !reducedMotion.matches) {
        root.style.setProperty("--tm-pointer-x", `${pointerX}px`);
        root.style.setProperty("--tm-pointer-y", `${pointerY}px`);
      }
    };
    const schedulePaint = () => {
      if (!frame) frame = window.requestAnimationFrame(paintDepth);
    };
    const onScroll = () => {
      latestScroll = window.scrollY;
      schedulePaint();
    };
    const onPointerMove = (event: PointerEvent) => {
      if (!finePointer.matches || reducedMotion.matches) return;
      pointerX = ((event.clientX / Math.max(window.innerWidth, 1)) - 0.5) * 14;
      pointerY = ((event.clientY / Math.max(window.innerHeight, 1)) - 0.5) * 9;
      schedulePaint();
    };
    const onMotionPreferenceChange = () => {
      if (reducedMotion.matches) {
        pointerX = 0;
        pointerY = 0;
        root.style.setProperty("--tm-pointer-x", "0px");
        root.style.setProperty("--tm-pointer-y", "0px");
      }
      schedulePaint();
    };

    paintDepth();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    reducedMotion.addEventListener("change", onMotionPreferenceChange);

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("pointermove", onPointerMove);
      reducedMotion.removeEventListener("change", onMotionPreferenceChange);
      if (frame) window.cancelAnimationFrame(frame);
      ["--tm-scroll-shift", "--tm-scroll-fade", "--tm-depth-parallax", "--tm-pointer-x", "--tm-pointer-y"].forEach((key) => root.style.removeProperty(key));
      if (document.body.dataset.trademunScene === scene) {
        delete document.body.dataset.trademunScene;
      }
    };
  }, [scene]);

  return (
    <div className="tm-page-atmosphere" data-scene={scene} aria-hidden="true">
      <div className="tm-nebula-layer" />
      <svg className="tm-depth-vector-layer" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="tm-depth-gold" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#d6ad60" stopOpacity=".0" />
            <stop offset=".48" stopColor="#d6ad60" stopOpacity=".42" />
            <stop offset="1" stopColor="#8ab8b2" stopOpacity=".05" />
          </linearGradient>
          <linearGradient id="tm-depth-teal" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#7db5ad" stopOpacity="0" />
            <stop offset=".5" stopColor="#7db5ad" stopOpacity=".3" />
            <stop offset="1" stopColor="#7db5ad" stopOpacity="0" />
          </linearGradient>
        </defs>
        <g className="tm-depth-backplane" fill="none" stroke="url(#tm-depth-teal)" strokeWidth="1">
          <path d="M720 250 L-80 900 M720 250 L120 900 M720 250 L320 900 M720 250 L520 900 M720 250 L920 900 M720 250 L1120 900 M720 250 L1320 900 M720 250 L1520 900" />
          <path d="M0 470 Q720 390 1440 470 M0 560 Q720 460 1440 560 M0 670 Q720 540 1440 670 M0 800 Q720 630 1440 800" />
        </g>
        <g className="tm-depth-orbits" fill="none" stroke="url(#tm-depth-gold)" strokeWidth="1.15">
          <ellipse cx="720" cy="410" rx="650" ry="190" transform="rotate(-13 720 410)" />
          <ellipse cx="720" cy="410" rx="520" ry="142" transform="rotate(-13 720 410)" />
          <ellipse cx="720" cy="410" rx="390" ry="98" transform="rotate(-13 720 410)" />
          <path d="M110 300 C380 80 1010 70 1320 310" strokeDasharray="3 12" />
        </g>
        <g className="tm-depth-stars" fill="#d6ad60">
          <circle cx="210" cy="260" r="2" /><circle cx="1110" cy="190" r="1.8" />
          <circle cx="1260" cy="520" r="1.5" /><circle cx="390" cy="610" r="1.5" />
          <circle cx="880" cy="130" r="1.4" />
        </g>
      </svg>
      <div className="tm-orbit-layer" />
      <div className="tm-dust-layer" />
      {scene === "market" && (
        <svg className="tm-home-depth-grid" viewBox="0 0 1000 700" preserveAspectRatio="xMidYMid slice">
          <defs>
            <pattern id="tm-home-grid-pattern" width="64" height="64" patternUnits="userSpaceOnUse">
              <path d="M64 0 H0 V64" fill="none" stroke="#8da0a8" strokeWidth="0.8" opacity="0.22" />
              <circle cx="0" cy="0" r="1.3" fill="#b9c3c6" opacity="0.22" />
            </pattern>
          </defs>
          <rect width="1000" height="700" fill="url(#tm-home-grid-pattern)" />
          <g fill="none" stroke="#9eabb0" strokeWidth="1" opacity="0.11">
            <path d="M0 470 H1000 M0 535 H1000 M0 610 H1000 M0 690 H1000" />
            <path d="M500 390 L0 700 M500 390 L125 700 M500 390 L250 700 M500 390 L375 700 M500 390 L625 700 M500 390 L750 700 M500 390 L875 700 M500 390 L1000 700" />
          </g>
        </svg>
      )}
      <div className="tm-starfield" />
      <svg className="tm-scene-drawing" viewBox="0 0 600 520" preserveAspectRatio="xMidYMid meet">
        <g className="tm-scene-motion">
          <SceneDrawing scene={scene} />
        </g>
      </svg>
      <div className="tm-atmosphere-vignette" />
    </div>
  );
}
