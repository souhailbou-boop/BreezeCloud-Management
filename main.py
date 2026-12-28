import asyncio
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import aiohttp
import discord
from discord.ext import commands
from config import TOKEN
import storage
from cogs.tickets import TicketControlsView, CloseConfirmView, TicketDashboardView, _build_panel_view
from cogs.welcomer import GreetEditorView


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"ok")

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()

    def log_message(self, format, *args):
        return


def _start_health_server():
    port = int(os.getenv("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[health] Listening on 0.0.0.0:{port}")


class BreezeCloudBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        extensions = [
            "cogs.tickets",
            "cogs.welcomer",
            "cogs.autorole",
            "cogs.stealemoji",
            "cogs.sendcontainer",
            "cogs.sendproof",
            "cogs.reactionrole",
            "cogs.changefooter",
            "cogs.giveaways",
        ]
        for ext in extensions:
            await self.load_extension(ext)

        self.add_view(TicketControlsView())
        self.add_view(CloseConfirmView())
        self.add_view(GreetEditorView())

        for gid in storage.get_all_guild_ids():
            self.add_view(TicketDashboardView(self, gid))
            self.add_view(_build_panel_view(gid))

        try:
            await self.tree.sync()
            print("Slash commands synced and persistent views registered.")
        except Exception as exc:
            print(f"[warn] Slash command sync failed (continuing startup): {exc}")

    async def on_ready(self):
        print(f"Logged in as {self.user} (ID: {self.user.id})")
        from cogs.tickets import _refresh_live_panel
        from cogs.reactionrole import _sync_panel_message

        for gid in storage.get_all_guild_ids():
            try:
                await _refresh_live_panel(self, gid)
            except Exception:
                pass
            gdata = storage.get_guild(gid)
            entries = gdata.get("reactionroles", [])
            if entries and gdata.get("reactionrole_channel_id"):
                guild = self.get_guild(gid)
                ch = guild.get_channel(int(gdata["reactionrole_channel_id"])) if guild else None
                if isinstance(ch, discord.TextChannel):
                    try:
                        await _sync_panel_message(guild, entries, ch)
                    except Exception:
                        pass


async def _keepalive_loop():
    """Only runs if KEEP_ALIVE_URL is explicitly set. UptimeRobot handles pings otherwise."""
    url = os.getenv("KEEP_ALIVE_URL", "").strip()
    if not url:
        return
    interval = max(60, int(os.getenv("KEEP_ALIVE_INTERVAL", "240")))
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    print(f"[keepalive] GET {url} -> {resp.status}")
            except Exception as exc:
                print(f"[keepalive] ping failed: {exc}")
            await asyncio.sleep(interval)


async def main():
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN environment variable is not set.")
    _start_health_server()
    bot = BreezeCloudBot()
    keepalive_task = asyncio.create_task(_keepalive_loop())
    try:
        async with bot:
            await bot.start(TOKEN)
    finally:
        keepalive_task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
