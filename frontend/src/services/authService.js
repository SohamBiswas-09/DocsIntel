import apiClient from "./apiClient";

export async function registerUser({ email, password, fullName }) {
  const response = await apiClient.post("/auth/register", {
    email,
    password,
    full_name: fullName || null,
  });
  return response.data;
}

export async function loginUser({ email, password }) {
  const response = await apiClient.post("/auth/login", { email, password });
  return response.data;
}

export async function getCurrentUser() {
  const response = await apiClient.get("/auth/me");
  return response.data;
}
