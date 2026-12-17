export async function fetchAuthStatus() {
  const resp = await fetch("/api/auth/status", { cache: "no-store" });
  if (!resp.ok) {
    return { auth_enabled: false, authenticated: true };
  }
  return resp.json();
}

export async function fetchHealthInfo() {
  const resp = await fetch("/api/health", { cache: "no-store" });
  if (resp.status === 401) {
    window.location.reload();
    throw new Error("未登录或会话已过期");
  }
  if (!resp.ok) {
    throw new Error(`GET /api/health failed with HTTP ${resp.status}`);
  }
  return resp.json();
}

export async function fetchArchiveDates() {
  const resp = await fetch("/api/archives", { cache: "no-store" });
  if (!resp.ok) {
    throw new Error(`GET /api/archives failed with HTTP ${resp.status}`);
  }
  const body = await resp.json();
  return body.dates || [];
}

export async function fetchArchivedDay(tradeDate, tier) {
  const encodedDate = encodeURIComponent(tradeDate);
  const encodedTier = encodeURIComponent(String(tier));
  const resp = await fetch(`/api/archive/${encodedDate}?tier=${encodedTier}`, {
    cache: "no-store",
  });
  if (!resp.ok) {
    const errBody = await resp.json().catch(() => ({}));
    throw new Error(errBody.detail || `HTTP ${resp.status}`);
  }
  return resp.json();
}

export async function postCredentialsUpdate(headers, replace) {
  const resp = await fetch("/api/admin/credentials", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ headers, replace: Boolean(replace), skip_probe: false }),
  });
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(body.detail || `HTTP ${resp.status}`);
  }
  return body;
}

export async function postLogout() {
  await fetch("/api/logout", { method: "POST" });
  window.location.reload();
}
