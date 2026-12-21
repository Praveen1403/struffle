import { Player } from "@remotion/player";
import { useEffect, useState } from "react";
import { ClipVideo } from "../../../remotion/src/compositions/ClipVideo";
import { api } from "@/lib/api";
import { Notice } from "./ui";

/** Remotion Player showing the hook, captions and style from the job's script. No footage or voice: word timing is approximate. */
export function Preview({ jobId, style, version }: { jobId: number; style: string; version: number }) {
  const [props, setProps] = useState<Record<string, any> | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    setError("");
    api.look(jobId, style).then(setProps).catch((e: Error) => setError(e.message));
  }, [jobId, style, version]);
  if (error) return <Notice>{error}</Notice>;
  if (!props) return <p className="text-sm text-muted">Loading preview…</p>;
  const tall = props.height > props.width;
  return (
    <div className="space-y-2">
      <div style={{ width: tall ? 240 : "100%", maxWidth: tall ? 240 : 640 }}>
        <Player
          component={ClipVideo}
          inputProps={props}
          durationInFrames={props.durationInFrames}
          fps={props.fps}
          compositionWidth={props.width}
          compositionHeight={props.height}
          controls
          style={{ width: "100%", borderRadius: 12, overflow: "hidden" }}
        />
      </div>
      <p className="text-xs text-muted">Look preview: text and style only. The real video has footage and voice.</p>
    </div>
  );
}
