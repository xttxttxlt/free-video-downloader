<script setup>
import { onMounted } from "vue";
import NavBar from "./components/NavBar.vue";
import HeroSection from "./components/HeroSection.vue";
import VideoCard from "./components/VideoCard.vue";
import PlaylistCard from "./components/PlaylistCard.vue";
import FeaturesSection from "./components/FeaturesSection.vue";
import PricingSection from "./components/PricingSection.vue";
import FaqSection from "./components/FaqSection.vue";
import FooterSection from "./components/FooterSection.vue";
import ToastMessage from "./components/ToastMessage.vue";
import AuthModal from "./components/AuthModal.vue";
import { api } from "./api.js";
import { authModal, clearPaymentUrlParams, refreshAuth, refreshStats, results, showToast } from "./stores/app.js";

async function pollOrder(orderId, attempts = 0) {
  try {
    const order = await api(`/api/payment/orders/${orderId}`);
    if (order.status === "paid") {
      clearPaymentUrlParams();
      showToast("支付成功，会员已经生效", 5000);
      await Promise.all([refreshAuth(), refreshStats()]);
      return;
    }
    if (order.status === "closed") {
      clearPaymentUrlParams();
      showToast("订单已关闭，没有扣款", 4500);
      return;
    }
    if (order.status === "refunded") {
      clearPaymentUrlParams();
      showToast("订单已退款", 4500);
      await Promise.all([refreshAuth(), refreshStats()]);
      return;
    }
  } catch (e) {
    if (e.status === 404 || e.status === 401) {
      clearPaymentUrlParams();
      return;
    }
    showToast(e.message);
  }
  if (attempts < 30) setTimeout(() => pollOrder(orderId, attempts + 1), 2000);
}

async function onAuthSuccess() {
  authModal.visible = false;
  clearPaymentUrlParams();
  await Promise.all([refreshAuth(), refreshStats()]);
}

onMounted(async () => {
  await Promise.all([refreshAuth(), refreshStats()]);
  const params = new URLSearchParams(window.location.search);
  const orderId = params.get("payment_order");
  if (orderId) pollOrder(orderId);
  if (params.get("payment_result") === "unknown") {
    showToast("暂时无法确认订单，请在会员套餐页查看状态", 5000);
  }
});
</script>

<template>
  <NavBar />
  <HeroSection />
  <main>
    <section class="results" v-show="results.length">
      <template v-for="r in results" :key="r.id">
        <PlaylistCard v-if="r.type === 'playlist'" :info="r.info" :url="r.url" />
        <VideoCard v-else :info="r.info" :url="r.url" />
      </template>
    </section>
    <FeaturesSection />
    <PricingSection />
    <FaqSection />
  </main>
  <FooterSection />
  <ToastMessage />
  <AuthModal
    :visible="authModal.visible"
    :mode="authModal.mode"
    @close="authModal.visible = false"
    @switch="authModal.mode = $event"
    @success="onAuthSuccess"
  />
</template>
