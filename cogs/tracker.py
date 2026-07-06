"""核心：監聽語音狀態變化，累計每個追蹤者的語音停留時間。

事件轉換：
  無 → 有       進入語音，開新 session
  有 → 無       離開語音，關閉 session
  A  → B       換頻道，關舊開新
  A  → A       靜音 / 開麥 等，忽略
"""
import discord
from discord.ext import commands

from timeutil import now_ts


class Tracker(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_ready(self):
        # on_ready 可能因重連多次觸發，reconcile 只跑一次
        if getattr(self.bot, "_reconciled", False):
            return
        self.bot._reconciled = True
        await self.reconcile()
        print(f"[tracker] 已登入為 {self.bot.user}，語音紀錄已就緒。")

    # ------------------------------------------------------------------
    async def _start(self, guild_id: int, user_id: int, channel_id: int):
        ts = now_ts()
        # 保險：先關掉任何懸空的舊 session，再開新的
        await self.bot.db.close_open_sessions_for_user(guild_id, user_id, ts)
        await self.bot.db.open_session(guild_id, user_id, channel_id, ts)

    async def _stop(self, guild_id: int, user_id: int):
        await self.bot.db.close_open_sessions_for_user(guild_id, user_id, now_ts())

    # ------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return
        guild_id = member.guild.id
        if not await self.bot.db.is_tracked(guild_id, member.id):
            return

        before_ch = before.channel
        after_ch = after.channel

        if before_ch is None and after_ch is not None:
            await self._start(guild_id, member.id, after_ch.id)
        elif before_ch is not None and after_ch is None:
            await self._stop(guild_id, member.id)
        elif before_ch and after_ch and before_ch.id != after_ch.id:
            await self._stop(guild_id, member.id)
            await self._start(guild_id, member.id, after_ch.id)
        # 同頻道內狀態變化（靜音等）忽略

    # ------------------------------------------------------------------
    async def reconcile(self):
        """啟動時對帳：修正 bot 離線期間造成的懸空 session。

        - 追蹤者仍在語音且已有 open session → 保留（停機時間會被計入，屬近似值）
        - 追蹤者已離開語音但仍有 open session → 以現在時間關閉
        - 追蹤者在語音但沒有 open session（停機時進來的）→ 現在開一筆
        - 同一人有多筆 open session → 只留最新，其餘關閉
        """
        db = self.bot.db
        ts = now_ts()
        for guild in self.bot.guilds:
            # 目前實際在語音的人
            actual = {}  # user_id -> channel_id
            for channel in guild.voice_channels:
                for m in channel.members:
                    if not m.bot:
                        actual[m.id] = channel.id

            # 資料庫中的 open session
            open_map = {}  # user_id -> [rows]
            for s in await db.get_all_open_sessions(guild.id):
                open_map.setdefault(s["user_id"], []).append(s)

            for user_id, rows in open_map.items():
                if user_id not in actual:
                    # 停機期間離開了
                    await db.close_open_sessions_for_user(guild.id, user_id, ts)
                elif len(rows) > 1:
                    # 保留最新一筆，關掉多餘的
                    rows.sort(key=lambda r: r["join_at"], reverse=True)
                    for extra in rows[1:]:
                        await db.close_session(extra["id"], ts)

            # 在語音但沒有 open session 的追蹤者
            for user_id, channel_id in actual.items():
                if user_id not in open_map and await db.is_tracked(guild.id, user_id):
                    await db.open_session(guild.id, user_id, channel_id, ts)


async def setup(bot):
    await bot.add_cog(Tracker(bot))
