CREATE DATABASE IF NOT EXISTS flashsave
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE flashsave;

CREATE TABLE IF NOT EXISTS auth_attempts (
  scope_key VARCHAR(128) NOT NULL,
  window_start DATETIME NOT NULL,
  failure_count INTEGER NOT NULL,
  blocked_until DATETIME NULL,
  PRIMARY KEY (scope_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS download_quota (
  principal_type VARCHAR(16) NOT NULL,
  principal_id VARCHAR(64) NOT NULL,
  quota_date DATE NOT NULL,
  used_count INTEGER NOT NULL,
  PRIMARY KEY (principal_type, principal_id, quota_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS payment_events (
  id BIGINT NOT NULL AUTO_INCREMENT,
  notify_id VARCHAR(160) NOT NULL,
  out_trade_no VARCHAR(64) NOT NULL,
  trade_no VARCHAR(64) NOT NULL,
  event_type VARCHAR(32) NOT NULL,
  trade_status VARCHAR(32) NOT NULL,
  amount_cents INTEGER NOT NULL,
  processed_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_payment_events_notify_id (notify_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS slider_challenges (
  id VARCHAR(36) NOT NULL,
  purpose VARCHAR(16) NOT NULL,
  target_x INTEGER NOT NULL,
  ip_hash VARCHAR(64) NOT NULL,
  expires_at DATETIME NOT NULL,
  consumed_at DATETIME NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER NOT NULL AUTO_INCREMENT,
  username VARCHAR(20) NOT NULL,
  username_key VARCHAR(20) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_users_username (username),
  UNIQUE KEY uq_users_username_key (username_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_sessions (
  token_hash VARCHAR(64) NOT NULL,
  user_id INTEGER NOT NULL,
  expires_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (token_hash),
  KEY idx_auth_sessions_user (user_id),
  CONSTRAINT fk_auth_sessions_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS orders (
  id VARCHAR(36) NOT NULL,
  out_trade_no VARCHAR(64) NOT NULL,
  user_id INTEGER NOT NULL,
  plan_id VARCHAR(16) NOT NULL,
  title VARCHAR(128) NOT NULL,
  amount_cents INTEGER NOT NULL,
  duration_days INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL,
  request_id VARCHAR(64) NOT NULL,
  pending_user_id INTEGER NULL,
  provider_trade_no VARCHAR(64) NULL,
  provider_status VARCHAR(32) NULL,
  payment_expires_at DATETIME NOT NULL,
  paid_at DATETIME NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_order_user_request (user_id, request_id),
  UNIQUE KEY uq_orders_out_trade_no (out_trade_no),
  UNIQUE KEY uq_orders_pending_user (pending_user_id),
  UNIQUE KEY uq_orders_provider_trade_no (provider_trade_no),
  KEY idx_order_user_status (user_id, status),
  CONSTRAINT fk_orders_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS membership_grants (
  id BIGINT NOT NULL AUTO_INCREMENT,
  order_id VARCHAR(36) NOT NULL,
  user_id INTEGER NOT NULL,
  starts_at DATETIME NOT NULL,
  ends_at DATETIME NOT NULL,
  duration_days INTEGER NOT NULL,
  revoked_at DATETIME NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_membership_grants_order (order_id),
  KEY idx_grant_user_active (user_id, revoked_at, ends_at),
  CONSTRAINT fk_membership_grants_order FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE RESTRICT,
  CONSTRAINT fk_membership_grants_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS refunds (
  id BIGINT NOT NULL AUTO_INCREMENT,
  order_id VARCHAR(36) NOT NULL,
  out_request_no VARCHAR(64) NOT NULL,
  amount_cents INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL,
  provider_refund_fee VARCHAR(32) NULL,
  requested_at DATETIME NOT NULL,
  confirmed_at DATETIME NULL,
  last_error TEXT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_refunds_out_request_no (out_request_no),
  CONSTRAINT fk_refunds_order FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
