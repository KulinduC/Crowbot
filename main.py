import asyncio
import os
from dotenv import load_dotenv
from server.server_bot import CrowBot

async def main():
    load_dotenv()
    TOKEN = os.getenv("DISCORD_TOKEN")
    bot = CrowBot()
    await bot.start(TOKEN)

if __name__ == "__main__":
    asyncio.run(main())