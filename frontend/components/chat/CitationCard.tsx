import { FileText } from "lucide-react";
import type { Citation } from "@/lib/streaming";

interface Props {
  citations: Citation[];
}

export function CitationCard({ citations }: Props) {
  if (!citations.length) return null;

  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {citations.map((c, i) => (
        <div
          key={i}
          className="flex items-center gap-1.5 rounded-md border bg-muted/50 px-2.5 py-1.5 text-xs text-muted-foreground"
        >
          <FileText className="h-3 w-3 shrink-0" />
          <span className="font-medium truncate max-w-[160px]">{c.filename}</span>
          <span className="text-muted-foreground/60">·</span>
          <span>p.{c.page_number}</span>
        </div>
      ))}
    </div>
  );
}
