import { Check } from "lucide-react";
import { useEffect, useState } from "react";
import type { Job } from "@/lib/api";
import { clock, isWide, when } from "@/lib/format";
import { go } from "@/lib/route";
import { cn } from "./ui";

/** A video as a film poster: title and state on the image. Resting the mouse on it plays the video without sound. */
export function Poster({ job, colour }: { job: Job; colour?: string }) {
  const [hover, setHover] = useState(false);
  const [play, setPlay] = useState(false);
  const wide = isWide(job);
  useEffect(() => { // a short wait, so moving across the wall does not start every video
    if (!hover || !job.video || matchMedia("(prefers-reduced-motion: reduce)").matches) return setPlay(false);
    const t = setTimeout(() => setPlay(true), 350);
    return () => clearTimeout(t);
  }, [hover, job.video]);
  const live = job.status === "running" || job.status === "queued";
  return (
    <button onClick={() => go(live ? "create" : "library", { job: job.id })} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}
      className="group relative aspect-[3/4] w-full cursor-pointer overflow-hidden rounded-2xl bg-panel text-left shadow-card ring-1 ring-line transition duration-300 hover:-translate-y-1 hover:shadow-pop hover:ring-white/25">
      {job.poster && wide && <img src={job.poster} alt="" loading="lazy" className="absolute inset-0 size-full scale-125 object-cover opacity-50 blur-xl" />}
      {job.poster && <img src={job.poster} alt="" loading="lazy" className={cn("absolute inset-0 size-full transition duration-500 group-hover:scale-[1.03]", wide ? "object-contain pb-16" : "object-cover")} />}
      {play && <video src={job.video!} autoPlay muted loop playsInline className={cn("absolute inset-0 size-full animate-fade", wide ? "object-contain pb-16" : "object-cover")} />}
      <div className="absolute inset-0 bg-linear-to-t from-black via-black/70 via-35% to-transparent to-75%" />
      <div className="absolute inset-x-3 top-3 flex items-center gap-1.5 text-[11px] font-medium">
        {job.status !== "done" && <span className={cn("rounded-full px-2 py-0.5 backdrop-blur-md", job.status === "failed" ? "bg-red-500/80 text-white" : "bg-accent text-black")}>{job.status === "running" ? `${job.stage ?? "starting"} ${job.pct}%` : job.status}</span>}
      </div>
      <div className="absolute inset-x-3.5 bottom-3.5 space-y-1.5">
        {job.youtube && <p className="flex items-center gap-1 text-[11px] font-medium text-accent"><Check size={13} /> On YouTube</p>}
        <p className="line-clamp-3 text-sm leading-snug font-semibold text-white">{job.title}</p>
        <p className="flex items-center gap-1.5 truncate text-[11px] text-white/65">{job.channel && <i className="size-1.5 shrink-0 rounded-full" style={{ background: colour }} />}<span className="truncate">{job.channel || when(job.created_at)}</span>{job.duration_s ? <span className="num ml-auto pl-1">{clock(job.duration_s)}</span> : null}</p>
      </div>
      {job.status === "running" && <div className="absolute inset-x-0 bottom-0 h-1 bg-white/10"><div className="h-full bg-accent transition-all duration-500" style={{ width: `${job.pct}%` }} /></div>}
    </button>
  );
}
