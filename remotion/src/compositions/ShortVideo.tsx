import React from "react";
import { AbsoluteFill, Sequence, useVideoConfig } from "remotion";
import { Video } from "@remotion/media";
import type { ShortVideoProps } from "../lib/types";
import { Subtitles } from "./Subtitles";
import { HookOverlay } from "./HookOverlay";
import { VideoEffects } from "./VideoEffects";
import { notoSerifFontFace, NOTO_SERIF_FONT_FAMILY } from "../lib/fonts";

/**
 * Main composition that layers all post-processing on top of the base video.
 * Uses @remotion/media Video for browser-side rendering compatibility.
 */
export const ShortVideo: React.FC<Record<string, unknown>> = (rawProps) => {
  const { fps } = useVideoConfig();
  const { videoUrl, subtitles, hook, effects, card } =
    rawProps as unknown as ShortVideoProps;
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {/* Layer 1: Base video with optional zoom/color effects */}
      <VideoEffects config={effects}>
        <Video
          src={videoUrl}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      </VideoEffects>

      {/* Layer 2: Animated subtitles */}
      {subtitles && <Subtitles config={subtitles} />}

      {/* Layer 3: Hook text overlay */}
      {hook && <HookOverlay config={hook} />}

      {/* Layer 4: Words of the title card at the end */}
      {card && (
        <Sequence from={Math.round(card.startSec * fps)}>
          <style>{notoSerifFontFace}</style>
          <AbsoluteFill
            style={{
              justifyContent: "center",
              alignItems: "center",
              textAlign: "center",
              padding: 80,
              fontFamily: `'${NOTO_SERIF_FONT_FAMILY}', 'Noto Serif', Georgia, serif`,
              fontSize: 84,
              fontWeight: 700,
              lineHeight: 1.4,
              color: "#FFFFFF",
            }}
          >
            {card.text}
          </AbsoluteFill>
        </Sequence>
      )}
    </AbsoluteFill>
  );
};
