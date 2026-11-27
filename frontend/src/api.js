function cookieValue(name) {
  const prefix = `${name}=`;
  const item = document.cookie.split("; ").find((row) => row.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

export function csrfToken() {
  return cookieValue("flashsave_csrf");
}

export async function api(path, body) {
  const headers = { "Content-Type": "application/json" };
  if (body) {
    const csrf = cookieValue("flashsave_csrf");
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }
  const res = await fetch(path, body ? {
    method: "POST",
    headers,
    credentials: "same-origin",
    body: JSON.stringify(body),
  } : { credentials: "same-origin" });
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json().catch(() => ({})) : await res.text();
  if (!res.ok) {
    const msg = typeof data === "object" ? data.detail || "出了点问题，稍后再试" : data || "出了点问题，稍后再试";
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}
