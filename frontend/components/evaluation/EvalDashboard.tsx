"use client";

import { useState, useEffect, useRef } from "react";
import useSWR from "swr";
import { AlertCircle, FlaskConical, Loader2, Clock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ScoreCard } from "@/components/evaluation/ScoreCard";
import { ScoreTrendChart } from "@/components/evaluation/ScoreTrendChart";
import { listEvalResults, runEvaluation, type EvalResult } from "@/lib/api";

interface Props {
  apiKey: string;
}

const SCORE_CARDS = [
  {
    key: "faithfulness" as const,
    label: "Faithfulness",
    description: "Answer is grounded in retrieved context",
  },
  {
    key: "answer_relevancy" as const,
    label: "Answer Relevancy",
    description: "Answer addresses the question asked",
  },
  {
    key: "context_precision" as const,
    label: "Context Precision",
    description: "Retrieved chunks are relevant to the query",
  },
  {
    key: "context_recall" as const,
    label: "Context Recall",
    description: "All relevant chunks were retrieved",
  },
];

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function pct(v: number): string {
  return `${(v * 100).toFixed(1)}%`;
}

export function EvalDashboard({ apiKey }: Props) {
  const [isRunning, setIsRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const { data, mutate, error } = useSWR(
    ["eval-results", apiKey],
    ([, key]) => listEvalResults(key),
    { refreshInterval: 0 }
  );

  const results: EvalResult[] = data?.results ?? [];
  const latest = results[0] ?? null;

  // Poll for new results while an eval job is running
  useEffect(() => {
    if (isRunning) {
      pollingRef.current = setInterval(() => {
        mutate();
      }, 5000);
    } else {
      if (pollingRef.current) {
        clearInterval(pollingRef.current);
        pollingRef.current = null;
      }
    }
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, [isRunning, mutate]);

  // Detect when a new result appears and stop polling
  const prevCountRef = useRef(results.length);
  useEffect(() => {
    if (isRunning && results.length > prevCountRef.current) {
      setIsRunning(false);
    }
    prevCountRef.current = results.length;
  }, [results.length, isRunning]);

  async function handleRunEval() {
    setRunError(null);
    setIsRunning(true);
    try {
      await runEvaluation(apiKey);
    } catch (e) {
      setRunError(e instanceof Error ? e.message : "Failed to start evaluation");
      setIsRunning(false);
    }
  }

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Evaluation</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            RAGAS quality scores for your RAG pipeline
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <Button onClick={handleRunEval} disabled={isRunning} className="gap-2">
            {isRunning ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Running…
              </>
            ) : (
              <>
                <FlaskConical className="h-4 w-4" />
                Run Evaluation
              </>
            )}
          </Button>
          {isRunning && (
            <p className="flex items-center gap-1 text-xs text-muted-foreground">
              <Clock className="h-3 w-3" />
              ~2 min · ~20 GPT calls
            </p>
          )}
        </div>
      </div>

      {runError && (
        <div className="flex items-center gap-2 rounded-lg border border-destructive/50 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {runError}
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-destructive/50 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" />
          Failed to load evaluation results.
        </div>
      )}

      {/* Latest score cards */}
      <div>
        <h2 className="text-sm font-medium text-muted-foreground mb-3">
          {latest ? `Latest run · ${formatDate(latest.created_at)}` : "Latest scores"}
        </h2>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {SCORE_CARDS.map(({ key, label, description }) => (
            <ScoreCard
              key={key}
              label={label}
              value={latest ? latest.scores[key] : null}
              description={description}
            />
          ))}
        </div>
      </div>

      {/* Trend chart */}
      {results.length >= 2 ? (
        <div className="rounded-xl border bg-card p-6">
          <h2 className="text-sm font-medium mb-4">Score Trends</h2>
          <ScoreTrendChart results={results} />
        </div>
      ) : null}

      {/* History table */}
      <div>
        <h2 className="text-sm font-medium text-muted-foreground mb-3">
          History ({results.length})
        </h2>

        {results.length === 0 ? (
          <div className="rounded-xl border border-dashed bg-muted/30 py-16 text-center">
            <FlaskConical className="mx-auto h-10 w-10 text-muted-foreground/40 mb-3" />
            <p className="text-sm font-medium text-muted-foreground">No evaluations yet</p>
            <p className="text-xs text-muted-foreground mt-1">
              Run your first evaluation to see RAGAS quality scores
            </p>
          </div>
        ) : (
          <div className="rounded-xl border overflow-hidden">
            <table className="w-full text-sm">
              <thead className="border-b bg-muted/40">
                <tr>
                  <th className="px-4 py-3 text-left font-medium text-muted-foreground">Date</th>
                  <th className="px-4 py-3 text-left font-medium text-muted-foreground">Collection</th>
                  <th className="px-4 py-3 text-right font-medium text-muted-foreground">Samples</th>
                  <th className="px-4 py-3 text-right font-medium text-muted-foreground">Faithfulness</th>
                  <th className="px-4 py-3 text-right font-medium text-muted-foreground">Relevancy</th>
                  <th className="px-4 py-3 text-right font-medium text-muted-foreground">Precision</th>
                  <th className="px-4 py-3 text-right font-medium text-muted-foreground">Recall</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {results.map((r) => (
                  <tr key={r.eval_id} className="hover:bg-muted/30 transition-colors">
                    <td className="px-4 py-3 text-muted-foreground whitespace-nowrap">
                      {formatDate(r.created_at)}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">{r.collection_name}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{r.sample_size}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{pct(r.scores.faithfulness)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{pct(r.scores.answer_relevancy)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{pct(r.scores.context_precision)}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{pct(r.scores.context_recall)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
