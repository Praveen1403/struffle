import { useEffect, useState } from "react";

/** State that survives leaving the page and closing the browser. */
export function useSaved<T extends object>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try { return { ...initial, ...JSON.parse(localStorage.getItem(key) ?? "{}") }; } catch { return initial; }
  });
  useEffect(() => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage is full or blocked: it just will not be remembered */ } }, [key, value]);
  return [value, (patch: Partial<T>) => setValue((old) => ({ ...old, ...patch }))] as const;
}
