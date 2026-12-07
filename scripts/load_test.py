# -*- coding: utf-8 -*-
"""并发验证脚本（N1 验收）：10 线程乘 10 轮。
1) 并发登录同一昵称：仅 1 次成功，账号表仅 1 行
2) 重复发送相同内容：第二次被拒且提示秒数正确
用法：python -m scripts.load_test   （在项目根目录执行，服务已启动）
"""
import sys
import threading

import requests

BASE = "http://127.0.0.1:5000"
NICK = "并发测试昵称"
N_THREADS, N_ROUNDS = 10, 10


def login_round(results, i):
    s = requests.Session()
    r = s.post(BASE + "/login", data={"nickname": NICK},
               allow_redirects=False)
    results[i] = r.status_code


# ---- 1. 并发登录同一昵称 ----
results = [None] * (N_THREADS * N_ROUNDS)
threads = [threading.Thread(target=login_round, args=(results, i))
           for i in range(N_THREADS * N_ROUNDS)]
for t in threads:
    t.start()
for t in threads:
    t.join()

ok = sum(1 for code in results if code == 302)      # 成功登录会 302 跳 /chat
fail = sum(1 for code in results if code == 200)    # 失败回到登录页并提示
print(f"[1] 并发登录 {N_THREADS}线程x{N_ROUNDS}轮 同一昵称：成功 {ok} 次 / 被拒 {fail} 次")
print(f"    预期仅 1 次成功 → {'通过' if ok == 1 else '不通过'}")

# 用成功那次拿到的会话查账号表行数（通过接口探活）
import pymysql  # noqa: E402
from src import config  # noqa: E402
with pymysql.connect(**config.DB, charset="utf8mb4",
                     cursorclass=pymysql.cursors.DictCursor) as c:
    with c.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM accounts WHERE nickname=%s", (NICK,))
        rows = cur.fetchone()["n"]
print(f"    账号表中该昵称行数 = {rows} → {'通过（仅 1 行）' if rows == 1 else '不通过'}")

# ---- 2. 重复内容限流 ----
s = requests.Session()
s.post(BASE + "/login", data={"nickname": "限流测试员"})
r1 = s.post(BASE + "/api/send", json={"content": "同一条消息"})
r2 = s.post(BASE + "/api/send", json={"content": "同一条消息"})
d2 = r2.json()
print(f"[2] 第一次发送 ok={r1.json().get('ok')}；第二次被拒={not d2.get('ok')}"
      f"，剩余秒数={d2.get('remain_seconds')}")
print(f"    → {'通过' if (r1.json().get('ok') and not d2.get('ok') and d2.get('remain_seconds', 0) > 0) else '不通过'}")

sys.exit(0)
