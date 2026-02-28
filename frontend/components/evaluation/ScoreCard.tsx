import { cn } from "@/lib/utils";

interface ScoreCardProps {
  label: string;
  value: number | null;
  description: string;
}

function scoreColor(value: number): string {
  if (value >= 0.8) return "text-emerald-600 dark:text-emerald-400";
  if (value >= 0.6) return "text-amber-500 dark:text-amber-400";
  return "text-red-500 dark:text-red-400";
}

function scoreBg(value: number): string {
  if (value >= 0.8) return "bg-emerald-50 border-emerald-200 dark:bg-emerald-950/30 dark:border-emerald-800";
  if (value >= 0.6) return "bg-amber-50 border-amber-200 dark:bg-amber-950/30 dark:border-amber-800";
  return "bg-red-50 border-red-200 dark:bg-red-950/30 dark:border-red-800";
}

export function ScoreCard({ label, value, description }: ScoreCardProps) {
  const hasValue = value !== null;

  return (
    <div
      className={cn(
        "rounded-xl border p-5 flex flex-col gap-2 transition-colors",
        hasValue ? scoreBg(value!) : "bg-muted/40 border-border"
      )}
    >
      <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
        {label}
      </p>
      {hasValue ? (
        <p className={cn("text-3xl font-bold tabular-nums", scoreColor(value!))}>
          {(value! * 100).toFixed(1)}
          <span className="text-base font-normal ml-0.5">%</span>
        </p>
      ) : (
        <p className="text-3xl font-bold text-muted-foreground/40">—</p>
      )}
      <p className="text-xs text-muted-foreground">{description}</p>
    </div>
  );
}
