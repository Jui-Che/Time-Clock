"""進入點：建立 bot、設定 intents、載入 cogs、連線資料庫、啟動。"""
import asyncio

import discord
from discord.ext import commands

import config
from db import Database

intents = discord.Intents.default()
intents.message_content = True  # 前綴指令需要（privileged intent）
intents.members = True          # 讀取成員（privileged intent）
intents.voice_states = True     # 語音狀態變化


class PunchBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=config.COMMAND_PREFIX,
            intents=intents,
            help_command=None,  # 使用自訂 !help
        )
        self.db = Database(config.DB_PATH)

    async def setup_hook(self):
        await self.db.connect()
        await self.load_extension("cogs.tracker")
        await self.load_extension("cogs.commands")

    async def close(self):
        await self.db.close()
        await super().close()


async def main():
    if not config.DISCORD_TOKEN:
        raise SystemExit("請先在 .env 設定 DISCORD_TOKEN（可複製 .env.example）。")
    bot = PunchBot()
    async with bot:
        await bot.start(config.DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
