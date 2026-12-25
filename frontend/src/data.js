import { useEffect, useState } from "react";

// City files are built by the pipeline into public/data and served as static JSON.
export function useJson(path) {
  const [state, setState] = useState({ path: null, data: null, error: null });

  useEffect(() => {
    let cancelled = false;
    fetch(path)
      .then((res) => {
        // dev servers answer a missing file with index.html, so a non-JSON reply also means "not found"
        const isJson = (res.headers.get("content-type") || "").includes("json");
        if (res.status === 404 || (res.ok && !isJson)) throw new Error("not-found");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => !cancelled && setState({ path, data, error: null }))
      .catch((error) => !cancelled && setState({ path, data: null, error }));
    return () => {
      cancelled = true;
    };
  }, [path]);

  const loading = state.path !== path;
  return { data: loading ? null : state.data, error: loading ? null : state.error, loading };
}

const dateFmt = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", year: "numeric" });
export const formatDate = (unix) => dateFmt.format(new Date(unix * 1000));
export const formatCount = (n) => n.toLocaleString("en-IN");
export const plural = (n, word, many = `${word}s`) => `${formatCount(n)} ${n === 1 ? word : many}`;
// Only let https links through, so a bad value in the data can never become a script link.
export const safeUrl = (url) => (typeof url === "string" && /^https:\/\//i.test(url) ? url : undefined);

export const titleCase = (s) => s.replace(/\b\w/g, (c) => c.toUpperCase());

export function timeAgo(unix) {
  const days = Math.floor((Date.now() / 1000 - unix) / 86400);
  if (days < 1) return "today";
  if (days < 30) return `${plural(days, "day")} ago`;
  const months = Math.floor(days / 30);
  if (months < 12) return `${plural(months, "month")} ago`;
  return formatDate(unix);
}
