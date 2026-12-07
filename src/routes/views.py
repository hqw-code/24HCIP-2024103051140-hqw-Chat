# -*- coding: utf-8 -*-
"""视图层：页面渲染、Cookie 下发与读取、表单校验提示。
禁止事项：本层不得出现任何 Redis / MySQL 客户端调用，一切读写经由服务层（A1）。"""
import uuid

from flask import Blueprint, redirect, render_template, request

from ..services import persist, realtime

bp = Blueprint("views", __name__)


def _current_nickname():
    return realtime.token_owner(request.cookies.get("token"))


@bp.route("/")
def login_page():
    if _current_nickname():
        return redirect("/chat")
    return render_template("login.html", error=None)


@bp.route("/login", methods=["POST"])
def login():
    nickname = (request.form.get("nickname") or "").strip()
    # F1：昵称 1 至 32 位字符
    if not nickname or len(nickname) > 32:
        return render_template("login.html", error="昵称必须为 1~32 位字符")

    degraded = False
    # 第一道闸：Redis 集合原子占位（并发下仅一人成功）
    if not realtime.claim_nickname(nickname):
        return render_template("login.html", error="昵称已被占用，换一个试试")

    # 第二道闸：MySQL 唯一约束（唯一性的最终裁决）。不可用时降级放行并提示。
    try:
        persist.save_account(nickname)
        persist.write_audit(nickname, "login", request.remote_addr or "-")
    except Exception:
        degraded = True

    token = realtime.issue_token(nickname)
    realtime.online_join(nickname)
    resp = redirect("/chat")
    resp.set_cookie("token", token, httponly=True, samesite="Lax")
    if degraded:
        resp.set_cookie("degraded", "1", max_age=30, samesite="Lax")
    return resp


@bp.route("/chat")
def chat():
    nickname = _current_nickname()
    if not nickname:
        return redirect("/")
    return render_template(
        "chat.html", nickname=nickname,
        degraded=request.cookies.get("degraded") == "1",
        db_alive=persist.db_alive(),
    )


@bp.route("/logout", methods=["POST"])
def logout():
    token = request.cookies.get("token")
    nickname = realtime.token_owner(token)
    if nickname:
        realtime.online_leave(nickname)
        try:
            persist.write_audit(nickname, "logout", request.remote_addr or "-")
        except Exception:
            pass  # 审计失败不影响登出
    realtime.revoke_token(token or "")
    resp = redirect("/")
    resp.delete_cookie("token")
    resp.delete_cookie("degraded")
    return resp
