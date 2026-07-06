"""`!` 前綴指令：追蹤設定、時間軸、區間統計、排行榜、選單、說明。"""
import discord
from discord.ext import commands

import reports
from timeutil import local_now, now_ts, parse_date


def _to_date(s: str):
    try:
        return parse_date(s)
    except ValueError:
        raise commands.BadArgument("日期格式錯誤")


class Commands(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ------------------------------------------------------------------
    # 功能 1：選擇要記錄的人（需管理員）
    # ------------------------------------------------------------------
    @commands.group(name="track", aliases=["t"], invoke_without_command=True)
    @commands.has_permissions(administrator=True)
    async def track(self, ctx):
        await ctx.send(embed=await reports.build_tracklist_embed(self.bot, ctx.guild))

    @track.command(name="add")
    @commands.has_permissions(administrator=True)
    async def track_add(self, ctx, member: discord.Member):
        await self.bot.db.add_tracked(ctx.guild.id, member.id)
        # 若此人此刻正在語音，立即開一筆 session
        if member.voice and member.voice.channel:
            await self.bot.db.close_open_sessions_for_user(ctx.guild.id, member.id, now_ts())
            await self.bot.db.open_session(
                ctx.guild.id, member.id, member.voice.channel.id, now_ts()
            )
        await ctx.send(f"✅ 已加入追蹤：{member.mention}")

    @track.command(name="remove", aliases=["rm"])
    @commands.has_permissions(administrator=True)
    async def track_remove(self, ctx, member: discord.Member):
        await self.bot.db.close_open_sessions_for_user(ctx.guild.id, member.id, now_ts())
        await self.bot.db.remove_tracked(ctx.guild.id, member.id)
        await ctx.send(f"🗑️ 已移除追蹤：{member.mention}")

    @track.command(name="list", aliases=["ls"])
    @commands.has_permissions(administrator=True)
    async def track_list(self, ctx):
        await ctx.send(embed=await reports.build_tracklist_embed(self.bot, ctx.guild))

    # ------------------------------------------------------------------
    # 功能 2：當日時間軸
    # ------------------------------------------------------------------
    @commands.command(name="timeline", aliases=["tl"])
    async def timeline(self, ctx, member: discord.Member, date: str = None):
        local_date = _to_date(date) if date else local_now().date()
        embed = await reports.build_timeline_embed(self.bot, ctx.guild, member, local_date)
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # 功能 3：區間統計
    # ------------------------------------------------------------------
    @commands.command(name="summary", aliases=["sum"])
    async def summary(self, ctx, member: discord.Member, start: str = None, end: str = None):
        today = local_now().date()
        start_date = _to_date(start) if start else today
        end_date = _to_date(end) if end else today
        embed = await reports.build_summary_embed(
            self.bot, ctx.guild, member, start_date, end_date
        )
        await ctx.send(embed=embed)

    @commands.command(name="leaderboard", aliases=["lb"])
    async def leaderboard(self, ctx, start: str = None, end: str = None):
        today = local_now().date()
        start_date = _to_date(start) if start else today
        end_date = _to_date(end) if end else today
        embed = await reports.build_leaderboard_embed(
            self.bot, ctx.guild, start_date, end_date
        )
        await ctx.send(embed=embed)

    # ------------------------------------------------------------------
    # 互動選單與說明
    # ------------------------------------------------------------------
    @commands.command(name="menu", aliases=["m"])
    async def menu(self, ctx):
        from cogs.ui import MainMenuView

        await ctx.send(embed=reports.build_menu_embed(), view=MainMenuView(self.bot))

    @commands.command(name="help", aliases=["h", "H"])
    async def help_cmd(self, ctx):
        await ctx.send(embed=reports.build_help_embed())

    # ------------------------------------------------------------------
    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("⛔ 你沒有權限使用這個指令（需要管理員）。")
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send("❓ 找不到這個成員，請用 @ 標註或正確名稱。")
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"⚠️ 缺少參數：`{error.param.name}`。輸入 `!help` 查看用法。")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("⚠️ 參數格式錯誤。日期請用 `YYYY-MM-DD`。")
        elif isinstance(error, commands.CommandNotFound):
            return
        else:
            await ctx.send("💥 發生未預期的錯誤。")
            raise error


async def setup(bot):
    await bot.add_cog(Commands(bot))
