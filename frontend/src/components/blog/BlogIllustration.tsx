import React from "react";

export type BlogSvgVariant =
  | "signals"
  | "nobitex"
  | "bot"
  | "psychology"
  | "risk"
  | "timeframes"
  | "oco"
  | "forex"
  | "tsetmc"
  | "transparency";

interface BlogIllustrationProps {
  variant: BlogSvgVariant;
  title: string;
  className?: string;
}

function renderVariantGraphic(variant: BlogSvgVariant) {
  switch (variant) {
    case "signals":
      return (
        <g>
          <path
            d="M70 218 C145 218, 165 110, 250 110 C335 110, 360 198, 445 198 C515 198, 535 92, 575 92"
            fill="none"
            stroke="#d6ad60"
            strokeWidth="3.5"
            strokeLinecap="round"
          />
          <path
            d="M70 238 C160 238, 185 152, 275 152 C365 152, 390 220, 470 220 C525 220, 545 142, 575 142"
            fill="none"
            stroke="#334155"
            strokeWidth="1.5"
            strokeDasharray="6 6"
          />
          {[
            { x: 120, y: 176, h: 48, t: 162, b: 238, fill: "#0f172a" },
            { x: 176, y: 138, h: 56, t: 122, b: 210, fill: "#d6ad60" },
            { x: 232, y: 102, h: 44, t: 88, b: 162, fill: "#0f172a" },
            { x: 288, y: 126, h: 52, t: 110, b: 192, fill: "#334155" },
            { x: 344, y: 158, h: 46, t: 144, b: 222, fill: "#0f172a" },
            { x: 400, y: 170, h: 38, t: 156, b: 224, fill: "#d6ad60" },
            { x: 456, y: 140, h: 64, t: 122, b: 216, fill: "#0f172a" },
            { x: 512, y: 98, h: 52, t: 82, b: 168, fill: "#d6ad60" },
          ].map((c) => (
            <g key={c.x}>
              <line x1={c.x} y1={c.t} x2={c.x} y2={c.b} stroke="#0f172a" strokeWidth="2" />
              <rect x={c.x - 10} y={c.y} width="20" height={c.h} rx="3" fill={c.fill} />
            </g>
          ))}
          <circle cx="512" cy="92" r="9" fill="#d6ad60" />
          <circle cx="512" cy="92" r="4" fill="#0f172a" />
        </g>
      );

    case "nobitex":
      return (
        <g>
          <rect x="82" y="96" width="128" height="128" rx="18" fill="#0f172a" />
          <rect x="430" y="96" width="128" height="128" rx="18" fill="#0f172a" />
          <rect x="108" y="128" width="76" height="14" rx="4" fill="#d6ad60" />
          <rect x="108" y="154" width="54" height="10" rx="4" fill="#f5f1e8" opacity="0.7" />
          <rect x="108" y="176" width="66" height="10" rx="4" fill="#f5f1e8" opacity="0.45" />
          <rect x="456" y="128" width="76" height="14" rx="4" fill="#f5f1e8" />
          <rect x="456" y="154" width="58" height="10" rx="4" fill="#d6ad60" />
          <rect x="456" y="176" width="44" height="10" rx="4" fill="#f5f1e8" opacity="0.45" />
          <path d="M210 140 L430 140" stroke="#334155" strokeWidth="2.5" strokeDasharray="7 5" />
          <path d="M210 180 L430 180" stroke="#d6ad60" strokeWidth="3" />
          <polygon points="320,86 368,108 368,162 320,210 272,162 272,108" fill="#f8f6f2" stroke="#0f172a" strokeWidth="4" />
          <polygon points="320,104 352,119 352,155 320,188 288,155 288,119" fill="#0f172a" />
          <path d="M306 146 L316 156 L336 134" fill="none" stroke="#d6ad60" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      );

    case "bot":
      return (
        <g>
          <rect x="116" y="64" width="408" height="192" rx="16" fill="#0f172a" />
          <rect x="136" y="84" width="368" height="28" rx="6" fill="#1e293b" />
          <circle cx="154" cy="98" r="5" fill="#d6ad60" />
          <circle cx="172" cy="98" r="5" fill="#64748b" />
          <circle cx="190" cy="98" r="5" fill="#475569" />
          <line x1="210" y1="168" x2="320" y2="142" stroke="#d6ad60" strokeWidth="3" />
          <line x1="320" y1="142" x2="430" y2="178" stroke="#d6ad60" strokeWidth="3" />
          <line x1="210" y1="168" x2="320" y2="210" stroke="#475569" strokeWidth="2" />
          <line x1="320" y1="210" x2="430" y2="178" stroke="#475569" strokeWidth="2" />
          <rect x="174" y="142" width="72" height="52" rx="10" fill="#f8f6f2" />
          <rect x="284" y="116" width="72" height="52" rx="10" fill="#d6ad60" />
          <rect x="394" y="152" width="72" height="52" rx="10" fill="#f8f6f2" />
          <rect x="294" y="198" width="52" height="24" rx="6" fill="#334155" />
          <circle cx="210" cy="168" r="10" fill="#0f172a" />
          <circle cx="320" cy="142" r="10" fill="#0f172a" />
          <circle cx="430" cy="178" r="10" fill="#0f172a" />
          <rect x="190" y="182" width="40" height="4" rx="2" fill="#334155" />
          <rect x="410" y="192" width="40" height="4" rx="2" fill="#334155" />
        </g>
      );

    case "psychology":
      return (
        <g>
          <circle cx="320" cy="160" r="98" fill="none" stroke="#0f172a" strokeWidth="3" />
          <circle cx="320" cy="160" r="76" fill="none" stroke="#334155" strokeWidth="1.5" strokeDasharray="5 5" />
          <circle cx="320" cy="160" r="52" fill="#0f172a" />
          <polygon points="320,96 334,158 320,148 306,158" fill="#d6ad60" />
          <polygon points="320,224 334,162 320,172 306,162" fill="#f5f1e8" />
          <circle cx="320" cy="160" r="7" fill="#0f172a" stroke="#d6ad60" strokeWidth="2.5" />
          <path
            d="M66 160 L146 160 L166 122 L188 198 L208 160 L236 160"
            fill="none"
            stroke="#d6ad60"
            strokeWidth="3.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M404 160 L432 160 L452 134 L472 184 L492 160 L574 160"
            fill="none"
            stroke="#0f172a"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      );

    case "risk":
      return (
        <g>
          <line x1="120" y1="242" x2="520" y2="242" stroke="#0f172a" strokeWidth="3.5" strokeLinecap="round" />
          <polygon points="320,242 296,268 344,268" fill="#d6ad60" />
          <rect x="136" y="182" width="44" height="60" rx="6" fill="#0f172a" />
          <rect x="198" y="150" width="44" height="92" rx="6" fill="#334155" />
          <rect x="260" y="114" width="44" height="128" rx="6" fill="#d6ad60" />
          <rect x="322" y="138" width="44" height="104" rx="6" fill="#0f172a" />
          <rect x="384" y="168" width="44" height="74" rx="6" fill="#334155" />
          <rect x="446" y="198" width="44" height="44" rx="6" fill="#d6ad60" />
          <line x1="120" y1="114" x2="520" y2="114" stroke="#0f172a" strokeWidth="2" strokeDasharray="8 6" />
          <circle cx="282" cy="114" r="8" fill="#0f172a" stroke="#f8f6f2" strokeWidth="3" />
          <rect x="410" y="66" width="110" height="32" rx="16" fill="#0f172a" />
          <rect x="428" y="79" width="74" height="6" rx="3" fill="#d6ad60" />
        </g>
      );

    case "timeframes":
      return (
        <g>
          <rect x="86" y="200" width="96" height="52" rx="8" fill="#334155" />
          <rect x="202" y="162" width="96" height="90" rx="8" fill="#0f172a" />
          <rect x="318" y="118" width="96" height="134" rx="8" fill="#334155" />
          <rect x="434" y="72" width="120" height="180" rx="8" fill="#0f172a" />
          <rect x="102" y="218" width="64" height="6" rx="3" fill="#f5f1e8" opacity="0.6" />
          <rect x="218" y="182" width="64" height="6" rx="3" fill="#d6ad60" />
          <rect x="218" y="198" width="44" height="6" rx="3" fill="#f5f1e8" opacity="0.5" />
          <rect x="334" y="138" width="64" height="6" rx="3" fill="#f5f1e8" opacity="0.7" />
          <rect x="334" y="154" width="48" height="6" rx="3" fill="#d6ad60" />
          <rect x="454" y="96" width="80" height="8" rx="4" fill="#d6ad60" />
          <rect x="454" y="116" width="56" height="6" rx="3" fill="#f5f1e8" opacity="0.6" />
          <path d="M134 188 L250 150 L366 106 L494 60" fill="none" stroke="#d6ad60" strokeWidth="3.5" strokeLinecap="round" />
          <circle cx="134" cy="188" r="6" fill="#0f172a" stroke="#d6ad60" strokeWidth="2" />
          <circle cx="250" cy="150" r="6" fill="#0f172a" stroke="#d6ad60" strokeWidth="2" />
          <circle cx="366" cy="106" r="6" fill="#0f172a" stroke="#d6ad60" strokeWidth="2" />
          <circle cx="494" cy="60" r="7" fill="#d6ad60" />
        </g>
      );

    case "oco":
      return (
        <g>
          <line x1="92" y1="88" x2="548" y2="88" stroke="#d6ad60" strokeWidth="3.5" strokeDasharray="8 6" />
          <line x1="92" y1="160" x2="548" y2="160" stroke="#0f172a" strokeWidth="4" />
          <line x1="92" y1="232" x2="548" y2="232" stroke="#334155" strokeWidth="3" strokeDasharray="8 6" />
          <path d="M180 88 L152 88 L152 232 L180 232" fill="none" stroke="#0f172a" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M460 88 L488 88 L488 232 L460 232" fill="none" stroke="#0f172a" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M196 188 L266 138 L330 164 L402 98 L444 114" fill="none" stroke="#0f172a" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
          <rect x="278" y="68" width="84" height="36" rx="18" fill="#d6ad60" />
          <text x="320" y="92" textAnchor="middle" fill="#0f172a" fontSize="14" fontWeight="700" fontFamily="sans-serif">TP</text>
          <rect x="278" y="142" width="84" height="36" rx="18" fill="#0f172a" />
          <text x="320" y="166" textAnchor="middle" fill="#f8f6f2" fontSize="14" fontWeight="700" fontFamily="sans-serif">OCO</text>
          <rect x="278" y="214" width="84" height="36" rx="18" fill="#334155" />
          <text x="320" y="238" textAnchor="middle" fill="#f8f6f2" fontSize="14" fontWeight="700" fontFamily="sans-serif">SL</text>
        </g>
      );

    case "forex":
      return (
        <g>
          <circle cx="256" cy="160" r="88" fill="#0f172a" opacity="0.94" />
          <circle cx="384" cy="160" r="88" fill="none" stroke="#d6ad60" strokeWidth="8" />
          <circle cx="384" cy="160" r="64" fill="#f8f6f2" stroke="#334155" strokeWidth="2" />
          <path d="M214 112 A96 96 0 0 1 426 112" fill="none" stroke="#d6ad60" strokeWidth="3" strokeLinecap="round" />
          <path d="M426 208 A96 96 0 0 1 214 208" fill="none" stroke="#0f172a" strokeWidth="3" strokeLinecap="round" />
          <polygon points="428,116 414,108 424,96" fill="#d6ad60" />
          <polygon points="212,204 226,212 216,224" fill="#0f172a" />
          <text x="242" y="168" textAnchor="middle" fill="#d6ad60" fontSize="28" fontWeight="700" fontFamily="sans-serif">€</text>
          <text x="384" y="168" textAnchor="middle" fill="#0f172a" fontSize="28" fontWeight="700" fontFamily="sans-serif">$</text>
        </g>
      );

    case "tsetmc":
      return (
        <g>
          <rect x="88" y="236" width="464" height="14" rx="4" fill="#0f172a" />
          <rect x="116" y="114" width="52" height="122" rx="6" fill="#0f172a" />
          <rect x="188" y="148" width="52" height="88" rx="6" fill="#334155" />
          <rect x="260" y="92" width="52" height="144" rx="6" fill="#0f172a" />
          <rect x="332" y="132" width="52" height="104" rx="6" fill="#334155" />
          <rect x="424" y="176" width="104" height="48" rx="8" fill="#d6ad60" stroke="#0f172a" strokeWidth="3" />
          <rect x="440" y="132" width="76" height="42" rx="8" fill="#d6ad60" stroke="#0f172a" strokeWidth="3" />
          <line x1="128" y1="86" x2="508" y2="86" stroke="#334155" strokeWidth="1.5" strokeDasharray="5 5" />
          <circle cx="286" cy="86" r="8" fill="#d6ad60" stroke="#0f172a" strokeWidth="2.5" />
          <circle cx="478" cy="153" r="6" fill="#0f172a" />
        </g>
      );

    case "transparency":
      return (
        <g>
          {[0, 1, 2, 3].map((row) =>
            [0, 1, 2, 3, 4].map((col) => {
              const x = 128 + col * 76;
              const y = 78 + row * 44;
              const highlighted = (row === 1 && col === 2) || (row === 2 && col === 3) || (row === 0 && col === 1);
              return (
                <rect
                  key={`${row}-${col}`}
                  x={x}
                  y={y}
                  width="56"
                  height="28"
                  rx="6"
                  fill={highlighted ? "#d6ad60" : "#0f172a"}
                  opacity={highlighted ? 0.95 : 0.14}
                />
              );
            })
          )}
          <circle cx="348" cy="154" r="64" fill="#f8f6f2" fillOpacity="0.88" stroke="#0f172a" strokeWidth="5" />
          <circle cx="348" cy="154" r="46" fill="none" stroke="#d6ad60" strokeWidth="2.5" strokeDasharray="6 4" />
          <path d="M326 155 L342 171 L374 137" fill="none" stroke="#0f172a" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
          <line x1="396" y1="202" x2="454" y2="254" stroke="#0f172a" strokeWidth="10" strokeLinecap="round" />
          <line x1="398" y1="204" x2="446" y2="246" stroke="#d6ad60" strokeWidth="3" strokeLinecap="round" />
        </g>
      );
  }
}

export default function BlogIllustration({
  variant,
  title,
  className = "",
}: BlogIllustrationProps) {
  const gradientId = `trademun-blog-bg-${variant}`;
  const gridId = `trademun-blog-grid-${variant}`;

  return (
    <svg
      viewBox="0 0 640 320"
      role="img"
      aria-label={title}
      className={`w-full h-auto block rounded-xl border border-[#d6ad60]/30 ${className}`.trim()}
      xmlns="http://www.w3.org/2000/svg"
    >
      <defs>
        <linearGradient id={gradientId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#f8f6f2" />
          <stop offset="55%" stopColor="#f5f1e8" />
          <stop offset="100%" stopColor="#efe9dc" />
        </linearGradient>
        <pattern id={gridId} width="32" height="32" patternUnits="userSpaceOnUse">
          <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#334155" strokeWidth="0.6" strokeOpacity="0.12" />
        </pattern>
      </defs>

      <rect width="640" height="320" fill={`url(#${gradientId})`} />
      <rect width="640" height="320" fill={`url(#${gridId})`} />

      <rect x="20" y="20" width="600" height="280" rx="16" fill="none" stroke="#0f172a" strokeOpacity="0.12" strokeWidth="1.5" />
      <rect x="36" y="36" width="44" height="4" rx="2" fill="#d6ad60" />
      <circle cx="592" cy="38" r="4" fill="#0f172a" opacity="0.55" />
      <circle cx="576" cy="38" r="4" fill="#d6ad60" />

      {renderVariantGraphic(variant)}
    </svg>
  );
}
