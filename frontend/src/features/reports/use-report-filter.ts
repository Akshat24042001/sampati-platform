"use client";

import { useCallback, useEffect, useState } from "react";
import { defaultFilter, parseFilter, serialiseFilter, type ReportFilter } from "./filters";

/**
 * The filter, kept in the page URL so a copied link opens the same view.
 * The first render uses the default (the page is built ahead of time), then the URL is read.
 */
export function useReportFilter(): [ReportFilter, (next: ReportFilter) => void] {
  const [filter, setFilter] = useState<ReportFilter>(() => defaultFilter(new Date()));

  useEffect(() => {
    const read = (): void => setFilter(parseFilter(window.location.search, new Date()));
    read();
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);

  const update = useCallback((next: ReportFilter) => {
    setFilter(next);
    window.history.replaceState(null, "", `${window.location.pathname}${serialiseFilter(next)}`);
  }, []);

  return [filter, update];
}
