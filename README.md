# MC 玩家上线微信群通知器 (`mc-wechat-notifier`)

每当有玩家进入你的 Minecraft 服务器，自动往**企业微信群机器人**（也支持 PushPlus 一对多微信推送 / 通用 Webhook）发送上线提醒卡片，显示玩家名、北京时间、当前在线人数与在线名单。

本仓库提供**两种形态**，按你的服务器环境二选一即可：

| 形态 | 目录 | 适用场景 | 客户端需要装吗？ |
| --- | --- | --- | --- |
| **NeoForge 1.21.1 纯服务端 Mod（`.jar`）⭐** | `neoforge-1.21.1/` | **DatHost** 等游戏托管面板服 / 任意 NeoForge 1.21.1 服务器 | **不需要**（仅放进服务端 `/mods`） |
| **独立 Python 日志监听程序** | `mc_notifier/` | 自建 Linux/Windows 云服务器（支持 Fabric / Forge / NeoForge / Vanilla / Paper） | **不需要** |

---

## 一、NeoForge 1.21.1 纯服务端 Mod 安装教程（DatHost 推荐 ⭐）

**不需要敲任何 bash 命令，不需要额外买服务器，朋友们游戏客户端也不用装！**

### 第 1 步：建群并获取企业微信群机器人 Webhook
1. 和一起玩 MC 的朋友打开**企业微信**（免费创建小团队即可，无需认证），建一个**内部群**。
2. 点击群右上角 `...` → **群机器人** → **添加机器人** → **新创建一个机器人**。
3. 复制生成的 **Webhook 地址**，格式类似：
   ```text
   https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
   ```

### 第 2 步：下载 `.jar` 上传到 DatHost
1. 打开本仓库右侧的 **[Releases](https://github.com/KaedeZzz/mc-wechat-notifier/releases)**，下载最新的 `mc_wechat_notifier-neoforge-1.21.1-1.0.1.jar`。
2. 打开 DatHost 网页后台 → 进入你的 MC 服务器 → **File Manager** → 打开 `/mods` 文件夹，把 `.jar` 拖进去。
3. **启动或重启一次服务器**（首次启动会自动生成配置文件）。

### 第 3 步：填写 Webhook 地址并测试
1. 在 DatHost 网页后台的 **File Manager** 中打开 `/config/mc_wechat_notifier-common.toml`。
2. 修改 `serverName`（服务器名）和 `webhookUrl`（粘贴第 1 步复制的 Webhook 地址）并保存：
   ```toml
   [general]
   serverName = "我的 MC 模组服"
   timezone = "Asia/Shanghai"
   notifyJoin = true
   notifyLeave = false
   joinCooldownSeconds = 600

   [wecom]
   enabled = true
   webhookUrl = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=替换成你的KEY"
   msgType = "markdown"
   mentionAll = false
   ```
3. 保存后配置文件会自动热重载（也可以重启一次服务器确保生效）。
4. 打开 DatHost 网页的 **Console（控制台）** 输入测试命令：
   ```text
   wechatnotify test
   ```
   群里立刻收到「✅ MC 上线通知 Mod 配置成功」即大功告成！

### 内置管理员命令（DatHost 控制台或游戏内 OP 可用）
- `wechatnotify test` — 发送一条测试卡片到群里，实时返回成功或失败原因。
- `wechatnotify simulate Steve` — 模拟玩家 `Steve` 上线，预览群里的通知效果。
- `wechatnotify status` — 查看当前配置状态与在线玩家列表。

### Mod 特色功能
- **纯服务端生效**：不注册方块/物品/网络包，客户端完全不用安装。
- **自动过滤假人**：自动识别并忽略 NeoForge `FakePlayer`（如机械动力 Deployer、通用机械假人等），也支持配置 `ignorePlayers` 正则名单。
- **北京时间自动校准**：默认 `timezone = "Asia/Shanghai"`，即使 DatHost 节点在海外 UTC 时区，群里仍显示准确的北京时间。
- **零卡服**：所有网络请求在独立后台线程异步发送 + 指数退避重试，绝不影响服务器 TPS。
- **防刷屏冷却**：同一玩家 10 分钟（600 秒）内掉线重连不重复轰炸群聊。

### 自行编译 Mod（开发者）
```bash
cd neoforge-1.21.1
gradle build
# 生成的 JAR 位于 neoforge-1.21.1/build/libs/
```

---

## 二、独立 Python 日志监听程序（自建 Linux/Windows 服务器适用）

如果你有自己的 Linux/Windows 服务器并想通过读取 `logs/latest.log` 监听任意版本的 MC 服务端（Fabric / Forge / NeoForge / Vanilla / Paper），可直接使用根目录下的 `mc_notifier/`（零第三方依赖，仅需 Python 3.8+）：

```bash
python3 -m mc_notifier --init-config config.json
# 编辑 config.json 中的 log_path 和 webhook_url
python3 -m mc_notifier --config config.json --test
python3 -m mc_notifier --config config.json
```

支持 Linux `systemd`（`deploy/mc-wechat-notifier.service`）、Windows 一键启动（`deploy/start.bat`）与 Docker Compose（`docker-compose.yml`）。
