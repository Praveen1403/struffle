import clsx, { type ClassValue } from "clsx";
import { Check, ChevronDown, X } from "lucide-react";
import { Dialog as RDialog, Select as RSelect, Switch as RSwitch, Tooltip as RTooltip } from "radix-ui";
import type { ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from "react";
import { twMerge } from "tailwind-merge";

export const cn = (...a: ClassValue[]) => twMerge(clsx(a));

const variants = {
  primary: "bg-accent text-black shadow-[0_1px_0_0_rgb(255_255_255/0.45)_inset,0_8px_24px_-12px_var(--color-accent)] hover:brightness-110",
  outline: "border border-line bg-raised/70 hover:border-white/20 hover:bg-raised",
  ghost: "text-muted hover:bg-raised hover:text-text",
  danger: "border border-red-500/40 text-red-300 hover:bg-red-500/10",
};
export function Button({ variant = "outline", className, type = "button", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants }) {
  return <button {...p} type={type} className={cn("inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap rounded-xl px-4 py-2 text-sm font-medium transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40 disabled:active:scale-100", variants[variant], className)} />;
}

export const Card = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) => <div {...p} className={cn("rounded-2xl border border-line bg-panel p-5 shadow-card", className)} />;

export const Badge = ({ className, ...p }: HTMLAttributes<HTMLSpanElement>) => <span {...p} className={cn("inline-flex items-center gap-1 rounded-full bg-raised px-2.5 py-0.5 text-xs text-muted", className)} />;

const field = "w-full rounded-xl border border-line bg-bg px-3.5 py-2 text-sm text-text outline-none transition placeholder:text-muted/70 hover:border-white/15 focus:border-accent disabled:opacity-50";
export const Input = ({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cn(field, className)} />;
export const Textarea = ({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cn(field, "resize-y", className)} />;

const NONE = "__none"; // Radix does not allow an empty value
export type Option = [value: string, label: ReactNode];
export function Select({ value, onChange, options, placeholder, className, ...p }: { value: string; onChange: (v: string) => void; options: Option[]; placeholder?: string; className?: string; "aria-label"?: string }) {
  const known = options.some(([v]) => v === value);
  return (
    <RSelect.Root value={known ? value || NONE : ""} onValueChange={(v) => v && onChange(v === NONE ? "" : v)}>
      <RSelect.Trigger {...p} className={cn(field, "flex cursor-pointer items-center justify-between gap-2 text-left data-[placeholder]:text-muted", className)}>
        <span className="truncate"><RSelect.Value placeholder={placeholder} /></span>
        <RSelect.Icon><ChevronDown size={15} className="text-muted" /></RSelect.Icon>
      </RSelect.Trigger>
      <RSelect.Portal>
        <RSelect.Content position="popper" sideOffset={6} className="z-[60] max-h-[min(20rem,var(--radix-select-content-available-height))] min-w-[var(--radix-select-trigger-width)] animate-fade overflow-hidden rounded-xl border border-line bg-raised p-1 shadow-pop">
          <RSelect.Viewport>
            {options.map(([v, label]) => (
              <RSelect.Item key={v || NONE} value={v || NONE} className="flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-1.5 text-sm outline-none data-[highlighted]:bg-white/8">
                <RSelect.ItemText>{label}</RSelect.ItemText>
                <RSelect.ItemIndicator><Check size={14} className="text-accent" /></RSelect.ItemIndicator>
              </RSelect.Item>
            ))}
          </RSelect.Viewport>
        </RSelect.Content>
      </RSelect.Portal>
    </RSelect.Root>
  );
}

export const Switch = ({ checked, onChange, id }: { checked: boolean; onChange: (v: boolean) => void; id: string }) => (
  <RSwitch.Root id={id} checked={checked} onCheckedChange={onChange} className="relative h-6 w-10 shrink-0 cursor-pointer rounded-full bg-line transition data-[state=checked]:bg-accent">
    <RSwitch.Thumb className="block size-4.5 translate-x-[3px] rounded-full bg-white shadow transition-transform data-[state=checked]:translate-x-[19px] data-[state=checked]:bg-black" />
  </RSwitch.Root>
);

export const Tip = ({ text, side = "right", children }: { text: string; side?: "right" | "top"; children: ReactNode }) => (
  <RTooltip.Root>
    <RTooltip.Trigger asChild>{children}</RTooltip.Trigger>
    <RTooltip.Portal><RTooltip.Content side={side} sideOffset={8} className="z-[70] animate-fade rounded-lg border border-line bg-raised px-2.5 py-1 text-xs shadow-pop">{text}</RTooltip.Content></RTooltip.Portal>
  </RTooltip.Root>
);
export const TipProvider = ({ children }: { children: ReactNode }) => <RTooltip.Provider delayDuration={250}>{children}</RTooltip.Provider>;

export const Label = ({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) => (
  <label className="block space-y-1.5">
    <span className="text-sm font-medium">{title}</span>
    {children}
    {hint && <span className="block text-xs text-muted">{hint}</span>}
  </label>
);

export const Notice = ({ children, tone = "error" }: { children: ReactNode; tone?: "error" | "info" }) =>
  children ? <p role={tone === "error" ? "alert" : undefined} className={cn("rounded-xl px-3.5 py-2.5 text-sm break-words", tone === "error" ? "bg-red-500/10 text-red-300" : "bg-raised text-muted")}>{children}</p> : null;

export function Dialog({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: ReactNode }) {
  return (
    <RDialog.Root open onOpenChange={(open) => !open && onClose()}>
      <RDialog.Portal>
        <RDialog.Overlay className="fixed inset-0 z-50 flex animate-fade items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <RDialog.Content aria-describedby={undefined} className={cn("max-h-[92vh] w-full animate-rise space-y-4 overflow-y-auto rounded-2xl border border-line bg-panel p-6 shadow-pop outline-none", wide ? "max-w-2xl" : "max-w-lg")}>
            <div className="flex items-center justify-between gap-4">
              <RDialog.Title className="text-lg font-semibold">{title}</RDialog.Title>
              <RDialog.Close aria-label="Close" className="cursor-pointer rounded-lg p-1.5 text-muted transition hover:bg-raised hover:text-text"><X size={18} /></RDialog.Close>
            </div>
            {children}
          </RDialog.Content>
        </RDialog.Overlay>
      </RDialog.Portal>
    </RDialog.Root>
  );
}

export const Progress = ({ pct }: { pct: number }) => (
  <div role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} className="h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-accent transition-all duration-500" style={{ width: `${pct}%` }} /></div>
);

/** One choice out of a few, shown side by side. */
export const Segmented = ({ value, onChange, options, label }: { value: string; onChange: (v: string) => void; options: Option[]; label: string }) => (
  <div role="group" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-xl border border-line bg-bg p-1">
    {options.map(([v, text]) => (
      <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)} className={cn("flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition", v === value ? "bg-raised text-text shadow-card" : "text-muted hover:text-text")}>{text}</button>
    ))}
  </div>
);

export const PageTitle = ({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) => (
  <header className="flex flex-wrap items-end gap-x-3 gap-y-4">
    <div className="mr-auto"><h1 className="text-3xl font-semibold">{title}</h1>{sub && <p className="mt-1 text-sm text-muted">{sub}</p>}</div>
    {children}
  </header>
);
