import { reactive, ref } from "vue";
import { api } from "../api.js";

export const stats = reactive({ downloads: 0, quota: "-", unlimited: false });

export const auth = reactive({ user: null, membership: null, loading: false });
export const authModal = reactive({ visible: false, mode: "login" });

export const toast = reactive({ visible: false, message: "", action: null, seq: 0 });
let toastTimer = null;

export function showToast(message, ms = 3200, action = null) {
  toast.message = message;
  toast.action = action;
  toast.visible = true;
  toast.seq++;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.visible = false; }, ms);
}

export const results = reactive([]);
let resultSeq = 0;

export function addResult(info, url) {
  results.unshift({
    id: ++resultSeq,
    type: info.type === "playlist" ? "playlist" : "video",
    info,
    url,
  });
}

export const searchInput = ref(null);

export function focusSearch() {
  searchInput.value?.focus();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

export function openAuth(mode = "login") {
  authModal.mode = mode;
  authModal.visible = true;
}

export async function refreshAuth() {
  auth.loading = true;
  try {
    const data = await api("/api/auth/me");
    auth.user = data.authenticated ? data.user : null;
    auth.membership = data.membership;
  } catch {
    auth.user = null;
    auth.membership = null;
  } finally {
    auth.loading = false;
  }
}

export function clearPaymentUrlParams() {
  const url = new URL(window.location.href);
  if (!url.searchParams.has("payment_order") && !url.searchParams.has("payment_result")) return;
  url.searchParams.delete("payment_order");
  url.searchParams.delete("payment_result");
  window.history.replaceState({}, "", `${url.pathname}${url.search}${url.hash}`);
}

export async function logout() {
  try {
    await api("/api/auth/logout", {});
    auth.user = null;
    auth.membership = null;
    clearPaymentUrlParams();
    showToast("已退出登录");
    await refreshStats();
  } catch (e) {
    showToast(e.message);
  }
}

export async function refreshStats() {
  try {
    const [s, quota] = await Promise.all([api("/api/stats"), api("/api/quota")]);
    stats.downloads = s.downloads;
    stats.quota = quota.unlimited ? "不限" : quota.remaining;
    stats.unlimited = Boolean(quota.unlimited);
  } catch { /* 静默失败，与原实现一致 */ }
}

export function handleError(e) {
  if (e.status === 429) {
    refreshStats();
    showToast(e.message, 5000, { href: "#pricing", label: "看看会员 →" });
  } else {
    showToast(e.message);
  }
}
