'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import {
  MODEL_BLURBS,
  MODEL_LABELS,
  matchesTerm,
  searchApi,
  type BenchmarkResponse,
  type ClassificationMetric,
  type ClassificationModel,
  type ClassificationResult,
  type CompareResponse,
  type Corpus,
  type FusionModel,
  type KBEvaluation,
  type KBModel,
  type MetricKey,
  type RankedKey,
  type SearchHit,
  type SearchModel,
  type SearchResponse,
  type StructuredResponse,
} from '@/lib/search/api';
import styles from './GuideSearch.module.css';

type Tab = 'search' | 'compare' | 'structured' | 'evaluation';

const FUSION_MODELS: FusionModel[] = [
  'LSI', 'Extended Boolean', 'Extended Boolean (free text)', 'BM25',
  'RRF (LSI + EB)', 'RRF (LSI + EB, free text)', 'Weighted (LSI + EB)',
];

const TABS: { id: Tab; label: string }[] = [
  { id: 'search', label: 'Search' },
  { id: 'compare', label: 'Compare models' },
  { id: 'structured', label: 'Structured' },
  { id: 'evaluation', label: 'Evaluation' },
];

const MODELS: SearchModel[] = [
  'boolean',
  'bim',
  'bim_feedback',
  'bm25',
  'bm25f',
  'fuzzy',
  'extended_boolean',
  'gvsm',
  'lsi',
  'rrf_lsi_extended',
  'weighted_lsi_extended',
];

const CORPORA: { id: Corpus; label: string }[] = [
  { id: 'guides', label: 'Pose guides (30)' },
  { id: 'kb', label: 'Knowledge base (107)' },
];

/**
 * Example chips for the two operator-aware models. Fuzzy gets everyday user
 * queries (adjacent words mean fuzzy AND); extended Boolean gets queries that
 * show off AND, OR and NOT. Every other model uses EXAMPLES below.
 */
const MODEL_EXAMPLES: Partial<Record<SearchModel, string[]>> = {
  fuzzy: ['hamstring stretch', 'calm breathing'],
  extended_boolean: [
    '(beginner OR intermediate) AND balance',
    '(hip OR hamstring) AND stretch NOT intermediate',
  ],
  // The concept-space models shine on plain language, synonyms included.
  gvsm: ['calm the mind', 'open the hips', 'relieve sciatica'],
  lsi: ['calm the mind', 'open the hips', 'relieve sciatica'],
  rrf_lsi_extended: ['calm the mind', 'open the hips', 'relieve sciatica'],
  weighted_lsi_extended: ['calm the mind', 'open the hips', 'relieve sciatica'],
};

const PLACEHOLDERS: Partial<Record<SearchModel, string>> = {
  boolean: 'balance AND beginner NOT floor',
  fuzzy: 'hamstring stretch',
  extended_boolean: '(beginner OR intermediate) AND balance',
  gvsm: 'calm the mind',
  lsi: 'calm the mind',
  rrf_lsi_extended: 'calm the mind',
  weighted_lsi_extended: 'open the hips',
};

/** The judged benchmark queries (server/ir/evaluate.py), as one-tap examples. */
const EXAMPLES = [
  { text: 'standing leg bent tree', boolean: 'standing AND leg AND bent AND tree', from: 'coach' },
  { text: 'beginner balance', boolean: 'beginner AND balance NOT floor', from: 'user' },
  { text: 'gentle stretch lower back', boolean: 'gentle AND stretch AND lower AND back', from: 'user' },
  { text: 'hamstring stretch', boolean: 'hamstring AND stretch', from: 'user' },
  { text: 'arms overhead', boolean: 'arms AND overhead', from: 'coach' },
];

const STRUCTURED_EXAMPLES = [
  'cautions CONTAINING knee',
  'fault CONTAINING knee bent',
  'sentence CONTAINING arms WITHIN steps',
  'knee ... ankle',
  'knee ... ankle WITHIN fault',
];

function isTab(value: string | null): value is Tab {
  return TABS.some((t) => t.id === value);
}

function isModel(value: string | null): value is SearchModel {
  return MODELS.includes(value as SearchModel);
}

export function GuideSearch() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const tab: Tab = isTab(params.get('tab')) ? (params.get('tab') as Tab) : 'search';
  const fromCoach = params.get('from') === 'coach';

  const setTab = useCallback(
    (next: Tab) => {
      const p = new URLSearchParams(params.toString());
      p.set('tab', next);
      router.replace(`${pathname}?${p.toString()}`, { scroll: false });
    },
    [params, pathname, router]
  );

  return (
    <div className={styles.root}>
      {fromCoach && (
        <p className={styles.coachNote}>
          This search was built from a correction the coach gave you. The guide
          that explains it should be first.
        </p>
      )}

      <div className={styles.tabs} role="tablist" aria-label="Search mode">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className={styles.tab}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'search' && <SearchView />}
      {tab === 'compare' && <CompareView />}
      {tab === 'structured' && <StructuredView />}
      {tab === 'evaluation' && <EvaluationView />}
    </div>
  );
}

/* ── shared ─────────────────────────────────────────────────────────────── */

function useRequest<T>() {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const run = useCallback(async (fn: () => Promise<T>) => {
    setLoading(true);
    setError(null);
    try {
      setData(await fn());
    } catch (e) {
      setData(null);
      setError(
        e instanceof TypeError
          ? 'Could not reach the FitSync API. If it has been idle it may take up to a minute to wake — try again shortly.'
          : (e as Error).message
      );
    } finally {
      setLoading(false);
    }
  }, []);

  return { data, error, loading, run };
}

function Highlight({ text, terms }: { text: string; terms: string[] }) {
  const parts = text.split(/(\s+)/);
  return (
    <>
      {parts.map((part, i) =>
        matchesTerm(part, terms) ? (
          <mark key={i} className={styles.mark}>
            {part}
          </mark>
        ) : (
          <span key={i}>{part}</span>
        )
      )}
    </>
  );
}

function QueryBar({
  value,
  onChange,
  onSubmit,
  placeholder,
  label,
  loading,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  placeholder: string;
  label: string;
  loading: boolean;
}) {
  return (
    <form
      className={styles.queryBar}
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
    >
      <label className="sr-only" htmlFor={`q-${label}`}>
        {label}
      </label>
      <input
        id={`q-${label}`}
        className={styles.input}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
      />
      <button className="btn btn-primary" type="submit" disabled={loading || !value.trim()}>
        {loading ? 'Searching…' : 'Search'}
      </button>
    </form>
  );
}

function Chips({ items, onPick }: { items: { label: string; hint?: string }[]; onPick: (i: number) => void }) {
  return (
    <div className={styles.chips}>
      {items.map((item, i) => (
        <button key={item.label} type="button" className={styles.chip} onClick={() => onPick(i)}>
          {item.hint && <span className={styles.chipHint}>{item.hint}</span>}
          {item.label}
        </button>
      ))}
    </div>
  );
}

function GuideTitle({ doc }: { doc: SearchHit['doc'] }) {
  return (
    <div className={styles.guideTitle}>
      <span className={styles.guideName}>{doc.name}</span>
      <span className={styles.guideSanskrit}>{doc.sanskrit}</span>
      <span className={styles.badges}>
        <span className="tag tag-neutral">{doc.level}</span>
        {doc.trackable && (
          <Link href={`/session?pose=${doc.slug}`} className="tag tag-accent">
            Live coaching
          </Link>
        )}
      </span>
    </div>
  );
}

/* ── Search ─────────────────────────────────────────────────────────────── */

function SearchView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  const initialModel = params.get('model');
  const [model, setModel] = useState<SearchModel>(isModel(initialModel) ? initialModel : 'bm25f');
  const [query, setQuery] = useState(params.get('q') ?? '');
  const [corpus, setCorpus] = useState<Corpus>(params.get('corpus') === 'kb' ? 'kb' : 'guides');
  const { data, error, loading, run } = useRequest<SearchResponse>();

  const submit = useCallback(
    (q: string, m: SearchModel, c: Corpus = corpus) => {
      if (!q.trim()) return;
      const p = new URLSearchParams(params.toString());
      p.set('q', q);
      p.set('model', m);
      p.set('tab', 'search');
      if (c === 'kb') p.set('corpus', c);
      else p.delete('corpus');
      router.replace(`${pathname}?${p.toString()}`, { scroll: false });
      run(() => searchApi.search(q, m, c));
    },
    [corpus, params, pathname, router, run]
  );

  // Run a query that arrived in the URL (e.g. from the session summary).
  useEffect(() => {
    const q = params.get('q');
    if (q)
      run(() =>
        searchApi.search(q, isModel(params.get('model')) ? (params.get('model') as SearchModel) : 'bm25f', corpus)
      );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pickModel = (m: SearchModel) => {
    setModel(m);
    if (query.trim()) submit(query, m);
  };

  const pickCorpus = (c: Corpus) => {
    setCorpus(c);
    if (query.trim()) submit(query, model, c);
  };

  return (
    <section>
      <div className={styles.models} role="radiogroup" aria-label="Retrieval model">
        {MODELS.map((m) => (
          <button
            key={m}
            role="radio"
            aria-checked={model === m}
            className={styles.model}
            onClick={() => pickModel(m)}
          >
            {MODEL_LABELS[m]}
          </button>
        ))}
      </div>
      <p className={styles.blurb}>{MODEL_BLURBS[model]}</p>

      <div className={styles.models} role="radiogroup" aria-label="Collection">
        {CORPORA.map((c) => (
          <button
            key={c.id}
            role="radio"
            aria-checked={corpus === c.id}
            className={styles.model}
            onClick={() => pickCorpus(c.id)}
          >
            {c.label}
          </button>
        ))}
      </div>

      <QueryBar
        label="Search pose guides"
        value={query}
        onChange={setQuery}
        onSubmit={() => submit(query, model)}
        placeholder={PLACEHOLDERS[model] ?? 'gentle stretch lower back'}
        loading={loading}
      />
      {MODEL_EXAMPLES[model] ? (
        <Chips
          items={MODEL_EXAMPLES[model]!.map((label) => ({ label }))}
          onPick={(i) => {
            const q = MODEL_EXAMPLES[model]![i];
            setQuery(q);
            submit(q, model);
          }}
        />
      ) : (
        <Chips
          items={EXAMPLES.map((e) => ({
            label: model === 'boolean' ? e.boolean : e.text,
            hint: e.from === 'coach' ? 'coach' : undefined,
          }))}
          onPick={(i) => {
            const q = model === 'boolean' ? EXAMPLES[i].boolean : EXAMPLES[i].text;
            setQuery(q);
            submit(q, model);
          }}
        />
      )}

      {error && <p className={styles.error}>{error}</p>}

      {data && (
        <>
          <p className={styles.meta}>
            {data.total} {data.corpus === 'kb' ? (data.total === 1 ? 'pose' : 'poses') : data.total === 1 ? 'guide' : 'guides'}
            {data.expression && !data.ranked ? (
              <>
                {' '}match <code className={styles.code}>{data.expression}</code>, in no particular order
              </>
            ) : data.expression ? (
              <>
                {' '}ranked by {MODEL_LABELS[data.model]} for{' '}
                <code className={styles.code}>{data.expression}</code>
              </>
            ) : (
              <>
                {' '}ranked by {MODEL_LABELS[data.model]} for terms{' '}
                <code className={styles.code}>{data.terms.join(' · ') || '—'}</code>
              </>
            )}
          </p>
          {data.results.length === 0 ? (
            <p className={styles.empty}>
              Nothing matched.{' '}
              {data.model === 'boolean'
                ? 'Every condition must hold at once — try OR, or a ranked model.'
                : data.model === 'gvsm' || data.model === 'lsi'
                  ? 'None of these words are in the vocabulary, so the query has no concept vector.'
                  : 'None of these words appear in any guide.'}
            </p>
          ) : (
            <ol className={styles.results}>
              {data.results.map((hit, i) => (
                <ResultCard key={hit.doc.id} hit={hit} rank={data.ranked ? i + 1 : null} model={data.model} terms={data.terms} />
              ))}
            </ol>
          )}
        </>
      )}
    </section>
  );
}

function ResultCard({
  hit,
  rank,
  model,
  terms,
}: {
  hit: SearchHit;
  rank: number | null;
  model: SearchModel;
  terms: string[];
}) {
  const [open, setOpen] = useState(rank === 1);
  return (
    <li className={styles.card}>
      <div className={styles.cardHead}>
        <span className={styles.rank} aria-label={rank ? `Rank ${rank}` : 'Unranked'}>
          {rank ?? '•'}
        </span>
        <GuideTitle doc={hit.doc} />
        {hit.score !== null && <span className={styles.score}>{hit.score.toFixed(3)}</span>}
      </div>
      {hit.snippet && (
        <p className={styles.snippet}>
          <Highlight text={hit.snippet} terms={terms} />
        </p>
      )}
      {hit.terms.length > 0 && (
        <>
          <button type="button" className={`btn btn-ghost ${styles.why}`} onClick={() => setOpen((o) => !o)}>
            {open ? 'Hide' : 'Why this rank?'}
          </button>
          {open && <Evidence model={model} hit={hit} />}
        </>
      )}
    </li>
  );
}

function Evidence({ model, hit }: { model: SearchModel; hit: SearchHit }) {
  const fmt = (n: number | undefined, d = 3) => (n === undefined ? '—' : n.toFixed(d));
  const columns =
    model === 'bim' || model === 'bim_feedback'
      ? ['term', 'df', 'p', 'u', 'weight']
      : model === 'bm25'
        ? ['term', 'tf', 'df', 'idf', 'length norm', 'contribution']
        : model === 'fuzzy'
          ? ['term', 'tf', 'df', 'membership', 'used as']
          : model === 'extended_boolean'
            ? ['term', 'in guide', 'role', 'found in', 'BM25F tie-break']
            : model === 'gvsm' || model === 'lsi'
              ? ['term', 'in guide', 'tf', 'df']
              : ['term', 'found in', 'idf', 'weighted tf', 'contribution'];

  return (
    <div className={styles.evidence}>
      <table className={styles.table}>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hit.terms.map((t) => (
            <tr key={t.term}>
              <td className={styles.termCell}>{t.term}</td>
              {(model === 'bim' || model === 'bim_feedback') && (
                <>
                  <td>{t.df}</td>
                  <td>{fmt(t.p)}</td>
                  <td>{fmt(t.u)}</td>
                  <td className={t.contribution < 0 ? styles.negative : undefined}>{fmt(t.contribution)}</td>
                </>
              )}
              {model === 'bm25' && (
                <>
                  <td>{t.tf}</td>
                  <td>{t.df}</td>
                  <td>{fmt(t.idf)}</td>
                  <td>{fmt(t.length_norm)}</td>
                  <td>{fmt(t.contribution)}</td>
                </>
              )}
              {model === 'fuzzy' && (
                <>
                  <td>{t.tf}</td>
                  <td>{t.df}</td>
                  <td>{fmt(t.membership)}</td>
                  <td>{t.negated ? `1 − μ = ${fmt(t.contribution)}` : fmt(t.contribution)}</td>
                </>
              )}
              {model === 'extended_boolean' && (
                <>
                  <td>{t.matched ? 'yes' : 'no'}</td>
                  <td>{t.negated ? 'excluded (NOT)' : 'required'}</td>
                  <td>
                    {Object.entries(t.fields ?? {})
                      .map(([f, n]) => `${f}×${n}`)
                      .join(', ') || '—'}
                  </td>
                  <td>{fmt(t.contribution)}</td>
                </>
              )}
              {(model === 'gvsm' || model === 'lsi') && (
                <>
                  <td>{t.matched ? 'yes' : 'no — matched by concept'}</td>
                  <td>{t.tf}</td>
                  <td>{t.df}</td>
                </>
              )}
              {model === 'bm25f' && (
                <>
                  <td>
                    {Object.entries(t.fields ?? {})
                      .map(([f, n]) => `${f}×${n}`)
                      .join(', ')}
                  </td>
                  <td>{fmt(t.idf)}</td>
                  <td>{fmt(t.weighted_tf)}</td>
                  <td>{fmt(t.contribution)}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td colSpan={columns.length - 1}>
              {model === 'fuzzy'
                ? 'score = min (AND) / max (OR) of the last column, following the query'
                : model === 'gvsm' || model === 'lsi'
                  ? 'score = cosine between query and guide in concept space (not a sum over words)'
                  : model === 'extended_boolean'
                    ? `score = 1.0 (in the set) · order = BM25F tie-break ${fmt(
                        hit.terms.reduce((sum, t) => sum + t.contribution, 0)
                      )}`
                    : 'score = sum of the last column'}
            </td>
            <td>{fmt(hit.score ?? undefined)}</td>
          </tr>
        </tfoot>
      </table>
      <p className={styles.evidenceNote}>
        {model === 'bim' || model === 'bim_feedback'
          ? 'BIM only asks whether each word is present. Words in more than half the guides get a negative weight — they count as evidence against relevance.'
          : model === 'bm25'
            ? 'Length norm above 1 means a longer-than-average guide, which shrinks every match it has.'
            : model === 'fuzzy'
              ? 'μ is the guide’s degree of membership for each word: its normalised TF-IDF weight, where 1 is the guide that uses the word most. AND takes the minimum, OR the maximum, NOT turns μ into 1 − μ.'
              : model === 'extended_boolean'
                ? 'Set logic decides inclusion: every guide in the set scores 1.0 and every guide outside it is dropped. Inside the set, guides are ordered by BM25F over the words that are not under a NOT.'
                : model === 'lsi'
                  ? 'LSI compares the query and the guide as weights over hidden concepts (TF-IDF → truncated SVD, k = 50). A guide can score well while containing none of the query words, when it uses words that keep the same company.'
                  : model === 'rrf_lsi_extended'
                    ? 'RRF combines LSI and Extended Boolean by rank. A guide receives 1/(60 + rank) from each model that retrieved it; no raw-score calibration is required.'
                    : model === 'weighted_lsi_extended'
                      ? 'Weighted fusion min-max normalises LSI and Extended Boolean per query, then combines them with LSI weight a = 0.8 and Extended Boolean weight 0.2.'
                      : model === 'gvsm'
                        ? 'GVSM gives every word a concept vector (SVD of the term-document matrix, k = 50) and builds the guide from its words’ vectors, so related words pull guides together.'
                    : 'Each field’s count is weighted (name 3, mistakes 1.5, tags 1.5, benefits 1.2, overview 1, steps 0.8, cautions 0.6) and length-normalised, then summed before saturating.'}
      </p>
    </div>
  );
}

/* ── Compare ────────────────────────────────────────────────────────────── */

function CompareView() {
  const [text, setText] = useState(EXAMPLES[0].text);
  const [boolean, setBoolean] = useState(EXAMPLES[0].boolean);
  const { data, error, loading, run } = useRequest<CompareResponse>();

  const submit = useCallback(
    (t: string, b: string) => {
      if (t.trim()) run(() => searchApi.compare(t, b.trim() || undefined));
    },
    [run]
  );

  useEffect(() => {
    submit(EXAMPLES[0].text, EXAMPLES[0].boolean);
  }, [submit]);

  return (
    <section>
      <p className={styles.blurb}>
        One information need, every model. The Boolean and Extended Boolean columns receive the
        expression; the other models, fuzzy included, receive the plain words.
      </p>
      <Chips
        items={EXAMPLES.map((e) => ({ label: e.text, hint: e.from === 'coach' ? 'coach' : undefined }))}
        onPick={(i) => {
          setText(EXAMPLES[i].text);
          setBoolean(EXAMPLES[i].boolean);
          submit(EXAMPLES[i].text, EXAMPLES[i].boolean);
        }}
      />
      <form
        className={styles.compareForm}
        onSubmit={(e) => {
          e.preventDefault();
          submit(text, boolean);
        }}
      >
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Words (ranked models)</span>
          <input className={styles.input} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Boolean expression</span>
          <input className={styles.input} value={boolean} onChange={(e) => setBoolean(e.target.value)} />
        </label>
        <button className="btn btn-primary" type="submit" disabled={loading}>
          {loading ? 'Comparing…' : 'Compare'}
        </button>
      </form>

      {error && <p className={styles.error}>{error}</p>}

      {data && (
        <div className={styles.compareGrid}>
          {data.models.map((m) => (
            <div key={m.model} className={styles.column}>
              <h3 className={styles.columnTitle}>{MODEL_LABELS[m.model]}</h3>
              <p className={styles.columnMeta}>{m.ranked ? `${m.total} ranked` : `${m.total} matched, unordered`}</p>
              <ol className={styles.columnList}>
                {m.results.map((hit, i) => (
                  <li key={hit.doc.id} className={styles.columnItem}>
                    <span className={styles.columnRank}>{m.ranked ? i + 1 : '•'}</span>
                    <span className={styles.columnName}>{hit.doc.name}</span>
                    {hit.score !== null && <span className={styles.columnScore}>{hit.score.toFixed(2)}</span>}
                  </li>
                ))}
                {m.results.length === 0 && <li className={styles.columnEmpty}>Nothing</li>}
              </ol>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/* ── Structured ─────────────────────────────────────────────────────────── */

function StructuredView() {
  const [query, setQuery] = useState(STRUCTURED_EXAMPLES[0]);
  const { data, error, loading, run } = useRequest<StructuredResponse>();

  const submit = useCallback((q: string) => q.trim() && run(() => searchApi.structured(q)), [run]);

  useEffect(() => {
    submit(STRUCTURED_EXAMPLES[0]);
  }, [submit]);

  return (
    <section>
      <div className={styles.explain}>
        <p>
          <strong>Non-overlapped lists.</strong> Each guide is cut into regions three ways —{' '}
          <code className={styles.code}>section</code> (name, tags, overview, steps, benefits, cautions,
          mistakes), <code className={styles.code}>fault</code> (a mistake with its correction) and{' '}
          <code className={styles.code}>sentence</code>. Regions in one list never overlap; across lists
          they nest. Ask with <code className={styles.code}>region CONTAINING words [WITHIN region]</code>.
        </p>
        <p>
          <strong>Overlapped lists.</strong> <code className={styles.code}>a ... b</code> builds new
          regions from every <em>a</em> to a later <em>b</em>. Those regions can overlap each other, which
          a non-overlapped list cannot express; the shortest ones are marked.
        </p>
      </div>

      <QueryBar
        label="Structured query"
        value={query}
        onChange={setQuery}
        onSubmit={() => submit(query)}
        placeholder="cautions CONTAINING knee"
        loading={loading}
      />
      <Chips
        items={STRUCTURED_EXAMPLES.map((label) => ({ label }))}
        onPick={(i) => {
          setQuery(STRUCTURED_EXAMPLES[i]);
          submit(STRUCTURED_EXAMPLES[i]);
        }}
      />

      {error && <p className={styles.error}>{error}</p>}

      {data && (
        <>
          <div className={styles.statRow}>
            <span>
            </span>
            <span>{data.total_regions} regions in {data.documents.length} guides</span>
            {data.model === 'overlapped' && (
              <>
                <span>{data.overlapping_pairs} overlapping pairs</span>
                <span>{data.shortest_regions} shortest</span>
              </>
            )}
          </div>
          <ol className={styles.results}>
            {data.documents.map(({ doc, regions }) => (
              <li key={doc.id} className={styles.card}>
                <div className={styles.cardHead}>
                  <GuideTitle doc={doc} />
                  <span className={styles.score}>{regions.length}×</span>
                </div>
                <ul className={styles.regions}>
                  {regions.map((r) => (
                    <li
                      key={`${r.start}-${r.end}`}
                      className={`${styles.region} ${r.label === 'overlapping' ? styles.regionOverlap : ''}`}
                    >
                      <span className={styles.regionTag}>
                        {r.list}:{r.label} [{r.start}–{r.end}]
                      </span>
                      <span>
                        <Highlight text={r.text} terms={data.terms} />
                      </span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}

/* ── Evaluation ─────────────────────────────────────────────────────────── */

const METRICS: MetricKey[] = ['P@3', 'P@5', 'R@5', 'MAP', 'MRR'];

const CLASS_MODELS: ClassificationModel[] = ['Fuzzy', 'Extended Boolean'];
const CLASS_METRICS: { key: ClassificationMetric; label: string }[] = [
  { key: 'accuracy', label: 'Accuracy' },
  { key: 'precision', label: 'Precision' },
  { key: 'recall', label: 'Recall' },
  { key: 'f1', label: 'F1' },
];

/**
 * Fuzzy vs extended Boolean, scored as binary classifiers over every guide:
 * for each query a guide is retrieved or not, relevant or not.
 */
function ClassificationComparison({ result }: { result: ClassificationResult }) {
  const winner = (key: ClassificationMetric) =>
    Math.max(...CLASS_MODELS.map((m) => result.summary[m][key]));

  return (
    <div className={styles.classBlock}>
      <h3 className={styles.evalHeading}>Fuzzy vs Extended Boolean on the 30 pose guides</h3>
      <p className={styles.blurb}>
        Each model is scored as a classifier over all {result.n_docs} guides, on {result.n_queries}{' '}
        judged queries: every guide is either retrieved or not, and relevant or not. Both models
        receive the same Boolean expression. Fuzzy retrieves a guide when its membership is at
        least {result.alpha}.
      </p>

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Model</th>
              {CLASS_METRICS.map((m) => (
                <th key={m.key}>{m.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {CLASS_MODELS.map((model) => (
              <tr key={model}>
                <td className={styles.termCell}>{model}</td>
                {CLASS_METRICS.map(({ key }) => (
                  <td key={key} className={result.summary[model][key] === winner(key) ? styles.best : undefined}>
                    {result.summary[model][key].toFixed(3)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={styles.evidenceNote}>
        Accuracy = (TP + TN) / {result.n_docs} · Precision = TP / (TP + FP) · Recall = TP / (TP + FN) ·
        F1 = 2PR / (P + R), each averaged over the queries; the higher value is bold. Most guides are
        irrelevant to any one query, so even retrieving nothing scores high accuracy: precision,
        recall and F1 are the numbers that separate the models.
      </p>

      <details className={styles.classDetails}>
        <summary>Per-query results ({result.n_queries} queries)</summary>
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Query</th>
                <th>Model</th>
                <th>Retrieved</th>
                <th>TP</th>
                <th>FP</th>
                <th>FN</th>
                <th>TN</th>
                <th>Acc.</th>
                <th>P</th>
                <th>R</th>
                <th>F1</th>
              </tr>
            </thead>
            <tbody>
              {result.queries.map((q) =>
                CLASS_MODELS.map((model, i) => {
                  const m = q.models[model];
                  return (
                    <tr key={`${q.id}-${model}`} className={i === 0 ? styles.queryStart : undefined}>
                      {i === 0 && (
                        <td rowSpan={2} className={styles.queryCell}>
                          <b>{q.id}</b> <code className={styles.code}>{q.query}</code>
                          <div className={styles.querySource}>{q.source}</div>
                          <div className={styles.querySource}>Relevant: {q.relevant.join(', ')}</div>
                        </td>
                      )}
                      <td className={styles.termCell}>{model}</td>
                      <td className={styles.topCell}>
                        {m.retrieved.map((slug) => (
                          <span key={slug} className={q.relevant.includes(slug) ? styles.hit : styles.miss}>
                            {slug}
                          </span>
                        ))}
                        {m.retrieved.length === 0 && <span className={styles.miss}>nothing</span>}
                      </td>
                      <td>{m.tp}</td>
                      <td>{m.fp}</td>
                      <td>{m.fn}</td>
                      <td>{m.tn}</td>
                      <td>{m.accuracy.toFixed(2)}</td>
                      <td>{m.precision.toFixed(2)}</td>
                      <td>{m.recall.toFixed(2)}</td>
                      <td>{m.f1.toFixed(2)}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

const KB_MODELS: KBModel[] = ['Fuzzy', 'Extended Boolean', 'GVSM', 'LSI'];
const RANKED_KEYS: RankedKey[] = ['P@10', 'R-precision', 'MAP'];

/** Bold the best value in a column. */
function bestOf(values: number[]) {
  return Math.max(...values);
}

/**
 * Fuzzy, extended Boolean, GVSM and LSI on the 107-pose knowledge base, with
 * relevance taken from the CSV's label columns (which are not indexed).
 */
function KBComparison() {
  const { data, error, loading, run } = useRequest<KBEvaluation>();

  useEffect(() => {
    run(() => searchApi.kbBenchmarks());
  }, [run]);

  if (loading && !data)
    return (
      <div className={styles.classBlock}>
        <p className={styles.meta}>Scoring four models on 107 poses × 35 queries…</p>
      </div>
    );
  if (error) return <p className={styles.error}>{error}</p>;
  if (!data) return null;

  const cutoff = (m: KBModel) => {
    if (m === 'Extended Boolean') return 'result set';
    const c = data.cv_cutoffs[m];
    return c.min === c.max ? c.median.toFixed(2) : `${c.median.toFixed(2)} (${c.min.toFixed(2)}–${c.max.toFixed(2)})`;
  };

  const metricTable = (summary: KBEvaluation['summary'], extra?: boolean) => (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>Model</th>
            {CLASS_METRICS.map((m) => (
              <th key={m.key}>{m.label}</th>
            ))}
            {extra && (
              <>
                <th>F1 95% CI</th>
                <th>Cut-off</th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {KB_MODELS.map((model) => (
            <tr key={model}>
              <td className={styles.termCell}>{model}</td>
              {CLASS_METRICS.map(({ key }) => (
                <td
                  key={key}
                  className={summary[model][key] === bestOf(KB_MODELS.map((m) => summary[m][key])) ? styles.best : undefined}
                >
                  {summary[model][key].toFixed(3)}
                </td>
              ))}
              {extra && (
                <>
                  <td>
                    {data.bootstrap[model].low.toFixed(2)}–{data.bootstrap[model].high.toFixed(2)}
                  </td>
                  <td>{cutoff(model)}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className={styles.classBlock}>
      <h3 className={styles.evalHeading}>Four models on the {data.n_docs}-pose knowledge base</h3>
      <p className={styles.blurb}>
        {data.n_queries} judged queries. A pose is relevant when the CSV’s labels say so (pain area,
        pose type or target muscle), and those label columns are not indexed, so a model can only
        find a pose through its description, benefits, instructions and cautions. GVSM and LSI get
        the plain-language query; Fuzzy and Extended Boolean get its Boolean form. The cut-off for
        Fuzzy, GVSM and LSI is chosen by leave-one-query-out: for each query, the value that worked
        best on the other {data.n_queries - 1}.
      </p>

      {metricTable(data.summary, true)}
      <p className={styles.evidenceNote}>
        Averaged over queries; the best value in each column is bold. The confidence interval is a
        bootstrap over queries: where two models’ intervals overlap, the data cannot tell them apart.
      </p>

      {data.fusion && (
        <details className={styles.classDetails}>
          <summary>Fusion experiment: LSI + Extended Boolean</summary>
          <p className={styles.blurb}>
            Reciprocal-rank fusion (RRF, k = {data.fusion.rrf_k}) and weighted min-max fusion were
            tested on the same 107-pose corpus and 35 queries. Parameters were selected by
            leave-one-query-out so no held-out query influenced its own cut-off or weight.
          </p>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr><th>Model</th><th>P@10</th><th>R-precision</th><th>MAP</th></tr>
              </thead>
              <tbody>
                {FUSION_MODELS.map((model) => (
                  <tr key={model}>
                    <td className={styles.termCell}>{model}</td>
                    {RANKED_KEYS.map((key) => (
                      <td
                        key={key}
                        className={data.fusion!.ranked[model][key] === bestOf(FUSION_MODELS.map((m) => data.fusion!.ranked[m][key])) ? styles.best : undefined}
                      >{data.fusion!.ranked[model][key].toFixed(3)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr><th>Model</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th></tr>
              </thead>
              <tbody>
                {FUSION_MODELS.map((model) => (
                  <tr key={model}>
                    <td className={styles.termCell}>{model}</td>
                    {CLASS_METRICS.map(({ key }) => (
                      <td key={key}>{data.fusion!.summary[model][key].toFixed(3)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={styles.evidenceNote}>
            With each query’s hand-written Boolean expression, RRF raised MAP to{' '}
            {data.fusion.ranked['RRF (LSI + EB)'].MAP.toFixed(3)} from{' '}
            {data.fusion.ranked.LSI.MAP.toFixed(3)} for LSI (paired permutation p ={' '}
            {data.fusion.significance['RRF vs LSI'].p_value.toFixed(4)}). Given only the free text,
            as the search box sends it, RRF reached{' '}
            {data.fusion.ranked['RRF (LSI + EB, free text)'].MAP.toFixed(3)} (p ={' '}
            {data.fusion.significance['RRF free text vs LSI'].p_value.toFixed(4)}): the gain comes
            from the extra Boolean query, not from fusion alone.
          </p>
          <details className={styles.classDetails}>
            <summary>Per-query AP differences from LSI</summary>
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr><th>Query</th><th>LSI AP</th><th>RRF AP</th><th>RRF − LSI</th><th>RRF free-text AP</th><th>Free-text − LSI</th><th>Weighted AP</th><th>Weighted − LSI</th></tr>
                </thead>
                <tbody>
                  {data.fusion.per_query.map((row) => (
                    <tr key={row.id}>
                      <td className={styles.termCell}>{row.id}</td>
                      <td>{row['LSI AP'].toFixed(3)}</td>
                      <td>{row['RRF AP'].toFixed(3)}</td>
                      <td>{row['RRF - LSI'] >= 0 ? '+' : ''}{row['RRF - LSI'].toFixed(3)}</td>
                      <td>{row['RRF free-text AP'].toFixed(3)}</td>
                      <td>{row['RRF free-text - LSI'] >= 0 ? '+' : ''}{row['RRF free-text - LSI'].toFixed(3)}</td>
                      <td>{row['Weighted AP'].toFixed(3)}</td>
                      <td>{row['Weighted - LSI'] >= 0 ? '+' : ''}{row['Weighted - LSI'].toFixed(3)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </details>
      )}

      <details className={styles.classDetails}>
        <summary>Fixed cut-off α = θ = {data.fixed_cutoff}</summary>
        {metricTable(data.fixed_summary)}
        <p className={styles.evidenceNote}>
          One cut-off for every model. GVSM’s cosines bunch near the top of the scale and LSI’s near
          the bottom, so the same number means very different things for each.
        </p>
      </details>

      <details className={styles.classDetails}>
        <summary>Cut-off sweep (mean F1)</summary>
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Cut-off</th>
                <th>Fuzzy</th>
                <th>GVSM</th>
                <th>LSI</th>
              </tr>
            </thead>
            <tbody>
              {data.sweep.Fuzzy.map((row, i) => (
                <tr key={row.cutoff}>
                  <td>{row.cutoff.toFixed(2)}</td>
                  {(['Fuzzy', 'GVSM', 'LSI'] as const).map((m) => (
                    <td key={m}>{data.sweep[m][i].f1.toFixed(3)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className={styles.classDetails}>
        <summary>Number of latent concepts k</summary>
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>k</th>
                <th>GVSM F1</th>
                <th>GVSM MAP</th>
                <th>LSI F1</th>
                <th>LSI MAP</th>
              </tr>
            </thead>
            <tbody>
              {data.k_sweep.map((row) => (
                <tr key={row.k}>
                  <td className={row.k === data.k ? styles.termCell : undefined}>{row.k}</td>
                  <td>{row.GVSM.f1.toFixed(3)}</td>
                  <td>{row.GVSM.MAP.toFixed(3)}</td>
                  <td>{row.LSI.f1.toFixed(3)}</td>
                  <td>{row.LSI.MAP.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className={styles.classDetails}>
        <summary>Leakage check: what if the labels were indexed?</summary>
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Model</th>
                <th>F1 labels hidden</th>
                <th>F1 labels indexed</th>
                <th>MAP hidden</th>
                <th>MAP indexed</th>
              </tr>
            </thead>
            <tbody>
              {KB_MODELS.map((m) => (
                <tr key={m}>
                  <td className={styles.termCell}>{m}</td>
                  <td>{data.summary[m].f1.toFixed(3)}</td>
                  <td>{data.leakage.summary[m].f1.toFixed(3)}</td>
                  <td>{data.ranked[m].MAP.toFixed(3)}</td>
                  <td>{data.leakage.ranked[m].MAP.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className={styles.evidenceNote}>
          With the answer key inside the documents every model looks far better. That is why the
          headline numbers keep the labels out of the index.
        </p>
      </details>

      <details className={styles.classDetails}>
        <summary>Per-query F1: wins, ties, losses</summary>
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>A vs B</th>
                <th>A better</th>
                <th>Tie</th>
                <th>B better</th>
              </tr>
            </thead>
            <tbody>
              {data.paired.map((p) => (
                <tr key={`${p.a}-${p.b}`}>
                  <td className={styles.termCell}>
                    {p.a} vs {p.b}
                  </td>
                  <td>{p.wins}</td>
                  <td>{p.ties}</td>
                  <td>{p.losses}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className={styles.classDetails}>
        <summary>Per-query results ({data.n_queries} queries)</summary>
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Query</th>
                <th>Model</th>
                <th>Retrieved</th>
                <th>TP</th>
                <th>FP</th>
                <th>FN</th>
                <th>TN</th>
                <th>Acc.</th>
                <th>P</th>
                <th>R</th>
                <th>F1</th>
              </tr>
            </thead>
            <tbody>
              {data.queries.map((q) =>
                KB_MODELS.map((model, i) => {
                  const m = q.models[model];
                  return (
                    <tr key={`${q.id}-${model}`} className={i === 0 ? styles.queryStart : undefined}>
                      {i === 0 && (
                        <td rowSpan={KB_MODELS.length} className={styles.queryCell}>
                          <b>{q.id}</b> “{q.text}”
                          <div className={styles.querySource}>
                            Boolean: <code className={styles.code}>{q.boolean}</code>
                          </div>
                          <div className={styles.querySource}>
                            Relevant ({q.relevant.length}):{' '}
                            {Object.entries(q.rule)
                              .map(([col, vals]) => `${col} ∋ ${vals.join(' / ')}`)
                              .join(' or ')}
                          </div>
                        </td>
                      )}
                      <td className={styles.termCell}>
                        {model}
                        {m.cutoff !== null && <div className={styles.querySource}>≥ {m.cutoff.toFixed(2)}</div>}
                      </td>
                      <td className={`${styles.topCell} ${styles.retrievedCell}`}>
                        {m.retrieved.map((slug) => (
                          <span key={slug} className={q.relevant.includes(slug) ? styles.hit : styles.miss}>
                            {slug}
                          </span>
                        ))}
                        {m.retrieved.length === 0 && <span className={styles.miss}>nothing</span>}
                      </td>
                      <td>{m.tp}</td>
                      <td>{m.fp}</td>
                      <td>{m.fn}</td>
                      <td>{m.tn}</td>
                      <td>{m.accuracy.toFixed(2)}</td>
                      <td>{m.precision.toFixed(2)}</td>
                      <td>{m.recall.toFixed(2)}</td>
                      <td>{m.f1.toFixed(2)}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}

function EvaluationView() {
  const { data, error, loading, run } = useRequest<BenchmarkResponse>();

  useEffect(() => {
    run(() => searchApi.benchmarks());
  }, [run]);

  if (loading && !data) return <p className={styles.meta}>Scoring every model…</p>;
  if (error) return <p className={styles.error}>{error}</p>;
  if (!data) return null;

  const models = Object.keys(data.summary);
  const best = (key: MetricKey) =>
    Math.max(...models.filter((m) => m !== 'Boolean').map((m) => data.summary[m][key]));

  return (
    <section>
      <KBComparison />
      <ClassificationComparison result={data.classification} />

      <h3 className={styles.evalHeading}>All models: ranking quality</h3>
      <p className={styles.blurb}>
        Five queries from real FitSync situations, each with a hand-made list of the guides that
        actually answer it. Higher is better on every metric.
      </p>
      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Model</th>
              {METRICS.map((m) => (
                <th key={m}>{m}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {models.map((m) => (
              <tr key={m}>
                <td className={styles.termCell}>
                  {m}
                  {m === 'Boolean' ? ' *' : ''}
                </td>
                {METRICS.map((k) => (
                  <td key={k} className={m !== 'Boolean' && data.summary[m][k] === best(k) ? styles.best : undefined}>
                    {data.summary[m][k].toFixed(3)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={styles.evidenceNote}>
        * Boolean returns an unordered set, so its ranked scores depend on arbitrary order. Its set
        precision and recall are shown per query below.
      </p>

      <div className={styles.queryList}>
        {data.queries.map((q) => (
          <div key={q.id} className={styles.card}>
            <div className={styles.queryHead}>
              <span className={styles.rank}>{q.id}</span>
              <div>
                <div className={styles.guideName}>“{q.text}”</div>
                <div className={styles.guideSanskrit}>{q.source}</div>
              </div>
            </div>
            <p className={styles.meta}>
              Relevant: {q.relevant.join(', ')} · Boolean <code className={styles.code}>{q.boolean}</code>{' '}
              → P {q.boolean_set.precision.toFixed(2)}, R {q.boolean_set.recall.toFixed(2)}
            </p>
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>Top 3</th>
                    <th>P@3</th>
                    <th>AP</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map((m) => (
                    <tr key={m}>
                      <td className={styles.termCell}>{m}</td>
                      <td className={styles.topCell}>
                        {q.rankings[m].slice(0, 3).map((slug) => (
                          <span key={slug} className={q.relevant.includes(slug) ? styles.hit : styles.miss}>
                            {slug}
                          </span>
                        ))}
                        {q.rankings[m].length === 0 && <span className={styles.miss}>nothing</span>}
                      </td>
                      <td>{q.metrics[m]['P@3'].toFixed(2)}</td>
                      <td>{q.metrics[m]['AP'].toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
