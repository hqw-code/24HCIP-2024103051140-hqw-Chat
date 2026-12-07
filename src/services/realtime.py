# -*- coding: utf-8 -*-
"""实时服务层：只碰 Redis，负责毫秒级判定，不落库、不做历史分页。

Redis key 一律使用统一前缀 chat:，登记如下（与 docs/架构与数据架构.md 对应）：
| key                       | 类型   | 用途           | 过期策略       | 能否重建              |
|---------------------------|--------|----------------|----------------|-----------------------|
| chat:nicknames            | Set    | 昵称原子去重   | 不过期         | 能，从账号表全量重建  |
| chat:token:{token}        | String | 登录态校验     | 1800 秒        | 不能，需重新登录      |
| chat:hot_messages         | List   | 最近消息热窗口 | 裁剪控长不过期 | 能，从消息表最近200条 |
| chat:archive_queue        | List   | 待归档消息队列 | 消费后删除     | 不能，属易失队列      |
| chat:online               | Set    | 在线成员       | 定时清理       | 不能，易失状态        |
| chat:active               | Hash   | 昵称->最近活跃 | 定时清理       | 不能，易失状态        |
| chat:flood:{nick}:{md5}   | String | 刷屏限制标记   | 120 秒         | 不需要                |
"""
import hashlib
import json
import time
import uuid

import redis

from .. import config

PREFIX = "chat:"

_pool = redis.ConnectionPool(
    host=config.REDIS["host"], port=config.REDIS["port"], db=config.REDIS["db"],
    decode_responses=True,
)
r = redis.Redis(connection_pool=_pool)


# ---------- 昵称占位（A2：判断加写入由 SADD 单条命令完成） ----------
def claim_nickname(nickname: str) -> bool:
    """SADD 返回 1 表示首次占用。Redis 是第一道闸，MySQL 唯一约束是最终裁决。"""
    return r.sadd(PREFIX + "nicknames", nickname) == 1


def release_nickname(nickname: str):
    r.srem(PREFIX + "nicknames", nickname)


# ---------- 会话令牌 ----------
def issue_token(nickname: str) -> str:
    token = uuid.uuid4().hex
    r.set(PREFIX + "token:" + token, nickname, ex=config.SESSION_TTL)
    return token


def token_owner(token: str):
    """校验令牌并续期（滑动过期，30 分钟无操作即失效）。"""
    if not token:
        return None
    owner = r.get(PREFIX + "token:" + token)
    if owner:
        r.expire(PREFIX + "token:" + token, config.SESSION_TTL)
    return owner


def revoke_token(token: str):
    r.delete(PREFIX + "token:" + token)


# ---------- 热消息窗口 ----------
def _entry(idem_key: str, nickname: str, content: str, ts: float) -> str:
    return json.dumps({
        "idem_key": idem_key, "nickname": nickname,
        "content": content, "created_at": ts,
    }, ensure_ascii=False)


def push_message(idem_key: str, nickname: str, content: str):
    """写入热窗口并控长（LTRIM 保留最近 200 条），同时推入归档队列（写后异步落库）。"""
    entry = _entry(idem_key, nickname, content, time.time())
    pipe = r.pipeline()
    pipe.rpush(PREFIX + "hot_messages", entry)
    pipe.ltrim(PREFIX + "hot_messages", -config.HOT_WINDOW, -1)
    pipe.rpush(PREFIX + "archive_queue", entry)
    pipe.execute()


def read_hot(n: int):
    """读最近 n 条，按时间正序返回；为空时返回 None 供调用方回源。"""
    items = r.lrange(PREFIX + "hot_messages", -n, -1)
    if not items:
        return None
    return [json.loads(x) for x in items]


def backfill_hot(rows):
    """回源：只允许灌最近 200 条，不得把全量历史写回内存。"""
    pipe = r.pipeline()
    pipe.delete(PREFIX + "hot_messages")
    for row in rows[-config.HOT_WINDOW:]:
        pipe.rpush(PREFIX + "hot_messages", _entry(
            row["idem_key"], row["nickname"], row["content"],
            row["created_at"].timestamp() if hasattr(row["created_at"], "timestamp") else float(row["created_at"]),
        ))
    pipe.execute()


# ---------- 刷屏限制（A2：SET NX EX 单条命令完成判定与写入） ----------
def flood_check(nickname: str, content: str):
    """返回 (是否放行, 剩余秒数)。"""
    key = PREFIX + "flood:{}:{}".format(nickname, hashlib.md5(content.encode("utf-8")).hexdigest())
    if r.set(key, "1", ex=config.FLOOD_TTL, nx=True):
        return True, 0
    ttl = r.ttl(key)
    return False, ttl if ttl > 0 else config.FLOOD_TTL


# ---------- 在线状态 ----------
def online_join(nickname: str):
    pipe = r.pipeline()
    pipe.sadd(PREFIX + "online", nickname)
    pipe.hset(PREFIX + "active", nickname, time.time())
    pipe.execute()


def online_heartbeat(nickname: str):
    r.hset(PREFIX + "active", nickname, time.time())


def online_leave(nickname: str):
    pipe = r.pipeline()
    pipe.srem(PREFIX + "online", nickname)
    pipe.hdel(PREFIX + "active", nickname)
    pipe.execute()


def online_users() -> list:
    """返回在线昵称列表，并顺带清理超时成员（懒清理，避免后台线程）。"""
    members = r.smembers(PREFIX + "online")
    if not members:
        return []
    active = r.hgetall(PREFIX + "active")
    now = time.time()
    alive = []
    pipe = r.pipeline()
    for nick in members:
        ts = float(active.get(nick, 0))
        if now - ts <= config.ONLINE_TIMEOUT:
            alive.append(nick)
        else:
            pipe.srem(PREFIX + "online", nick)
            pipe.hdel(PREFIX + "active", nick)
    pipe.execute()
    return sorted(alive)


# ---------- 归档队列（写后异步落库） ----------
def pop_archive_batch(max_n: int) -> list:
    batch = r.lrange(PREFIX + "archive_queue", 0, max_n - 1)
    if batch:
        r.ltrim(PREFIX + "archive_queue", len(batch), -1)
    return [json.loads(x) for x in batch]
