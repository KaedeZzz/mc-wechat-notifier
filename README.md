# MC 模组服玩家上线微信群通知器 (`mc-wechat-notifier`)

轻量、零第三方依赖（仅需 Python 3.8+ 标准库）的独立守护程序，实时监听 Minecraft Java 版（Fabric / Forge / NeoForge / Vanilla / Paper）的 `logs/latest.log`，每当有玩家上线时自动推送通知到**企业微信群机器人**（同时内置支持 PushPlus 一对多微信推送和通用 Webhook）。

## 特性

- **全面兼容 Java 模组服**：内置解析 Fabric、Forge、NeoForge、Vanilla、Paper 日志格式（支持改名记录、离线中文 ID、ANSI 彩色日志）。
- **防聊天伪造**：玩家在游戏聊天框输入 `Steve joined the game` 或 `/me joined the game` 不会误触发通知。
- **跨天日志轮转安全**：自动检测 `latest.log` 重命名轮转（inode 变更）、清空截断或重启重建，7×24 小时稳定运行不漏报。
- **准确统计在线人数**：启动时自动从当前 `latest.log` 恢复当前在线玩家名单（不重复补发历史通知），服务器开关服自动重置状态。
- **防刷屏与假人过滤**：支持配置掉线重连冷却时间（默认 30 秒），以及正则表达式忽略列表（如 Carpet Mod 假人 `bot_.*`）。
- **异步发送与自动重试**：后台队列发送 + 指数退避重试，网络抖动不会阻塞日志监听。

---

## 第一步：建群并获取企业微信群机器人 Webhook

1. 几个人一起下载/打开**企业微信**（免费注册一个个人/小团队企业即可，不需要营业执照认证）。
2. 在企业微信里建一个**内部群**，把一起玩 MC 的朋友拉进群。
3. 在群右上角点击 `...` → **群机器人** → **添加机器人** → **新创建一个机器人**（例如命名为 `MC 报信官`）。
4. 复制生成的 **Webhook 地址**，格式类似：
   ```text
   https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
   ```

> **提示**：如果有朋友不想装企业微信，也可以在 `config.json` 中启用 `pushplus` 渠道（微信关注公众号即可一对多收提醒），甚至可以**同时开启**两个渠道。

---

## 第二步：配置并测试

1. 生成配置文件：
   ```bash
   python3 -m mc_notifier --init-config config.json
   ```
2. 编辑 `config.json`，至少修改以下两项：
   - `log_path`：指向你的 MC 服务器 `logs/latest.log`（Windows 下路径写成双反斜杠或正斜杠，例如 `"D:/mc-server/logs/latest.log"`）。
   - `notifiers[0].webhook_url`：填入上一步复制的企业微信机器人 Webhook 地址。

3. 发送一条测试消息验证配置：
   ```bash
   python3 -m mc_notifier --config config.json --test
   ```
   也可以模拟玩家上线，提前看一眼群里收到的卡片样式：
   ```bash
   python3 -m mc_notifier --config config.json --simulate-join Steve
   ```

---

## 第三步：长期后台运行

### 方式 1：直接命令行运行（Linux / Windows 通用）
```bash
python3 -m mc_notifier --config config.json
```
Windows 用户也可以直接双击 `deploy/start.bat`。

### 方式 2：Linux systemd 开机自启（推荐）
1. 修改 `deploy/mc-wechat-notifier.service` 中的 `User` 和路径。
2. 安装并启动服务：
   ```bash
   sudo cp deploy/mc-wechat-notifier.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now mc-wechat-notifier
   sudo journalctl -u mc-wechat-notifier -f
   ```

### 方式 3：Docker Compose
修改 `docker-compose.yml` 中宿主机 MC `logs` 目录的挂载路径后启动：
```bash
docker compose up -d --build
```

---

## 常用配置说明 (`config.json`)

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `server_name` | `"我的 MC 模组服"` | 通知卡片里显示的服务器名称 |
| `log_path` | `.../logs/latest.log` | MC 服务端日志路径（也可用环境变量 `MC_LOG_PATH` 覆盖） |
| `notify_join` | `true` | 玩家上线时发送通知 |
| `notify_leave` | `false` | 玩家下线时是否也发送通知 |
| `notify_server_start` | `false` | 服务器启动完成时是否通知 |
| `notify_server_stop` | `false` | 服务器关闭时是否通知 |
| `join_cooldown_seconds` | `30` | 同一玩家短时间重连冷却（秒），`0` 为关闭 |
| `ignore_players` | `[]` | 忽略的玩家名正则列表，如 `["bot_.*", "CarpetBot"]` |
| `notifiers[].mention_all` | `false` | 企业微信设为 `true` 时将切换为文本模式并 `@所有人` |

---

## 运行单元测试

```bash
python3 -m unittest discover -s tests -v
```
