# -*- coding: utf-8 -*-
"""重建脚本（N4 可恢复性验收）：清空 Redis 热区后从 MySQL 重建，并对账输出差异。
用法：python -m scripts.rebuild_hot   （在项目根目录执行，.env 已配置）
"""
import sys

sys.path.insert(0, ".")

from src import config                     # noqa: E402
from src.services import persist, realtime  # noqa: E402

P = "chat:"

# 1. 清空可重建的 key（令牌与在线状态属易失状态，一并清掉强制重新登录）
realtime.r.delete(P + "nicknames", P + "hot_messages", P + "archive_queue",
                  P + "online", P + "active")
for k in realtime.r.keys(P + "token:*"):
    realtime.r.delete(k)
print("[1] 已清空 Redis 热区")

# 2. 昵称集合：从账号表全量重建
with persist.conn() as c:
    with c.cursor() as cur:
        cur.execute("SELECT nickname FROM accounts")
        nicknames = [row["nickname"] for row in cur.fetchall()]
if nicknames:
    realtime.r.sadd(P + "nicknames", *nicknames)
print(f"[2] 昵称集合重建：Redis {realtime.r.scard(P + 'nicknames')} / MySQL {len(nicknames)}")

# 3. 热消息窗口：从消息表最近 200 条重建
rows = persist.latest_from_db(config.HOT_WINDOW)
realtime.backfill_hot(rows)
print(f"[3] 热窗口重建：Redis {realtime.r.llen(P + 'hot_messages')} / MySQL 取回 {len(rows)}")

# 4. 对账：重建后的热窗口与 MySQL 最近 200 条逐条比对，差异必须为 0
hot = realtime.r.lrange(P + "hot_messages", 0, -1)
import json
hot_keys = [json.loads(x)["idem_key"] for x in hot]
db_keys = [row["idem_key"] for row in rows]
diff = set(hot_keys) ^ set(db_keys)
print(f"[4] 对账结果：差异 {len(diff)} 条 {'→ 通过（差异为 0）' if not diff else '→ 失败: ' + str(list(diff)[:5])}")
sys.exit(0 if not diff else 1)
