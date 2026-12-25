import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { Popover } from "radix-ui";
import { useState } from "react";
import { monthGrid, shiftMonth, today, from24, to24 } from "@/lib/calendar";
import { HERE } from "@/lib/format";
import { cn, Label, Select } from "./ui";

const SLOTS = [12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11].flatMap((h) => ["00", "30"].map((m) => `${h}:${m}`)); // every 30 minutes, like YouTube
const step = "cursor-pointer rounded-md p-1 text-muted transition hover:bg-white/10 hover:text-text";
const nice = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/** Pick a day on a calendar and a time from a 30-minute list with an AM/PM switch. Values are "YYYY-MM-DD" and "HH:MM" (24-hour); empty until chosen. */
export function DateTimePicker({ date, time, tz = HERE, hint, onChange }: { date: string; time: string; tz?: string; hint?: string; onChange: (v: { date: string; time: string }) => void }) {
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
        <div className="min-w-40 flex-1"><Label title="Date">
          <Popover.Root open={open} onOpenChange={setOpen}>
            <Popover.Trigger className="flex w-full cursor-pointer items-center justify-between rounded-xl border border-line bg-bg px-3.5 py-2 text-sm transition hover:border-white/15">
              <span className={date ? "" : "text-muted"}>{date ? nice(date) : "Pick a date"}</span><CalendarDays size={15} className="text-muted" />
            </Popover.Trigger>
            <Popover.Portal>
              <Popover.Content align="start" sideOffset={6} collisionPadding={8} aria-label="Pick a date" className="z-[60] w-56 animate-fade rounded-xl border border-line bg-raised p-2.5 shadow-pop outline-none">
                <div className="mb-1 flex items-center justify-between">
                  <button type="button" aria-label="Previous month" className={step} onClick={() => setAnchor(shiftMonth(anchor, -1))}><ChevronLeft size={14} /></button>
                  <span className="text-xs font-medium">{new Date(`${anchor}T12:00:00Z`).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })}</span>
                  <button type="button" aria-label="Next month" className={step} onClick={() => setAnchor(shiftMonth(anchor, 1))}><ChevronRight size={14} /></button>
                </div>
                <div className="grid grid-cols-7 justify-items-center text-xs">
                  {["M", "T", "W", "T", "F", "S", "S"].map((d, i) => <span key={i} className="grid h-6 place-items-center text-[10px] text-muted">{d}</span>)}
                  {monthGrid(anchor).flat().map((day) => (
                    <button key={day} type="button" aria-label={nice(day)} disabled={day < min} onClick={() => { onChange({ date: day, time }); setOpen(false); }}
                      className={cn("num grid size-7 cursor-pointer place-items-center rounded-full transition hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-25 disabled:hover:bg-transparent", day.slice(0, 7) !== anchor.slice(0, 7) && "invisible",
                        day === min && "text-accent", day === date && "bg-accent font-semibold text-black hover:bg-accent")}>{+day.slice(8)}</button>
                  ))}
                </div>
              </Popover.Content>
            </Popover.Portal>
          </Popover.Root>
        </Label></div>
        <div className="w-36"><Label title="Time">
          <Select aria-label="Time" placeholder="Pick a time" value={key} onChange={(v) => { const [h, m] = v.split(":"); onChange({ date, time: to24(+h, m, pm) }); }}
            options={[...(key && !SLOTS.includes(key) ? [key] : []), ...SLOTS].map((s) => [s, s])} />
        </Label></div>
        <div role="group" aria-label="AM or PM" className="relative grid h-[38px] w-28 grid-cols-2 rounded-xl border border-line bg-bg p-0.5 text-sm font-medium">
          <span className={cn("absolute inset-y-0.5 left-0.5 w-[calc(50%-2px)] rounded-[10px] bg-accent transition-transform", pm && "translate-x-full")} />
          {[false, true].map((v) => (
            <button key={String(v)} type="button" aria-pressed={pm === v} onClick={() => flip(v)} className={cn("relative z-10 cursor-pointer rounded-[10px] transition-colors", pm === v ? "text-black" : "text-muted hover:text-white")}>{v ? "PM" : "AM"}</button>
          ))}
        </div>
      </div>
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}
