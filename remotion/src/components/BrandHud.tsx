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

export const TopHud: React.FC<TopHudProps> = ({
  sectionTag,
  discipline,
  sceneIdx,
  totalScenes,
  requestedBy,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 160 } });

  const isFirst = sceneIdx === 0;
  const isLast = sceneIdx === totalScenes - 1;
  const isKarat = sectionTag === "KARAT";
  const isDapur = sectionTag === "DAPUR";

  let pillText = `TAHAP ${sceneIdx} • PROSES SAINS`;
  let pillBg = "#3884FF";
  if (isFirst) {
    if (isKarat) {
      pillText = "KARAT • KABAR RISET TERKINI";
      pillBg = "#FF842A";
    } else if (isDapur) {
      pillText = "KIMIA DAPUR • SAINS RUMAH!";
      pillBg = "#24C47C";
    } else if (requestedBy) {
      pillText = `REQUEST PENONTON!`;
      pillBg = "#06B6D4";
    } else {
      pillText = "KOK BISA?!";
      pillBg = "#EE425C";
    }
  } else if (isLast) {
    pillText = "TERJAWAB!";
    pillBg = "#24C47C";
  }

  return (
    <div
      style={{
        position: "absolute",
        top: 74,
        left: 52,
        right: 52,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 14,
        pointerEvents: "none",
      }}
    >
      {/* Top row: @kimiabill + discipline badge */}
      <div
        style={{
          width: "100%",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <div
          style={{
            background: "rgba(12, 20, 36, 0.85)",
            border: "2.5px solid #FFFFFF",
            color: "#FFFFFF",
            fontSize: 23,
            fontWeight: 900,
            padding: "8px 20px",
            borderRadius: 999,
            boxShadow: "0 8px 18px rgba(0,0,0,0.45)",
          }}
        >
          🧪 @kimiabill
        </div>
        <div
          style={{
            background: "rgba(12, 20, 36, 0.78)",
            border: "2px solid #38D9FF",
            color: "#38D9FF",
            fontSize: 19,
            fontWeight: 800,
            padding: "6px 16px",
            borderRadius: 999,
            textTransform: "uppercase",
          }}
        >
          {discipline}
        </div>
      </div>

      {/* Stage / Hook Pill */}
      <div
        style={{
          transform: `scale(${interpolate(pop, [0, 1], [0.85, 1])})`,
          background: pillBg,
          border: "3px solid #0B1221",
          color: "#FFFFFF",
          fontSize: 28,
          fontWeight: 900,
          padding: "10px 30px",
          borderRadius: 999,
          boxShadow: "0 10px 24px rgba(0,0,0,0.45)",
          letterSpacing: 0.4,
        }}
      >
        {pillText}
      </div>
    </div>
  );
};

export const HookTitleBanner: React.FC<{
  title: string;
  sectionTag: string;
  discipline: string;
  requestedBy?: string | null;
}> = ({ title, sectionTag, discipline, requestedBy }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  // Kinetic hook title sits cleanly in lower-middle zone ONLY on scene 1 (leaving upper B-roll clear), fading smoothly by 4.2s
  const enter = spring({ frame, fps, config: { damping: 14, stiffness: 150 } });
  const fadeOut = t > 3.6 ? interpolate(t, [3.6, 4.2], [1, 0], { extrapolateRight: "clamp" }) : 1;
  if (fadeOut <= 0.02 || !title) return null;

  const eyebrow =
    sectionTag === "KARAT"
      ? "EDISI WEEKEND • KARAT"
      : sectionTag === "DAPUR"
        ? "EDISI SIANG • KIMIA DAPUR"
        : requestedBy
          ? `REQUEST • ${requestedBy.slice(0, 22)}`
          : `SAINS • ${discipline.toUpperCase()}`;

  return (
    <div
      style={{
        position: "absolute",
        left: 76,
        right: 76,
        top: 990,
        opacity: enter * fadeOut,
        transform: `translateY(${interpolate(enter, [0, 1], [24, 0])}px)`,
        background: "rgba(255, 255, 255, 0.96)",
        border: "5px solid #0B1221",
        borderRadius: 28,
        padding: "18px 26px",
        boxShadow: "8px 10px 0 rgba(11, 18, 33, 0.72)",
        textAlign: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "inline-block",
          background: sectionTag === "DAPUR" ? "#24C47C" : "#3884FF",
          color: "#FFFFFF",
          fontSize: 19,
          fontWeight: 900,
          padding: "5px 16px",
          borderRadius: 999,
          marginBottom: 10,
        }}
      >
        {eyebrow}
      </div>
      <div
        style={{
          color: "#0B1221",
          fontSize: 38,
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
