import apiClient from "./apiClient";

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

export async function listDocuments({ page = 1, limit = 20, status, docType } = {}) {
  const params = { page, limit };
  if (status) params.status = status;
  if (docType) params.doc_type = docType;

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
