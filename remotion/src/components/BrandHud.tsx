import React from "react";
import { Lottie } from "@remotion/lottie";
import { Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import hookPulseData from "../lottie/hookPulse.json";
import subscribeTapData from "../lottie/subscribeTap.json";
import type { MascotUrls } from "../types";

interface TopHudProps {
  sectionTag: string;
  discipline: string;
  sceneIdx: number;
  totalScenes: number;
  requestedBy?: string | null;
}

export const TopHud: React.FC<TopHudProps> = () => {
  // Clean creator-first frameless look: zero generic AI top-left / top-right corner badges
  return null;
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
  // Clean 0-3.2s bold kinetic typography + Lottie shockwave inside safe zone (left >= 64, right >= 148)
  const enter = spring({ frame, fps, config: { damping: 12, stiffness: 220 } });
  const accentSweep = interpolate(frame, [0, Math.max(1, Math.round(0.9 * fps))], [0, 1], {
    extrapolateRight: "clamp",
  });
  const fadeOut = t > 2.7 ? interpolate(t, [2.7, 3.2], [1, 0], { extrapolateRight: "clamp" }) : 1;
  if (fadeOut <= 0.02 || !title) return null;

  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        right: 148,
        top: 460,
        opacity: fadeOut,
        transform: `translateY(${interpolate(enter, [0, 1], [14, 0])}px) scale(${interpolate(enter, [0, 1], [0.96, 1.0])})`,
        background: "rgba(8, 13, 24, 0.88)",
        backdropFilter: "blur(8px)",
        border: "1.5px solid rgba(255, 214, 51, 0.45)",
        borderLeft: "8px solid #FFD633",
        borderRadius: 16,
        padding: "16px 20px 14px",
        boxShadow: "0 16px 36px rgba(0, 0, 0, 0.62)",
        textAlign: "left",
        pointerEvents: "none",
        overflow: "hidden",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <div style={{ width: 54, height: 54, flexShrink: 0 }}>
          <Lottie animationData={hookPulseData} style={{ width: 54, height: 54 }} loop />
        </div>
        <div
          style={{
            color: "#FFFFFF",
            fontSize: 40,
            fontWeight: 900,
            lineHeight: 1.15,
            letterSpacing: -0.35,
            textShadow: "0 2px 8px rgba(0,0,0,0.45)",
          }}
        >
          {title}
        </div>
      </div>
      <div
        style={{
          marginTop: 10,
          height: 3.5,
          width: `${Math.round(accentSweep * 100)}%`,
          borderRadius: 999,
          background: "linear-gradient(90deg, #FFD633 0%, #38D9FF 100%)",
        }}
      />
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
  // Seamless loop protection: suppress generic outro CTA pill so viewers don't swipe away early before looping
  if (!requestedBy) return null;
  if (t < Math.max(0.5, durationSec - 1.1)) return null;
  const pop = spring({
    frame: Math.max(0, Math.round((t - Math.max(0.5, durationSec - 1.1)) * fps)),
    fps,
    config: { damping: 12, stiffness: 190 },
  });

  return (
    <div
      style={{
        position: "absolute",
        bottom: 585,
        left: 110,
        right: 165,
        transform: `scale(${0.90 + 0.10 * pop})`,
        background: "rgba(238, 66, 92, 0.94)",
        border: "3px solid #FFFFFF",
        borderRadius: 16,
        padding: "8px 16px",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 10,
        color: "#FFFFFF",
        fontSize: 22,
        fontWeight: 900,
        boxShadow: "0 12px 26px rgba(0,0,0,0.48)",
        pointerEvents: "none",
      }}
    >
      <div style={{ width: 34, height: 34, flexShrink: 0 }}>
        <Lottie animationData={subscribeTapData} style={{ width: 34, height: 34 }} loop />
      </div>
      <span>{requestedBy ? `SUBSCRIBE • NEXT REQUEST KAMU!` : `SUBSCRIBE • KIMIABILL SAINS`}</span>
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
