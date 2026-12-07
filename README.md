# 聊天室 Chat（项目一：用 Redis 开发一个聊天室网站）

| 项目信息 | 内容 |
|---|---|
| 班级 | 24级HCIP卓越大数据工程师本科1班 |
| 学号 | 2024103051140 |
| 姓名 | 何绮雯 |
| 项目名 | 聊天室 Chat |
| GitHub | hqw-code |
| 仓库地址 | https://github.com/hqw-code/24HCIP-2024103051140-hqw-Chat |

## 项目简介

50 人以内的内部聊天室：用户输入昵称即可进入，页面显示最近消息与在线人数；同一昵称短时间内不能重复发送相同内容；内存中的消息量可控（热窗口最多 200 条），更早的消息可翻查；Redis 清空后可用脚本一键重建。采用 **MySQL 8.0（权威持久层）+ Redis 5.0（实时缓存与状态层）** 双库协作。

## 采用的架构类型

**分层单体（Layered Monolith）+ 旁路缓存（Cache-Aside）+ 热冷分层存储（Hot-Cold Tiering）**

- 请求先到 Flask 视图层，实时状态交 Redis（内存级），持久事实交 MySQL（磁盘级）
- Redis 是可从 MySQL 重建的加速层，MySQL 是不可替代的持久层
- 读走旁路缓存（未命中回源并只回填最近 200 条）；写走写后异步落库（Write-Behind，归档线程批量幂等写入）

## 数据架构说明

详见 [docs/架构与数据架构.md](docs/架构与数据架构.md)，含架构图、六条数据流向、表与 key 清单、一致性策略。要点：

- MySQL 三张表：账号表（昵称唯一）、消息表（幂等键唯一 + 时间索引 + 昵称序号复合索引）、审计表（昵称时间复合索引）
- Redis 六类 key：昵称占用集合、会话令牌、热消息窗口、归档队列、在线集合、活跃时间映射、刷屏限制标记，统一前缀 `chat:`
- 幂等：幂等键在 Redis 消息体与 MySQL 唯一索引中共用同一值，重复归档自动丢弃

## 运行步骤

```bash
# 0. 启动 Redis：双击 D:\nosql\Redis-5.0.14.1\启动Redis.bat（或 redis-server redis.windows.conf）

# 1. 建库建表（MySQL 密码换成自己的）
mysql -uroot -p < sql/schema.sql

# 2. 配置环境：复制 .env.example 为 .env，填入你的 MySQL 密码
copy .env.example .env

# 3. 创建虚拟环境并装依赖
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# 4. 启动服务（在项目根目录）
python -m src.app
# 打开 http://127.0.0.1:5000

# 5. 验收脚本
python -m scripts.load_test    # N1 并发正确性 + F4 限流
python -m scripts.rebuild_hot  # N4 清空 Redis 重建 + 对账差异为 0
```

## Trae 使用说明

- 项目根目录 `D:\nosql\chatroom` 用 Trae 打开，所有编码、运行、调试在 Trae 内置终端完成
- 虚拟环境创建、依赖安装、服务启动、测试脚本均在 Trae 终端执行（命令见上）
- 版本管理用 Trae 的源代码管理面板完成暂存、提交与推送
- 过程证据：编辑与终端运行截图、源代码管理面板提交截图、GitHub 仓库页截图、AI 对话记录，存 `docs/evidence/`

## 验收对照表

| 编号 | 需求 | 实现位置 | 验收方式 |
|---|---|---|---|
| F1 | 昵称登录 1~32 位，重复拒绝 | views.login + realtime.claim_nickname（SADD 原子占位）+ accounts 唯一约束 | scripts.load_test 第 1 段 |
| F2 | 30 分钟无操作重新登录 | realtime.token_owner 滑动续期，SESSION_TTL=1800 | 删令牌后访问 /chat 跳回登录页 |
| F3 | 首屏最近 20 条 | api.latest（先热窗口，为空回源） | 造 30 条后检查首屏 |
| F4 | 500 字限制 + 120 秒重复拒 | api.send + realtime.flood_check（SET NX EX） | scripts.load_test 第 2 段 |
| F5 | 在线人数/列表/10 分钟超时 | realtime.online_* 懒清理 | 双窗口验证进出与超时 |
| F6 | 历史翻页每页 20 条 | api.history（主键游标，只走 MySQL） | 连续翻 3 页不重不漏 |
| F7 | 热窗口 ≤200 条 | realtime.push_message 的 LTRIM | 发 300 条后 LLEN ≤200 |
| N2 | P95 ≤100ms | 发送只写 Redis，不落盘 | 1000 条后压测对比 |
| N3 | 落地时延 ≤3s | archiver 每秒批量归档 | 对账查询时延 |
| N4 | 清空 Redis 可重建 | scripts/rebuild_hot.py | 对账差异为 0 |
