"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Circle, Loader2, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { getJobStatus } from "@/lib/api";

const STAGES = ["queued", "parsing", "chunking", "embedding", "storing", "ready"] as const;
type Stage = (typeof STAGES)[number];

const STAGE_LABELS: Record<Stage, string> = {
  queued: "Queued",
  parsing: "Parsing",
  chunking: "Chunking",
  embedding: "Embedding",
  storing: "Storing",
  ready: "Ready",
};

interface Props {
  jobId: string;
  filename: string;
  apiKey: string;
  onComplete: () => void;
}

export function ProcessingStatus({ jobId, filename, apiKey, onComplete }: Props) {
  const [stage, setStage] = useState<Stage>("queued");
  const [failed, setFailed] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let stopped = false;

    async function poll() {
      while (!stopped) {
        try {
          const res = await getJobStatus(apiKey, jobId);
          const currentStage = (res.stage ?? res.status) as Stage;

          if (STAGES.includes(currentStage)) setStage(currentStage);

          if (res.status === "ready") {
            setStage("ready");
            onComplete();
            return;
          }
          if (res.status === "failed") {
            setFailed(true);
            setErrorMsg(res.error ?? "Processing failed");
            return;
          }
        } catch {
          // network hiccup — keep polling
        }
        await new Promise((r) => setTimeout(r, 2000));
      }
    }

    poll();
    return () => { stopped = true; };
  }, [jobId, apiKey, onComplete]);

  const currentIdx = STAGES.indexOf(stage);

  return (
    <div className="rounded-lg border bg-card p-4">
      <p className="mb-3 text-sm font-medium truncate">{filename}</p>

      {failed ? (
        <div className="flex items-center gap-2 text-destructive text-sm">
          <XCircle className="h-4 w-4 shrink-0" />
          {errorMsg}
        </div>
      ) : (
        <div className="flex items-center gap-1 flex-wrap">
          {STAGES.map((s, idx) => {
            const done = idx < currentIdx || stage === "ready";
            const active = s === stage && stage !== "ready";

            return (
              <div key={s} className="flex items-center gap-1">
                {done ? (
                  <CheckCircle2 className="h-4 w-4 text-green-500 shrink-0" />
                ) : active ? (
                  <Loader2 className="h-4 w-4 animate-spin text-primary shrink-0" />
                ) : (
                  <Circle className="h-4 w-4 text-muted-foreground shrink-0" />
                )}
                <span
                  className={cn(
                    "text-xs",
                    done && "text-green-600 dark:text-green-400",
                    active && "text-primary font-medium",
                    !done && !active && "text-muted-foreground"
                  )}
                >
                  {STAGE_LABELS[s]}
                </span>
                {idx < STAGES.length - 1 && (
                  <span className="text-muted-foreground text-xs mx-0.5">→</span>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
