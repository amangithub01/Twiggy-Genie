import { storage } from "./storage";
// Empty for the bundled Docker app. Static deployments call Render directly.
const base = (import.meta.env.VITE_API_URL || "").trim().replace(/\/+$/, "");
const apiRoot = base + "/api/";

export function auth() {
  return {
    Authorization: "Bearer " + storage.getItem("twiggy"),
    "Content-Type": "application/json",
  };
}
export async function api(path, data, method) {
  const r = await fetch(apiRoot + path, {
    headers: auth(),
    method: method || (data ? "POST" : "GET"),
    body: data ? JSON.stringify(data) : undefined,
  });
  const v = await r.json();
  if (!r.ok) {
    if (r.status === 401) storage.removeItem("twiggy");
    throw Error(
      Array.isArray(v.detail)
        ? v.detail[0].msg
        : v.detail || "Service unavailable",
    );
  }
  return v;
}
export async function events(path, data, onData, signal) {
  const response = await fetch(apiRoot + path, {
    method: data ? "POST" : "GET",
    headers: auth(),
    body: data ? JSON.stringify(data) : undefined,
    signal,
  });
  if (!response.ok)
    throw Error("Connection unavailable. Refresh and try again.");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    let parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (let row of parts) {
      if (!row.startsWith("data: ")) continue;
      const e = JSON.parse(row.slice(6));
      if (e.error) throw Error(e.error);
      onData(e);
    }
  }
}
