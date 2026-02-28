"use client";

import { useAuth } from "@/lib/auth-context";
import { EvalDashboard } from "@/components/evaluation/EvalDashboard";

export default function EvaluationPage() {
  const { apiKey } = useAuth();
  if (!apiKey) return null;

  return (
    <div className="p-8 max-w-6xl">
      <EvalDashboard apiKey={apiKey} />
    </div>
  );
}
