"""時間工具：UTC 時間戳、時區轉換、日期解析、時長格式化。

原則：資料庫一律存 Unix 秒（UTC）；只在「顯示」與「日界計算」時才用 Asia/Taipei。
"""
from datetime import datetime, timedelta, timezone

from config import TIMEZONE


def now_ts() -> int:
    """現在的 Unix 秒（UTC）。"""
    return int(datetime.now(timezone.utc).timestamp())


def local_now() -> datetime:
    """現在時間（Asia/Taipei）。"""
    return datetime.now(TIMEZONE)


def parse_date(s: str):
    """解析 'YYYY-MM-DD' 為 date，失敗則丟 ValueError。"""
    return datetime.strptime(s.strip(), "%Y-%m-%d").date()


def local_day_bounds(local_date):
    """給一個本地日期，回傳當天 [00:00, 隔日00:00) 的 UTC 時間戳 (start, end)。"""
    start_local = datetime(
        local_date.year, local_date.month, local_date.day, tzinfo=TIMEZONE
    )
    end_local = start_local + timedelta(days=1)
    return int(start_local.timestamp()), int(end_local.timestamp())


def ts_to_local_str(ts: int, fmt: str = "%H:%M") -> str:
    """UTC 時間戳轉本地時間字串。"""
    return datetime.fromtimestamp(ts, TIMEZONE).strftime(fmt)


def fmt_duration(seconds) -> str:
    """秒數格式化為中文時長，例如 '1 小時 28 分'。"""
    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    if h and m:
        return f"{h} 小時 {m} 分"
    if h:
        return f"{h} 小時"
    return f"{m} 分"
