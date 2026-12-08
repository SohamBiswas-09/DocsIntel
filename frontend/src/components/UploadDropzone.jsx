import { useRef, useState } from "react";
import { UploadCloud, FileText, AlertCircle, CheckCircle2 } from "lucide-react";

const ALLOWED_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif"];
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MB

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function UploadDropzone({ onUpload }) {
  const fileInputRef = useRef(null);
  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState("idle"); // idle | uploading | success | error
  const [errorMessage, setErrorMessage] = useState("");
  const [uploadResult, setUploadResult] = useState(null);

  function validateClientFile(file) {
    if (!file) return "Please select a file.";
    const lowerName = file.name.toLowerCase();
    const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
    if (!hasValidExt) {
      return `Unsupported file type. Allowed formats: ${ALLOWED_EXTENSIONS.join(", ")}`;
    }
    if (file.size === 0) {
      return "Selected file is empty.";
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      return "File exceeds the 10 MB upload limit.";
    }
    return null;
  }

  function handleFileSelected(file) {
    const validationError = validateClientFile(file);
    if (validationError) {
      setSelectedFile(null);
      setStatus("error");
      setErrorMessage(validationError);
      setUploadResult(null);
      return;
    }
    setSelectedFile(file);
    setStatus("idle");
    setErrorMessage("");
    setUploadResult(null);
    setProgress(0);
  }

  function handleDrop(event) {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file) handleFileSelected(file);
  }

  async function handleSubmit() {
    if (!selectedFile) return;
    setStatus("uploading");
    setErrorMessage("");
    setProgress(0);

    try {
      const result = await onUpload(selectedFile, setProgress);
      setStatus("success");
      setUploadResult(result);
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      const serverMsg =
        err?.response?.data?.error?.message ||
        err?.message ||
        "Upload failed. Please try again.";
      setStatus("error");
      setErrorMessage(serverMsg);
    }
  }

  return (
    <div className="rounded-xl bg-white border border-slate-200 shadow-sm p-6">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
        }}
        className={`cursor-pointer rounded-lg border-2 border-dashed p-10 text-center transition-colors ${
          isDragging
            ? "border-indigo-500 bg-indigo-50"
            : "border-slate-300 hover:border-indigo-400 hover:bg-slate-50"
        }`}
      >
        <UploadCloud className="mx-auto h-10 w-10 text-indigo-600" />
        <p className="mt-3 text-sm font-medium text-slate-800">
          Drag and drop a document here, or click to browse
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Supported: PDF, PNG, JPG, JPEG, TIFF (max 10 MB, up to 10 pages)
        </p>
        <input
          ref={fileInputRef}
          type="file"
          accept={ALLOWED_EXTENSIONS.join(",")}
          className="hidden"
          onChange={(e) => handleFileSelected(e.target.files?.[0])}
        />
      </div>

      {selectedFile && (
        <div className="mt-4 flex items-center justify-between rounded-lg bg-slate-50 border border-slate-200 px-4 py-3">
          <div className="flex items-center gap-3 min-w-0">
            <FileText className="h-5 w-5 text-indigo-600 shrink-0" />
            <div className="truncate">
              <p className="text-sm font-medium text-slate-900 truncate">
                {selectedFile.name}
              </p>
              <p className="text-xs text-slate-500">
                {formatBytes(selectedFile.size)}
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={status === "uploading"}
            onClick={handleSubmit}
            className="ml-4 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {status === "uploading" ? "Uploading..." : "Upload Document"}
          </button>
        </div>
      )}

      {status === "uploading" && (
        <div className="mt-4">
          <div className="flex justify-between text-xs text-slate-600 mb-1">
            <span>Uploading document...</span>
            <span>{progress}%</span>
          </div>
          <div className="h-2 w-full rounded-full bg-slate-200 overflow-hidden">
            <div
              className="h-full bg-indigo-600 transition-all duration-150"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {status === "error" && (
        <div className="mt-4 flex items-start gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <span>{errorMessage}</span>
        </div>
      )}

      {status === "success" && uploadResult && (
        <div className="mt-4 flex items-start gap-2 rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-sm text-emerald-800">
          <CheckCircle2 className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <p className="font-medium">
              Uploaded &ldquo;{uploadResult.document.original_filename}&rdquo;
            </p>
            <p className="text-xs text-emerald-700 mt-0.5">
              Status: {uploadResult.status} · Pages:{" "}
              {uploadResult.document.page_count} · Job ID: {uploadResult.job_id}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
