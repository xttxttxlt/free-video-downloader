<script setup>
import { ref } from "vue";
import { sliderVerify } from "vue3-slider-verify";
import { api } from "../api.js";

const props = defineProps({ purpose: String });
const emit = defineEmits(["verified", "close"]);

const visible = ref(false);
const verifyImage = ref("");
const challenge = ref(null);
const componentKey = ref(0);
const loadedAt = ref(0);
const error = ref("");

const IMAGE_BASE_PATH = "/images/verifyImages/";
const IMAGE_EXTENSION = ".jpeg";
const IMAGE_COUNT = 4;
const SLIDER_WIDTH = 480;
const SLIDER_HEIGHT = 270;

function generateVerifyImg() {
  const index = Math.floor(Math.random() * IMAGE_COUNT) + 1;
  return `${IMAGE_BASE_PATH}bg${index}${IMAGE_EXTENSION}`;
}

async function openDialog() {
  visible.value = true;
  error.value = "";
  challenge.value = null;
  componentKey.value += 1;
  verifyImage.value = generateVerifyImg();
  try {
    challenge.value = await api(`/api/auth/slider?purpose=${props.purpose}`);
    loadedAt.value = Date.now();
  } catch (e) {
    error.value = e.message;
  }
}

function closeDialog() {
  visible.value = false;
  emit("close");
}

function onSuccess() {
  if (!challenge.value) return;
  visible.value = false;
  emit("verified", {
    challenge_id: challenge.value.challenge_id,
    target_x: challenge.value.target_x,
    elapsed_ms: Date.now() - loadedAt.value,
  });
}

function onError(result) {
  error.value = result?.message || "验证失败，再试一次";
}

defineExpose({ openDialog, closeDialog });
</script>

<template>
  <div v-if="visible" class="modal-mask slider-modal-mask" @click.self="closeDialog">
    <div class="auth-modal slider-modal">
      <button class="modal-close" type="button" @click="closeDialog">×</button>
      <h2>请完成滑块验证</h2>
      <p class="modal-sub">验证通过后会自动{{ purpose === 'login' ? '登录' : '注册' }}</p>
      <div class="captcha-wrap">
        <slider-verify
          :key="componentKey"
          :width="SLIDER_WIDTH"
          :height="SLIDER_HEIGHT"
          :verifyPass="true"
          :img="verifyImage"
          @onSuccess="onSuccess"
          @onError="onError"
        />
      </div>
      <div v-if="error" class="auth-error">{{ error }}</div>
      <button class="btn btn-ghost auth-submit" type="button" @click="closeDialog">取消</button>
    </div>
  </div>
</template>
