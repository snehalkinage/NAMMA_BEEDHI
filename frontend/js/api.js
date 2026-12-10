// API client, token persistence, and client-side image-to-analysis-PNG converter

const TOKEN_KEY = "nb_auth_token";
const USER_KEY = "nb_auth_user";

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function getSavedUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function saveSession(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.body && typeof options.body === "object" && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  const resp = await fetch(path, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = new Error(data.error || `Request failed (${resp.status})`);
    err.status = resp.status;
    err.data = data;
    throw err;
  }
  return data;
}

export function readFileAsDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Failed to read file"));
    reader.readAsDataURL(file);
  });
}

// Convert any browser-supported image (JPG/WebP/HEIC/PNG) into a normalized 96x96 PNG
// so the pure-Python offline Zero-Shot/One-Shot AI always gets exact RGB pixels.
export async function prepareImagePayload(file) {
  const dataUrl = await readFileAsDataURL(file);
  const analysisPngB64 = await new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = 96;
      canvas.height = 96;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0, 96, 96);
      resolve(canvas.toDataURL("image/png"));
    };
    img.onerror = () => resolve("");
    img.src = dataUrl;
  });

  return {
    photo_b64: dataUrl,
    photo_filename: file.name || "hazard.jpg",
    analysis_png_b64: analysisPngB64,
  };
}
