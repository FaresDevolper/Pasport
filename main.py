import discord
from discord.ext import commands

import config
from database import Database


class RavBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix=commands.when_mentioned, intents=intents, help_command=None)
        self.db = Database(config.MONGO_URI, config.MONGO_DB)

    async def setup_hook(self):
        await self.db.connect()
        await self.load_extension("cogs.passport")

    async def close(self):
        await self.db.close()
        await super().close()


if __name__ == "__main__":
    RavBot().run(config.TOKEN, root_logger=True)
