let session = {};
export const setSession = (next) => (session = next);

export async function api(path, { method = "GET", body } = {}) {
  const form = body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      ...(session.token && { Authorization: `Bearer ${session.token}`, "X-Membership-Id": session.workspace }),
      ...(body && !form && { "Content-Type": "application/json" }),
    },
    body: form ? body : body && JSON.stringify(body),
  });
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail : "Request failed. Check your input.");
  }
  if (res.status === 204) return null;
  return res.headers.get("content-type").includes("json") ? res.json() : res.blob();
}
