import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { monthGrid, shiftMonth, today, from24, to24 } from "@/lib/calendar";
import { cn, Button, Label, Select } from "./ui";

const SLOTS = [12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].flatMap((h) => ["00", "30"].map((m) => `${h}:${m}`)); // every 30 minutes, like YouTube
const nice = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/** Pick a day on a calendar and a time from a 30-minute list with an AM/PM switch. Values are "YYYY-MM-DD" and "HH:MM" (24-hour); empty until chosen. */
export function DateTimePicker({ date, time, tz = "Asia/Kolkata", hint, onChange }: { date: string; time: string; tz?: string; hint?: string; onChange: (v: { date: string; time: string }) => void }) {
  const [open, setOpen] = useState(false);
  const [anchor, setAnchor] = useState(date || today(tz));
  const [emptyPm, setEmptyPm] = useState(true); // which side the switch rests on before a time is picked
  const t = time ? from24(time) : null;
  const pm = t ? t.pm : emptyPm;
  const key = t ? `${t.h12}:${t.minute}` : "";
  const min = today(tz);
  const flip = (v: boolean) => { setEmptyPm(v); if (t) onChange({ date, time: to24(t.h12, t.minute, v) }); };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1"><Label title="Date">
          <Button variant="outline" className="w-full justify-between font-normal" onClick={() => setOpen(!open)} aria-expanded={open}>
            <span className={date ? "" : "text-muted"}>{date ? nice(date) : "Pick a date"}</span><CalendarDays size={16} />
          </Button>
        </Label></div>
        <div className="w-32"><Label title="Time">
          <Select value={key} onChange={(e) => { const [h, m] = e.target.value.split(":"); onChange({ date, time: to24(+h, m, pm) }); }}>
            <option value="" disabled>Pick a time</option>
            {key && !SLOTS.includes(key) && <option value={key}>{key}</option>}
            {SLOTS.map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        </Label></div>
        <div role="group" aria-label="AM or PM" className="relative grid h-[38px] w-28 grid-cols-2 rounded-lg border border-line bg-bg p-0.5 text-sm font-medium">
          <span className={cn("absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-md bg-accent transition-transform", pm && "translate-x-full")} />
          {[false, true].map((v) => (
            <button key={String(v)} type="button" aria-pressed={pm === v} onClick={() => flip(v)} className={cn("relative z-10 rounded-md transition-colors", pm === v ? "text-black" : "text-muted hover:text-white")}>{v ? "PM" : "AM"}</button>
          ))}
        </div>
      </div>
      {hint && <p className="text-xs text-muted">{hint}</p>}
      {open && (
        <div className="rounded-lg border border-line bg-bg p-3">
          <div className="mb-2 flex items-center justify-between">
            <Button variant="ghost" className="px-2 py-1" aria-label="Previous month" onClick={() => setAnchor(shiftMonth(anchor, -1))}><ChevronLeft size={16} /></Button>
            <span className="text-sm font-medium">{new Date(`${anchor}T12:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</span>
            <Button variant="ghost" className="px-2 py-1" aria-label="Next month" onClick={() => setAnchor(shiftMonth(anchor, 1))}><ChevronRight size={16} /></Button>
          </div>
          <div className="grid grid-cols-7 gap-1 text-center text-sm">
            {["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].map((d) => <span key={d} className="py-1 text-xs text-muted">{d}</span>)}
            {monthGrid(anchor).flat().map((day) => (
              <button key={day} type="button" disabled={day < min} onClick={() => { onChange({ date: day, time }); setOpen(false); }}
                className={cn("rounded-md py-1.5 hover:bg-raised disabled:cursor-not-allowed disabled:opacity-25 disabled:hover:bg-transparent", day.slice(0, 7) !== anchor.slice(0, 7) && "opacity-40",
                  day === min && "ring-1 ring-accent", day === date && "bg-accent text-black hover:bg-accent")}>{+day.slice(8)}</button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
