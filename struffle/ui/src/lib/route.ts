import { useEffect, useState } from "react";

function parse() {
  const [page, query] = location.hash.replace(/^#\/?/, "").split("?");
  return { page: page || "create", query: new URLSearchParams(query) };
}

export function useRoute() {
  const [route, setRoute] = useState(parse);
  useEffect(() => {
    const on = () => setRoute(parse());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return route;
}

export const go = (page: string, query: Record<string, string | number> = {}) => {
  const q = new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)])).toString();
  location.hash = `/${page}${q ? `?${q}` : ""}`;
};
