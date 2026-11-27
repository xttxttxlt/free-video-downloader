<script setup>
import { computed, onMounted, ref } from "vue";import { api } from "../api.js";
import { auth, focusSearch, openAuth, refreshAuth, showToast } from "../stores/app.js";

const paidPlans = ref([]);
const buying = ref("");
const isDesktop = ref(window.matchMedia("(min-width: 769px)").matches);
window.addEventListener("resize", () => {
  isDesktop.value = window.matchMedia("(min-width: 769px)").matches;
});

const freePlan = {
  id: "free",
  name: "免费版",
  price_cents: 0,
  duration_days: 0,
  items: ["每天 5 次下载", "支持全部平台", "仅音频 MP3", "无需注册即可下载"],
};

const plans = computed(() => [freePlan, ...paidPlans.value.map((plan) => ({
  ...plan,
  hot: plan.id === "monthly",
  items: ["会员期内下载不限次数", "一次性购买，不自动续费", "支付成功后立即生效", "有效期内续费自动顺延"],
}))]);

onMounted(async () => {
  try {
    const data = await api("/api/membership/plans");
    paidPlans.value = data.plans || [];
  } catch { /* 保持空列表，按钮给出提示 */ }
});

function priceText(cents) {
  return cents === 0 ? "¥0" : `¥${(cents / 100).toFixed(2)}`;
}

function unitText(plan) {
  if (plan.id === "free") return "/永久";
  return plan.id === "monthly" ? `/${plan.duration_days} 天` : `/${plan.duration_days} 天`;
}

async function onPlanClick(plan) {
  if (plan.id === "free") return focusSearch();
  if (!isDesktop.value) return showToast("请使用电脑浏览器购买会员");
  if (!auth.user) return openAuth("login");
  if (buying.value) return;
  buying.value = plan.id;
  try {
    const order = await api("/api/payment/orders", {
      plan_id: plan.id,
      request_id: crypto.randomUUID(),
    });
    window.location.assign(order.pay_url);
  } catch (e) {
    showToast(e.message, 4500);
    if (e.status === 401) openAuth("login");
  } finally {
    buying.value = "";
  }
}
</script>

<template>
  <section class="pricing" id="pricing">
    <h2>选个适合你的<span class="hl">套餐</span></h2>
    <p class="section-sub">免费版够日常用，会员期内下载不限次数</p>
    <div v-if="auth.membership?.active" class="member-note">
      会员有效期至 {{ new Date(auth.membership.expires_at).toLocaleDateString("zh-CN") }}，续费会自动顺延
    </div>
    <div class="price-grid">
      <div class="price-card" :class="{ 'price-card-hot': plan.hot }" v-for="plan in plans" :key="plan.id">
        <div class="hot-badge" v-if="plan.hot">最受欢迎</div>
        <h3>{{ plan.name }}</h3>
        <div class="price">{{ priceText(plan.price_cents) }}<span>{{ unitText(plan) }}</span></div>
        <ul>
          <li v-for="(item, i) in plan.items" :key="i">✔ {{ item }}</li>
        </ul>
        <button class="btn price-btn" :class="plan.hot ? 'btn-primary' : 'btn-ghost'" :disabled="buying === plan.id" @click="onPlanClick(plan)">
          {{ buying === plan.id ? "正在创建订单…" : plan.id === "free" ? "免费开始" : !isDesktop ? "请用电脑购买" : auth.user ? (auth.membership?.active ? "续费会员" : "立即购买") : "登录后购买" }}
        </button>
      </div>
    </div>
  </section>
</template>
