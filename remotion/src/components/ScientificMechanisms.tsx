import React from "react";
import { Lottie } from "@remotion/lottie";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import scienceOrbitData from "../lottie/scienceOrbit.json";
import type { MechanismVisual } from "../types";

const PALETTE: Record<string, { primary: string; secondary: string; glow: string }> = {
  blue: { primary: "#3884FF", secondary: "#38D9FF", glow: "rgba(56, 132, 255, 0.38)" },
  cyan: { primary: "#38D9FF", secondary: "#7CF0FF", glow: "rgba(56, 217, 255, 0.38)" },
  green: { primary: "#24C47C", secondary: "#7DFFBD", glow: "rgba(36, 196, 124, 0.38)" },
  orange: { primary: "#FF842A", secondary: "#FFD633", glow: "rgba(255, 132, 42, 0.38)" },
  amber: { primary: "#FFC41C", secondary: "#FFF0A6", glow: "rgba(255, 196, 28, 0.38)" },
  red: { primary: "#EE425C", secondary: "#FF8599", glow: "rgba(238, 66, 92, 0.38)" },
  purple: { primary: "#8B5CF6", secondary: "#C4B5FD", glow: "rgba(139, 92, 246, 0.38)" },
};

function getTheme(accent?: string | null, discipline?: string) {
  if (accent && PALETTE[accent]) return PALETTE[accent];
  if (discipline === "fisika") return PALETTE.blue;
  if (discipline === "biologi") return PALETTE.green;
  if (discipline === "medisinal") return PALETTE.red;
  if (discipline === "matematika") return PALETTE.purple;
  return PALETTE.cyan;
}

function wrapSvgLines(raw: string, maxChars: number, maxLines = 2): string[] {
  const words = (raw || "").trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return [""];
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    const cand = cur ? `${cur} ${w}` : w;
    if (cand.length <= maxChars) {
      cur = cand;
    } else {
      if (cur) {
        lines.push(cur);
        cur = w;
      } else {
        lines.push(w);
        cur = "";
      }
      if (lines.length >= maxLines) break;
    }
  }
  if (cur && lines.length < maxLines) {
    lines.push(cur);
  } else if (cur && lines.length === maxLines) {
    lines[maxLines - 1] = `${lines[maxLines - 1]} ${cur}`.trim();
  }
  return lines.slice(0, maxLines);
}

const SvgText: React.FC<{
  text: string;
  x: number;
  y: number;
  fill: string;
  fontSize?: number;
  fontWeight?: number;
  textAnchor?: "start" | "middle" | "end";
  maxChars?: number;
  maxLines?: number;
  lineHeight?: number;
}> = ({
  text,
  x,
  y,
  fill,
  fontSize = 20,
  fontWeight = 800,
  textAnchor = "middle",
  maxChars = 14,
  maxLines = 2,
  lineHeight = 1.18,
}) => {
  const lines = wrapSvgLines(text, maxChars, maxLines);
  const effSize = lines.length > 1 ? Math.max(15, fontSize - 2) : text.length > maxChars - 1 ? Math.max(15, fontSize - 2) : fontSize;
  const step = effSize * lineHeight;
  const startY = y - ((lines.length - 1) * step) / 2;
  return (
    <text x={x} y={startY} fill={fill} fontSize={effSize} fontWeight={fontWeight} textAnchor={textAnchor}>
      {lines.map((ln, idx) => (
        <tspan key={idx} x={x} dy={idx === 0 ? 0 : step}>
          {ln}
        </tspan>
      ))}
    </text>
  );
};

interface Props {
  mechanism: MechanismVisual;
  discipline: string;
  variant: "overlay" | "full_canvas";
}

export const ScientificMechanismCard: React.FC<Props> = ({
  mechanism,
  discipline,
  variant,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const theme = getTheme(mechanism.accent_color, discipline);
  const enter = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 130, mass: 0.7 },
  });
  const tSec = frame / fps;
  const isFull = variant === "full_canvas";

  const svgW = 860;
  const svgH = isFull ? 480 : 250;

  const renderScientificDiagram = () => {
    const k = mechanism.kind;
    const cx = svgW / 2;
    const cy = svgH / 2;
    const scaleY = isFull ? 1.25 : 0.95;

    switch (k) {
      case "electron_transfer":
      case "redox_reaction": {
        const travel = (tSec * 0.75) % 1;
        const ex = interpolate(travel, [0, 1], [235, 625]);
        const ey = cy - Math.sin(travel * Math.PI) * 95;
        return (
          <g>
            {/* Donor / Anoda orbital */}
            <circle cx={210} cy={cy} r={68 * scaleY} fill="rgba(56,217,255,0.14)" stroke={theme.secondary} strokeWidth={4} />
            <circle cx={210} cy={cy} r={44 * scaleY} fill="none" stroke={theme.secondary} strokeDasharray="7 6" strokeWidth={2.5} opacity={0.65} />
            <SvgText text={mechanism.actor_a} x={210} y={cy - 10} fill="#FFFFFF" fontSize={20} maxChars={12} />
            <text x={210} y={cy + 28} fill={theme.secondary} fontSize={15} fontWeight={700} textAnchor="middle">Donor e⁻</text>

            {/* Curved redox vector path */}
            <path
              d={`M 235 ${cy - 30} Q ${cx} ${cy - 135} 625 ${cy - 30}`}
              fill="none"
              stroke={theme.primary}
              strokeWidth={4}
              strokeDasharray="10 8"
            />
            <polygon points={`630,${cy - 26} 610,${cy - 42} 618,${cy - 18}`} fill={theme.primary} />

            {/* Animated Electron packet */}
            <circle cx={ex} cy={ey} r={18} fill="#FFD633" stroke="#0B1221" strokeWidth={4} />
            <text x={ex} y={ey + 6} fill="#0B1221" fontSize={18} fontWeight={900} textAnchor="middle">e⁻</text>

            {/* Acceptor / Katoda orbital */}
            <circle cx={650} cy={cy} r={68 * scaleY} fill="rgba(255,132,42,0.16)" stroke="#FF842A" strokeWidth={4} />
            <SvgText text={mechanism.actor_b || "Akseptor"} x={650} y={cy - 10} fill="#FFFFFF" fontSize={20} maxChars={12} />
            <text x={650} y={cy + 28} fill="#FFD633" fontSize={15} fontWeight={700} textAnchor="middle">Reduksi</text>
          </g>
        );
      }

      case "receptor_binding": {
        const dock = interpolate(Math.sin(tSec * 2.4), [-1, 1], [0.15, 1]);
        const ligandX = interpolate(dock, [0, 1], [195, 420]);
        const pulse = dock > 0.8 ? (dock - 0.8) * 5 : 0;
        return (
          <g>
            {/* Cell Membrane Bilayer */}
            <rect x={435} y={24} width={38} height={svgH - 48} rx={18} fill="rgba(56,217,255,0.18)" stroke={theme.secondary} strokeWidth={3} />
            {/* Receptor Pocket Lock */}
            <path
              d={`M 435 ${cy - 68} L 520 ${cy - 68} L 520 ${cy - 32} L 470 ${cy - 32} L 470 ${cy + 32} L 520 ${cy + 32} L 520 ${cy + 68} L 435 ${cy + 68} Z`}
              fill={theme.primary}
              stroke="#FFFFFF"
              strokeWidth={3.5}
            />
            <SvgText text={mechanism.actor_b || "Reseptor"} x={480} y={cy + 92} fill={theme.secondary} fontSize={17} maxChars={16} />
            {/* Ligand Key */}
            <g transform={`translate(${ligandX}, ${cy})`}>
              <path d="M -98 -32 L 32 -32 L 32 -18 L 64 -18 L 64 18 L 32 18 L 32 32 L -98 32 Z" fill="#FFD633" stroke="#0B1221" strokeWidth={4} />
              <SvgText text={mechanism.actor_a} x={-33} y={2} fill="#0B1221" fontSize={16} fontWeight={900} maxChars={11} />
            </g>
            {/* Signal cascade wave */}
            <circle cx={585} cy={cy} r={22 + pulse * 44} fill="none" stroke="#24C47C" strokeWidth={4} opacity={Math.max(0, 1 - pulse)} />
            <SvgText text={mechanism.result} x={715} y={cy + 2} fill="#7DFFBD" fontSize={19} maxChars={14} />
          </g>
        );
      }

      case "osmosis_membrane": {
        const waterDots = [0, 1, 2, 3, 4].map((i) => {
          const p = ((tSec * 0.55 + i * 0.2) % 1);
          const x = interpolate(p, [0, 1], [150, 700]);
          const y = cy + Math.sin(i * 1.9 + tSec * 3) * 52;
          return { x, y };
        });
        return (
          <g>
            {/* Low conc vs High conc */}
            <rect x={80} y={40} width={310} height={svgH - 80} rx={16} fill="rgba(56,217,255,0.08)" stroke="rgba(56,217,255,0.35)" strokeWidth={2} />
            <rect x={470} y={40} width={310} height={svgH - 80} rx={16} fill="rgba(255,196,28,0.10)" stroke="rgba(255,196,28,0.35)" strokeWidth={2} />
            {/* Phospholipid Membrane Pore Column */}
            {[0, 1, 2, 3, 4].map((row) => {
              const py = 54 + row * ((svgH - 108) / 4.2);
              if (row === 2) {
                return (
                  <g key={row}>
                    <rect x={408} y={py - 12} width={44} height={42} rx={8} fill="rgba(36,196,124,0.28)" stroke="#24C47C" strokeWidth={3} />
                  </g>
                );
              }
              return (
                <g key={row}>
                  <circle cx={420} cy={py} r={10} fill="#38D9FF" />
                  <circle cx={440} cy={py} r={10} fill="#38D9FF" />
                  <line x1={420} y1={py + 10} x2={420} y2={py + 22} stroke="#94A3B8" strokeWidth={2} />
                  <line x1={440} y1={py + 10} x2={440} y2={py + 22} stroke="#94A3B8" strokeWidth={2} />
                </g>
              );
            })}
            {/* H2O Bent Molecules migrating */}
            {waterDots.map((d, i) => (
              <g key={i} transform={`translate(${d.x}, ${d.y})`}>
                <circle cx={0} cy={0} r={12} fill="#EE425C" stroke="#FFFFFF" strokeWidth={2} />
                <circle cx={-12} cy={10} r={7} fill="#FFFFFF" />
                <circle cx={12} cy={10} r={7} fill="#FFFFFF" />
              </g>
            ))}
            <text x={225} y={68} fill="#7CF0FF" fontSize={18} fontWeight={700} textAnchor="middle">H₂O Tinggi</text>
            <text x={635} y={68} fill="#FFD633" fontSize={18} fontWeight={700} textAnchor="middle">Zat Terlarut Pekat</text>
          </g>
        );
      }

      case "protein_cleavage": {
        const cutPos = interpolate((tSec * 0.45) % 1, [0, 1], [160, 680]);
        const nodes = [0, 1, 2, 3, 4, 5, 6];
        return (
          <g>
            {nodes.map((n, idx) => {
              const nx = 155 + n * 92;
              const separated = nx < cutPos - 15;
              const ny = cy + (separated ? -22 : 12) + Math.sin(tSec * 3 + n) * 8;
              const nextNx = nx + 92;
              return (
                <g key={n}>
                  {idx < nodes.length - 1 && Math.abs(nx + 46 - cutPos) > 40 && (
                    <line x1={nx} y1={ny} x2={nextNx} y2={cy + (nextNx < cutPos - 15 ? -22 : 12)} stroke="#94A3B8" strokeWidth={6} />
                  )}
                  <circle cx={nx} cy={ny} r={24} fill={separated ? "#24C47C" : theme.primary} stroke="#FFFFFF" strokeWidth={3} />
                  <text x={nx} y={ny + 6} fill="#FFFFFF" fontSize={16} fontWeight={800} textAnchor="middle">AA</text>
                </g>
              );
            })}
            {/* Protease Enzyme Wedge */}
            <g transform={`translate(${cutPos}, ${cy - 48})`}>
              <polygon points="-28,-22 28,-22 0,34" fill="#FFD633" stroke="#0B1221" strokeWidth={3.5} />
              <text x={0} y={-32} fill="#FFD633" fontSize={18} fontWeight={800} textAnchor="middle">Enzim</text>
            </g>
          </g>
        );
      }

      case "phase_transition": {
        const heat = interpolate(Math.sin(tSec * 1.4), [-1, 1], [0.1, 1]);
        const particles = Array.from({ length: 10 }, (_, i) => {
          const baseX = 330 + (i % 5) * 82;
          const baseY = cy - 35 + Math.floor(i / 5) * 65;
          const amp = 10 + heat * 62;
          const px = baseX + Math.sin(tSec * (3 + heat * 6) + i * 1.7) * amp;
          const py = baseY + Math.cos(tSec * (3.5 + heat * 6) + i * 2.3) * amp * 0.85;
          return { px, py };
        });
        const thermH = 140 * heat;
        return (
          <g>
            {/* Thermometer */}
            <rect x={120} y={cy - 90} width={34} height={155} rx={17} fill="#0F172A" stroke="#FFFFFF" strokeWidth={3} />
            <rect x={127} y={cy + 60 - thermH} width={20} height={thermH} rx={10} fill="#EE425C" />
            <circle cx={137} cy={cy + 78} r={26} fill="#EE425C" stroke="#FFFFFF" strokeWidth={3} />
            <text x={137} y={cy - 105} fill="#FFD633" fontSize={19} fontWeight={800} textAnchor="middle">ΔT / Kalor</text>

            {/* Expanding Particles Box */}
            <rect x={245} y={35} width={520} height={svgH - 70} rx={20} fill="rgba(255,132,42,0.10)" stroke={theme.primary} strokeWidth={3} />
            {particles.map((p, i) => (
              <circle key={i} cx={p.px} cy={p.py} r={14} fill={heat > 0.6 ? "#FF842A" : "#38D9FF"} stroke="#FFFFFF" strokeWidth={2.5} />
            ))}
          </g>
        );
      }

      case "surface_surfactant": {
        const lift = interpolate(Math.sin(tSec * 1.6), [-1, 1], [0, -52]);
        const angleList = Array.from({ length: 10 }, (_, i) => (i / 10) * Math.PI * 2 + tSec * 0.4);
        return (
          <g>
            <line x1={120} y1={cy + 82} x2={740} y2={cy + 82} stroke="#94A3B8" strokeWidth={5} />
            <g transform={`translate(${cx}, ${cy + 12 + lift})`}>
              <circle cx={0} cy={0} r={46} fill="#FFD633" stroke="#FF842A" strokeWidth={4} />
              <text x={0} y={6} fill="#0B1221" fontSize={19} fontWeight={900} textAnchor="middle">Lipid</text>
              {angleList.map((ang, idx) => {
                const hx = Math.cos(ang) * 86;
                const hy = Math.sin(ang) * 86;
                const tx = Math.cos(ang) * 52;
                const ty = Math.sin(ang) * 52;
                return (
                  <g key={idx}>
                    <line x1={tx} y1={ty} x2={hx} y2={hy} stroke="#38D9FF" strokeWidth={3.5} />
                    <circle cx={hx} cy={hy} r={11} fill="#38D9FF" stroke="#FFFFFF" strokeWidth={2} />
                  </g>
                );
              })}
            </g>
            <text x={180} y={cy - 70} fill="#7CF0FF" fontSize={18} fontWeight={700} textAnchor="middle">Misel Polar-Nonpolar</text>
          </g>
        );
      }

      case "acid_base_bubble": {
        const bubbles = [0, 1, 2, 3, 4, 5].map((i) => {
          const p = (tSec * 0.65 + i * 0.17) % 1;
          return {
            x: cx - 150 + (i % 5) * 72 + Math.sin(tSec * 4 + i) * 10,
            y: interpolate(p, [0, 1], [cy + 22, 42]),
            r: 10 + (i % 3) * 4,
          };
        });
        return (
          <g>
            <rect x={155} y={cy + 36} width={550} height={68} rx={14} fill="rgba(56,217,255,0.22)" stroke={theme.secondary} strokeWidth={3} />
            <SvgText
              text={`${mechanism.actor_a}${mechanism.actor_b ? ` + ${mechanism.actor_b}` : ""}`}
              x={cx}
              y={cy + 70}
              fill="#FFFFFF"
              fontSize={20}
              maxChars={32}
            />
            {bubbles.map((b, i) => (
              <circle key={i} cx={b.x} cy={b.y} r={b.r} fill="rgba(124,240,255,0.38)" stroke="#FFFFFF" strokeWidth={2.5} />
            ))}
            <SvgText text={`${mechanism.result} ↑`} x={810} y={54} fill="#FFD633" fontSize={19} textAnchor="end" maxChars={18} />
          </g>
        );
      }

      case "crystal_lattice": {
        const disrupt = interpolate(Math.sin(tSec * 1.5), [-1, 1], [0, 18]);
        const pts: Array<{ x: number; y: number }> = [];
        for (let r = -1; r <= 1; r++) {
          for (let c = -2; c <= 2; c++) {
            pts.push({
              x: cx + c * 82 + (r % 2) * 20 + (c === 0 ? disrupt : 0),
              y: cy + r * 56 + (r === 0 ? -disrupt * 0.6 : 0),
            });
          }
        }
        return (
          <g>
            {pts.map((pt, i) => (
              <g key={i}>
                {i % 5 !== 4 && (
                  <line x1={pt.x} y1={pt.y} x2={pts[i + 1].x} y2={pts[i + 1].y} stroke={theme.secondary} strokeWidth={2.5} opacity={0.65} />
                )}
                <circle cx={pt.x} cy={pt.y} r={16} fill={i % 2 === 0 ? theme.primary : "#FFD633"} stroke="#FFFFFF" strokeWidth={2.5} />
              </g>
            ))}
          </g>
        );
      }

      case "force_wave": {
        const pts = Array.from({ length: 42 }, (_, i) => {
          const x = 110 + i * 15.5;
          const y = cy + Math.sin(i * 0.42 - tSec * 6.5) * 52;
          return `${x},${y}`;
        }).join(" ");
        return (
          <g>
            <line x1={100} y1={cy} x2={760} y2={cy} stroke="rgba(255,255,255,0.28)" strokeDasharray="6 6" strokeWidth={2} />
            <polyline fill="none" stroke={theme.secondary} strokeWidth={6} strokeLinecap="round" points={pts} />
            <text x={cx} y={38} fill="#FFD633" fontSize={19} fontWeight={800} textAnchor="middle">Osilasi &amp; Transfer Energi (λ)</text>
          </g>
        );
      }

      case "math_geometry": {
        const sweep = interpolate(enter, [0, 1], [0, 1]);
        const topicBlob = `${mechanism.title} ${mechanism.actor_a} ${mechanism.actor_b} ${mechanism.result} ${mechanism.caption}`.toLowerCase();
        const isHexagonTopic = /heksa|sarang\s*lebah|honeycomb|120/.test(topicBlob);
        if (isHexagonTopic) {
          const hexLabel = mechanism.result || mechanism.actor_a || "Struktur Optimal";
          const hexPts = Array.from({ length: 6 }, (_, i) => {
            const a = (i / 6) * Math.PI * 2 - Math.PI / 6;
            return `${cx + Math.cos(a) * 90 * sweep},${cy + Math.sin(a) * 90 * sweep}`;
          }).join(" ");
          return (
            <g>
              <line x1={140} y1={cy + 95} x2={720} y2={cy + 95} stroke="rgba(255,255,255,0.35)" strokeWidth={2.5} />
              <line x1={170} y1={35} x2={170} y2={cy + 105} stroke="rgba(255,255,255,0.35)" strokeWidth={2.5} />
              <polygon points={hexPts} fill="rgba(139,92,246,0.26)" stroke="#FFD633" strokeWidth={4.5} />
              <SvgText text={hexLabel} x={cx} y={cy + 4} fill="#FFFFFF" fontSize={22} maxChars={16} />
            </g>
          );
        }

        const axisY = cy + 68;
        const curveSpan = isFull ? 145 : 120;
        const curvePts = Array.from({ length: 24 }, (_, i) => {
          const frac = (i / 23) * sweep;
          const px = 175 + frac * 535;
          const py = axisY - 2 - Math.pow(frac, 1.85) * curveSpan;
          return `${px.toFixed(1)},${py.toFixed(1)}`;
        }).join(" ");
        const tipFrac = sweep;
        const tipX = 175 + tipFrac * 535;
        const tipY = axisY - 2 - Math.pow(tipFrac, 1.85) * curveSpan;
        return (
          <g>
            <line x1={155} y1={axisY} x2={730} y2={axisY} stroke="rgba(255,255,255,0.4)" strokeWidth={2.5} />
            <line x1={175} y1={28} x2={175} y2={axisY + 12} stroke="rgba(255,255,255,0.4)" strokeWidth={2.5} />
            <line x1={175} y1={axisY - Math.round(curveSpan * 0.48)} x2={725} y2={axisY - Math.round(curveSpan * 0.48)} stroke="rgba(255,214,51,0.3)" strokeDasharray="7 6" strokeWidth={2} />
            <polyline fill="none" stroke={theme.secondary} strokeWidth={5.5} strokeLinecap="round" points={curvePts} />
            <circle cx={tipX} cy={tipY} r={10} fill="#FFD633" stroke="#0B1221" strokeWidth={3} />
            <SvgText text={mechanism.actor_a} x={450} y={axisY + 26} fill="#E2E8F0" fontSize={18} fontWeight={700} maxChars={24} maxLines={1} />
            <SvgText text={mechanism.result} x={720} y={42} fill="#FFD633" fontSize={20} fontWeight={900} textAnchor="end" maxChars={20} />
          </g>
        );
      }

      case "mechanical_stress":
      case "polymer_crosslink": {
        const bend = Math.sin(tSec * 2.5) * 22;
        return (
          <g>
            <path d={`M 140 ${cy - 30} Q ${cx} ${cy - 30 + bend} 720 ${cy - 30}`} fill="none" stroke={theme.secondary} strokeWidth={7} />
            <path d={`M 140 ${cy + 40} Q ${cx} ${cy + 40 + bend} 720 ${cy + 40}`} fill="none" stroke={theme.primary} strokeWidth={7} />
            {[260, 430, 600].map((bx, i) => (
              <line key={i} x1={bx} y1={cy - 30 + bend * 0.7} x2={bx} y2={cy + 40 + bend * 0.7} stroke="#FFD633" strokeWidth={5} strokeDasharray="6 4" />
            ))}
          </g>
        );
      }

      case "highlight_stat":
      case "minimal_formula_badge": {
        const pop = spring({ frame, fps, config: { damping: 12, stiffness: 150 } });
        return (
          <g transform={`scale(${0.92 + 0.08 * pop})`} style={{ transformOrigin: `${cx}px ${cy}px` }}>
            <rect x={120} y={cy - 72} width={620} height={144} rx={26} fill="rgba(15,23,42,0.75)" stroke="#FFD633" strokeWidth={4} />
            <SvgText text={mechanism.result} x={cx} y={cy - 14} fill="#FFD633" fontSize={32} fontWeight={900} maxChars={22} maxLines={1} />
            <SvgText
              text={`${mechanism.actor_a}${mechanism.actor_b ? ` + ${mechanism.actor_b}` : ""}`}
              x={cx}
              y={cy + 34}
              fill="#E2E8F0"
              fontSize={21}
              fontWeight={700}
              maxChars={32}
              maxLines={1}
            />
          </g>
        );
      }

      case "concept_comparison": {
        return (
          <g>
            <rect x={85} y={cy - 70} width={305} height={140} rx={22} fill="rgba(56,217,255,0.16)" stroke={theme.secondary} strokeWidth={3.5} />
            <SvgText text={mechanism.actor_a} x={237} y={cy - 14} fill="#FFFFFF" fontSize={23} maxChars={16} />
            <text x={237} y={cy + 36} fill="#7CF0FF" fontSize={17} fontWeight={700} textAnchor="middle">Sisi A</text>

            <text x={cx} y={cy + 10} fill="#FFD633" fontSize={28} fontWeight={900} textAnchor="middle">VS</text>

            <rect x={470} y={cy - 70} width={305} height={140} rx={22} fill="rgba(255,132,42,0.18)" stroke="#FF842A" strokeWidth={3.5} />
            <SvgText text={mechanism.actor_b || mechanism.result} x={622} y={cy - 14} fill="#FFFFFF" fontSize={23} maxChars={16} />
            <text x={622} y={cy + 36} fill="#FFD633" fontSize={17} fontWeight={700} textAnchor="middle">Sisi B</text>
          </g>
        );
      }

      case "molecular_reaction":
      case "process_flow":
      default: {
        const pulseX = interpolate((tSec * 0.85) % 1, [0, 1], [235, 625]);
        return (
          <g>
            <rect x={60} y={cy - 54} width={220} height={108} rx={20} fill="rgba(56,132,255,0.22)" stroke={theme.secondary} strokeWidth={3.5} />
            <SvgText text={mechanism.actor_a} x={170} y={cy + 2} fill="#FFFFFF" fontSize={20} maxChars={14} />

            <line x1={286} y1={cy} x2={336} y2={cy} stroke="#FFD633" strokeWidth={4} />
            <rect x={340} y={cy - 54} width={185} height={108} rx={20} fill="rgba(139,92,246,0.24)" stroke="#C4B5FD" strokeWidth={3.5} />
            <SvgText text={mechanism.actor_b || "Proses"} x={432} y={cy + 2} fill="#FFFFFF" fontSize={19} maxChars={12} />

            <line x1={531} y1={cy} x2={576} y2={cy} stroke="#24C47C" strokeWidth={4} />
            <rect x={580} y={cy - 54} width={220} height={108} rx={20} fill="rgba(36,196,124,0.24)" stroke="#24C47C" strokeWidth={3.5} />
            <SvgText text={mechanism.result} x={690} y={cy + 2} fill="#7DFFBD" fontSize={20} maxChars={14} />

            <circle cx={pulseX} cy={cy - 68} r={8} fill="#FFD633" />
          </g>
        );
      }
    }
  };

  return (
    <div
      style={{
        position: "absolute",
        left: 52,
        right: 148,
        top: isFull ? 285 : 740,
        transform: `translateY(${interpolate(enter, [0, 1], [28, 0])}px) scale(${interpolate(enter, [0, 1], [0.93, 1])})`,
        opacity: enter,
        background: isFull ? "rgba(8, 15, 30, 0.86)" : "rgba(10, 18, 34, 0.84)",
        backdropFilter: "blur(10px)",
        border: `2.5px solid ${theme.secondary}`,
        borderRadius: 28,
        boxShadow: `0 18px 46px rgba(0,0,0,0.48), 0 0 28px ${theme.glow}`,
        padding: isFull ? "24px 26px 22px" : "14px 18px 12px",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: isFull ? 10 : 6,
      }}
    >
      {/* Header Row: Title + Condition Badge */}
      <div
        style={{
          width: "100%",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 12,
        }}
      >
        <div
          style={{
            background: theme.primary,
            color: "#FFFFFF",
            fontSize: 21,
            fontWeight: 900,
            lineHeight: 1.15,
            padding: "6px 16px 6px 10px",
            borderRadius: 999,
            letterSpacing: 0.3,
            display: "inline-flex",
            alignItems: "center",
            gap: 8,
            flexShrink: 1,
            minWidth: 0,
          }}
        >
          <div style={{ width: 28, height: 28, flexShrink: 0 }}>
            <Lottie animationData={scienceOrbitData} style={{ width: 28, height: 28 }} loop />
          </div>
          <span>{mechanism.title}</span>
        </div>
        {mechanism.condition_badge ? (
          <div
            style={{
              background: "rgba(255, 214, 51, 0.16)",
              border: "1.5px solid #FFD633",
              color: "#FFD633",
              fontSize: 19,
              fontWeight: 800,
              padding: "5px 14px",
              borderRadius: 999,
              flexShrink: 0,
              whiteSpace: "nowrap",
            }}
          >
            {mechanism.condition_badge}
          </div>
        ) : null}
      </div>

      {/* Main SVG Scientific Simulation */}
      <svg
        viewBox={`0 0 ${svgW} ${svgH}`}
        style={{ width: "100%", height: isFull ? 440 : 215, overflow: "visible" }}
      >
        {renderScientificDiagram()}
      </svg>

      {/* Bottom Concrete Label Pill */}
      <div
        style={{
          width: "100%",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          borderTop: "1px solid rgba(255,255,255,0.14)",
          paddingTop: 8,
          gap: 12,
        }}
      >
        <div
          style={{
            color: "#E2E8F0",
            fontSize: 19,
            fontWeight: 700,
            flex: 1,
            minWidth: 0,
            lineHeight: 1.2,
          }}
        >
          {mechanism.caption || mechanism.mechanism_note || `${mechanism.actor_a}${mechanism.actor_b ? ` × ${mechanism.actor_b}` : ""}`}
        </div>
        <div
          style={{
            color: "#7DFFBD",
            fontSize: 19,
            fontWeight: 900,
            lineHeight: 1.2,
            textAlign: "right",
            maxWidth: "46%",
            flexShrink: 0,
          }}
        >
          → {mechanism.result}
        </div>
      </div>
    </div>
  );
};
