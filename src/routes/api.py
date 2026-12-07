# -*- coding: utf-8 -*-
"""JSON 接口层：发送与限流、热消息读取与回源、历史分页、在线状态、心跳。
本层同样只经由服务层读写存储（A1）。"""
import time
import uuid

from flask import Blueprint, jsonify, request

from .. import config
from ..services import persist, realtime

bp = Blueprint("api", __name__, url_prefix="/api")


def _current_nickname():
    return realtime.token_owner(request.cookies.get("token"))


@bp.route("/send", methods=["POST"])
def send():
    nickname = _current_nickname()
    if not nickname:
        return jsonify(ok=False, reason="未登录"), 401
    content = (request.json or {}).get("content", "").strip()
    if not content:
        return jsonify(ok=False, reason="消息不能为空")
    if len(content) > config.MAX_LEN:  # F4：单条不超过 500 字
        return jsonify(ok=False, reason="单条消息不能超过 500 字")

    # 限流判定在最前（毫秒级，走 Redis，不碰 MySQL）
    allowed, remain = realtime.flood_check(nickname, content)
    if not allowed:  # F4：120 秒内重复内容被拒并提示剩余秒数
        return jsonify(ok=False, reason="120 秒内不能重复发送相同内容",
                       remain_seconds=remain)

    idem_key = uuid.uuid4().hex
    realtime.push_message(idem_key, nickname, content)
    # 请求到此即返回成功：写后异步落库（Write-Behind），归档由后台线程完成
    return jsonify(ok=True, sent_at=time.time())


@bp.route("/latest")
def latest():
    """F3：进入聊天室显示最近 20 条。读走旁路缓存：先热窗口，为空才回源。"""
    if not _current_nickname():
        return jsonify(ok=False, reason="未登录"), 401
    entries = realtime.read_hot(config.FIRST_SCREEN)
    source = "redis"
    if entries is None:  # 缓存未命中：回源 MySQL，只回填最近 200 条
        try:
            rows = persist.latest_from_db(config.HOT_WINDOW)
            realtime.backfill_hot(rows)
            entries = realtime.read_hot(config.FIRST_SCREEN) or []
            source = "mysql"
        except Exception:
            return jsonify(ok=False, reason="热区为空且 MySQL 不可用，暂时无法展示历史",
                           degraded=True), 503
    return jsonify(ok=True, source=source, messages=entries)


@bp.route("/history")
def history():
    """F6：历史翻页只走 MySQL 冷区，每页 20 条，主键游标向前翻。
    历史量大会撑爆内存且耗时长，所以不允许走缓存。"""
    if not _current_nickname():
        return jsonify(ok=False, reason="未登录"), 401
    try:
        raw = request.args.get("before_id")
        before_id = int(raw) if raw else None
        rows = persist.history_before(before_id, config.PAGE_SIZE)
    except Exception:
        return jsonify(ok=False, reason="MySQL 不可用，历史查询暂不可用",
                       degraded=True), 503
    has_more = len(rows) == config.PAGE_SIZE
    return jsonify(ok=True, messages=rows, has_more=has_more,
                   oldest_id=rows[-1]["id"] if rows else None)


@bp.route("/online")
def online():
    """F5：在线人数与昵称列表。"""
    if not _current_nickname():
        return jsonify(ok=False, reason="未登录"), 401
    users = realtime.online_users()
    return jsonify(ok=True, count=len(users), users=users)


@bp.route("/heartbeat", methods=["POST"])
def heartbeat():
    """F5：10 分钟无活动视为离线；心跳同时续期会话令牌（F2 滑动过期）。"""
    nickname = _current_nickname()
    if not nickname:
        return jsonify(ok=False, reason="会话已过期，请重新登录"), 401
    realtime.online_heartbeat(nickname)
    return jsonify(ok=True)
