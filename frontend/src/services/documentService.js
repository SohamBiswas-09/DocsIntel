import apiClient from "./apiClient";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export async function uploadDocument(file, onProgress) {
  const formData = new FormData();
  formData.append("file", file);

  const response = await apiClient.post("/documents/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    onUploadProgress: (progressEvent) => {
      if (onProgress && progressEvent.total) {
        const percent = Math.round(
          (progressEvent.loaded * 100) / progressEvent.total
        );
        onProgress(percent);
      }
    },
  });
  return response.data;
}

export async function listDocuments({
  page = 1,
  limit = 20,
  status,
  docType,
  q,
} = {}) {
  const params = { page, limit };
  if (status) params.status = status;
  if (docType) params.doc_type = docType;
  if (q && q.trim()) params.q = q.trim();

  const response = await apiClient.get("/documents", { params });
  return response.data;
}

export async function getDocument(documentId) {
  const response = await apiClient.get(`/documents/${documentId}`);
  return response.data;
}

export async function deleteDocument(documentId) {
  await apiClient.delete(`/documents/${documentId}`);
}

export async function reprocessDocument(documentId) {
  const response = await apiClient.post(`/documents/${documentId}/reprocess`);
  return response.data;
}

export async function getJob(jobId) {
  const response = await apiClient.get(`/jobs/${jobId}`);
  return response.data;
}

export async function getDocumentOCR(documentId) {
  const response = await apiClient.get(`/documents/${documentId}/ocr`);
  return response.data;
}

export async function getDocumentClassification(documentId) {
  const response = await apiClient.get(
    `/documents/${documentId}/classification`
  );
  return response.data;
}

export async function getDocumentExtraction(documentId) {
  const response = await apiClient.get(`/documents/${documentId}/extraction`);
  return response.data;
}

export async function getDashboardStats() {
  const response = await apiClient.get("/stats/summary");
  return response.data;
}

export async function fetchDocumentFileBlob(documentId) {
  const response = await apiClient.get(`/documents/${documentId}/file`, {
    responseType: "blob",
  });
  return response.data;
}

export async function fetchDocumentPageImageBlob(documentId, pageNumber = 1) {
  const response = await apiClient.get(
    `/documents/${documentId}/pages/${pageNumber}/image`,
    { responseType: "blob" }
  );
  return response.data;
}

export async function downloadDocumentExport(documentId, format, baseFilename) {
  const response = await apiClient.get(
    `/documents/${documentId}/export/${format}`,
    { responseType: "blob" }
  );
  const url = window.URL.createObjectURL(response.data);
  const link = window.document.createElement("a");
  const stem = (baseFilename || "document").replace(/\.[^.]+$/, "");
  link.href = url;
  link.download = `${stem}_extracted.${format}`;
  window.document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export function getDocumentFileUrl(documentId) {
  return `${API_BASE}/documents/${documentId}/file`;
}

export function getExportJsonUrl(documentId) {
  return `${API_BASE}/documents/${documentId}/export/json`;
}

export function getExportCsvUrl(documentId) {
  return `${API_BASE}/documents/${documentId}/export/csv`;
}
