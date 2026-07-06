"""互動 UI：主選單、追蹤管理、時間軸翻頁、區間統計（含自訂 Modal）。

注意：這個模組不是 cog，不用 load_extension，由 commands.py 直接 import。
View 有 VIEW_TIMEOUT 秒閒置逾時；逾時後重新輸入 `!menu` 叫出即可。
"""
from datetime import timedelta

import discord

import reports
from config import VIEW_TIMEOUT
from timeutil import local_now, now_ts, parse_date


# ======================================================================
# 主選單
# ======================================================================
class MainMenuView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.bot = bot

    @discord.ui.button(label="追蹤名單", emoji="👥", style=discord.ButtonStyle.secondary)
    async def tracklist_btn(self, interaction: discord.Interaction, button):
        embed = await reports.build_tracklist_embed(self.bot, interaction.guild)
        await interaction.response.send_message(
            embed=embed, view=TrackManageView(self.bot), ephemeral=True
        )

    @discord.ui.button(label="當日時間軸", emoji="📅", style=discord.ButtonStyle.primary)
    async def timeline_btn(self, interaction: discord.Interaction, button):
        await interaction.response.send_message(
            "請選擇要查詢的成員：", view=TimelineView(self.bot), ephemeral=True
        )

    @discord.ui.button(label="區間統計", emoji="📈", style=discord.ButtonStyle.success)
    async def summary_btn(self, interaction: discord.Interaction, button):
        await interaction.response.send_message(
            "請選擇要查詢的成員：", view=SummaryView(self.bot), ephemeral=True
        )

    @discord.ui.button(label="排行榜", emoji="🏆", style=discord.ButtonStyle.secondary)
    async def leaderboard_btn(self, interaction: discord.Interaction, button):
        today = local_now().date()
        embed = await reports.build_leaderboard_embed(
            self.bot, interaction.guild, today - timedelta(days=6), today
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


# ======================================================================
# 追蹤管理（功能 1）— 僅管理員
# ======================================================================
class TrackManageView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.bot = bot

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("⛔ 需要管理員權限。", ephemeral=True)
            return False
        return True

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="點選成員切換追蹤（可多選）",
        min_values=1,
        max_values=25,
    )
    async def toggle_select(self, interaction: discord.Interaction, select):
        """同一個選單：已追蹤者→移除，未追蹤者→加入。"""
        ts = now_ts()
        added, removed = [], []
        for user in select.values:
            if await self.bot.db.is_tracked(interaction.guild.id, user.id):
                await self.bot.db.close_open_sessions_for_user(interaction.guild.id, user.id, ts)
                await self.bot.db.remove_tracked(interaction.guild.id, user.id)
                removed.append(user.display_name)
            else:
                await self.bot.db.add_tracked(interaction.guild.id, user.id)
                member = interaction.guild.get_member(user.id)
                if member and member.voice and member.voice.channel:
                    await self.bot.db.close_open_sessions_for_user(interaction.guild.id, user.id, ts)
                    await self.bot.db.open_session(
                        interaction.guild.id, user.id, member.voice.channel.id, ts
                    )
                added.append(user.display_name)

        parts = []
        if added:
            parts.append("➕ 加入：" + "、".join(added))
        if removed:
            parts.append("➖ 移除：" + "、".join(removed))
        content = "\n".join(parts) if parts else "沒有變更"

        embed = await reports.build_tracklist_embed(self.bot, interaction.guild)
        await interaction.response.edit_message(content=content, embed=embed, view=self)


# ======================================================================
# 時間軸（功能 2）— 選人 + 翻頁
# ======================================================================
class TimelineView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.bot = bot
        self.member = None
        self.date = local_now().date()

    async def _refresh(self, interaction: discord.Interaction):
        member = interaction.guild.get_member(self.member.id) or self.member
        embed = await reports.build_timeline_embed(self.bot, interaction.guild, member, self.date)
        await interaction.response.edit_message(content=None, embed=embed, view=self)

    async def _need_member(self, interaction) -> bool:
        if self.member is None:
            await interaction.response.send_message("請先選擇成員。", ephemeral=True)
            return True
        return False

    @discord.ui.select(
        cls=discord.ui.UserSelect, placeholder="選擇成員", min_values=1, max_values=1
    )
    async def pick(self, interaction: discord.Interaction, select):
        self.member = select.values[0]
        self.date = local_now().date()
        await self._refresh(interaction)

    @discord.ui.button(label="◀ 前一天", row=1, style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        self.date -= timedelta(days=1)
        await self._refresh(interaction)

    @discord.ui.button(label="今天", row=1, style=discord.ButtonStyle.primary)
    async def today(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        self.date = local_now().date()
        await self._refresh(interaction)

    @discord.ui.button(label="後一天 ▶", row=1, style=discord.ButtonStyle.secondary)
    async def nxt(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        self.date += timedelta(days=1)
        await self._refresh(interaction)


# ======================================================================
# 區間統計（功能 3）— 選人 + 快捷區間 + 自訂 Modal
# ======================================================================
class SummaryView(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=VIEW_TIMEOUT)
        self.bot = bot
        self.member = None

    async def _need_member(self, interaction) -> bool:
        if self.member is None:
            await interaction.response.send_message("請先選擇成員。", ephemeral=True)
            return True
        return False

    async def _show(self, interaction, start_date, end_date):
        member = interaction.guild.get_member(self.member.id) or self.member
        embed = await reports.build_summary_embed(
            self.bot, interaction.guild, member, start_date, end_date
        )
        await interaction.response.edit_message(content=None, embed=embed, view=self)

    @discord.ui.select(
        cls=discord.ui.UserSelect, placeholder="選擇成員", min_values=1, max_values=1
    )
    async def pick(self, interaction: discord.Interaction, select):
        self.member = select.values[0]
        await interaction.response.edit_message(
            content=f"已選擇 **{self.member.display_name}**，請選擇區間：", view=self
        )

    @discord.ui.button(label="本週", row=1, style=discord.ButtonStyle.primary)
    async def week(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        today = local_now().date()
        await self._show(interaction, today - timedelta(days=today.weekday()), today)

    @discord.ui.button(label="本月", row=1, style=discord.ButtonStyle.primary)
    async def month(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        today = local_now().date()
        await self._show(interaction, today.replace(day=1), today)

    @discord.ui.button(label="近 7 天", row=1, style=discord.ButtonStyle.primary)
    async def last7(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        today = local_now().date()
        await self._show(interaction, today - timedelta(days=6), today)

    @discord.ui.button(label="自訂區間", row=1, style=discord.ButtonStyle.secondary)
    async def custom(self, interaction: discord.Interaction, button):
        if await self._need_member(interaction):
            return
        await interaction.response.send_modal(CustomRangeModal(self.bot, self.member))


class CustomRangeModal(discord.ui.Modal, title="自訂區間"):
    start = discord.ui.TextInput(label="開始日期 (YYYY-MM-DD)", placeholder="2026-07-01")
    end = discord.ui.TextInput(label="結束日期 (YYYY-MM-DD)", placeholder="2026-07-06")

    def __init__(self, bot, member):
        super().__init__()
        self.bot = bot
        self.member = member

    async def on_submit(self, interaction: discord.Interaction):
        try:
            s = parse_date(str(self.start))
            e = parse_date(str(self.end))
        except ValueError:
            await interaction.response.send_message(
                "⚠️ 日期格式錯誤，請用 `YYYY-MM-DD`。", ephemeral=True
            )
            return
        member = interaction.guild.get_member(self.member.id) or self.member
        embed = await reports.build_summary_embed(self.bot, interaction.guild, member, s, e)
        await interaction.response.send_message(embed=embed, ephemeral=True)
