"""呈現層：把查詢結果組成 discord.Embed。指令與互動 UI 共用這裡的函式。"""
from datetime import timedelta

import discord

from config import TIMEZONE
from timeutil import fmt_duration, local_day_bounds, now_ts, ts_to_local_str

TZ_NAME = TIMEZONE.key


def _session_seg(s, start_ts: int, end_ts: int, now: int) -> int:
    """一段 session 落在 [start_ts, end_ts) 內的有效秒數（未結束者以現在為準）。"""
    join = s["join_at"]
    leave = s["leave_at"] if s["leave_at"] is not None else now
    return max(0, min(leave, end_ts) - max(join, start_ts))


async def build_timeline_embed(bot, guild, member, local_date) -> discord.Embed:
    """功能 2：某人某天的進出時間軸。"""
    db = bot.db
    start_ts, end_ts = local_day_bounds(local_date)
    now = now_ts()
    sessions = await db.get_sessions_in_range(guild.id, member.id, start_ts, end_ts)

    lines = []
    total = 0
    for s in sessions:
        seg = _session_seg(s, start_ts, end_ts, now)
        total += seg
        ch = guild.get_channel(s["channel_id"])
        ch_name = ch.name if ch else f"頻道 {s['channel_id']}"

        join, leave = s["join_at"], s["leave_at"]
        join_disp = "00:00＊" if join < start_ts else ts_to_local_str(join)
        if leave is None:
            leave_disp = "24:00＊" if now >= end_ts else "仍在線"
        elif leave > end_ts:
            leave_disp = "24:00＊"
        else:
            leave_disp = ts_to_local_str(leave)

        lines.append(
            f"`{join_disp}` → `{leave_disp}`　**{ch_name}**（{fmt_duration(seg)}）"
        )

    embed = discord.Embed(
        title=f"📅 {member.display_name} 的時間軸",
        description=f"日期：{local_date.strftime('%Y-%m-%d')}（{TZ_NAME}）",
        color=0x5865F2,
    )
    embed.add_field(
        name="進出紀錄",
        value="\n".join(lines) if lines else "（當天沒有語音紀錄）",
        inline=False,
    )
    embed.add_field(name="當日總計", value=f"**{fmt_duration(total)}**", inline=False)
    if any("＊" in ln for ln in lines):
        embed.set_footer(text="＊ 表示跨越午夜，時間已切齊當日")
    return embed


async def build_summary_embed(bot, guild, member, start_date, end_date) -> discord.Embed:
    """功能 3：區間內每天 / 總計時間。"""
    if end_date < start_date:
        start_date, end_date = end_date, start_date

    db = bot.db
    range_start_ts, _ = local_day_bounds(start_date)
    _, range_end_ts = local_day_bounds(end_date)
    now = now_ts()
    sessions = await db.get_sessions_in_range(guild.id, member.id, range_start_ts, range_end_ts)

    lines = []
    grand = 0
    d = start_date
    while d <= end_date:
        ds, de = local_day_bounds(d)
        day_total = sum(_session_seg(s, ds, de, now) for s in sessions)
        grand += day_total
        if day_total > 0:
            lines.append(f"`{d.strftime('%m-%d')}`　{fmt_duration(day_total)}")
        d += timedelta(days=1)

    embed = discord.Embed(
        title=f"📈 {member.display_name} 的區間統計",
        description=f"{start_date} ~ {end_date}（{TZ_NAME}）",
        color=0x57F287,
    )
    embed.add_field(
        name="每日時間",
        value="\n".join(lines) if lines else "（區間內沒有語音紀錄）",
        inline=False,
    )
    embed.add_field(name="區間總計", value=f"**{fmt_duration(grand)}**", inline=False)
    return embed


async def build_leaderboard_embed(bot, guild, start_date, end_date) -> discord.Embed:
    """加分功能：區間內全體追蹤者的語音時間排行榜。"""
    if end_date < start_date:
        start_date, end_date = end_date, start_date

    db = bot.db
    range_start_ts, _ = local_day_bounds(start_date)
    _, range_end_ts = local_day_bounds(end_date)
    now = now_ts()

    totals = []
    for uid in await db.list_tracked(guild.id):
        sessions = await db.get_sessions_in_range(guild.id, uid, range_start_ts, range_end_ts)
        total = sum(_session_seg(s, range_start_ts, range_end_ts, now) for s in sessions)
        totals.append((uid, total))
    totals.sort(key=lambda x: x[1], reverse=True)

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    rank = 0
    for uid, total in totals:
        if total <= 0:
            continue
        member = guild.get_member(uid)
        name = member.display_name if member else f"使用者 {uid}"
        prefix = medals[rank] if rank < 3 else f"{rank + 1}."
        lines.append(f"{prefix} **{name}** — {fmt_duration(total)}")
        rank += 1

    embed = discord.Embed(
        title="🏆 語音時間排行榜",
        description=f"{start_date} ~ {end_date}（{TZ_NAME}）",
        color=0xFEE75C,
    )
    embed.add_field(
        name="排名",
        value="\n".join(lines) if lines else "（區間內沒有語音紀錄）",
        inline=False,
    )
    return embed


async def build_tracklist_embed(bot, guild) -> discord.Embed:
    """功能 1：目前追蹤名單。"""
    tracked = await bot.db.list_tracked(guild.id)
    lines = []
    for uid in tracked:
        member = guild.get_member(uid)
        lines.append(f"• {member.mention if member else f'使用者 {uid}'}")

    embed = discord.Embed(
        title="👥 追蹤名單",
        description="\n".join(lines) if lines else "（尚未設定任何追蹤對象）",
        color=0xEB459E,
    )
    embed.set_footer(text=f"共 {len(tracked)} 人")
    return embed


def build_menu_embed() -> discord.Embed:
    embed = discord.Embed(
        title="📊 語音打卡機器人",
        description="點選下方按鈕直接操作，或輸入 `!help` 查看指令。",
        color=0x5865F2,
    )
    return embed


def build_help_embed() -> discord.Embed:
    embed = discord.Embed(
        title="📖 指令說明",
        description="所有指令前綴為 `!`，日期格式 `YYYY-MM-DD`（時區 Asia/Taipei）。",
        color=0x5865F2,
    )
    embed.add_field(
        name="👥 追蹤設定（需管理員）",
        value=(
            "`!track add @成員`　別名 `!t add` — 加入追蹤\n"
            "`!track remove @成員`　別名 `!t rm` — 移除追蹤\n"
            "`!track list`　別名 `!t ls` — 追蹤名單"
        ),
        inline=False,
    )
    embed.add_field(
        name="📅 當日時間軸",
        value=(
            "`!timeline @成員 [日期]`　別名 `!tl`\n"
            "　例：`!tl @王小明 2026-07-06`（省略日期＝今天）"
        ),
        inline=False,
    )
    embed.add_field(
        name="📈 區間統計",
        value=(
            "`!summary @成員 [起] [迄]`　別名 `!sum`\n"
            "　例：`!sum @王小明 2026-07-01 2026-07-06`\n"
            "　省略：只給起日＝到今天；全省略＝今天。迄日含當天"
        ),
        inline=False,
    )
    embed.add_field(
        name="🏆 排行榜",
        value="`!leaderboard [起] [迄]`　別名 `!lb`",
        inline=False,
    )
    embed.add_field(
        name="🖱️ 互動選單",
        value="`!menu`　別名 `!m` — 用按鈕與下拉選單點選操作",
        inline=False,
    )
    return embed
