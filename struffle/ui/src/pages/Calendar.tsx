import { ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import { useMemo, useState } from "react";
import { ScheduleDialog } from "@/components/ScheduleDialog";
import { Button, Card, Input, Notice, Select } from "@/components/ui";
import { api, type Channel, type Job, type Upload } from "@/lib/api";
import { addDays, localParts, monthGrid, shiftMonth, slotsOn, today, weekDays } from "@/lib/calendar";
import { channelColour, clock, matches, SORTS } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const label = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

export function Calendar() {
  const { data: channels } = useApi(api.channels);
  const { data: jobs, reload: reloadJobs } = useApi(api.jobs);
  const { data: uploads, reload: reloadUploads } = useApi(() => api.uploads("2000-01-01"), [], 3000);
  const [view, setView] = useState<"week" | "month">("week");
  const tzOf = (c: string) => channels?.find((x) => x.name === c)?.timezone ?? "Asia/Kolkata";
  const [anchor, setAnchor] = useState(() => today("Asia/Kolkata"));
  const [drag, setDrag] = useState<Job | null>(null);
  const [dialog, setDialog] = useState<{ job: Job; preset?: { channel: string; when: string } } | null>(null);
  const [find, setFind] = useState("");
  const [sort, setSort] = useState<keyof typeof SORTS>("newest");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const names = channels?.map((c) => c.name) ?? [];

  const placed = useMemo(() => { // uploads by channel-local day
    const by: Record<string, { upload: Upload; time: string }[]> = {};
    for (const u of uploads ?? []) {
      const { day, time } = localParts(u.publish_at, tzOf(u.channel));
      (by[day] ??= []).push({ upload: u, time });
    }
    return by;
  }, [uploads, channels]); // eslint-disable-line react-hooks/exhaustive-deps

  const titleOf = (u: Upload) => jobs?.find((j) => j.id === u.job_id)?.title ?? u.job_dir.split("/").pop() ?? "";
  const busy = new Set((uploads ?? []).filter((u) => u.status !== "failed").map((u) => u.job_id));
  const allReady = (jobs ?? []).filter((j) => j.status === "done" && !busy.has(j.id));
  const ready = allReady.filter((j) => matches(j, find)).sort(SORTS[sort]);
  const SHOWN = 40;
  const drop = (day: string, time: string, channel: Channel) => {
    if (!drag) return;
    if (drag.channel && drag.channel !== channel.name) { setError(`This video is for ${drag.channel}. Drop it on a ${drag.channel} slot.`); setDrag(null); return; }
    setError(""); setNote("");
    setDialog({ job: drag, preset: { channel: channel.name, when: `${day}T${time}` } });
    setDrag(null);
  };

  const days = view === "week" ? [weekDays(anchor)] : monthGrid(anchor);
  const step = (n: number) => setAnchor(view === "week" ? addDays(anchor, 7 * n) : shiftMonth(anchor, n));
  const compact = view === "month";
  const now = today("Asia/Kolkata");

  return (
    <div className="space-y-5">
      <Card className="space-y-3">
        <h2 className="font-semibold">Ready to schedule</h2>
        <div className="flex flex-wrap items-center gap-3">
          <p className="mr-auto text-xs text-muted">Drag a video onto a dashed slot, or press Upload.</p>
          <Input className="w-56" type="search" placeholder="Search" aria-label="Search ready videos" value={find} onChange={(e) => setFind(e.target.value)} />
          <Select className="w-40" aria-label="Sort ready videos" value={sort} onChange={(e) => setSort(e.target.value as keyof typeof SORTS)}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="title">Title A to Z</option><option value="longest">Longest first</option>
          </Select>
        </div>
        {!ready.length && <p className="text-sm text-muted">{allReady.length ? "No videos match your search." : "No finished videos waiting."}</p>}
        {ready.length > SHOWN && <p className="text-xs text-muted">Showing {SHOWN} of {ready.length}. Search to narrow it down.</p>}
        <div className="flex gap-3 overflow-x-auto pb-1">
          {ready.slice(0, SHOWN).map((j) => (
            <div key={j.id} draggable onDragStart={() => setDrag(j)} onDragEnd={() => setDrag(null)} className="w-60 shrink-0 cursor-grab space-y-2 rounded-lg border border-line bg-raised p-3 active:cursor-grabbing">
              <p className="line-clamp-2 text-sm">{j.title}</p>
              <div className="flex items-center gap-2 text-xs text-muted">
                <i className="size-2 rounded-full" style={{ background: channelColour(names, j.channel) }} />{j.channel || "no channel"}{j.duration_s ? ` · ${clock(j.duration_s)}` : ""}
                <Button className="ml-auto px-2 py-1 text-xs" onClick={() => { setError(""); setNote(""); setDialog({ job: j }); }}>Upload</Button>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto whitespace-nowrap text-xl font-semibold">{view === "week" ? `${label(weekDays(anchor)[0])} – ${label(weekDays(anchor)[6])}` : new Date(`${anchor}T12:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</h1>
          <Button onClick={() => step(-1)} aria-label="Previous"><ChevronLeft size={16} /></Button>
          <Button onClick={() => setAnchor(now)}>Today</Button>
          <Button onClick={() => step(1)} aria-label="Next"><ChevronRight size={16} /></Button>
          <Button variant={view === "week" ? "primary" : "outline"} onClick={() => setView("week")}>Week</Button>
          <Button variant={view === "month" ? "primary" : "outline"} onClick={() => setView("month")}>Month</Button>
        </div>
        <Notice>{error}</Notice><Notice tone="info">{note}</Notice>
        <div className="flex flex-wrap gap-4 text-xs text-muted">{names.map((n) => <span key={n} className="flex items-center gap-1.5"><i className="size-2.5 rounded-full" style={{ background: channelColour(names, n) }} />{n}</span>)}</div>
        <div className="grid grid-cols-7 gap-px overflow-hidden rounded-xl border border-line bg-line">
          {DAY_NAMES.map((d) => <div key={d} className="bg-panel px-2 py-1.5 text-xs text-muted">{d}</div>)}
          {days.flat().map((day) => (
            <div key={day} className={`min-w-0 space-y-1 bg-panel p-1.5 ${compact ? "min-h-24" : "min-h-56"} ${day === now ? "ring-1 ring-inset ring-accent" : ""} ${compact && day.slice(0, 7) !== anchor.slice(0, 7) ? "opacity-40" : ""}`}>
              <p className="text-xs text-muted">{label(day)}</p>
              {(placed[day] ?? []).map(({ upload: u, time }) => (
                <div key={u.id} title={u.error ?? titleOf(u)} className="rounded-md border-l-4 bg-raised px-1.5 py-1 text-xs" style={{ borderColor: channelColour(names, u.channel) }}>
                  <div className="flex flex-wrap items-center gap-x-1.5"><span className="font-medium">{time}</span>
                    <span className={u.status === "failed" ? "text-red-300" : "text-muted"}>{u.mode === "private" && u.status !== "failed" ? "private, no time" : u.status}</span>
                    {u.studio_url && <a href={u.studio_url} target="_blank" rel="noreferrer" aria-label="Open in YouTube Studio" className="ml-auto text-muted hover:text-white"><ExternalLink size={12} /></a>}
                  </div>
                  {!compact && <p className="line-clamp-2">{titleOf(u)}</p>}
                </div>
              ))}
              {(channels ?? []).flatMap((c) => slotsOn(day, c.slots).map((time) => ({ c, time }))).filter(({ c, time }) => !(placed[day] ?? []).some((p) => p.upload.channel === c.name && p.time === time && p.upload.status !== "failed")).map(({ c, time }) => (
                <div key={c.name + time} onDragOver={(e) => drag && e.preventDefault()} onDrop={() => drop(day, time, c)}
                  title={`${c.name} ${time}`} className={`truncate rounded-md border border-dashed px-1.5 py-1 text-xs text-muted ${drag ? "border-accent text-white" : "border-line"}`} style={{ borderLeft: `4px dashed ${channelColour(names, c.name)}` }}>
                  {time}{compact ? "" : ` ${c.name}`}
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>
      {dialog && <ScheduleDialog job={dialog.job} channels={channels ?? []} preset={dialog.preset} onClose={() => setDialog(null)}
        onDone={(m) => { setNote(m); reloadUploads(); reloadJobs(); }} />}
    </div>
  );
}
