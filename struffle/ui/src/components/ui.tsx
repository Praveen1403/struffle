import clsx, { type ClassValue } from "clsx";
import { X } from "lucide-react";
import type { ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { twMerge } from "tailwind-merge";

export const cn = (...a: ClassValue[]) => twMerge(clsx(a));

const variants = {
  primary: "bg-accent text-black hover:brightness-110",
  outline: "border border-line bg-raised hover:border-muted",
  ghost: "hover:bg-raised",
  danger: "border border-red-500/40 text-red-300 hover:bg-red-500/10",
};
export function Button({ variant = "outline", className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof variants }) {
  return <button {...p} className={cn("inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40", variants[variant], className)} />;
}

export const Card = ({ className, ...p }: HTMLAttributes<HTMLDivElement>) => <div {...p} className={cn("rounded-xl border border-line bg-panel p-5", className)} />;

export const Badge = ({ className, ...p }: HTMLAttributes<HTMLSpanElement>) => <span {...p} className={cn("inline-flex items-center rounded-full bg-raised px-2.5 py-0.5 text-xs text-muted", className)} />;

const field = "w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm outline-none focus:border-accent";
export const Input = ({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cn(field, className)} />;
export const Select = ({ className, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cn(field, className)} />;
export const Textarea = ({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cn(field, "resize-y", className)} />;

export const Label = ({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) => (
  <label className="block space-y-1.5">
    <span className="text-sm font-medium">{title}</span>
    {children}
    {hint && <span className="block text-xs text-muted">{hint}</span>}
  </label>
);

export const Notice = ({ children, tone = "error" }: { children: ReactNode; tone?: "error" | "info" }) =>
  children ? <p className={cn("rounded-lg px-3 py-2 text-sm", tone === "error" ? "bg-red-500/10 text-red-300" : "bg-raised text-muted")}>{children}</p> : null;

export function Dialog({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onMouseDown={onClose}>
      <div className={cn("max-h-[92vh] w-full space-y-4 overflow-y-auto rounded-xl border border-line bg-panel p-6", wide ? "max-w-2xl" : "max-w-md")} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="text-muted hover:text-white"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export const Progress = ({ pct }: { pct: number }) => (
  <div className="h-2 overflow-hidden rounded-full bg-raised"><div className="h-full bg-accent transition-all" style={{ width: `${pct}%` }} /></div>
);

export const StatusBadge = ({ status }: { status: string }) => (
  <Badge className={cn(status === "done" && "bg-emerald-500/15 text-emerald-300", status === "failed" && "bg-red-500/15 text-red-300", status === "running" && "bg-accent/15 text-accent")}>{status}</Badge>
);
