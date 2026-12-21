import { CalendarDays, Lightbulb, Library as LibraryIcon, Plus, Settings as SettingsIcon } from "lucide-react";
import { useEffect } from "react";
import { cn } from "@/components/ui";
import { go, useRoute } from "@/lib/route";
import { Calendar } from "@/pages/Calendar";
import { Create } from "@/pages/Create";
import { Ideas } from "@/pages/Ideas";
import { Library } from "@/pages/Library";
import { Settings } from "@/pages/Settings";

const NAV = [
  { page: "create", label: "Create", icon: Plus },
  { page: "library", label: "Library", icon: LibraryIcon },
  { page: "calendar", label: "Calendar", icon: CalendarDays },
  { page: "ideas", label: "Ideas", icon: Lightbulb },
  { page: "settings", label: "Settings", icon: SettingsIcon },
];

export function App() {
  const { page, query } = useRoute();
  useEffect(() => { // N starts a new video, unless you are typing
    const on = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key.toLowerCase() === "n" && !e.metaKey && !e.ctrlKey && !e.altKey && !/INPUT|TEXTAREA|SELECT/.test(t.tagName)) { e.preventDefault(); go("create"); }
    };
    addEventListener("keydown", on);
    return () => removeEventListener("keydown", on);
  }, []);
  const job = query.get("job") ? Number(query.get("job")) : null;
  return (
    <div className="flex min-h-full flex-col lg:flex-row">
      <nav className="flex shrink-0 items-center gap-1 border-b border-line bg-panel p-2 lg:sticky lg:top-0 lg:h-screen lg:w-52 lg:flex-col lg:items-stretch lg:border-b-0 lg:border-r lg:p-4">
        <p className="px-3 py-2 text-lg font-bold tracking-tight lg:mb-4"><span className="text-accent">●</span> Struffle</p>
        {NAV.map(({ page: p, label, icon: Icon }) => (
          <a key={p} href={`#/${p}`} className={cn("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-muted transition hover:bg-raised hover:text-white", page === p && "bg-raised text-white")}>
            <Icon size={17} className={page === p ? "text-accent" : ""} />{label}
            {p === "create" && <kbd className="ml-auto hidden rounded border border-line px-1.5 text-xs lg:block">N</kbd>}
          </a>
        ))}
      </nav>
      <main className="min-w-0 flex-1 p-4 lg:p-8">
        {page === "create" && <Create jobId={job} />}
        {page === "library" && <Library jobId={job} />}
        {page === "calendar" && <Calendar />}
        {page === "ideas" && <Ideas />}
        {page === "settings" && <Settings />}
      </main>
    </div>
  );
}
