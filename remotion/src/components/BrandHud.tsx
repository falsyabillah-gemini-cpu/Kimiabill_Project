import React from "react";
import { Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { MascotUrls } from "../types";

interface TopHudProps {
  sectionTag: string;
  discipline: string;
  sceneIdx: number;
  totalScenes: number;
  requestedBy?: string | null;
}

export const TopHud: React.FC<TopHudProps> = () => {
  return (
    <div
      style={{
        position: "absolute",
        top: 68,
        left: 48,
        pointerEvents: "none",
      }}
    >
      {/* Minimal subtle channel handle only — anti-clutter layout (no stacked discipline/stage pills) */}
      <div
        style={{
          background: "rgba(12, 20, 36, 0.58)",
          border: "1.5px solid rgba(255, 255, 255, 0.45)",
          color: "rgba(255, 255, 255, 0.92)",
          fontSize: 19,
          fontWeight: 800,
          padding: "5px 14px",
          borderRadius: 999,
          letterSpacing: 0.3,
        }}
      >
        @kimiabill
      </div>
    </div>
  );
};

export const HookTitleBanner: React.FC<{
  title: string;
  sectionTag: string;
  discipline: string;
  requestedBy?: string | null;
}> = ({ title }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  // Clean 0-3s hook card only (no stacked eyebrow badge), fading smoothly by 3.2s
  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 150 } });
  const fadeOut = t > 2.7 ? interpolate(t, [2.7, 3.2], [1, 0], { extrapolateRight: "clamp" }) : 1;
  if (fadeOut <= 0.02 || !title) return null;

  return (
    <div
      style={{
        position: "absolute",
        left: 84,
        right: 84,
        top: 1020,
        opacity: enter * fadeOut,
        transform: `translateY(${interpolate(enter, [0, 1], [20, 0])}px)`,
        background: "rgba(11, 18, 33, 0.84)",
        border: "3px solid rgba(255, 255, 255, 0.85)",
        borderRadius: 22,
        padding: "16px 24px",
        boxShadow: "0 12px 28px rgba(0, 0, 0, 0.55)",
        textAlign: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          color: "#FFFFFF",
          fontSize: 36,
          fontWeight: 900,
          lineHeight: 1.2,
        }}
      >
        {title}
      </div>
    </div>
  );
};

export const ClosingSubscribePill: React.FC<{
  durationSec: number;
  requestedBy?: string | null;
}> = ({ durationSec, requestedBy }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  // Appears only in the final ~1.4s for clean seamless loop
  if (t < Math.max(0.5, durationSec - 1.45)) return null;
  const pop = spring({
    frame: Math.max(0, Math.round((t - Math.max(0.5, durationSec - 1.45)) * fps)),
    fps,
    config: { damping: 12, stiffness: 190 },
  });

  return (
    <div
      style={{
        position: "absolute",
        bottom: 245,
        left: 205,
        right: 205,
        transform: `scale(${0.88 + 0.12 * pop})`,
        background: "#EE425C",
        border: "4px solid #FFFFFF",
        borderRadius: 999,
        padding: "12px 20px",
        textAlign: "center",
        color: "#FFFFFF",
        fontSize: 23,
        fontWeight: 900,
        boxShadow: "0 12px 26px rgba(0,0,0,0.48)",
        pointerEvents: "none",
      }}
    >
      {requestedBy ? `🔔 SUBSCRIBE • NEXT REQUEST KAMU!` : `🔔 SUBSCRIBE • SAINS TIAP HARI!`}
    </div>
  );
};

export const MascotPairOverlay: React.FC<{
  poseType: "curious" | "explain" | "celebrate";
  side?: "both" | "left" | "right";
  mascotUrls: MascotUrls;
}> = ({ poseType, side = "both", mascotUrls }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bob = Math.sin((frame / fps) * 3.5) * 6;

  const leftUrl =
    poseType === "curious"
      ? mascotUrls.male_curious
      : poseType === "celebrate"
        ? mascotUrls.male_celebrate
        : mascotUrls.male_explain;
  const rightUrl =
    poseType === "curious"
      ? mascotUrls.female_curious
      : poseType === "celebrate"
        ? mascotUrls.female_celebrate
        : mascotUrls.female_explain;

  return (
    <>
      {(side === "both" || side === "left") && leftUrl ? (
        <Img
          src={leftUrl}
          style={{
            position: "absolute",
            left: 22,
            bottom: 155 + bob,
            height: 175,
            objectFit: "contain",
            pointerEvents: "none",
            filter: "drop-shadow(0 8px 16px rgba(0,0,0,0.45))",
          }}
        />
      ) : null}
      {(side === "both" || side === "right") && rightUrl ? (
        <Img
          src={rightUrl}
          style={{
            position: "absolute",
            right: 22,
            bottom: 155 - bob,
            height: 175,
            objectFit: "contain",
            pointerEvents: "none",
            filter: "drop-shadow(0 8px 16px rgba(0,0,0,0.45))",
          }}
        />
      ) : null}
    </>
  );
};
