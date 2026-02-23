"use client";

import { useCallback, useState } from "react";
import { useDropzone } from "react-dropzone";
import { Upload, FileX } from "lucide-react";
import { cn } from "@/lib/utils";
import { uploadDocument, type UploadResponse } from "@/lib/api";

const ACCEPT = {
  "application/pdf": [".pdf"],
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
  "text/plain": [".txt"],
  "text/csv": [".csv"],
};
const MAX_SIZE = 50 * 1024 * 1024; // 50 MB

interface Props {
  apiKey: string;
  onUploadStarted: (jobId: string, filename: string) => void;
}

export function UploadZone({ apiKey, onUploadStarted }: Props) {
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onDrop = useCallback(
    async (accepted: File[]) => {
      if (!accepted.length) return;
      setError(null);
      setUploading(true);
      try {
        for (const file of accepted) {
          const res: UploadResponse = await uploadDocument(apiKey, file);
          onUploadStarted(res.job_id, file.name);
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "Upload failed");
      } finally {
        setUploading(false);
      }
    },
    [apiKey, onUploadStarted]
  );

  const { getRootProps, getInputProps, isDragActive, isDragReject, fileRejections } = useDropzone({
    onDrop,
    accept: ACCEPT,
    maxSize: MAX_SIZE,
    multiple: true,
  });

  const rejectionMsg =
    fileRejections.length > 0
      ? fileRejections[0].errors.map((e) => e.message).join(", ")
      : null;

  return (
    <div className="space-y-2">
      <div
        {...getRootProps()}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 transition-colors",
          isDragActive && !isDragReject && "border-primary bg-primary/5",
          isDragReject && "border-destructive bg-destructive/5",
          !isDragActive && "border-border hover:border-primary/50 hover:bg-accent/40"
        )}
      >
        <input {...getInputProps()} />
        {isDragReject ? (
          <FileX className="mb-3 h-10 w-10 text-destructive" />
        ) : (
          <Upload className="mb-3 h-10 w-10 text-muted-foreground" />
        )}
        <p className="text-sm font-medium">
          {uploading
            ? "Uploading..."
            : isDragActive
            ? "Drop files here"
            : "Drag & drop files here, or click to browse"}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          PDF, DOCX, TXT, CSV — up to 50 MB each
        </p>
      </div>

      {(error ?? rejectionMsg) && (
        <p className="text-xs text-destructive">{error ?? rejectionMsg}</p>
      )}
    </div>
  );
}
