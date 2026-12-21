/**
 * Client for the pose-guide retrieval API (server/api/search_routes.py).
 *
 * These types mirror the server's responses. As with lib/contracts/yoga.ts,
 * this file is the only place the wire format is written down on the client.
 */

import { config } from '@/lib/config';

export type SearchModel =
  | 'boolean'
  | 'bim'
  | 'bim_feedback'
  | 'bm25'
  | 'bm25f'
  | 'fuzzy'
  | 'extended_boolean'
  | 'gvsm'
  | 'lsi'
  | 'rrf_lsi_extended'
  | 'weighted_lsi_extended';

/** guides: the 30 hand-written pose guides. kb: the 107-pose knowledge base CSV. */
export type Corpus = 'guides' | 'kb';

export const MODEL_LABELS: Record<SearchModel, string> = {
  boolean: 'Boolean',
  bim: 'BIM',
  bim_feedback: 'BIM + feedback',
  bm25: 'BM25',
  bm25f: 'BM25F',
  fuzzy: 'Fuzzy',
  extended_boolean: 'Extended Boolean',
  gvsm: 'GVSM',
  lsi: 'LSI',
  rrf_lsi_extended: 'RRF: LSI + Extended Boolean',
  weighted_lsi_extended: 'Weighted: LSI + Extended Boolean',
};

/** One line of plain language per model, shown under the switch. */
export const MODEL_BLURBS: Record<SearchModel, string> = {
  boolean:
    'Yes or no. Every word is a set of guides; AND, OR and NOT combine the sets. Nothing is ranked.',
  bim:
    'Rare words are better clues. Each query word a guide contains adds its rarity weight — once, however often it appears.',
  bim_feedback:
    'BIM, then assume the top 3 are relevant, re-estimate every word’s weight from them, and rank again.',
  bm25:
    'BIM’s rarity, plus: more mentions help but with diminishing returns, and long guides get a handicap.',
  bm25f:
    'BM25 where a word in the pose’s name or its mistakes counts more than the same word in a caution.',
  fuzzy: 'Scores each guide by how strongly it matches your query — partial matches included',
  extended_boolean:
    'Set-based search with AND, OR, NOT operators and precise include/exclude control',
  gvsm:
    'Each word becomes a concept vector learned from which words appear together; a guide is the weighted sum of its words’ vectors, compared to the query by cosine.',
  lsi:
    'SVD squeezes the guides into 50 hidden concepts; the query is projected into the same space, so a guide can match without sharing a single word.',
  rrf_lsi_extended:
    'Combines LSI and Extended Boolean by reciprocal rank: each result earns 1/(60 + rank) from every model that retrieved it.',
  weighted_lsi_extended:
    'Min-max normalises LSI and Extended Boolean scores per query, then combines them with LSI weight a = 0.8 and Boolean weight 0.2.',
};

export interface GuideSummary {
  id: number;
  slug: string;
  name: string;
  sanskrit: string;
  level: string;
  category: string;
  trackable: boolean;
  overview: string;
}

/** Per-term evidence. Which keys are present depends on the model. */
export interface TermEvidence {
  term: string;
  df: number;
  contribution: number;
  tf?: number;
  idf?: number;
  length_norm?: number;
  p?: number;
  u?: number;
  fields?: Record<string, number>;
  weighted_tf?: number;
  /** Fuzzy: μ, the guide's degree of membership for this word (0–1). */
  membership?: number;
  /** Fuzzy and extended Boolean: the word sits under a NOT. */
  negated?: boolean;
  /** Extended Boolean: the guide contains the word (in its field, if scoped). */
  matched?: boolean;
}

export interface SearchHit {
  doc: GuideSummary;
  score: number | null;
  terms: TermEvidence[];
  snippet: string | null;
}

export interface SearchResponse {
  model: SearchModel;
  corpus: Corpus;
  query: string;
  expression: string | null;
  terms: string[];
  ranked: boolean;
  total: number;
  results: SearchHit[];
}

export interface CompareResponse {
  query: string;
  boolean: string;
  models: SearchResponse[];
}

export interface RegionHit {
  doc_id: number;
  list: string;
  label: string;
  start: number;
  end: number;
  text: string;
}

export interface StructuredResponse {
  model: 'non_overlapped' | 'overlapped';
  expression: string;
  terms: string[];
  regions_considered: number;
  documents: { doc: GuideSummary; regions: RegionHit[] }[];
  total_regions: number;
  shortest_regions?: number;
  overlapping_pairs: number;
}

export type MetricKey = 'P@3' | 'P@5' | 'R@5' | 'MAP' | 'MRR';

export interface BenchmarkResponse {
  queries: {
    id: string;
    text: string;
    boolean: string;
    source: string;
    relevant: string[];
    rankings: Record<string, string[]>;
    metrics: Record<string, Record<string, number>>;
    boolean_set: { precision: number; recall: number; f1: number; retrieved: number };
  }[];
  summary: Record<string, Record<MetricKey, number>>;
  classification: ClassificationResult;
}

/** Retrieval as binary classification over every guide (server: classification_evaluate). */
export interface Confusion {
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
}

export type ClassificationModel = 'Fuzzy' | 'Extended Boolean';
export type ClassificationMetric = 'accuracy' | 'precision' | 'recall' | 'f1';

export interface ClassificationResult {
  /** Fuzzy retrieves a guide when its membership is at least this. */
  alpha: number;
  n_docs: number;
  n_queries: number;
  queries: {
    id: string;
    query: string;
    source: string;
    relevant: string[];
    models: Record<ClassificationModel, Confusion & { retrieved: string[] }>;
  }[];
  summary: Record<ClassificationModel, Record<ClassificationMetric, number>>;
}

/** Fuzzy, extended Boolean, GVSM and LSI on the knowledge base (server: ir/kb_evaluate.py). */
export type KBModel = 'Fuzzy' | 'Extended Boolean' | 'GVSM' | 'LSI';
export type RankedKey = 'P@10' | 'R-precision' | 'MAP';

export interface KBEvaluation {
  n_docs: number;
  n_queries: number;
  /** Latent concepts used by GVSM and LSI. */
  k: number;
  fixed_cutoff: number;
  /** Leave-one-query-out cut-offs: the headline numbers. */
  summary: Record<KBModel, Record<ClassificationMetric, number>>;
  fixed_summary: Record<KBModel, Record<ClassificationMetric, number>>;
  cv_cutoffs: Record<'Fuzzy' | 'GVSM' | 'LSI', { median: number; min: number; max: number }>;
  ranked: Record<KBModel, Record<RankedKey, number>>;
  sweep: Record<'Fuzzy' | 'GVSM' | 'LSI', ({ cutoff: number } & Record<ClassificationMetric, number>)[]>;
  bootstrap: Record<KBModel, { low: number; high: number }>;
  paired: { a: KBModel; b: KBModel; wins: number; ties: number; losses: number }[];
  k_sweep: ({ k: number } & Record<'GVSM' | 'LSI', { f1: number; MAP: number }>)[];
  leakage: {
    summary: Record<KBModel, Record<ClassificationMetric, number>>;
    ranked: Record<KBModel, Record<RankedKey, number>>;
  };
  fusion?: FusionEvaluation;
  queries: {
    id: string;
    text: string;
    boolean: string;
    rule: Record<string, string[]>;
    relevant: string[];
    models: Record<KBModel, Confusion & { retrieved: string[]; cutoff: number | null }>;
  }[];
}

export type FusionModel =
  | 'LSI'
  | 'Extended Boolean'
  | 'Extended Boolean (free text)'
  | 'BM25'
  | 'RRF (LSI + EB)'
  | 'RRF (LSI + EB, free text)'
  | 'Weighted (LSI + EB)';

export interface FusionEvaluation {
  n_docs: number;
  n_queries: number;
  k: number;
  rrf_k: number;
  summary: Record<FusionModel, Record<ClassificationMetric, number>>;
  ranked: Record<FusionModel, Record<RankedKey, number>>;
  cutoffs: Record<string, { median: number; min: number; max: number }>;
  per_query: {
    id: string;
    need: string;
    'LSI AP': number;
    'RRF AP': number;
    'RRF - LSI': number;
    'RRF free-text AP': number;
    'RRF free-text - LSI': number;
    'Weighted AP': number;
    'Weighted - LSI': number;
  }[];
  significance: Record<string, {
    observed_mean_difference: number;
    p_value: number;
    permutations: number;
  }>;
}

async function get<T>(path: string, params: Record<string, string> = {}): Promise<T> {
  const url = new URL(`${config.api.baseUrl}/api/search${path}`);
  for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v);
  const res = await fetch(url);
  if (!res.ok) {
    let detail = `Search failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      // Not JSON — keep the status line.
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const searchApi = {
  search: (q: string, model: SearchModel, corpus: Corpus = 'guides') =>
    get<SearchResponse>('', { q, model, corpus }),
  compare: (q: string, boolean?: string) =>
    get<CompareResponse>('/compare', boolean ? { q, boolean } : { q }),
  structured: (q: string) => get<StructuredResponse>('/structured', { q }),
  benchmarks: () => get<BenchmarkResponse>('/benchmarks'),
  kbBenchmarks: () => get<KBEvaluation>('/benchmarks/kb'),
};

/**
 * Whether a displayed word is an occurrence of a stemmed query term.
 * "balanc" should light up "balance" and "balancing"; "arm" lights "arms".
 */
export function matchesTerm(word: string, terms: string[]): boolean {
  const w = word.toLowerCase().replace(/[^a-z0-9]/g, '');
  if (!w) return false;
  return terms.some((t) => w === t || (t.length >= 3 && w.startsWith(t)));
}
