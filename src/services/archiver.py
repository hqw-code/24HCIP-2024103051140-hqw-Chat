# -*- coding: utf-8 -*-
"""归档机制：把 Redis 归档队列里的新增消息批量、幂等地写入 MySQL。
- 不修改热窗口内容（只消费队列）
- 幂等：消息表 idem_key 唯一索引 + INSERT IGNORE，重复归档自动丢弃
- 落地时延目标 N3：发送到出现在 MySQL 不超过 3 秒（每秒一轮批量）
"""
import threading
import time

from . import persist, realtime

_batch = 200
_interval = 1.0

_stats = {"archived": 0, "duplicated": 0, "errors": 0}


def _loop():
    while True:
        try:
            batch = realtime.pop_archive_batch(_batch)
            if batch:
                for entry in batch:
                    affected = persist.insert_message(
                        entry["idem_key"], entry["nickname"], entry["content"])
                    if affected:
                        _stats["archived"] += 1
                    else:
                        _stats["duplicated"] += 1
        except Exception:
            _stats["errors"] += 1
            time.sleep(1)
        time.sleep(_interval)


def start():
    threading.Thread(target=_loop, daemon=True, name="archiver").start()


def stats() -> dict:
    return dict(_stats)
