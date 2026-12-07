# -*- coding: utf-8 -*-
"""持久服务层：只碰 MySQL，负责账号落库、消息归档、审计、历史分页。
不参与毫秒级限流判定（那是实时服务层的职责）。"""
import pymysql

from .. import config


def conn():
    return pymysql.connect(
        **config.DB, charset="utf8mb4", autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


def db_alive() -> bool:
    """故障分支探测：MySQL 不可用时视图层给出降级提示。"""
    try:
        with conn() as c:
            with c.cursor() as cur:
                cur.execute("SELECT 1")
            return True
    except Exception:
        return False


def save_account(nickname: str) -> bool:
    """账号落库。昵称唯一约束是唯一性的最终裁决，INSERT IGNORE 保证幂等。"""
    with conn() as c:
        with c.cursor() as cur:
            cur.execute(
                "INSERT IGNORE INTO accounts (nickname) VALUES (%s)", (nickname,))
            cur.execute(
                "UPDATE accounts SET last_login_at = NOW() WHERE nickname = %s",
                (nickname,))
            cur.execute("SELECT COUNT(*) AS n FROM accounts WHERE nickname=%s",
                        (nickname,))
            return cur.fetchone()["n"] == 1


def nickname_taken_in_db(nickname: str) -> bool:
    with conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT 1 FROM accounts WHERE nickname=%s", (nickname,))
            return cur.fetchone() is not None


def insert_message(idem_key: str, nickname: str, content: str) -> int:
    """归档写入。幂等键唯一索引兜底，重复归档自动丢弃。返回受影响行数。"""
    with conn() as c:
        with c.cursor() as cur:
            return cur.execute(
                "INSERT IGNORE INTO messages (idem_key, nickname, content) "
                "VALUES (%s, %s, %s)",
                (idem_key, nickname, content),
            )


def history_before(before_id=None, limit=None):
    """历史分页：按主键游标向后翻（时间索引 + 主键游标，翻页不重不漏）。"""
    limit = limit or config.PAGE_SIZE
    with conn() as c:
        with c.cursor() as cur:
            if before_id is None:
                cur.execute(
                    "SELECT id, nickname, content, created_at FROM messages "
                    "ORDER BY id DESC LIMIT %s", (limit,))
            else:
                cur.execute(
                    "SELECT id, nickname, content, created_at FROM messages "
                    "WHERE id < %s ORDER BY id DESC LIMIT %s",
                    (before_id, limit))
            return cur.fetchall()


def latest_from_db(n: int):
    with conn() as c:
        with c.cursor() as cur:
            cur.execute(
                "SELECT idem_key, nickname, content, created_at FROM messages "
                "ORDER BY id DESC LIMIT %s", (n,))
            return cur.fetchall()


def total_messages() -> int:
    with conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM messages")
            return cur.fetchone()["n"]


def write_audit(nickname: str, action: str, ip: str):
    with conn() as c:
        with c.cursor() as cur:
            cur.execute(
                "INSERT INTO audit (nickname, action, source_ip) "
                "VALUES (%s, %s, %s)", (nickname, action, ip))


def count_accounts() -> int:
    with conn() as c:
        with c.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM accounts")
            return cur.fetchone()["n"]
