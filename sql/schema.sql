-- ============================================================
-- 项目一 聊天室 MySQL 建库建表脚本（可直接执行）
-- 要求：InnoDB、utf8mb4；约束必须建立（字段可增不可少）
-- 执行：mysql -uroot -p < sql/schema.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS chatroom
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE chatroom;

-- 1. 账号表：昵称唯一约束是“唯一性的最终裁决”
CREATE TABLE IF NOT EXISTS accounts (
  id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  nickname      VARCHAR(32)  NOT NULL,
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login_at DATETIME     NULL,
  status        TINYINT      NOT NULL DEFAULT 1 COMMENT '1 正常 0 封禁',
  PRIMARY KEY (id),
  UNIQUE KEY uk_accounts_nickname (nickname)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. 消息表：幂等键唯一 + 时间索引 + 昵称加序号复合索引
CREATE TABLE IF NOT EXISTS messages (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  idem_key   CHAR(32)     NOT NULL COMMENT '幂等键，与 Redis 消息体共用同一值',
  nickname   VARCHAR(32)  NOT NULL COMMENT '冗余昵称，读历史不需要关联账号表',
  content    VARCHAR(500) NOT NULL,
  created_at DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uk_messages_idem (idem_key),
  KEY idx_messages_time (created_at),
  KEY idx_messages_nick_seq (nickname, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. 审计表：昵称加时间复合索引
CREATE TABLE IF NOT EXISTS audit (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  nickname   VARCHAR(32) NOT NULL,
  action     VARCHAR(10) NOT NULL COMMENT 'login / logout',
  source_ip  VARCHAR(45) NOT NULL DEFAULT '-',
  created_at DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_audit_nick_time (nickname, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
