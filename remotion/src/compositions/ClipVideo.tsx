import React from "react";
import {
  AbsoluteFill,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Audio, Video } from "@remotion/media";
import { loadFont } from "@remotion/google-fonts/Montserrat";
import { loadFont as loadMukta } from "@remotion/google-fonts/Mukta";
import type { CaptionWord, HookConfig, SubtitleConfig } from "../lib/types";
import { Subtitles } from "./Subtitles";
import { HookOverlay } from "./HookOverlay";

const { fontFamily: latin } = loadFont("normal", { weights: ["700"] });
const { fontFamily: devanagari } = loadMukta("normal", { weights: ["700"], subsets: ["devanagari"] });
const montserrat = `${latin}, ${devanagari}`; // Montserrat has no Hindi glyphs

export interface Scene {
  src: string; // path under public/, "" when no media
  kind: "video" | "image" | "none";
  startMs: number;
  endMs: number;
  focus?: { x: number; y: number; zoom: number; aspect: number; backdrop: string }; // painting close-up; x and y are 0-1 in the image
}

export interface ClipVideoProps {
  fps: number;
  width: number;
  height: number;
  durationInFrames: number;
  voiceSrc: string;
  musicSrc: string | null;
  musicVolume: number;
  handle: string;
  accent: string;
  hook: HookConfig | null;
  subtitles: SubtitleConfig;
  scenes: Scene[];
}

const msToFrame = (ms: number, fps: number) => Math.round((ms / 1000) * fps);

// Slow Ken Burns: images alternate zoom in / zoom out / pan; videos drift in gently.
// Minimum scale 1.08 anchored above centre also crops the AI-image corner watermark.
const SceneMedia: React.FC<{ scene: Scene; index: number; frames: number }> = ({ scene, index, frames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = interpolate(frame, [0, frames], [0, 1], { extrapolateRight: "clamp" });
  const mode = scene.kind === "video" ? 0 : index % 3;
  let scale = 1.08 + 0.06 * t;
  let x = 0;
  if (mode === 1) scale = 1.2 - 0.1 * t;
  if (mode === 2) {
    scale = 1.15;
    x = interpolate(t, [0, 1], [-3, 3]);
  }
  // cut punch: quick zoom settle on every scene after the first
  const punch = index === 0 ? 0 : 0.07 * (1 - spring({ frame, fps, config: { damping: 200 }, durationInFrames: 10 }));
  const style: React.CSSProperties = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    transform: `scale(${scale + punch}) translateX(${x}%)`,
    transformOrigin: "50% 40%",
  };
  const flash = index === 0 ? 0 : interpolate(frame, [0, 5], [0.3, 0], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill>
      {scene.kind === "video" && <Video src={staticFile(scene.src)} muted loop style={style} />}
      {scene.kind === "image" && <Img src={staticFile(scene.src)} style={style} />}
      <AbsoluteFill style={{ backgroundColor: "white", opacity: flash }} />
    </AbsoluteFill>
  );
};

// Painting: centre the focus point and drift in slowly, over a pre-blurred backdrop that fills the 16:9 frame.
const PaintingMedia: React.FC<{ scene: Scene; frames: number }> = ({ scene, frames }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const { x, y, zoom, aspect, backdrop } = scene.focus!;
  const w = Math.min(width, height * aspect);
  const h = w / aspect;
  const scale = zoom * interpolate(frame, [0, frames], [1, 1.06], { extrapolateRight: "clamp" });
  // never pan past the painting's edge; a side narrower than the frame stays centred
  const pan = (p: number, size: number, view: number) => {
    const max = Math.max(0, (size * scale - view) / 2);
    return Math.min(max, Math.max(-max, (0.5 - p) * size * scale));
  };
  return (
    <AbsoluteFill style={{ backgroundColor: "black", overflow: "hidden" }}>
      <Img src={staticFile(backdrop)} style={{ position: "absolute", width: "100%", height: "100%", opacity: 0.35 }} />
      <Img
        src={staticFile(scene.src)}
        style={{
          position: "absolute", width: w, height: h, left: (width - w) / 2, top: (height - h) / 2,
          transform: `translate(${pan(x, w, width)}px, ${pan(y, h, height)}px) scale(${scale})`,
        }}
      />
    </AbsoluteFill>
  );
};

const ProgressBar: React.FC<{ accent: string }> = ({ accent }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  return (
    <div style={{ position: "absolute", top: 0, left: 0, height: 8, width: `${(frame / durationInFrames) * 100}%`, backgroundColor: accent, opacity: 0.9 }} />
  );
};

export const ClipVideo: React.FC<Record<string, unknown>> = (raw) => {
  const p = raw as unknown as ClipVideoProps;
  const { fps, durationInFrames } = useVideoConfig();
  const subtitles: SubtitleConfig = {
    ...p.subtitles,
    style: { ...p.subtitles.style, fontFamily: montserrat },
  };
  const fadeOutStart = Math.max(0, durationInFrames - fps);
  const tall = p.height > p.width;

  return (
    <AbsoluteFill style={{ background: "linear-gradient(160deg, #f6d6a8 0%, #c98f6a 45%, #5b4a6b 100%)" }}>
      {p.scenes.map((scene, i) => {
        const from = msToFrame(scene.startMs, fps);
        const frames = Math.max(1, msToFrame(scene.endMs, fps) - from);
        return (
          <Sequence key={i} from={from} durationInFrames={frames} premountFor={fps}>
            {scene.focus ? <PaintingMedia scene={scene} frames={frames} /> : <SceneMedia scene={scene} index={i} frames={frames} />}
          </Sequence>
        );
      })}

      {/* readability: soft darkening behind a Short's centred captions */}
      {tall && <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 52%, rgba(0,0,0,0.42) 0%, rgba(0,0,0,0.12) 55%, rgba(0,0,0,0.25) 100%)" }} />}

      <Subtitles config={subtitles} />
      {p.hook && <HookOverlay config={p.hook} />}

      {tall && <ProgressBar accent={p.accent} />}
      <div style={{ position: "absolute", top: "8.5%", width: "100%", textAlign: "center", fontFamily: montserrat, fontWeight: 700, fontSize: 34, color: "white", opacity: 0.6, letterSpacing: 1, textShadow: "0 2px 8px rgba(0,0,0,0.6)" }}>
        {p.handle}
      </div>

      {p.voiceSrc && <Audio src={staticFile(p.voiceSrc)} />}
      {p.musicSrc && (
        <Audio
          src={staticFile(p.musicSrc)}
          loop
          volume={(f) => p.musicVolume * interpolate(f, [fadeOutStart, durationInFrames], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
        />
      )}
    </AbsoluteFill>
  );
};

export type { CaptionWord };
