import { CalendarDays, Clapperboard, Lightbulb, Plus, Settings as SettingsIcon } from "lucide-react";
import { motion, MotionConfig } from "motion/react";
import { useEffect } from "react";
import { Toaster } from "sonner";
import { cn, Tip, TipProvider } from "@/components/ui";
import { api } from "@/lib/api";
import { go, useRoute } from "@/lib/route";
import { useApi } from "@/lib/useApi";
import { Calendar } from "@/pages/Calendar";
import { Create } from "@/pages/Create";
import { Ideas } from "@/pages/Ideas";
import { Library } from "@/pages/Library";
import { Settings } from "@/pages/Settings";

const NAV = [
  { page: "create", label: "Create", icon: Plus },
  { page: "library", label: "Library", icon: Clapperboard },
  { page: "calendar", label: "Calendar", icon: CalendarDays },
  { page: "ideas", label: "Ideas", icon: Lightbulb },
  { page: "settings", label: "Settings", icon: SettingsIcon },
];

/** The video being made right now, as a ring that fills up. */
function Rendering({ id, title, stage, pct }: { id: number; title: string; stage: string | null; pct: number }) {
  return (
    <Tip text={`Making "${title}": ${stage ?? "starting"} ${pct}%`}>
      <button onClick={() => go("create", { job: id })} aria-label={`Rendering, ${pct}%`} className="relative grid size-11 cursor-pointer place-items-center rounded-full">
        <svg viewBox="0 0 44 44" className="absolute inset-0 -rotate-90"><circle cx="22" cy="22" r="19" fill="none" strokeWidth="3" className="stroke-line" />
          <circle cx="22" cy="22" r="19" fill="none" strokeWidth="3" strokeLinecap="round" pathLength="100" strokeDasharray={`${pct} 100`} className="stroke-accent transition-all duration-500" /></svg>
        <span className="num text-[11px] font-semibold">{pct}</span>
      </button>
    </Tip>
  );
}

export function App() {
  const { page, query } = useRoute();
  const { data: jobs, error } = useApi(api.jobs, [], 4000);
  const { data: uploads } = useApi(() => api.uploads(new Date().toISOString()), [], 15000);
  useEffect(() => { // N starts a new video, unless you are typing or a window is open
    const on = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key.toLowerCase() === "n" && !e.metaKey && !e.ctrlKey && !e.altKey && !/INPUT|TEXTAREA|SELECT/.test(t.tagName) && !document.querySelector("[role=dialog],[role=listbox]") && t.getAttribute("role") !== "combobox") { e.preventDefault(); go("create"); }
    };
    addEventListener("keydown", on);
    return () => removeEventListener("keydown", on);
  }, []);
  const job = query.get("job") ? Number(query.get("job")) : null;
  const running = jobs?.find((j) => j.status === "running");
  const scheduled = (uploads ?? []).filter((u) => u.mode === "scheduled" && u.status === "scheduled").length;
  return (
    <MotionConfig reducedMotion="user">
      <TipProvider>
        <div className="min-h-full lg:pl-20">
          <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 flex items-center justify-around border-t border-line bg-panel/90 px-2 py-1.5 backdrop-blur-xl lg:inset-y-0 lg:right-auto lg:w-20 lg:flex-col lg:justify-start lg:gap-2 lg:border-t-0 lg:border-r lg:py-5">
            <a href="#/create" aria-label="Struffle, home" className="mb-5 hidden size-10 place-items-center rounded-xl bg-accent text-black lg:grid"><svg viewBox="0 0 32 32" className="size-7"><path d="M12 9.5v13l11-6.5z" fill="currentColor" /></svg></a>
            {NAV.map(({ page: p, label, icon: Icon }) => (
              <Tip key={p} text={p === "create" ? "Create (press N)" : p === "calendar" && scheduled ? `Calendar: ${scheduled} scheduled` : label}>
                <a href={`#/${p}`} aria-label={label} aria-current={page === p ? "page" : undefined} className={cn("relative grid size-12 place-items-center rounded-2xl text-muted transition hover:text-text", page === p && "text-accent")}>
                  {page === p && <motion.span layoutId="nav" transition={{ type: "spring", stiffness: 500, damping: 40 }} className="absolute inset-0 rounded-2xl bg-raised ring-1 ring-line" />}
                  <Icon size={20} className="relative" />
                  {p === "calendar" && scheduled > 0 && <span className="num absolute top-1 right-1 grid h-4 min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-bold text-black">{scheduled}</span>}
                </a>
              </Tip>
            ))}
            {running && <div className="lg:mt-auto"><Rendering {...running} /></div>}
          </nav>
          <motion.main key={page + (job ?? "")} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22, ease: "easeOut" }} className="mx-auto max-w-[1500px] px-4 pt-6 pb-24 sm:px-8 lg:px-10 lg:py-9">
            {error && <p role="alert" className="mb-5 rounded-xl bg-red-500/10 px-3.5 py-2.5 text-sm text-red-300">Struffle is not answering. Start it with: uv run struffle serve</p>}
            {page === "library" ? <Library jobId={job} /> : page === "calendar" ? <Calendar /> : page === "ideas" ? <Ideas /> : page === "settings" ? <Settings /> : <Create jobId={job} jobs={jobs ?? []} scheduled={scheduled} />}
          </motion.main>
        </div>
        <Toaster theme="dark" position="bottom-right" mobileOffset={{ bottom: 76 }} toastOptions={{ style: { background: "var(--color-raised)", border: "1px solid var(--color-line)", color: "var(--color-text)", borderRadius: 14 } }} />
      </TipProvider>
    </MotionConfig>
  );
}
