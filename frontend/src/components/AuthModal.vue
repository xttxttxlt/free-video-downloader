<script setup>
import { computed, ref, watch } from "vue";
import SliderVerifyDialog from "./SliderVerifyDialog.vue";
import { api } from "../api.js";

const props = defineProps({ visible: Boolean, mode: String });
const emit = defineEmits(["close", "switch", "success"]);

const username = ref("");
const password = ref("");
const confirmPassword = ref("");
const loading = ref(false);
const error = ref("");
const sliderDialog = ref(null);

const isLogin = computed(() => props.mode !== "register");
const purpose = computed(() => isLogin.value ? "login" : "register");

watch(() => [props.visible, props.mode], ([visible]) => {
  if (visible) {
    username.value = "";
    password.value = "";
    confirmPassword.value = "";
    error.value = "";
  }
});

function submit() {
  error.value = "";
  if (!username.value.trim() || !password.value) {
    error.value = "先把账号和密码填好";
    return;
  }
  if (!isLogin.value && password.value !== confirmPassword.value) {
    error.value = "两次输入的密码不一样";
    return;
  }
  sliderDialog.value?.openDialog();
}

async function onSliderSuccess(proof) {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    await api(isLogin.value ? "/api/auth/login" : "/api/auth/register", {
      username: username.value.trim(),
      password: password.value,
      slider_id: proof.challenge_id,
      slider_x: proof.target_x,
      elapsed_ms: proof.elapsed_ms,
    });
    emit("success");
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div v-if="visible" class="modal-mask" @click.self="$emit('close')">
    <div class="auth-modal">
      <button class="modal-close" type="button" @click="$emit('close')">×</button>
      <h2>{{ isLogin ? "欢迎回来" : "创建账号" }}</h2>
      <p class="modal-sub">{{ isLogin ? "登录后即可购买会员" : "账号用于保存会员和订单" }}</p>
      <div class="auth-tabs">
        <button :class="{ on: isLogin }" @click="$emit('switch', 'login')">登录</button>
        <button :class="{ on: !isLogin }" @click="$emit('switch', 'register')">注册</button>
      </div>
      <form @submit.prevent="submit">
        <input v-model="username" class="auth-input" autocomplete="username" maxlength="20" placeholder="账号（3～20 位字母、数字或下划线）">
        <input v-model="password" class="auth-input" type="password" :autocomplete="isLogin ? 'current-password' : 'new-password'" maxlength="64" placeholder="密码（8～64 位）">
        <input v-if="!isLogin" v-model="confirmPassword" class="auth-input" type="password" autocomplete="new-password" maxlength="64" placeholder="确认密码（再输入一次）">
        <div v-if="error" class="auth-error">{{ error }}</div>
        <button class="btn btn-primary auth-submit" :disabled="loading" type="submit">
          {{ loading ? "请稍候…" : isLogin ? "登录" : "注册并登录" }}
        </button>
      </form>
    </div>
    <SliderVerifyDialog ref="sliderDialog" :purpose="purpose" @verified="onSliderSuccess" />
  </div>
</template>
