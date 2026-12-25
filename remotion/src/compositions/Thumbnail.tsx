import React, { useLayoutEffect, useRef } from "react";
import { AbsoluteFill, Img, staticFile, useVideoConfig } from "remotion";

type Props = { src: string; backdrop: string; aspect: number; text: string; x: number; y: number; zoom: number };

const BOX = 800; // px on the right for the painting; the words start on the left and may overlap its faded edge

// Painting-video thumbnail: big words on the left, a close-up of the painting on the right.
export const Thumbnail: React.FC<Record<string, unknown>> = (raw) => {
  const p = raw as unknown as Props;
  const { height } = useVideoConfig();
  const h = Math.max(height * p.zoom, BOX / p.aspect);
  const w = h * p.aspect;
  const place = (view: number, size: number, c: number) => Math.min(0, Math.max(view - size, view / 2 - c * size));
  const words = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const e = words.current!;
    for (let s = 170; s >= 60; s -= 2) {
      e.style.fontSize = `${s}px`;
      if (e.offsetWidth <= 590 && e.offsetHeight <= 680) break;
    }
  }, [p.text]);
  return (
    <AbsoluteFill style={{ backgroundColor: "black", overflow: "hidden" }}>
      {p.backdrop && <Img src={staticFile(p.backdrop)} style={{ position: "absolute", width: "100%", height: "100%", filter: "brightness(0.45)" }} />}
      <div style={{ position: "absolute", right: 0, top: 0, width: BOX, height, overflow: "hidden", WebkitMaskImage: "linear-gradient(90deg, transparent 0, #000 22%)" }}>
        {p.src && <Img src={staticFile(p.src)} style={{ position: "absolute", maxWidth: "none", width: w, height: h, left: place(BOX, w, p.x), top: place(height, h, p.y), filter: "contrast(1.06) saturate(1.15)" }} />}
      </div>
      <div
        ref={words}
        style={{
          position: "absolute", left: 44, top: "50%", transform: "translateY(-50%)", whiteSpace: "pre", fontWeight: 700, lineHeight: 1.32,
          fontFamily: '"Kohinoor Devanagari", "Devanagari Sangam MN"', color: "#FFE14A", WebkitTextStroke: "15px #000", paintOrder: "stroke fill",
        }}
      >
        {p.text}
      </div>
    </AbsoluteFill>
  );
};
