"use client";

import { useCallback, useState } from "react";
import useSWR from "swr";
import { useAuth } from "@/lib/auth-context";
import { listDocuments, type Document } from "@/lib/api";
import { UploadZone } from "@/components/documents/UploadZone";
import { ProcessingStatus } from "@/components/documents/ProcessingStatus";
import { DocumentList } from "@/components/documents/DocumentList";

interface ActiveJob {
  jobId: string;
  filename: string;
}

export default function DocumentsPage() {
  const { apiKey } = useAuth();
  const [activeJobs, setActiveJobs] = useState<ActiveJob[]>([]);

  const { data, mutate } = useSWR(
    apiKey ? ["documents", apiKey] : null,
    ([, key]) => listDocuments(key)
  );

  const documents: Document[] = data?.documents ?? [];

  const handleUploadStarted = useCallback((jobId: string, filename: string) => {
    setActiveJobs((prev) => [...prev, { jobId, filename }]);
  }, []);

  const handleJobComplete = useCallback(
    (jobId: string) => {
      setActiveJobs((prev) => prev.filter((j) => j.jobId !== jobId));
      mutate(); // refresh document list
    },
    [mutate]
  );

  const handleDeleted = useCallback(
    (docId: string) => {
      mutate(
        (prev) =>
          prev
            ? { documents: prev.documents.filter((d) => d.document_id !== docId) }
            : prev,
        { revalidate: false }
      );
    },
    [mutate]
  );

  if (!apiKey) return null;

  return (
    <div className="p-8 space-y-6 max-w-6xl">
      <div>
        <h1 className="text-2xl font-semibold">Documents</h1>
        <p className="mt-1 text-muted-foreground text-sm">
          Upload documents to query them with AI.
        </p>
      </div>

      <UploadZone apiKey={apiKey} onUploadStarted={handleUploadStarted} />

      {activeJobs.length > 0 && (
        <div className="space-y-2">
          <h2 className="text-sm font-medium text-muted-foreground">Processing</h2>
          {activeJobs.map((job) => (
            <ProcessingStatus
              key={job.jobId}
              jobId={job.jobId}
              filename={job.filename}
              apiKey={apiKey}
              onComplete={() => handleJobComplete(job.jobId)}
            />
          ))}
        </div>
      )}

      <div className="space-y-2">
        <h2 className="text-sm font-medium text-muted-foreground">
          Your documents ({documents.length})
        </h2>
        <DocumentList
          documents={documents}
          apiKey={apiKey}
          onDeleted={handleDeleted}
        />
      </div>
    </div>
  );
}
