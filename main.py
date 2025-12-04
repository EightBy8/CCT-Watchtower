# main.py

import os
import datetime
import aiohttp
import discord
from discord.ext import commands, tasks
from discord import app_commands
from dotenv import load_dotenv
from colorama import init, Fore
from zoneinfo import ZoneInfo
import asyncio

# Initialize colorama
init(autoreset=True)

# Load environment variables
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")  # Optional: for testing
if not TOKEN:
    raise ValueError(Fore.RED + "[ERROR] DISCORD_TOKEN is not set in the environment.")

# ---------------- Defaults ---------------- #
DEFAULT_CHANNEL_ID: int | None = 1408529701609144363
DEFAULT_PING_ROLE_ID: int | None = 1409636998200954990

# ---------------- Guild-Specific Config ---------------- #
# Stores channel_id and ping_role_id per guild
guild_configs: dict[int, dict[str, int | None]] = {}

# Eastern Timezone
EASTERN = ZoneInfo("America/New_York")

# ---------------- Logging ---------------- #
def log(message: str, level: str = "INFO") -> None:
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    colors = {
        "INFO": Fore.CYAN,
        "SUCCESS": Fore.GREEN,
        "WARNING": Fore.YELLOW,
        "ERROR": Fore.RED,
    }
    color = colors.get(level, "")
    print(color + f"[{timestamp}] [{level}] {message}")

# ---------------- Bot Setup ---------------- #
intents = discord.Intents.default()  # message content intent not required
bot = commands.Bot(command_prefix="?", intents=intents)
tree = bot.tree

# ---------------- Helper Functions ---------------- #
async def get_ctfs() -> list[dict]:
    """Fetch CTF events starting within the next 7 days."""
    url = "https://ctftime.org/api/v1/events/?limit=50"
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                log(f"Failed to fetch events: HTTP {resp.status}", "ERROR")
                return []
            data = await resp.json()

    now = datetime.datetime.now(datetime.timezone.utc)
    week_later = now + datetime.timedelta(days=7)
    upcoming = []
    for e in data:
        try:
            start_dt = datetime.datetime.fromisoformat(e["start"].replace("Z", "+00:00"))
            if now <= start_dt <= week_later:
                upcoming.append(e)
        except Exception as ex:
            log(f"Failed to parse event {e.get('title', 'Unknown')}: {ex}", "WARNING")
            continue
    return upcoming

def format_ctfs(events: list[dict]) -> str:
    """Format CTF events for Discord in Eastern Time without URL embed."""
    if not events:
        return "No CTFs found for the upcoming 7 days."

    lines = []
    for e in events:
        title = e.get("title", "Unknown Event")
        url = e.get("url", "")

        try:
            start_dt = datetime.datetime.fromisoformat(e["start"].replace("Z", "+00:00")).astimezone(EASTERN)
            finish_dt = datetime.datetime.fromisoformat(e["finish"].replace("Z", "+00:00")).astimezone(EASTERN)
            start_str = start_dt.strftime("%b %d %Y, %I:%M %p %Z")
            finish_str = finish_dt.strftime("%b %d %Y, %I:%M %p %Z")
        except Exception:
            start_str = e.get("start", "")[:16].replace("T", " ")
            finish_str = e.get("finish", "")[:16].replace("T", " ")

        lines.append(f"**{title}**\n📅 {start_str} → {finish_str}\n🔗 <{url}>\n")

    return "# Upcoming CTFs (next 7 days):\n" + "\n".join(lines)

async def post_ctfs_for_guild(guild_id: int):
    """Fetch and post CTFs to a specific guild's configured channel."""
    config = guild_configs.get(guild_id, {})
    channel_id = config.get("channel_id", DEFAULT_CHANNEL_ID)
    ping_role_id = config.get("ping_role_id", DEFAULT_PING_ROLE_ID)

    channel = bot.get_channel(channel_id) if channel_id else None
    if not channel:
        log(f"Warning: Channel {channel_id} not found in guild {guild_id}. Skipping.", "WARNING")
        return

    events = await get_ctfs()
    message = format_ctfs(events)

    role = channel.guild.get_role(ping_role_id) if ping_role_id else None
    if ping_role_id and not role:
        log(f"Warning: Role {ping_role_id} not found in guild {guild_id}", "WARNING")
    if role:
        message = f"{role.mention}\n" + message

    await channel.send(message)
    log(f"Posted {len(events)} events to #{channel.name} in guild {guild_id}", "SUCCESS")

# ---------------- Weekly Loop ---------------- #
async def wait_until_next_wednesday_noon():
    now = datetime.datetime.now(EASTERN)
    days_ahead = 2 - now.weekday()
    if days_ahead < 0 or (days_ahead == 0 and now.hour >= 12):
        days_ahead += 7

    next_wednesday = datetime.datetime(
        year=now.year,
        month=now.month,
        day=now.day,
        hour=12,
        minute=0,
        second=0,
        tzinfo=EASTERN
    ) + datetime.timedelta(days=days_ahead)
    delta = (next_wednesday - now).total_seconds()
    log(f"Waiting {delta/3600:.2f} hours until next Wednesday 12:00 PM ET", "INFO")
    await asyncio.sleep(delta)


async def weekly_task():
    """Single weekly loop posting per guild."""
    await wait_until_next_wednesday_noon()
    while True:
        for guild_id in guild_configs.keys():
            await post_ctfs_for_guild(guild_id)
        await asyncio.sleep(7 * 24 * 3600)  # 7 days

# ---------------- Bot Events ---------------- #
@bot.event
async def on_ready():
    if GUILD_ID:
        guild = discord.Object(id=int(GUILD_ID))
        await tree.sync(guild=guild)
        log(f"Synced commands to guild {GUILD_ID}", "SUCCESS")
    else:
        await tree.sync()
        log("Synced commands globally (may take up to 1 hour)", "SUCCESS")

    # Start single weekly loop
    asyncio.create_task(weekly_task())
    log(f"Bot {bot.user} is now running!", "SUCCESS")

# ---------------- Slash Commands ---------------- #
@tree.command(name="set_channel", description="Set the channel where weekly CTFs will be posted")
@app_commands.checks.has_permissions(administrator=True)
async def set_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    guild_id = interaction.guild_id
    if guild_id not in guild_configs:
        guild_configs[guild_id] = {}
    guild_configs[guild_id]["channel_id"] = channel.id
    await interaction.response.send_message(f"✅ Channel set to {channel.mention}")
    log(f"Guild {guild_id}: Posting channel set to #{channel.name} ({channel.id})", "INFO")

@tree.command(name="set_ping", description="Set the role to ping when CTFs are posted")
@app_commands.checks.has_permissions(administrator=True)
async def set_ping(interaction: discord.Interaction, role: discord.Role | None):
    guild_id = interaction.guild_id
    if guild_id not in guild_configs:
        guild_configs[guild_id] = {}
    if role:
        guild_configs[guild_id]["ping_role_id"] = role.id
        await interaction.response.send_message(f"✅ Ping role set to {role.mention}")
        log(f"Guild {guild_id}: Ping role set to {role.name} ({role.id})", "INFO")
    else:
        guild_configs[guild_id]["ping_role_id"] = None
        await interaction.response.send_message("✅ Ping role cleared. No one will be pinged.")
        log(f"Guild {guild_id}: Ping role cleared", "INFO")

@tree.command(name="fetch", description="Fetch CTFs happening in the next 7 days now")
@app_commands.checks.has_permissions(administrator=True)
async def fetch(interaction: discord.Interaction):
    guild_id = interaction.guild_id
    await interaction.response.send_message("⏳ Fetching CTFs...", ephemeral=True)
    await post_ctfs_for_guild(guild_id)

# ---------------- Run ---------------- #
def main():
    try:
        bot.run(TOKEN)
    except Exception as e:
        log(f"Failed to start bot: {e}", "ERROR")

if __name__ == "__main__":
    main()

