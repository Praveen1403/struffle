import { useEffect, useRef, useState } from "react";
import { api, type Job } from "@/lib/api";
import { clock, isWide } from "@/lib/format";
import { Button, cn, Segmented, type Option } from "./ui";

/** keep: the one the video already has. none: YouTube picks. Nothing is saved until the upload starts. */
export type Thumb = { kind: "keep" | "none" | "file" | "frame"; file?: File; second?: number };

/** Save the chosen image or frame beside the video; false if there is nothing new to save. */
export async function saveThumbnail(job: Job, t: Thumb): Promise<boolean> {
  if (t.kind === "file" && t.file) await api.setThumbnail(job.id, { path: await api.upload(t.file) });
  else if (t.kind === "frame") await api.setThumbnail(job.id, { second: t.second ?? 1 });
  else return false;
  return true;
}

/** `onYouTube`: the video is already there, so the choice is to change its thumbnail or leave it (YouTube cannot be asked to pick again). */
export function ThumbnailPicker({ job, value, onChange, onYouTube }: { job: Job; value: Thumb; onChange: (t: Thumb) => void; onYouTube?: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState("");
  const [length, setLength] = useState(job.duration_s ?? 0);
  const second = value.second ?? 1;
  useEffect(() => {
    if (!value.file) return setUrl("");
    const made = URL.createObjectURL(value.file);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [value.file]);
  useEffect(() => { if (value.kind === "frame" && video.current) video.current.currentTime = second; }, [value.kind, second]);

  const image = value.kind === "keep" ? job.thumbnail : value.kind === "file" ? url : null;
  const box = cn("shrink-0 rounded-xl bg-bg object-contain ring-1 ring-line", isWide(job) ? "aspect-video w-48" : "aspect-[9/16] w-24");
  const start: Option[] = onYouTube ? [["keep", "No change"]] : [...(job.thumbnail ? [["keep", "Current"] as Option] : []), ["none", "YouTube picks"]];
  const options: Option[] = [...start, ["frame", "Video frame"], ["file", "My image"]];
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium">Thumbnail</p>
      <Segmented label="Thumbnail" value={value.kind} options={options} onChange={(kind) => onChange({ ...value, kind: kind as Thumb["kind"] })} />
      {value.kind !== "none" && !(onYouTube && value.kind === "keep") && (
        <div className="flex items-center gap-4">
          {value.kind === "frame" ? <video ref={video} src={job.video ?? undefined} muted playsInline preload="auto" aria-label="Chosen frame" className={box} onLoadedMetadata={(e) => { setLength(e.currentTarget.duration); e.currentTarget.currentTime = second; }} />
            : image ? <img src={image} alt="Thumbnail" className={box} /> : <div className={box} />}
          <div className="min-w-0 flex-1 space-y-2 text-xs text-muted">
            {value.kind === "frame" && <>
              <input type="range" aria-label="Moment in the video" className="w-full cursor-pointer accent-accent" min={0} max={Math.max(0, length - 0.2)} step={0.1} value={second} onChange={(e) => onChange({ ...value, second: +e.target.value })} />
              <p className="num">{clock(Math.floor(second))} of {clock(Math.floor(length))}</p>
            </>}
            {value.kind === "file" && <>
              <Button onClick={() => input.current?.click()}>{value.file ? "Choose another" : "Choose image"}</Button>
              <input ref={input} type="file" hidden aria-label="Thumbnail image" accept=".jpg,.jpeg,.png,.webp" onChange={(e) => { const file = e.target.files?.[0]; if (file) onChange({ ...value, file }); e.target.value = ""; }} />
              <p className="truncate">{value.file?.name ?? `JPG, PNG or WebP. Best size: ${isWide(job) ? "1280 × 720, wide" : "2160 × 3840, upright"}.`}</p>
            </>}
            {value.kind === "keep" && <p>Saved with this video.</p>}
          </div>
        </div>
      )}
    </div>
  );
}
