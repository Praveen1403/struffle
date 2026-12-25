import { useCallback, useEffect, useRef, useState } from "react";

/** Load something now and again every `pollMs` (0 = once). `reload()` fetches again. */
export function useApi<T>(load: () => Promise<T>, deps: unknown[] = [], pollMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const loadRef = useRef(load);
  loadRef.current = load;
  const reload = useCallback(() => loadRef.current().then((d) => { setData(d); setError(""); }).catch((e: Error) => setError(e.message)), []);
  useEffect(() => {
    reload();
    if (!pollMs) return;
    const t = setInterval(reload, pollMs);
    return () => clearInterval(t);
  }, [reload, pollMs, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, reload, setData };
}
