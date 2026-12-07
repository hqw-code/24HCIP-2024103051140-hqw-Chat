# -*- coding: utf-8 -*-
"""全局配置：从项目根目录的 .env 读取敏感信息，代码中不出现真实口令。"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_env():
    path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


_load_env()

DB = dict(
    host=os.environ.get("DB_HOST", "127.0.0.1"),
    port=int(os.environ.get("DB_PORT", "3306")),
    user=os.environ.get("DB_USER", "root"),
    password=os.environ.get("DB_PASSWORD", ""),
    database=os.environ.get("DB_NAME", "chatroom"),
)

REDIS = dict(
    host=os.environ.get("REDIS_HOST", "127.0.0.1"),
    port=int(os.environ.get("REDIS_PORT", "6379")),
    db=0,
)

# ---- 业务常量（与验收判据一一对应）----
HOT_WINDOW = 200        # F7：内存热窗口最多 200 条
SESSION_TTL = 1800      # F2：会话 30 分钟无操作过期
FLOOD_TTL = 120         # F4：同一昵称 120 秒内重复内容被拒
ONLINE_TIMEOUT = 600    # F5：10 分钟无活动视为离线
FIRST_SCREEN = 20       # F3：进入聊天室显示最近 20 条
PAGE_SIZE = 20          # F6：历史翻页每页 20 条
MAX_LEN = 500           # F4：单条消息不超过 500 字
