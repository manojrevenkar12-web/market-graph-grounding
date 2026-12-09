import { useCallback, useEffect, useState } from "react";

/* Shapes of the files `mgg export` writes to public/data. The dashboard reads only the fields it shows. */
export interface Summary {
  hallucination: number; wrong_connection: number; omission: number; financial_context: number;
  clean_share: number; driver_accuracy: number; cost_per_1k: number; latency_p95_s: number; n: number;
}
export interface DesignRow { explanations: Summary; previews: Summary; clean_share: number }
export interface Quality { precision: number; recall: number; edges: number; stale: number }
export interface Change { ship: boolean; cost_per_1k: number; base_cost_per_1k: number; clean_explanations: number;
  gate: Record<string, { diff: number; lo: number; hi: number }> }
export interface Results {
  split: string;
  world: { companies: number; documents: number; sentences: number; moves: number; earnings_events: number; supply_links: number };
  designs: Record<string, DesignRow>;
  graph: { verified: Quality; raw: Quality; reviews: number; extraction_cost_usd: number };
  ablations: Record<string, { explanations: Summary; previews: Summary; graph: Quality }>;
  extraction_methods: Record<string, { raw: Quality; verified: Quality; cost_usd: number; calls: number }>;
  routing: Record<string, { extractor: string; writer: string; checker: boolean; explanations: Summary; previews: Summary; cost_per_1k: number; graph_build_usd: number }>;
  stream: {
    mined: { end_cues: string[]; hypothetical_cues: string[]; aliases: string[] };
    graph_views: { page_views: number; wrong_links_reported: number; missing_links_reported: number; false_reports: number };
    reviewed_examples: { ends: number; rejected: number };
    fix_gate: { ship: boolean };
    graph_end_of_b: { v1: Quality; shipped: Quality };
    phase_b: { before: { previews: Summary; explanations: Summary }; after: { previews: Summary; explanations: Summary } };
    changes: Record<string, Change>;
  };
  scale: Record<string, number>;
}
export interface DesignText { text: string[]; clean: boolean; hallucination: boolean; wrong_connection: boolean; omission: boolean; financial_context: boolean }
export interface Example { company: string; day: number; truth: string; designs: Record<string, DesignText> }
export interface Examples { split: string; examples: Example[]; names?: Record<string, string> }
export interface GraphEdge { rel: string; src: string; dst: string; share: number | null; score: number; status: string;
  sources: { day: number; doc: string; text: string }[] }
export interface GraphData { as_of_day: number; names: Record<string, string>; focus: string[]; edges: GraphEdge[] }

export type Load<T> = { state: "loading" } | { state: "error"; message: string } | { state: "empty" } | { state: "ready"; data: T };

export function useJson<T>(path: string, isEmpty: (d: T) => boolean = () => false): Load<T> & { retry: () => void } {
  const [load, setLoad] = useState<Load<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);
  useEffect(() => {
    let live = true;
    setLoad({ state: "loading" });
    fetch(path)
      .then(async (r) => {
        if (r.status === 404) { if (live) setLoad({ state: "empty" }); return; }
        if (!r.ok) throw new Error(`${path} answered HTTP ${r.status}`);
        const data = (await r.json()) as T;
        if (live) setLoad(isEmpty(data) ? { state: "empty" } : { state: "ready", data });
      })
      .catch((e: Error) => { if (live) setLoad({ state: "error", message: e.message }); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, attempt]);
  return { ...load, retry } as Load<T> & { retry: () => void };
}

export const pct = (x: number, d = 1) => `${(100 * x).toFixed(d)}%`;
export const usd = (x: number) => (x >= 10 ? `$${x.toFixed(1)}` : `$${x.toFixed(2)}`);

export const CLASSES = [
  { key: "hallucination", label: "Hallucination", help: "a cause that is not a real event, or one that did not drive the move" },
  { key: "wrong_connection", label: "Wrong connection", help: "a relationship false on that day: direction, namesake, rival, a customer that had left" },
  { key: "omission", label: "Omission", help: "the true driver, or a materially exposed supplier, is missing" },
  { key: "financial_context", label: "Financial context", help: "a printed number differs from the source: unit, basis, currency, beat/miss, period, share" },
] as const;

export const DESIGN_LABEL: Record<string, string> = {
  llm_only: "Model alone",
  doc_rag: "Retrieve documents",
  graph_raw: "LLM-built graph",
  graph_verified: "Verified graph",
  full: "Verified graph + checker",
};

export const ROUTE_LABEL: Record<string, string> = {
  frontier_no_checker: "Frontier everywhere, no checker",
  balanced_checked: "Balanced + balanced, checked",
  balanced_extract_fast_write: "Balanced extractor, fast writer, checked",
  fast_everywhere: "Fast + fast, checked",
  frontier_extract_fast_write: "Frontier extractor, fast writer, checked",
};
