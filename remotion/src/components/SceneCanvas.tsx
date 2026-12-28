import React from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { MascotUrls, TimelineSegment } from "../types";
import { ClosingSubscribePill, HookTitleBanner, MascotPairOverlay, TopHud } from "./BrandHud";
import { ScientificMechanismCard } from "./ScientificMechanisms";

interface SceneCanvasProps {
  segment: TimelineSegment;
  sceneIdx: number;
  totalScenes: number;
  title: string;
  discipline: string;
  sectionTag: string;
  requestedBy?: string | null;
  useMascot: boolean;
  mascotUrls: MascotUrls;
}

const LabGridBackdrop: React.FC<{ discipline: string }> = ({ discipline }) => {
  const accent =
    discipline === "fisika"
      ? "#3884FF"
      : discipline === "biologi"
        ? "#24C47C"
        : discipline === "medisinal"
          ? "#EE425C"
          : discipline === "matematika"
            ? "#8B5CF6"
            : "#38D9FF";

  return (
    <AbsoluteFill
      style={{
        background:
          "radial-gradient(circle at 50% 35%, #122447 0%, #0A1328 58%, #050914 100%)",
      }}
    >
      {/* Calm static laboratory scientific grid (no drifting background to prevent dizziness) */}
      <svg
        width="1080"
        height="1920"
        viewBox="0 0 1080 1920"
        style={{ position: "absolute", inset: 0, opacity: 0.18 }}
      >
        <defs>
          <pattern
            id="labgrid"
            width="80"
            height="80"
            patternUnits="userSpaceOnUse"
          >
            <path d="M 80 0 L 0 0 0 80" fill="none" stroke={accent} strokeWidth="1.1" />
          </pattern>
        </defs>
        <rect width="1080" height="1920" fill="url(#labgrid)" />
      </svg>
    </AbsoluteFill>
  );
};

export const SceneCanvas: React.FC<SceneCanvasProps> = ({
  segment,
  sceneIdx,
  totalScenes,
  title,
  discipline,
  sectionTag,
  requestedBy,
  useMascot,
  mascotUrls,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  const isFirst = sceneIdx === 0;
  const isLast = sceneIdx === totalScenes - 1;
  const isRemotionFull = segment.visual_mode === "remotion_full_science";
  const hasMechanismOverlay = !isFirst && !isLast && !isRemotionFull && Boolean(segment.mechanism);

  // Jitter-free smooth camera: zero 2s micro-beat teleports, zero CSS panX/panY pixel stepping.
  // Keep video completely steady (1.0) during mechanism overlays so eyes focus calmly on the diagram;
  // use only a very gentle 1.00 -> 1.035 scale on pure B-roll scenes.
  const motionScale = hasMechanismOverlay
    ? 1.0
    : segment.motion === "slow_zoom_out"
      ? interpolate(frame, [0, Math.max(1, durationInFrames)], [1.035, 1.0])
      : segment.motion === "static"
        ? 1.0
        : interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.035]);

  // Smooth 4-frame opacity cross-in between scenes (no jarring scale snap or flash sweep)
  const sceneFadeIn =
    sceneIdx > 0
      ? interpolate(frame, [0, 4], [0, 1], { extrapolateRight: "clamp" })
      : 1;

  const startFromFrames = Math.max(0, Math.round((segment.footage_start_offset || 0) * fps));

  return (
    <AbsoluteFill
      style={{
        overflow: "hidden",
        opacity: sceneFadeIn,
      }}
    >
      {/* Layer 1: Either Real Footage OR Calm Static Remotion Scientific Backdrop */}
      {isRemotionFull ? (
        <LabGridBackdrop discipline={discipline} />
      ) : (
        <AbsoluteFill style={{ backgroundColor: "#060B16" }}>
          <OffthreadVideo
            src={segment.footage_url}
            startFrom={startFromFrames}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: motionScale !== 1.0 ? `scale(${motionScale.toFixed(4)})` : undefined,
              filter: hasMechanismOverlay
                ? "brightness(0.42) saturate(1.08)"
                : undefined,
            }}
          />
          {/* Clean static readability vignette (zero distracting floating particles) */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              background: hasMechanismOverlay
                ? "radial-gradient(circle at 50% 44%, rgba(10,18,36,0.28) 0%, rgba(6,11,22,0.58) 58%, rgba(4,8,16,0.88) 100%)"
                : "linear-gradient(180deg, rgba(6,11,22,0.52) 0%, rgba(6,11,22,0.05) 22%, rgba(6,11,22,0.06) 62%, rgba(6,11,22,0.70) 100%)",
            }}
          />
        </AbsoluteFill>
      )}

      {/* Layer 2: Top Brand + Stage Pill */}
      <TopHud
        sectionTag={sectionTag}
        discipline={discipline}
        sceneIdx={sceneIdx}
        totalScenes={totalScenes}
        requestedBy={requestedBy}
      />

      {/* Layer 3: Max 1 primary visual element per frame (always Hook banner on 0-3s Scene 1; Mechanism card or callout pill on body scenes) */}
      {isFirst && (
        <HookTitleBanner
          title={title}
          sectionTag={sectionTag}
          discipline={discipline}
          requestedBy={requestedBy}
        />
      )}

      {!isFirst && !isLast && segment.mechanism ? (
        <ScientificMechanismCard
          mechanism={segment.mechanism}
          discipline={discipline}
          variant={isRemotionFull ? "full_canvas" : "overlay"}
        />
      ) : !isFirst && !isLast && isRemotionFull && segment.overlay_badge ? (
        <ScientificMechanismCard
          mechanism={{
            kind: "minimal_formula_badge",
            title: "KONSEP SAINS",
            actor_a: segment.overlay_badge,
            actor_b: "",
            result: segment.overlay_badge,
            caption: "",
          }}
          discipline={discipline}
          variant="full_canvas"
        />
      ) : !isFirst && !isLast && segment.overlay_badge ? (
        <div
          style={{
            position: "absolute",
            top: 430,
            left: 64,
            right: 148,
            display: "flex",
            justifyContent: "flex-start",
            pointerEvents: "none",
            opacity: interpolate(frame, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
            transform: `translateY(${interpolate(frame, [0, 6], [14, 0], { extrapolateRight: "clamp" })}px)`,
          }}
        >
          <div
            style={{
              background: "rgba(9, 15, 29, 0.86)",
              borderLeft: "6px solid #38D9FF",
              borderRadius: 14,
              padding: "10px 18px",
              color: "#FFFFFF",
              fontSize: 28,
              fontWeight: 900,
              boxShadow: "0 10px 24px rgba(0,0,0,0.45)",
              maxWidth: "100%",
            }}
          >
            {segment.overlay_badge}
          </div>
        </div>
      ) : null}

      {/* Layer 4: Mascots ONLY if explicitly enabled AND frame has no mechanism/hook card */}
      {useMascot && !isFirst && !segment.mechanism && (
        <MascotPairOverlay
          poseType={isLast ? "celebrate" : "explain"}
          side={sceneIdx % 2 === 1 ? "left" : "right"}
          mascotUrls={mascotUrls}
        />
      )}

      {/* Layer 5: Minimal subtle Closing Pill on final ~1.2s */}
      {isLast && (
        <ClosingSubscribePill
          durationSec={segment.duration_sec}
          requestedBy={requestedBy}
        />
      )}
    </AbsoluteFill>
  );
};
