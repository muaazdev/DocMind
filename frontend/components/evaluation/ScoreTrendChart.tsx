"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { EvalResult } from "@/lib/api";

interface Props {
  results: EvalResult[];
}

const METRICS = [
  { key: "faithfulness", label: "Faithfulness", color: "#10b981" },
  { key: "answer_relevancy", label: "Answer Relevancy", color: "#3b82f6" },
  { key: "context_precision", label: "Context Precision", color: "#f59e0b" },
  { key: "context_recall", label: "Context Recall", color: "#8b5cf6" },
] as const;

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function formatTick(value: number): string {
  return `${(value * 100).toFixed(0)}%`;
}

export function ScoreTrendChart({ results }: Props) {
  // Recharts expects oldest → newest on X axis
  const data = [...results]
    .reverse()
    .map((r) => ({
      date: formatDate(r.created_at),
      faithfulness: r.scores.faithfulness,
      answer_relevancy: r.scores.answer_relevancy,
      context_precision: r.scores.context_precision,
      context_recall: r.scores.context_recall,
    }));

  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 12 }}
          className="fill-muted-foreground"
        />
        <YAxis
          domain={[0, 1]}
          tickFormatter={formatTick}
          tick={{ fontSize: 12 }}
          width={44}
          className="fill-muted-foreground"
        />
        <Tooltip
          formatter={(value: number) => `${(value * 100).toFixed(1)}%`}
          contentStyle={{ fontSize: 12 }}
        />
        <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
        {METRICS.map(({ key, label, color }) => (
          <Line
            key={key}
            type="monotone"
            dataKey={key}
            name={label}
            stroke={color}
            strokeWidth={2}
            dot={{ r: 3 }}
            activeDot={{ r: 5 }}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
