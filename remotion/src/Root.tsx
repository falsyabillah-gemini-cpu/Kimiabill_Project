import React from "react";
import { Composition } from "remotion";
import { ShortsComposition } from "./ShortsComposition";
import type { RemotionRenderProps } from "./types";

const DEFAULT_PROPS: RemotionRenderProps = {
  title: "Kimiabill Sains Nyata",
  discipline: "kimia",
  section_tag: "REGULER",
  section_tagline: "",
  requested_by: null,
  use_mascot: false,
  mascot_urls: {},
  audio_url: "",
  total_duration_sec: 30,
  segments: [],
  subtitles: [],
  word_timings: [],
  subtitle_font_size_ratio: 0.052,
  render_width: 1080,
  render_height: 1920,
  render_fps: 30,
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="KimiabillShorts"
      component={ShortsComposition as unknown as React.ComponentType<Record<string, unknown>>}
      durationInFrames={900}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={({ props }) => {
        const fps = Number(props.render_fps || 30);
        const width = Number(props.render_width || 1080);
        const height = Number(props.render_height || 1920);
        const durSec = Math.max(1, Number(props.total_duration_sec || 30));
        return {
          fps,
          width,
          height,
          durationInFrames: Math.max(15, Math.ceil(durSec * fps)),
        };
      }}
    />
  );
};
