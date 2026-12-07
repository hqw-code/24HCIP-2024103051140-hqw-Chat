# -*- coding: utf-8 -*-
"""应用入口：分层单体架构。
请求 -> Flask 视图层 -> 实时服务层(Redis) / 持久服务层(MySQL) -> 归档线程
启动：python -m src.app   （需先执行 sql/schema.sql 建库建表，并配好 .env）
"""
from flask import Flask

from src.routes import api, views
from src.services import archiver

app = Flask(__name__)
app.register_blueprint(views.bp)
app.register_blueprint(api.bp)

archiver.start()  # 写后异步落库：独立后台线程批量归档

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
