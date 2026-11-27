<script setup>
import { auth, logout, openAuth } from "../stores/app.js";
</script>

<template>
  <nav class="nav">
    <div class="nav-inner">
      <a class="brand" href="#top">
        <span class="brand-mark">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v10M7 10l5 5 5-5M5 19h14"/></svg>
        </span>
        <span class="brand-name">闪存视频</span>
      </a>
      <div class="nav-links">
        <a href="#top" class="active">下载视频</a>
        <a href="#platforms">支持平台</a>
        <a href="#features">功能亮点</a>
        <a href="#pricing">会员套餐</a>
        <a href="#faq">常见问题</a>
      </div>
      <div class="nav-account">
        <template v-if="auth.user">
          <a href="#pricing" class="member-link">{{ auth.user.username }}{{ auth.membership?.active ? `（${auth.membership.plan_name || '会员'}）` : '' }}</a>
          <button class="nav-logout" @click="logout">退出</button>
        </template>
        <button v-else class="btn btn-primary btn-sm nav-cta" @click="openAuth('login')">登录 / 注册</button>
      </div>
    </div>
  </nav>
</template>
