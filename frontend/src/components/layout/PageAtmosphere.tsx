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
    case "login":
      return <g {...common}>
        <path d="M92 310 C150 310 158 250 214 250 S278 178 334 178 S398 116 452 116" />
        <path d="M92 354 H452 M132 394 H412" strokeDasharray="2 9" />
        <circle cx="214" cy="250" r="7" />
        <circle cx="334" cy="178" r="7" />
        <circle cx="452" cy="116" r="7" />
        <path d="M214 250 L214 326 M334 178 L334 326 M452 116 L452 326" strokeDasharray="2 8" />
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
    let frame = 0;
    let latestScroll = window.scrollY;

    const paintDepth = () => {
      frame = 0;
      const progress = Math.min(latestScroll / 1200, 1);
      root.style.setProperty("--tm-scroll-shift", reducedMotion.matches ? "0px" : `${-progress * 44}px`);
      root.style.setProperty("--tm-scroll-fade", `${progress * 0.012}`);
    };
    const schedulePaint = () => {
      if (!frame) frame = window.requestAnimationFrame(paintDepth);
    };
    const onScroll = () => {
      latestScroll = window.scrollY;
      schedulePaint();
    };

    paintDepth();
    window.addEventListener("scroll", onScroll, { passive: true });

    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
      ["--tm-scroll-shift", "--tm-scroll-fade"].forEach((key) => root.style.removeProperty(key));
      if (document.body.dataset.trademunScene === scene) {
        delete document.body.dataset.trademunScene;
      }
    };
  }, [scene]);

  return (
    <div className="tm-page-atmosphere" data-scene={scene} aria-hidden="true">
      <svg className="tm-scene-drawing" viewBox="0 0 540 520" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
        <g className="tm-scene-motion">
          <SceneDrawing scene={scene} />
        </g>
      </svg>
      <svg className="tm-neural-mesh" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <g className="tm-neural-links">
          <path d="M180 620 L330 520 L480 590 L650 440 L820 500 L980 360" />
          <path d="M330 520 L360 340 L520 260 L650 440 L780 250 L980 360 L1130 250" />
          <path d="M820 500 L900 660 L1080 590 L1240 690" />
        </g>
        <g className="tm-neural-nodes">
          <circle cx="180" cy="620" r="3" /><circle cx="330" cy="520" r="4" />
          <circle cx="480" cy="590" r="2.5" /><circle cx="650" cy="440" r="4" />
          <circle cx="820" cy="500" r="3" /><circle cx="980" cy="360" r="4" />
          <circle cx="360" cy="340" r="2.5" /><circle cx="520" cy="260" r="3" />
          <circle cx="780" cy="250" r="2.5" /><circle cx="1130" cy="250" r="3" />
          <circle cx="900" cy="660" r="2.5" /><circle cx="1080" cy="590" r="3" />
          <circle cx="1240" cy="690" r="2.5" />
        </g>
      </svg>
      <svg className="tm-floating-candles" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <g className="candle-plane candle-plane--far" transform="translate(0 0) scale(1.12)">
          <g className="candle-wick" fill="none">
            <path className="candle-up" d="M170 160 V292 M170 190 V258 M520 90 V250 M520 130 V210 M1130 130 V310 M1130 180 V270" />
            <path className="candle-down" d="M310 80 V230 M310 120 V194 M890 70 V220 M890 112 V184 M1280 250 V420 M1280 292 V372" />
          </g>
          <rect className="candle-up" x="162" y="202" width="16" height="46" rx="2" />
          <rect className="candle-up" x="512" y="148" width="16" height="58" rx="2" />
          <rect className="candle-up" x="1122" y="202" width="16" height="52" rx="2" />
          <rect className="candle-down" x="302" y="132" width="16" height="48" rx="2" />
          <rect className="candle-down" x="882" y="122" width="16" height="42" rx="2" />
          <rect className="candle-down" x="1272" y="310" width="16" height="48" rx="2" />
        </g>
        <g className="candle-plane candle-plane--mid">
          <g fill="none" className="candle-wick">
            <path className="candle-up" d="M90 480 V650 M90 520 V610 M430 360 V520 M430 390 V485 M1010 430 V620 M1010 470 V570 M1370 510 V690" />
            <path className="candle-down" d="M250 390 V560 M250 430 V520 M700 300 V470 M700 340 V430 M1190 390 V560" />
          </g>
          <rect className="candle-up" x="82" y="540" width="16" height="60" rx="2" />
          <rect className="candle-up" x="422" y="410" width="16" height="58" rx="2" />
          <rect className="candle-up" x="1002" y="490" width="16" height="64" rx="2" />
          <rect className="candle-up" x="1362" y="560" width="16" height="62" rx="2" />
          <rect className="candle-down" x="242" y="445" width="16" height="52" rx="2" />
          <rect className="candle-down" x="692" y="350" width="16" height="64" rx="2" />
          <rect className="candle-down" x="1182" y="430" width="16" height="58" rx="2" />
        </g>
        <g className="candle-plane candle-plane--near">
          <g fill="none" className="candle-wick">
            <path className="candle-up" d="M350 660 V820 M350 690 V785 M820 570 V760 M820 610 V720 M1240 650 V830" />
            <path className="candle-down" d="M570 600 V760 M570 630 V720 M1080 590 V760" />
          </g>
          <rect className="candle-up" x="342" y="700" width="16" height="62" rx="2" />
          <rect className="candle-up" x="812" y="630" width="16" height="66" rx="2" />
          <rect className="candle-up" x="1232" y="690" width="16" height="68" rx="2" />
          <rect className="candle-down" x="562" y="640" width="16" height="56" rx="2" />
          <rect className="candle-down" x="1072" y="630" width="16" height="58" rx="2" />
        </g>
      </svg>
      <svg className="tm-coin-bubbles" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        <g className="tm-coin-plane tm-coin-plane--far">
          <circle cx="390" cy="270" r="17" />
          <circle cx="390" cy="270" r="12" />
          <path d="M383 270h14 M390 263v14" />
          <circle cx="1090" cy="390" r="13" />
          <circle cx="1090" cy="390" r="9" />
          <path d="M1085 390h10 M1090 385v10" />
        </g>
        <g className="tm-coin-plane tm-coin-plane--near">
          <circle cx="760" cy="735" r="23" />
          <circle cx="760" cy="735" r="17" />
          <path d="M751 735h18 M760 726v18" />
          <circle cx="1320" cy="180" r="19" />
          <circle cx="1320" cy="180" r="14" />
          <path d="M1313 180h14 M1320 173v14" />
        </g>
      </svg>

    </div>
  );
}
