import React from "react";
import { Lottie } from "@remotion/lottie";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import scienceOrbitData from "../lottie/scienceOrbit.json";
import type { MechanismVisual } from "../types";

const PALETTE: Record<string, { primary: string; secondary: string; glow: string }> = {
  blue: { primary: "#3884FF", secondary: "#38D9FF", glow: "rgba(56, 132, 255, 0.45)" },
  cyan: { primary: "#38D9FF", secondary: "#7CF0FF", glow: "rgba(56, 217, 255, 0.45)" },
  green: { primary: "#24C47C", secondary: "#7DFFBD", glow: "rgba(36, 196, 124, 0.45)" },
  orange: { primary: "#FF842A", secondary: "#FFD633", glow: "rgba(255, 132, 42, 0.45)" },
  amber: { primary: "#FFC41C", secondary: "#FFF0A6", glow: "rgba(255, 196, 28, 0.45)" },
  red: { primary: "#EE425C", secondary: "#FF8599", glow: "rgba(238, 66, 92, 0.45)" },
  purple: { primary: "#8B5CF6", secondary: "#C4B5FD", glow: "rgba(139, 92, 246, 0.45)" },
};

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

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
  fontSize = 24,
  fontWeight = 900,
  textAnchor = "middle",
  maxChars = 14,
  maxLines = 2,
  lineHeight = 1.15,
}) => {
  const lines = wrapSvgLines(text, maxChars, maxLines);
  const effSize =
    lines.length > 1
      ? Math.max(16, fontSize - 3)
      : text.length > maxChars - 1
        ? Math.max(16, fontSize - 2)
        : fontSize;
  const step = effSize * lineHeight;
  const startY = y - ((lines.length - 1) * step) / 2;
  return (
    <text
      x={x}
      y={startY}
      fill={fill}
      fontSize={effSize}
      fontWeight={fontWeight}
      textAnchor={textAnchor}
      style={{ paintOrder: "stroke", stroke: "rgba(4,8,16,0.88)", strokeWidth: 5, strokeLinejoin: "round" }}
    >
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

/**
 * Style 1 (Approved Standard): Frameless Layered Full Motion Graphics (Vox / Cleo Abram).
 * Zero boxy card borders — 3D-shaded glowing nodes, animated beam paths, ribbon particle trails,
 * shockwaves, sparks, micro-shake on impact, and 3-phase choreography synced to scene duration.
 */
export const ScientificMechanismCard: React.FC<Props> = ({
  mechanism,
  discipline,
  variant,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const theme = getTheme(mechanism.accent_color, discipline);

  const isFull = variant === "full_canvas";
  const durF = Math.max(24, durationInFrames || Math.round(4 * fps));
  const tSec = frame / fps;
  const p = clamp01(frame / Math.max(1, durF - 1)); // 0 -> 1 across scene

  // 3-phase choreography:
  // Phase 1 (0 - 24%): elements spring in & connector paths self-draw
  // Phase 2 (16% - 82%): projectiles/waves/reactions fire with trails, shockwaves & sparks
  // Phase 3 (68% - 100%): result payoff locks in with glow
  const enter = spring({ frame, fps, config: { damping: 24, stiffness: 120, mass: 0.9 } });
  const enterB = spring({ frame: Math.max(0, frame - 6), fps, config: { damping: 24, stiffness: 115, mass: 0.9 } });
  const drawPath = clamp01(interpolate(p, [0.05, 0.28], [0, 1]));
  const reactionP = clamp01(interpolate(p, [0.22, 0.85], [0, 1]));
  const payoffSpring = spring({
    frame: Math.max(0, frame - Math.round(durF * 0.58)),
    fps,
    config: { damping: 24, stiffness: 130, mass: 0.85 },
  });

  // Zero camera shake so scientific diagrams stay crisp and comfortable to watch
  const shakeEnv = 0;

  const svgW = 880;
  const svgH = isFull ? 580 : 540;
  const uid = `kb_${mechanism.kind}_${variant}`;

  const renderScientificDiagram = () => {
    const k = mechanism.kind;
    const cx = svgW / 2;
    const cy = svgH * 0.48;

    switch (k) {
      case "electron_transfer":
      case "redox_reaction": {
        const leftX = 185;
        const rightX = 695;
        const ctrlY = cy - 220;
        const atomR = 82;
        const qBez = (u: number) => {
          const inv = 1 - u;
          return {
            x: inv * inv * (leftX + 52) + 2 * inv * u * cx + u * u * (rightX - 52),
            y: inv * inv * (cy - 28) + 2 * inv * u * ctrlY + u * u * (cy - 18),
          };
        };
        const rustPhase = clamp01(interpolate(p, [0.5, 0.88], [0, 1]));
        const electrons = [0, 1, 2, 3].map((idx) => {
          const st = 0.16 + idx * 0.12;
          const span = 0.24;
          const rawU = (p - st) / span;
          const u = clamp01(rawU);
          const active = rawU >= 0 && rawU <= 1;
          const struck = rawU > 1 && rawU <= 1.28;
          const struckP = struck ? clamp01((rawU - 1) / 0.28) : 0;
          const pos = qBez(u);
          const trail = Array.from({ length: 9 }).map((_, ti) => {
            const tu = Math.max(0, u - ti * 0.036);
            return { ...qBez(tu), a: (1 - ti / 9) * 0.85, r: (1 - ti / 10) * 14 };
          });
          return { idx, active, pos, trail, struck, struckP };
        });
        const rustBuds = [
          { dx: -48, dy: -62, r: 20 },
          { dx: 12, dy: -76, r: 24 },
          { dx: 60, dy: -46, r: 19 },
          { dx: 70, dy: 18, r: 22 },
          { dx: 36, dy: 66, r: 20 },
          { dx: -32, dy: 68, r: 18 },
        ];
        const arcPath = `M ${leftX + 52} ${cy - 28} Q ${cx} ${ctrlY} ${rightX - 52} ${cy - 18}`;
        return (
          <g>
            {/* Glowing arc path */}
            <path
              d={arcPath}
              fill="none"
              stroke={theme.secondary}
              strokeWidth={16}
              opacity={0.22 * drawPath}
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray="1"
              strokeDashoffset={1 - drawPath}
              filter={`url(#${uid}_glowStrong)`}
            />
            <path
              d={arcPath}
              fill="none"
              stroke={`url(#${uid}_beamGrad)`}
              strokeWidth={5}
              strokeDasharray="16 14"
              strokeDashoffset={-tSec * 145}
              opacity={drawPath}
            />

            {/* Left Donor Sphere */}
            <g transform={`translate(${leftX}, ${cy}) scale(${0.65 + 0.35 * enter})`} opacity={clamp01(enter)}>
              <ellipse cx={0} cy={0} rx={atomR + 34} ry={(atomR + 34) * 0.4} fill="none" stroke={theme.secondary} strokeWidth={2.5} opacity={0.55} transform={`rotate(${tSec * 50})`} />
              <ellipse cx={0} cy={0} rx={atomR + 44} ry={(atomR + 44) * 0.32} fill="none" stroke="#FFD633" strokeWidth={2} opacity={0.38} transform={`rotate(${-tSec * 36 + 52})`} />
              <circle cx={0} cy={0} r={atomR + 18} fill={theme.glow} opacity={0.45} filter={`url(#${uid}_glowStrong)`} />
              <circle cx={0} cy={0} r={atomR} fill={`url(#${uid}_sphereCool)`} stroke={theme.secondary} strokeWidth={3.5} />
              <ellipse cx={-24} cy={-28} rx={22} ry={11} fill="rgba(255,255,255,0.34)" transform="rotate(-26)" />
              <SvgText text={mechanism.actor_a} x={0} y={-4} fill="#FFFFFF" fontSize={26} maxChars={10} />
              <text x={0} y={36} fill="#7CF0FF" fontSize={16} fontWeight={800} textAnchor="middle">DONOR e⁻</text>
              <line x1={0} y1={atomR + 12} x2={0} y2={atomR + 54} stroke={theme.secondary} strokeWidth={3} strokeDasharray="6 4" />
              <circle cx={0} cy={atomR + 54} r={5} fill={theme.secondary} />
              <text x={0} y={atomR + 82} fill="#E2E8F0" fontSize={20} fontWeight={800} textAnchor="middle">Oksidasi</text>
            </g>

            {/* Right Acceptor Sphere morphing into reaction product */}
            <g transform={`translate(${rightX}, ${cy}) scale(${0.65 + 0.35 * enterB})`} opacity={clamp01(enterB)}>
              <circle cx={0} cy={0} r={atomR + 26} fill={rustPhase > 0.3 ? "rgba(234,88,12,0.34)" : theme.glow} filter={`url(#${uid}_glowStrong)`} />
              {rustBuds.map((b, i) => {
                const bp = clamp01((rustPhase - i * 0.09) * 1.9);
                if (bp <= 0.01) return null;
                return (
                  <circle key={i} cx={b.dx * (0.4 + 0.6 * bp)} cy={b.dy * (0.4 + 0.6 * bp)} r={b.r * bp} fill={`url(#${uid}_sphereWarm)`} stroke="#FDBA74" strokeWidth={2} filter={`url(#${uid}_glowSoft)`} />
                );
              })}
              <circle cx={0} cy={0} r={atomR} fill={rustPhase > 0.45 ? `url(#${uid}_sphereWarm)` : `url(#${uid}_sphereAccent)`} stroke={rustPhase > 0.45 ? "#FDBA74" : "#7CF0FF"} strokeWidth={3.5} />
              <ellipse cx={-24} cy={-28} rx={22} ry={11} fill="rgba(255,255,255,0.34)" transform="rotate(-26)" />
              <SvgText text={rustPhase > 0.5 ? mechanism.result : (mechanism.actor_b || "Akseptor")} x={0} y={-4} fill="#FFFFFF" fontSize={24} maxChars={11} />
              <text x={0} y={36} fill={rustPhase > 0.5 ? "#FFD633" : "#BAE6FD"} fontSize={16} fontWeight={800} textAnchor="middle">
                {rustPhase > 0.5 ? "PRODUK" : "REDUKSI"}
              </text>
              <line x1={0} y1={atomR + 12} x2={0} y2={atomR + 54} stroke={rustPhase > 0.5 ? "#FF842A" : "#38D9FF"} strokeWidth={3} strokeDasharray="6 4" />
              <circle cx={0} cy={atomR + 54} r={5} fill={rustPhase > 0.5 ? "#FF842A" : "#38D9FF"} />
              <text x={0} y={atomR + 82} fill={rustPhase > 0.5 ? "#FDBA74" : "#E2E8F0"} fontSize={20} fontWeight={800} textAnchor="middle">
                {mechanism.actor_b || "Akseptor"}
              </text>
            </g>

            {/* Electron projectiles + ribbon trails + impact shockwaves & sparks */}
            {electrons.map((el) => (
              <g key={el.idx}>
                {el.active && (
                  <>
                    {el.trail.map((pt, ti) => (
                      <circle key={ti} cx={pt.x} cy={pt.y} r={pt.r} fill={ti < 3 ? "#FFD633" : "#38D9FF"} opacity={pt.a * 0.72} />
                    ))}
                    <circle cx={el.pos.x} cy={el.pos.y} r={24} fill={`url(#${uid}_elecCore)`} filter={`url(#${uid}_glowStrong)`} />
                    <text x={el.pos.x} y={el.pos.y + 7} fill="#0B1221" fontSize={20} fontWeight={900} textAnchor="middle">e⁻</text>
                  </>
                )}
                {el.struck && (
                  <g transform={`translate(${rightX - 42}, ${cy - 18})`}>
                    <circle cx={0} cy={0} r={22 + el.struckP * 92} fill="none" stroke="#FFD633" strokeWidth={6 * (1 - el.struckP)} opacity={1 - el.struckP} />
                    {Array.from({ length: 8 }).map((_, si) => {
                      const ang = (si * Math.PI) / 4 + el.idx * 0.4;
                      const dist = 18 + el.struckP * 84;
                      return (
                        <circle key={si} cx={Math.cos(ang) * dist} cy={Math.sin(ang) * dist} r={5.5 * (1 - el.struckP * 0.65)} fill={si % 2 === 0 ? "#FFD633" : "#FF6B2B"} opacity={1 - el.struckP} />
                      );
                    })}
                  </g>
                )}
              </g>
            ))}
          </g>
        );
      }

      case "receptor_binding": {
        const dock = clamp01(interpolate(p, [0.16, 0.56], [0, 1]));
        const easedDock = 1 - Math.pow(1 - dock, 3);
        const ligandX = interpolate(easedDock, [0, 1], [175, 422]);
        const pulse = clamp01(interpolate(p, [0.54, 0.92], [0, 1]));
        return (
          <g>
            {/* Glowing Cell Membrane Bilayer */}
            <rect x={432} y={36} width={44} height={svgH - 96} rx={22} fill="rgba(56,217,255,0.18)" stroke={theme.secondary} strokeWidth={3} filter={`url(#${uid}_glowSoft)`} />
            {[0, 1, 2, 3, 4, 5, 6].map((idx) => (
              <g key={idx}>
                <circle cx={444} cy={70 + idx * 62} r={8} fill="#7CF0FF" opacity={0.65} />
                <circle cx={464} cy={70 + idx * 62} r={8} fill="#38D9FF" opacity={0.65} />
              </g>
            ))}
            {/* Receptor Pocket Lock */}
            <path
              d={`M 432 ${cy - 86} L 542 ${cy - 86} L 542 ${cy - 40} L 478 ${cy - 40} L 478 ${cy + 40} L 542 ${cy + 40} L 542 ${cy + 86} L 432 ${cy + 86} Z`}
              fill={`url(#${uid}_sphereCool)`}
              stroke={theme.secondary}
              strokeWidth={4}
              filter={`url(#${uid}_glowSoft)`}
            />
            <SvgText text={mechanism.actor_b || "Reseptor"} x={492} y={cy + 126} fill="#7CF0FF" fontSize={21} maxChars={16} />

            {/* Docking Ligand Key with glow trail */}
            <g transform={`translate(${ligandX}, ${cy})`}>
              {dock < 0.98 && (
                <ellipse cx={-60} cy={0} rx={75} ry={22} fill="#FFD633" opacity={0.18} filter={`url(#${uid}_glowStrong)`} />
              )}
              <path
                d="M -112 -40 L 38 -40 L 38 -22 L 78 -22 L 78 22 L 38 22 L 38 40 L -112 40 Z"
                fill={`url(#${uid}_elecCore)`}
                stroke="#FFFFFF"
                strokeWidth={3.5}
                filter={`url(#${uid}_glowSoft)`}
              />
              <SvgText text={mechanism.actor_a} x={-38} y={2} fill="#0B1221" fontSize={20} fontWeight={900} maxChars={11} />
            </g>

            {/* Signal cascade shockwaves */}
            {pulse > 0.01 &&
              [0, 1, 2].map((ring) => {
                const rp = clamp01((pulse - ring * 0.2) * 1.4);
                return (
                  <circle
                    key={ring}
                    cx={610}
                    cy={cy}
                    r={28 + rp * 125}
                    fill="none"
                    stroke={ring % 2 === 0 ? "#24C47C" : "#FFD633"}
                    strokeWidth={5 * (1 - rp)}
                    opacity={1 - rp}
                  />
                );
              })}
            <SvgText text={mechanism.result} x={720} y={cy + 4} fill="#7DFFBD" fontSize={26} maxChars={13} />
          </g>
        );
      }

      case "osmosis_membrane": {
        const waterDots = Array.from({ length: 7 }, (_, i) => {
          const wp = ((p * 1.15 + i * 0.14) % 1);
          const x = interpolate(wp, [0, 1], [110, 770]);
          const y = cy + Math.sin(i * 1.8 + tSec * 3.4) * 95;
          return { x, y };
        });
        return (
          <g>
            {/* Glowing translucent chambers */}
            <rect x={60} y={60} width={340} height={svgH - 130} rx={26} fill="rgba(56,217,255,0.08)" stroke="rgba(56,217,255,0.4)" strokeWidth={2.5} />
            <rect x={480} y={60} width={340} height={svgH - 130} rx={26} fill="rgba(255,196,28,0.10)" stroke="rgba(255,196,28,0.45)" strokeWidth={2.5} />
            {/* Phospholipid Bilayer + glowing aquaporin gate */}
            {[0, 1, 2, 3, 4, 5, 6].map((row) => {
              const py = 82 + row * 60;
              if (row === 3) {
                return (
                  <rect key={row} x={410} y={py - 22} width={60} height={58} rx={14} fill="rgba(36,196,124,0.34)" stroke="#7DFFBD" strokeWidth={3.5} filter={`url(#${uid}_glowStrong)`} />
                );
              }
              return (
                <g key={row}>
                  <circle cx={428} cy={py} r={12} fill="#38D9FF" filter={`url(#${uid}_glowSoft)`} />
                  <circle cx={452} cy={py} r={12} fill="#7CF0FF" filter={`url(#${uid}_glowSoft)`} />
                  <line x1={428} y1={py + 12} x2={428} y2={py + 28} stroke="#94A3B8" strokeWidth={2.5} />
                  <line x1={452} y1={py + 12} x2={452} y2={py + 28} stroke="#94A3B8" strokeWidth={2.5} />
                </g>
              );
            })}
            {waterDots.map((d, i) => (
              <g key={i} transform={`translate(${d.x}, ${d.y})`}>
                <circle cx={0} cy={0} r={22} fill="rgba(56,217,255,0.22)" filter={`url(#${uid}_glowSoft)`} />
                <circle cx={0} cy={0} r={15} fill="#EE425C" stroke="#FFFFFF" strokeWidth={2} />
                <circle cx={-14} cy={12} r={8.5} fill="#FFFFFF" />
                <circle cx={14} cy={12} r={8.5} fill="#FFFFFF" />
              </g>
            ))}
            <SvgText text={mechanism.actor_a} x={230} y={102} fill="#7CF0FF" fontSize={22} maxChars={16} />
            <SvgText text={mechanism.actor_b || "Larutan Pekat"} x={650} y={102} fill="#FFD633" fontSize={22} maxChars={16} />
          </g>
        );
      }

      case "protein_cleavage": {
        const cutPos = interpolate(reactionP, [0, 1], [140, 725]);
        const nodes = [0, 1, 2, 3, 4, 5, 6];
        return (
          <g>
            {nodes.map((n, idx) => {
              const nx = 140 + n * 100;
              const separated = nx < cutPos - 18;
              const ny = cy + (separated ? -52 : 24) + Math.sin(tSec * 3.2 + n) * 10;
              const nextNx = nx + 100;
              const cutNow = Math.abs(nx + 50 - cutPos) < 35;
              return (
                <g key={n}>
                  {idx < nodes.length - 1 && Math.abs(nx + 50 - cutPos) > 42 && (
                    <line x1={nx} y1={ny} x2={nextNx} y2={cy + (nextNx < cutPos - 18 ? -52 : 24)} stroke="#7CF0FF" strokeWidth={7} opacity={0.75} />
                  )}
                  {cutNow && (
                    <circle cx={nx + 50} cy={cy - 10} r={34} fill="rgba(255,214,51,0.38)" filter={`url(#${uid}_glowStrong)`} />
                  )}
                  <circle cx={nx} cy={ny} r={31} fill={separated ? `url(#${uid}_sphereGreen)` : `url(#${uid}_sphereCool)`} stroke="#FFFFFF" strokeWidth={3} filter={`url(#${uid}_glowSoft)`} />
                  <text x={nx} y={ny + 7} fill="#FFFFFF" fontSize={18} fontWeight={900} textAnchor="middle">AA</text>
                </g>
              );
            })}
            <g transform={`translate(${cutPos}, ${cy - 78})`}>
              <polygon points="-36,-28 36,-28 0,42" fill={`url(#${uid}_elecCore)`} stroke="#0B1221" strokeWidth={4} filter={`url(#${uid}_glowStrong)`} />
              <text x={0} y={-40} fill="#FFD633" fontSize={22} fontWeight={900} textAnchor="middle">ENZIM</text>
            </g>
            <SvgText text={mechanism.actor_a} x={240} y={cy + 140} fill="#7DFFBD" fontSize={22} maxChars={16} />
            <SvgText text={mechanism.result} x={640} y={cy + 140} fill="#FFD633" fontSize={22} maxChars={16} />
          </g>
        );
      }

      case "phase_transition": {
        const heat = clamp01(interpolate(p, [0.08, 0.85], [0.12, 1]));
        const thermH = 240 * heat;
        const particles = Array.from({ length: 14 }, (_, i) => {
          const baseX = 330 + (i % 5) * 92;
          const baseY = cy - 75 + Math.floor(i / 5) * 78;
          const amp = 10 + heat * 68;
          return {
            px: baseX + Math.sin(tSec * (3.5 + heat * 6.5) + i * 1.7) * amp,
            py: baseY + Math.cos(tSec * (4 + heat * 6.5) + i * 2.3) * amp * 0.78,
            r: 13 + (i % 3) * 4,
          };
        });
        return (
          <g>
            {/* Glowing thermometer */}
            <rect x={115} y={cy - 155} width={44} height={260} rx={22} fill="rgba(15,23,42,0.72)" stroke="#FFFFFF" strokeWidth={3.5} />
            <rect x={124} y={cy + 98 - thermH} width={26} height={thermH} rx={13} fill={heat > 0.6 ? "#FF6B2B" : "#38D9FF"} filter={`url(#${uid}_glowStrong)`} />
            <circle cx={137} cy={cy + 120} r={34} fill={heat > 0.6 ? "#EE425C" : "#0EA5E9"} stroke="#FFFFFF" strokeWidth={3.5} filter={`url(#${uid}_glowSoft)`} />
            <text x={137} y={cy - 180} fill="#FFD633" fontSize={22} fontWeight={900} textAnchor="middle">ΔT PANAS</text>

            {/* Frameless glowing thermal chamber */}
            <ellipse cx={525} cy={cy} rx={270} ry={175} fill={heat > 0.55 ? "rgba(234,88,12,0.18)" : "rgba(56,217,255,0.14)"} filter={`url(#${uid}_glowStrong)`} />
            {particles.map((pt, i) => (
              <circle
                key={i}
                cx={pt.px}
                cy={pt.py}
                r={pt.r}
                fill={heat > 0.58 ? `url(#${uid}_sphereWarm)` : `url(#${uid}_sphereCool)`}
                stroke="#FFFFFF"
                strokeWidth={2}
                filter={`url(#${uid}_glowSoft)`}
              />
            ))}
            <SvgText text={mechanism.result} x={525} y={cy + 205} fill="#FFD633" fontSize={24} maxChars={22} />
          </g>
        );
      }

      case "surface_surfactant": {
        const lift = interpolate(reactionP, [0, 1], [38, -86]);
        const angleList = Array.from({ length: 12 }, (_, i) => (i / 12) * Math.PI * 2 + tSec * 0.55);
        return (
          <g>
            <line x1={90} y1={cy + 145} x2={790} y2={cy + 145} stroke="#94A3B8" strokeWidth={7} strokeLinecap="round" />
            <text x={440} y={cy + 185} fill="#CBD5E1" fontSize={19} fontWeight={800} textAnchor="middle">Permukaan</text>
            <g transform={`translate(${cx}, ${cy + lift})`}>
              <circle cx={0} cy={0} r={96} fill="rgba(255,214,51,0.16)" filter={`url(#${uid}_glowStrong)`} />
              <circle cx={0} cy={0} r={68} fill={`url(#${uid}_elecCore)`} stroke="#FF842A" strokeWidth={4} />
              <SvgText text={mechanism.actor_a || "Lipid"} x={0} y={4} fill="#0B1221" fontSize={24} maxChars={10} />
              {angleList.map((ang, idx) => {
                const hx = Math.cos(ang) * 124;
                const hy = Math.sin(ang) * 124;
                const tx = Math.cos(ang) * 74;
                const ty = Math.sin(ang) * 74;
                return (
                  <g key={idx}>
                    <line x1={tx} y1={ty} x2={hx} y2={hy} stroke="#38D9FF" strokeWidth={4} />
                    <circle cx={hx} cy={hy} r={14} fill={`url(#${uid}_sphereCool)`} stroke="#FFFFFF" strokeWidth={2.5} filter={`url(#${uid}_glowSoft)`} />
                  </g>
                );
              })}
            </g>
            <SvgText text={mechanism.result} x={cx} y={62} fill="#7CF0FF" fontSize={24} maxChars={22} />
          </g>
        );
      }

      case "acid_base_bubble": {
        const bubbles = Array.from({ length: 10 }, (_, i) => {
          const bp = (tSec * 0.6 + i * 0.1) % 1;
          return {
            x: cx - 220 + (i % 6) * 86 + Math.sin(tSec * 4 + i) * 18,
            y: interpolate(bp, [0, 1], [cy + 85, 58]),
            r: 12 + (i % 4) * 5,
          };
        });
        return (
          <g>
            <ellipse cx={cx} cy={cy + 110} rx={310} ry={66} fill="rgba(56,217,255,0.22)" stroke={theme.secondary} strokeWidth={3.5} filter={`url(#${uid}_glowSoft)`} />
            <SvgText text={`${mechanism.actor_a}${mechanism.actor_b ? ` + ${mechanism.actor_b}` : ""}`} x={cx} y={cy + 114} fill="#FFFFFF" fontSize={26} maxChars={30} />
            {bubbles.map((b, i) => (
              <g key={i}>
                <circle cx={b.x} cy={b.y} r={b.r} fill="rgba(124,240,255,0.34)" stroke="#FFFFFF" strokeWidth={2.5} filter={`url(#${uid}_glowSoft)`} />
                <circle cx={b.x - b.r * 0.3} cy={b.y - b.r * 0.3} r={b.r * 0.25} fill="#FFFFFF" opacity={0.75} />
              </g>
            ))}
            <SvgText text={`${mechanism.result} ↑`} x={cx} y={66} fill="#FFD633" fontSize={28} maxChars={22} />
          </g>
        );
      }

      case "crystal_lattice": {
        const wavePos = interpolate(reactionP, [0, 1], [-2.5, 2.5]);
        const pts: Array<{ x: number; y: number; hot: boolean }> = [];
        for (let r = -1; r <= 1; r++) {
          for (let c = -2; c <= 2; c++) {
            const dist = Math.abs(c - wavePos);
            const push = Math.max(0, 1 - dist) * 28;
            pts.push({
              x: cx + c * 124 + (r % 2) * 32 + push * 0.6,
              y: cy + r * 92 - push * 0.7,
              hot: dist < 0.75,
            });
          }
        }
        return (
          <g>
            {pts.map((pt, i) => (
              <g key={i}>
                {i % 5 !== 4 && (
                  <line x1={pt.x} y1={pt.y} x2={pts[i + 1].x} y2={pts[i + 1].y} stroke={pt.hot ? "#FFD633" : theme.secondary} strokeWidth={3.5} opacity={0.7} />
                )}
                {i < 10 && (
                  <line x1={pt.x} y1={pt.y} x2={pts[i + 5].x} y2={pts[i + 5].y} stroke={theme.secondary} strokeWidth={2.5} opacity={0.45} />
                )}
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r={pt.hot ? 28 : 22}
                  fill={pt.hot ? `url(#${uid}_elecCore)` : `url(#${uid}_sphereCool)`}
                  stroke="#FFFFFF"
                  strokeWidth={2.5}
                  filter={pt.hot ? `url(#${uid}_glowStrong)` : undefined}
                />
              </g>
            ))}
            <SvgText text={mechanism.result} x={cx} y={cy + 185} fill="#FFD633" fontSize={26} maxChars={22} />
          </g>
        );
      }

      case "force_wave": {
        const outerPts = Array.from({ length: 48 }, (_, i) => {
          const x = 70 + i * 15.8;
          const y = cy + Math.sin(i * 0.36 - tSec * 7.5) * 96;
          return `${x},${y}`;
        }).join(" ");
        const innerPts = Array.from({ length: 48 }, (_, i) => {
          const x = 70 + i * 15.8;
          const y = cy + Math.sin(i * 0.36 - tSec * 7.5 + 0.6) * 58;
          return `${x},${y}`;
        }).join(" ");
        const orbX = interpolate((p * 1.4) % 1, [0, 1], [80, 800]);
        const orbIdx = Math.min(47, Math.max(0, Math.round((orbX - 70) / 15.8)));
        const orbY = cy + Math.sin(orbIdx * 0.36 - tSec * 7.5) * 96;
        return (
          <g>
            <line x1={70} y1={cy} x2={810} y2={cy} stroke="rgba(255,255,255,0.28)" strokeDasharray="8 8" strokeWidth={2.5} />
            <polyline fill="none" stroke={theme.secondary} strokeWidth={12} strokeLinecap="round" points={outerPts} opacity={0.28} filter={`url(#${uid}_glowStrong)`} />
            <polyline fill="none" stroke={`url(#${uid}_beamGrad)`} strokeWidth={6} strokeLinecap="round" points={outerPts} />
            <polyline fill="none" stroke="#FFD633" strokeWidth={3.5} strokeLinecap="round" opacity={0.75} points={innerPts} />
            <circle cx={orbX} cy={orbY} r={18} fill={`url(#${uid}_elecCore)`} filter={`url(#${uid}_glowStrong)`} />
            <SvgText text={mechanism.result} x={cx} y={cy - 148} fill="#FFD633" fontSize={26} maxChars={22} />
          </g>
        );
      }

      case "math_geometry": {
        const sweep = clamp01(interpolate(p, [0.05, 0.7], [0, 1]));
        const topicBlob = `${mechanism.title} ${mechanism.actor_a} ${mechanism.actor_b} ${mechanism.result} ${mechanism.caption}`.toLowerCase();
        if (/heksa|sarang\s*lebah|honeycomb|120/.test(topicBlob)) {
          const hexPts = Array.from({ length: 6 }, (_, i) => {
            const a = (i / 6) * Math.PI * 2 - Math.PI / 6;
            return `${cx + Math.cos(a) * 140 * sweep},${cy + Math.sin(a) * 140 * sweep}`;
          }).join(" ");
          return (
            <g>
              <polygon points={hexPts} fill="rgba(139,92,246,0.22)" stroke="#FFD633" strokeWidth={6} filter={`url(#${uid}_glowStrong)`} />
              <SvgText text={mechanism.result || mechanism.actor_a} x={cx} y={cy + 6} fill="#FFFFFF" fontSize={30} maxChars={16} />
            </g>
          );
        }
        const axisY = cy + 125;
        const curveSpan = 240;
        const curvePts = Array.from({ length: 28 }, (_, i) => {
          const frac = (i / 27) * sweep;
          return `${(140 + frac * 600).toFixed(1)},${(axisY - 4 - Math.pow(frac, 1.85) * curveSpan).toFixed(1)}`;
        }).join(" ");
        const tipX = 140 + sweep * 600;
        const tipY = axisY - 4 - Math.pow(sweep, 1.85) * curveSpan;
        return (
          <g>
            <line x1={120} y1={axisY} x2={760} y2={axisY} stroke="rgba(255,255,255,0.45)" strokeWidth={3} />
            <line x1={140} y1={65} x2={140} y2={axisY + 14} stroke="rgba(255,255,255,0.45)" strokeWidth={3} />
            <polyline fill="none" stroke={`url(#${uid}_beamGrad)`} strokeWidth={12} opacity={0.28} strokeLinecap="round" points={curvePts} filter={`url(#${uid}_glowStrong)`} />
            <polyline fill="none" stroke={theme.secondary} strokeWidth={6} strokeLinecap="round" points={curvePts} />
            <circle cx={tipX} cy={tipY} r={16} fill={`url(#${uid}_elecCore)`} filter={`url(#${uid}_glowStrong)`} />
            <SvgText text={mechanism.actor_a} x={440} y={axisY + 46} fill="#E2E8F0" fontSize={22} maxChars={24} maxLines={1} />
            <SvgText text={mechanism.result} x={740} y={96} fill="#FFD633" fontSize={28} textAnchor="end" maxChars={20} />
          </g>
        );
      }

      case "mechanical_stress":
      case "polymer_crosslink": {
        const bend = Math.sin(tSec * 2.8) * 48;
        return (
          <g>
            <path d={`M 90 ${cy - 68} Q ${cx} ${cy - 68 + bend} 790 ${cy - 68}`} fill="none" stroke={theme.secondary} strokeWidth={14} strokeLinecap="round" opacity={0.25} filter={`url(#${uid}_glowStrong)`} />
            <path d={`M 90 ${cy - 68} Q ${cx} ${cy - 68 + bend} 790 ${cy - 68}`} fill="none" stroke={theme.secondary} strokeWidth={8} strokeLinecap="round" />
            <path d={`M 90 ${cy + 68} Q ${cx} ${cy + 68 + bend} 790 ${cy + 68}`} fill="none" stroke={theme.primary} strokeWidth={8} strokeLinecap="round" />
            {[240, 440, 640].map((bx, i) => (
              <g key={i}>
                <line x1={bx} y1={cy - 68 + bend * 0.65} x2={bx} y2={cy + 68 + bend * 0.65} stroke="#FFD633" strokeWidth={6} strokeDasharray="10 6" />
                <circle cx={bx} cy={cy - 68 + bend * 0.65} r={10} fill="#FFD633" filter={`url(#${uid}_glowSoft)`} />
                <circle cx={bx} cy={cy + 68 + bend * 0.65} r={10} fill="#FFD633" filter={`url(#${uid}_glowSoft)`} />
              </g>
            ))}
            <SvgText text={mechanism.result} x={cx} y={cy + 165} fill="#FFD633" fontSize={26} maxChars={22} />
          </g>
        );
      }

      case "highlight_stat":
      case "minimal_formula_badge": {
        const pop = spring({ frame, fps, config: { damping: 11, stiffness: 150 } });
        return (
          <g transform={`translate(${cx}, ${cy}) scale(${0.76 + 0.24 * pop})`}>
            <circle cx={0} cy={0} r={185} fill="none" stroke={theme.secondary} strokeWidth={3} strokeDasharray="14 10" opacity={0.45} transform={`rotate(${tSec * 22})`} />
            <circle cx={0} cy={0} r={148} fill={theme.glow} opacity={0.28} filter={`url(#${uid}_glowStrong)`} />
            <SvgText text={mechanism.result} x={0} y={-20} fill="#FFD633" fontSize={48} maxChars={18} maxLines={2} />
            <SvgText text={`${mechanism.actor_a}${mechanism.actor_b ? ` + ${mechanism.actor_b}` : ""}`} x={0} y={66} fill="#FFFFFF" fontSize={26} maxChars={28} maxLines={2} />
          </g>
        );
      }

      case "concept_comparison": {
        return (
          <g>
            <g transform={`translate(225, ${cy}) scale(${0.75 + 0.25 * enter})`}>
              <circle cx={0} cy={0} r={128} fill={`url(#${uid}_sphereCool)`} stroke={theme.secondary} strokeWidth={4} opacity={0.92} filter={`url(#${uid}_glowSoft)`} />
              <SvgText text={mechanism.actor_a} x={0} y={-8} fill="#FFFFFF" fontSize={26} maxChars={13} />
              <text x={0} y={54} fill="#7CF0FF" fontSize={18} fontWeight={800} textAnchor="middle">SISI A</text>
            </g>
            <g transform={`translate(${cx}, ${cy}) scale(${0.92 + 0.1 * Math.sin(tSec * 5)})`}>
              <circle cx={0} cy={0} r={44} fill={`url(#${uid}_elecCore)`} filter={`url(#${uid}_glowStrong)`} />
              <text x={0} y={10} fill="#0B1221" fontSize={30} fontWeight={900} textAnchor="middle">VS</text>
            </g>
            <g transform={`translate(655, ${cy}) scale(${0.75 + 0.25 * enterB})`}>
              <circle cx={0} cy={0} r={128} fill={`url(#${uid}_sphereWarm)`} stroke="#FDBA74" strokeWidth={4} opacity={0.92} filter={`url(#${uid}_glowSoft)`} />
              <SvgText text={mechanism.actor_b || mechanism.result} x={0} y={-8} fill="#FFFFFF" fontSize={26} maxChars={13} />
              <text x={0} y={54} fill="#FFD633" fontSize={18} fontWeight={800} textAnchor="middle">SISI B</text>
            </g>
          </g>
        );
      }

      case "molecular_reaction":
      case "process_flow":
      default: {
        const ctxText = `${mechanism.title} ${mechanism.actor_a} ${mechanism.actor_b} ${mechanism.result} ${mechanism.caption || ""} ${mechanism.mechanism_note || ""}`.toLowerCase();
        const isBioAccumulation =
          /(usus|pencernaan|jaringan|sel\b|mukosa|lambung|villi|organ|paru|darah|mikroplastik|microplastic|plastik|endap|akumulasi|menumpuk|gut|intestin|tissue|cell|blood|deposit|accumulat|toxin|racun)/.test(
            ctxText
          );

        if (isBioAccumulation) {
          // Anatomical cross-section: intestinal villi lining + lumen flow + jagged microplastic/toxin fragments embedding & accumulating
          const villiCount = 7;
          const baseY = cy + 168;
          const crestY = cy + 36;
          const leftEdge = 70;
          const rightEdge = svgW - 70;
          const segW = (rightEdge - leftEdge) / villiCount;

          // Build smooth continuous finger-like villi wave path along bottom wall
          let villiPath = `M ${leftEdge} ${baseY + 55} L ${leftEdge} ${baseY - 35}`;
          for (let i = 0; i < villiCount; i++) {
            const x0 = leftEdge + i * segW;
            const xm = x0 + segW * 0.5;
            const x1 = x0 + segW;
            const tipY = crestY + (i % 2 === 0 ? -8 : 8);
            villiPath += ` C ${x0 + segW * 0.14} ${baseY - 40}, ${xm - segW * 0.24} ${tipY}, ${xm} ${tipY}`;
            villiPath += ` C ${xm + segW * 0.24} ${tipY}, ${x1 - segW * 0.14} ${baseY - 40}, ${x1} ${baseY - 35}`;
          }
          villiPath += ` L ${rightEdge} ${baseY + 55} Z`;

          // Jagged microplastic/particle shards descending from lumen & lodging into villi crevices
          const shards = [
            { id: 0, sx: 145, sy: 52, tx: 175, ty: cy + 68, rot: 22, delay: 0.04, size: 13, color: "#FFD633" },
            { id: 1, sx: 265, sy: 38, tx: 278, ty: cy + 98, rot: -35, delay: 0.10, size: 15, color: "#FF842A" },
            { id: 2, sx: 380, sy: 60, tx: 388, ty: cy + 72, rot: 48, delay: 0.16, size: 12, color: "#38D9FF" },
            { id: 3, sx: 495, sy: 44, tx: 492, ty: cy + 108, rot: -18, delay: 0.22, size: 16, color: "#FF5C77" },
            { id: 4, sx: 610, sy: 55, tx: 598, ty: cy + 76, rot: 64, delay: 0.28, size: 13, color: "#FFD633" },
            { id: 5, sx: 725, sy: 42, tx: 702, ty: cy + 102, rot: -52, delay: 0.34, size: 14, color: "#FF842A" },
            { id: 6, sx: 330, sy: 32, tx: 342, ty: cy + 132, rot: 15, delay: 0.40, size: 11, color: "#FF5C77" },
            { id: 7, sx: 550, sy: 36, tx: 545, ty: cy + 136, rot: -28, delay: 0.46, size: 12, color: "#FFD633" },
            { id: 8, sx: 440, sy: 48, tx: 442, ty: cy + 124, rot: 38, delay: 0.52, size: 14, color: "#38D9FF" },
          ];

          const depositGlow = clamp01(interpolate(p, [0.55, 0.92], [0, 1]));

          return (
            <g>
              {/* Soft translucent lumen flow lines at top */}
              {[0, 1, 2].map((li) => (
                <path
                  key={li}
                  d={`M ${leftEdge + 20} ${74 + li * 34} Q ${cx} ${58 + li * 34}, ${rightEdge - 20} ${74 + li * 34}`}
                  fill="none"
                  stroke="rgba(124, 240, 255, 0.22)"
                  strokeWidth={2.5}
                  strokeDasharray="16 14"
                  strokeDashoffset={-tSec * 42}
                />
              ))}

              {/* Intestinal tissue / villi cross-section wall */}
              <g opacity={clamp01(enter)}>
                {/* Deep mucosa & capillary base */}
                <path
                  d={villiPath}
                  fill="rgba(190, 49, 82, 0.42)"
                  stroke="#FB7185"
                  strokeWidth={3.5}
                  strokeLinejoin="round"
                />
                {/* Inner sub-mucosal layer */}
                <rect
                  x={leftEdge}
                  y={baseY + 2}
                  width={rightEdge - leftEdge}
                  height={54}
                  rx={12}
                  fill="rgba(136, 19, 55, 0.62)"
                />
                {/* Subtle capillary vessels inside villi */}
                {Array.from({ length: villiCount }).map((_, vi) => {
                  const vx = leftEdge + (vi + 0.5) * segW;
                  const topV = crestY + (vi % 2 === 0 ? 18 : 30);
                  return (
                    <path
                      key={vi}
                      d={`M ${vx - 6} ${baseY + 18} L ${vx - 4} ${topV} Q ${vx} ${topV - 12}, ${vx + 4} ${topV} L ${vx + 6} ${baseY + 18}`}
                      fill="none"
                      stroke="rgba(253, 164, 175, 0.45)"
                      strokeWidth={2.2}
                    />
                  );
                })}
                {/* Inflammation / accumulation warning tint as particles lodge */}
                <ellipse
                  cx={cx}
                  cy={cy + 118}
                  rx={310}
                  ry={62}
                  fill="rgba(255, 132, 42, 0.28)"
                  opacity={depositGlow}
                  filter={`url(#${uid}_glowStrong)`}
                />
              </g>

              {/* Jagged microplastic / toxin shards descending & embedding into villi */}
              {shards.map((sh) => {
                const prog = clamp01((p - sh.delay) / 0.46);
                // Smooth cubic ease-out so shards glide cleanly and settle without bounce
                const ease = 1 - Math.pow(1 - prog, 3);
                const px = sh.sx + (sh.tx - sh.sx) * ease;
                const py = sh.sy + (sh.ty - sh.sy) * ease;
                const r = sh.size;
                const polyPts = `${-r},${-r * 0.4} ${r * 0.2},${-r} ${r},${-r * 0.2} ${r * 0.5},${r * 0.9} ${-r * 0.7},${r * 0.6}`;
                const lodged = prog > 0.85;
                return (
                  <g
                    key={sh.id}
                    transform={`translate(${px.toFixed(1)}, ${py.toFixed(1)}) rotate(${sh.rot})`}
                    opacity={clamp01(prog * 3)}
                  >
                    {lodged ? (
                      <circle
                        cx={0}
                        cy={0}
                        r={r * 1.45}
                        fill="rgba(255, 92, 119, 0.32)"
                        filter={`url(#${uid}_glowSoft)`}
                      />
                    ) : null}
                    <polygon
                      points={polyPts}
                      fill={sh.color}
                      stroke="#FFFFFF"
                      strokeWidth={1.6}
                      strokeLinejoin="round"
                    />
                  </g>
                );
              })}

              {/* Clean anatomical callout labels (actor_a top, actor_b tissue wall, result badge) */}
              <g opacity={clamp01(enter)}>
                <rect x={leftEdge + 12} y={14} width={250} height={42} rx={21} fill="rgba(9,15,29,0.78)" stroke="#FFD633" strokeWidth={1.8} />
                <SvgText text={mechanism.actor_a} x={leftEdge + 137} y={42} fill="#FFD633" fontSize={20} maxChars={18} maxLines={1} />
              </g>
              <g opacity={clamp01(enterB)}>
                <rect x={rightEdge - 262} y={baseY + 8} width={250} height={40} rx={20} fill="rgba(9,15,29,0.82)" stroke="#FB7185" strokeWidth={1.8} />
                <SvgText text={mechanism.actor_b || "Jaringan Usus"} x={rightEdge - 137} y={baseY + 35} fill="#FDA4AF" fontSize={20} maxChars={18} maxLines={1} />
              </g>
              <g opacity={clamp01(payoffSpring)}>
                <rect x={leftEdge + 12} y={baseY + 8} width={270} height={40} rx={20} fill="rgba(127,29,29,0.86)" stroke="#FF842A" strokeWidth={2} />
                <SvgText text={mechanism.result} x={leftEdge + 147} y={baseY + 35} fill="#FFFFFF" fontSize={20} maxChars={20} maxLines={1} />
              </g>
            </g>
          );
        }

        const packetX = interpolate(reactionP, [0, 1], [155, 725]);
        return (
          <g>
            <line x1={155} y1={cy} x2={725} y2={cy} stroke={`url(#${uid}_beamGrad)`} strokeWidth={10} opacity={0.32 * drawPath} filter={`url(#${uid}_glowStrong)`} />
            <line x1={155} y1={cy} x2={725} y2={cy} stroke={`url(#${uid}_beamGrad)`} strokeWidth={4.5} strokeDasharray="12 10" strokeDashoffset={-tSec * 70} opacity={drawPath} />

            {/* Stage A (Hexagonal molecular node) */}
            <g transform={`translate(155, ${cy}) scale(${0.75 + 0.25 * enter})`}>
              <polygon points="-82,0 -41,-71 41,-71 82,0 41,71 -41,71" fill={`url(#${uid}_sphereCool)`} stroke={theme.secondary} strokeWidth={3.5} filter={`url(#${uid}_glowSoft)`} />
              <SvgText text={mechanism.actor_a} x={0} y={2} fill="#FFFFFF" fontSize={22} maxChars={11} />
            </g>
            {/* Stage B (Rounded diamond process node) */}
            <g transform={`translate(${cx}, ${cy}) scale(${0.75 + 0.25 * enterB})`}>
              <rect x={-82} y={-68} width={164} height={136} rx={26} fill={`url(#${uid}_sphereAccent)`} stroke="#C4B5FD" strokeWidth={3.5} filter={`url(#${uid}_glowSoft)`} />
              <SvgText text={mechanism.actor_b || "Proses"} x={0} y={2} fill="#FFFFFF" fontSize={22} maxChars={11} />
            </g>
            {/* Stage Result (Shield/hex payoff node) */}
            <g transform={`translate(725, ${cy}) scale(${0.78 + 0.22 * clamp01(payoffSpring)})`}>
              <polygon points="-86,0 -43,-75 43,-75 86,0 43,75 -43,75" fill={`url(#${uid}_sphereGreen)`} stroke="#7DFFBD" strokeWidth={4} filter={`url(#${uid}_glowStrong)`} />
              <SvgText text={mechanism.result} x={0} y={2} fill="#FFFFFF" fontSize={22} maxChars={11} />
            </g>

            {/* Smooth traveling energy pulse */}
            {reactionP > 0.02 && reactionP < 0.98 && (
              <circle cx={packetX} cy={cy - 96} r={13} fill={`url(#${uid}_elecCore)`} filter={`url(#${uid}_glowSoft)`} />
            )}
          </g>
        );
      }
    }
  };

  return (
    <div
      style={{
        position: "absolute",
        left: 48,
        right: 112,
        top: isFull ? 280 : 300,
        transform: `translate(${shakeEnv}px, ${interpolate(enter, [0, 1], [24, 0])}px)`,
        opacity: clamp01(enter * 1.15),
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 10,
        pointerEvents: "none",
      }}
    >
      {/* Frameless HTML/CSS Flexbox Header Row — Lottie icon & text can NEVER overlap */}
      <div
        style={{
          width: "100%",
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 10,
        }}
      >
        <div
          style={{
            background: "rgba(7, 16, 32, 0.78)",
            backdropFilter: "blur(8px)",
            border: `2px solid ${theme.secondary}`,
            boxShadow: `0 0 22px ${theme.glow}`,
            color: "#FFFFFF",
            fontSize: 22,
            fontWeight: 900,
            lineHeight: 1.15,
            padding: "8px 20px 8px 12px",
            borderRadius: 999,
            letterSpacing: 0.5,
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            maxWidth: "100%",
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
              backdropFilter: "blur(6px)",
              border: "2px solid #FFD633",
              color: "#FFD633",
              fontSize: 20,
              fontWeight: 900,
              padding: "7px 16px",
              borderRadius: 999,
              whiteSpace: "nowrap",
            }}
          >
            {mechanism.condition_badge}
          </div>
        ) : null}
      </div>

      {/* Wide Frameless SVG Full Motion Graphics Stage */}
      <svg
        viewBox={`0 0 ${svgW} ${svgH}`}
        style={{ width: "100%", height: isFull ? 580 : 530, overflow: "visible" }}
      >
        <defs>
          <filter id={`${uid}_glowStrong`} x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="11" result="b1" />
            <feMerge>
              <feMergeNode in="b1" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <filter id={`${uid}_glowSoft`} x="-45%" y="-45%" width="190%" height="190%">
            <feGaussianBlur stdDeviation="5.5" result="b1" />
            <feMerge>
              <feMergeNode in="b1" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <radialGradient id={`${uid}_sphereCool`} cx="34%" cy="30%" r="72%">
            <stop offset="0%" stopColor="#E0F2FE" />
            <stop offset="42%" stopColor={theme.primary} />
            <stop offset="100%" stopColor="#0F172A" />
          </radialGradient>
          <radialGradient id={`${uid}_sphereWarm`} cx="34%" cy="30%" r="72%">
            <stop offset="0%" stopColor="#FED7AA" />
            <stop offset="48%" stopColor="#EA580C" />
            <stop offset="100%" stopColor="#7C2D12" />
          </radialGradient>
          <radialGradient id={`${uid}_sphereGreen`} cx="34%" cy="30%" r="72%">
            <stop offset="0%" stopColor="#BBF7D0" />
            <stop offset="48%" stopColor="#16A34A" />
            <stop offset="100%" stopColor="#064E3B" />
          </radialGradient>
          <radialGradient id={`${uid}_sphereAccent`} cx="34%" cy="30%" r="72%">
            <stop offset="0%" stopColor="#DDD6FE" />
            <stop offset="48%" stopColor="#7C3AED" />
            <stop offset="100%" stopColor="#1E1B4B" />
          </radialGradient>
          <radialGradient id={`${uid}_elecCore`} cx="40%" cy="35%" r="65%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="45%" stopColor="#FFD633" />
            <stop offset="100%" stopColor="#F59E0B" />
          </radialGradient>
          <linearGradient id={`${uid}_beamGrad`} x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor={theme.secondary} />
            <stop offset="50%" stopColor="#FFD633" />
            <stop offset="100%" stopColor="#FF842A" />
          </linearGradient>
        </defs>
        {renderScientificDiagram()}
      </svg>

      {/* Floating Payoff Pill — stays comfortably above bottom: 460 karaoke captions */}
      <div
        style={{
          display: "inline-flex",
          alignItems: "center",
          justifyContent: "center",
          flexWrap: "wrap",
          gap: "6px 14px",
          background: "rgba(9, 15, 29, 0.80)",
          backdropFilter: "blur(8px)",
          border: "2px solid #FFD633",
          boxShadow: "0 12px 28px rgba(0,0,0,0.45), 0 0 18px rgba(255,214,51,0.22)",
          borderRadius: 999,
          padding: "10px 24px",
          maxWidth: "100%",
          transform: `scale(${0.86 + 0.14 * clamp01(payoffSpring)})`,
          opacity: clamp01(enter * 0.4 + payoffSpring * 0.7),
        }}
      >
        {(mechanism.caption || mechanism.mechanism_note) ? (
          <span style={{ color: "#E2E8F0", fontSize: 20, fontWeight: 700, textAlign: "center" }}>
            {mechanism.caption || mechanism.mechanism_note}
          </span>
        ) : null}
        <span style={{ color: "#FFD633", fontSize: 22, fontWeight: 900, textAlign: "center" }}>
          → {mechanism.result}
        </span>
      </div>
    </div>
  );
};
