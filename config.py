"""設定：讀取 .env、時區、資料庫路徑等全域常數。"""
import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

# Discord Bot Token（放在 .env）
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

# 指令前綴
COMMAND_PREFIX = "!"

# 顯示用時區（資料庫一律存 UTC，顯示時轉這個時區）
TIMEZONE = ZoneInfo("Asia/Taipei")

# SQLite 檔案路徑
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "punch.db")

# 互動 UI（按鈕/選單）閒置逾時秒數
VIEW_TIMEOUT = 180
