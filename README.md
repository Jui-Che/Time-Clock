# Discord 語音打卡機器人

紀錄伺服器成員每天在**語音頻道**停留的時間，支援指令與互動式 UI。

## 功能

1. **選擇追蹤對象** — `!track add/remove/list`
2. **當日進出時間軸** — `!timeline @成員 [日期]`
3. **區間累計統計** — `!summary @成員 [起] [迄]`
4. 額外：**排行榜** `!leaderboard`、**互動選單** `!menu`、**說明** `!help`

時區固定 `Asia/Taipei`，日期格式 `YYYY-MM-DD`（迄日含當天）。

## 安裝

```bash
pip install -r requirements.txt
cp .env.example .env    # 填入 DISCORD_TOKEN
python bot.py
```

## Discord 開發者後台設定

在 [Discord Developer Portal](https://discord.com/developers/applications) → 你的 App → **Bot**，開啟以下 Privileged Gateway Intents：

- ✅ **SERVER MEMBERS INTENT**
- ✅ **MESSAGE CONTENT INTENT**（`!` 前綴指令需要）
- Presence 不需要（我們只追蹤語音）

邀請 bot 時勾選權限：`View Channels`、`Send Messages`、`Embed Links`、`Read Message History`。

## 指令一覽

| 功能 | 指令 | 別名 |
|------|------|------|
| 加入追蹤 | `!track add @成員` | `!t add` |
| 移除追蹤 | `!track remove @成員` | `!t rm` |
| 追蹤名單 | `!track list` | `!t ls` |
| 當日時間軸 | `!timeline @成員 [日期]` | `!tl` |
| 區間統計 | `!summary @成員 [起] [迄]` | `!sum` |
| 排行榜 | `!leaderboard [起] [迄]` | `!lb` |
| 互動選單 | `!menu` | `!m` |
| 說明 | `!help` | `!h` / `!H` |

`!track` 系列需要管理員權限。

## 架構

```
bot.py            進入點、intents、載入 cogs
config.py         token / 時區 / DB 路徑
timeutil.py       UTC 時間戳、時區轉換、時長格式化
db.py             SQLite（aiosqlite）連線與查詢
reports.py        把查詢結果組成 Embed（指令與 UI 共用）
cogs/tracker.py   監聽 voiceStateUpdate、啟動時對帳
cogs/commands.py  ! 前綴指令
cogs/ui.py        按鈕 / 下拉選單 / Modal
data/punch.db     SQLite 資料檔（自動建立）
```

## 設計備註

- 資料庫只存每段語音的 `join_at` / `leave_at`（UTC 秒），時間軸與區間統計都由此計算。
- **跨午夜**的段落在查詢時會切齊當日（時間軸中以 `＊` 標示）。
- bot 重啟時會 `reconcile`：比對目前實際在語音的人，修正離線期間的懸空紀錄（停機時間屬近似值）。
