"""
Discord Quest Control Bot  (real bot — deploy บน Railway ได้)
สั่งทำเควสผ่าน slash command คุมหลาย user-account ทีเดียว

ENV ที่ต้องตั้ง (Railway → Variables):
  DISCORD_BOT_TOKEN   token ของ bot (Developer Portal)
  USER_TOKENS         user-token หลายตัว คั่นด้วย comma
  OWNER_ID            Discord user id ของคุณ (คนเดียวที่สั่งบอทได้ + รับ DM)
  GUILD_ID            (optional) server id — ใส่แล้ว slash sync ทันที
  NOTIFY_CHANNEL_ID   (optional) channel แจ้งเตือน — ไม่ใส่ = DM OWNER
"""
from __future__ import annotations

import os
import asyncio
import logging
from datetime import datetime, timezone

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from quest_api import QuestAccount, Quest

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("questbot")

BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")
USER_TOKENS = [t.strip() for t in os.getenv("USER_TOKENS", "").split(",") if t.strip()]
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)
NOTIFY_CHANNEL_ID = int(os.getenv("NOTIFY_CHANNEL_ID", "0") or 0)
POLL_INTERVAL = 60

TYPE_EMOJI = {
    "WATCH_VIDEO": "📺", "WATCH_VIDEO_ON_MOBILE": "📱",
    "PLAY_ON_DESKTOP": "🖥️", "STREAM_ON_DESKTOP": "📡", "PLAY_ACTIVITY": "🎮",
}


class QuestBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.default())
        self.session: aiohttp.ClientSession | None = None
        self.accounts: list[QuestAccount] = []
        self.farm_tasks: dict[tuple[str, str], asyncio.Task] = {}
        self.notified: set[tuple[str, str]] = set()
        self.primed = False

    async def setup_hook(self):
        self.session = aiohttp.ClientSession()
        # login user-accounts
        for tok in USER_TOKENS:
            acc = QuestAccount(tok, self.session)
            if await acc.login():
                self.accounts.append(acc)
                log.info(f"✓ account {acc.username}")
            else:
                log.warning(f"⛔ token ใช้ไม่ได้ ({tok[:18]}...) — ข้าม")
        # slash sync
        if GUILD_ID:
            g = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=g)
            await self.tree.sync(guild=g)
        else:
            await self.tree.sync()
        self.watcher.start()

    async def close(self):
        if self.session:
            await self.session.close()
        await super().close()

    # ── notify ───────────────────────────────────────────────
    async def notify(self, embed: discord.Embed):
        try:
            if NOTIFY_CHANNEL_ID:
                ch = self.get_channel(NOTIFY_CHANNEL_ID) or await self.fetch_channel(NOTIFY_CHANNEL_ID)
                await ch.send(embed=embed)
            elif OWNER_ID:
                u = await self.fetch_user(OWNER_ID)
                await u.send(embed=embed)
        except Exception as e:
            log.error(f"notify failed: {e}")

    # ── background watcher: เฝ้า completion ทุก account ──────
    @tasks.loop(seconds=POLL_INTERVAL)
    async def watcher(self):
        for acc in self.accounts:
            try:
                for q in await acc.list_quests():
                    key = (acc.user_id, q.id)
                    if q.completed and key not in self.notified:
                        self.notified.add(key)
                        if self.primed:
                            await self._notify_complete(acc, q)
            except Exception as e:
                log.error(f"watch {acc.username}: {e}")
        self.primed = True

    @watcher.before_loop
    async def _before(self):
        await self.wait_until_ready()

    async def _notify_complete(self, acc: QuestAccount, q: Quest):
        e = discord.Embed(title="🎉 Quest Completed!", color=0x57F287,
                          timestamp=datetime.now(timezone.utc))
        e.add_field(name="Account", value=acc.username, inline=True)
        e.add_field(name="Quest", value=f"{TYPE_EMOJI.get(q.task_type,'')} {q.name}", inline=True)
        await self.notify(e)
        log.info(f"✅ {acc.username}: {q.name} completed")


bot = QuestBot()


def is_owner(interaction: discord.Interaction) -> bool:
    return OWNER_ID == 0 or interaction.user.id == OWNER_ID


def pick(account: str | None) -> list[QuestAccount]:
    if not account or account.lower() == "all":
        return bot.accounts
    return [a for a in bot.accounts if a.username.lower() == account.lower()]


# ── /accounts ────────────────────────────────────────────────
@bot.tree.command(description="ดู account ที่เชื่อมอยู่")
async def accounts(interaction: discord.Interaction):
    if not is_owner(interaction):
        return await interaction.response.send_message("ไม่มีสิทธิ์", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    lines = []
    for a in bot.accounts:
        qs = await a.list_quests()
        active = [q for q in qs if not q.completed]
        lines.append(f"• **{a.username}** — {len(active)} quest active")
    await interaction.followup.send("\n".join(lines) or "ไม่มี account", ephemeral=True)


# ── /quests ──────────────────────────────────────────────────
@bot.tree.command(description="ดู quest ทั้งหมด (active)")
@app_commands.describe(account="ชื่อ account หรือเว้นว่าง = ทั้งหมด")
async def quests(interaction: discord.Interaction, account: str | None = None):
    if not is_owner(interaction):
        return await interaction.response.send_message("ไม่มีสิทธิ์", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    accs = pick(account)
    if not accs:
        return await interaction.followup.send("ไม่เจอ account นั้น", ephemeral=True)
    e = discord.Embed(title="🎯 Active Quests", color=0x5865F2)
    for a in accs:
        qs = [q for q in await a.list_quests() if not q.completed]
        if not qs:
            continue
        val = "\n".join(
            f"{TYPE_EMOJI.get(q.task_type,'')} **{q.name}** "
            f"{q.pct()}% ({q.progress}/{q.target}s)"
            f"{' ✓enrolled' if q.enrolled else ''}"
            f"{' 💚video' if q.headless_farmable else ''}"
            for q in qs[:15])
        e.add_field(name=a.username, value=val or "—", inline=False)
    await interaction.followup.send(embed=e, ephemeral=True)


# ── /enroll ──────────────────────────────────────────────────
@bot.tree.command(description="สมัคร quest ทั้งหมด (auto-enroll)")
@app_commands.describe(account="ชื่อ account หรือเว้นว่าง = ทั้งหมด")
async def enroll(interaction: discord.Interaction, account: str | None = None):
    if not is_owner(interaction):
        return await interaction.response.send_message("ไม่มีสิทธิ์", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    n = 0
    for a in pick(account):
        for q in await a.list_quests():
            if not q.enrolled and not q.completed:
                try:
                    await a.enroll(q.id)
                    n += 1
                except Exception as e:
                    log.warning(f"enroll {q.name}: {e}")
    await interaction.followup.send(f"📋 enrolled {n} quest(s)", ephemeral=True)


# ── /farm ────────────────────────────────────────────────────
@bot.tree.command(description="สั่งทำเควส: video=farm จบในตัว, desktop=enroll+เฝ้า")
@app_commands.describe(account="ชื่อ account หรือเว้นว่าง = ทั้งหมด")
async def farm(interaction: discord.Interaction, account: str | None = None):
    if not is_owner(interaction):
        return await interaction.response.send_message("ไม่มีสิทธิ์", ephemeral=True)
    await interaction.response.defer(ephemeral=True)
    started_video, desktop_pending = 0, 0
    for a in pick(account):
        for q in await a.list_quests():
            if q.completed:
                continue
            if not q.enrolled:
                try:
                    await a.enroll(q.id)
                except Exception:
                    continue
            key = (a.user_id, q.id)
            if q.headless_farmable:
                if key not in bot.farm_tasks:
                    bot.farm_tasks[key] = asyncio.create_task(_run_video(a, q))
                    started_video += 1
            else:
                desktop_pending += 1  # PLAY_ON_DESKTOP — ต้อง desktop script
    msg = (f"🚜 เริ่ม farm video {started_video} quest\n"
           f"🖥️ PLAY_ON_DESKTOP {desktop_pending} quest — enroll แล้ว "
           f"รัน desktop script ที่เครื่อง (cloud credit ไม่ได้) แล้วบอทจะ DM ตอนเสร็จ")
    await interaction.followup.send(msg, ephemeral=True)


async def _run_video(acc: QuestAccount, q: Quest):
    try:
        ok = await acc.farm_video(q)
        if ok:
            e = discord.Embed(title="🎉 Video Quest Completed!", color=0x57F287,
                              timestamp=datetime.now(timezone.utc))
            e.add_field(name="Account", value=acc.username, inline=True)
            e.add_field(name="Quest", value=q.name, inline=True)
            await bot.notify(e)
            bot.notified.add((acc.user_id, q.id))
    except Exception as e:
        log.error(f"farm_video {acc.username}/{q.name}: {e}")
    finally:
        bot.farm_tasks.pop((acc.user_id, q.id), None)


# ── /status ──────────────────────────────────────────────────
@bot.tree.command(description="ดูงาน farm ที่กำลังรัน")
async def status(interaction: discord.Interaction):
    if not is_owner(interaction):
        return await interaction.response.send_message("ไม่มีสิทธิ์", ephemeral=True)
    running = [k for k, t in bot.farm_tasks.items() if not t.done()]
    await interaction.response.send_message(
        f"⚙️ farm tasks กำลังรัน: {len(running)}\n"
        f"accounts: {len(bot.accounts)} | watcher: {'on' if bot.watcher.is_running() else 'off'}",
        ephemeral=True)


# ── /stop ────────────────────────────────────────────────────
@bot.tree.command(description="หยุดงาน farm ทั้งหมด")
async def stop(interaction: discord.Interaction):
    if not is_owner(interaction):
        return await interaction.response.send_message("ไม่มีสิทธิ์", ephemeral=True)
    n = 0
    for t in bot.farm_tasks.values():
        if not t.done():
            t.cancel(); n += 1
    bot.farm_tasks.clear()
    await interaction.response.send_message(f"🛑 หยุด {n} task", ephemeral=True)


@bot.event
async def on_ready():
    log.info(f"🟢 bot online: {bot.user} | {len(bot.accounts)} accounts")


if __name__ == "__main__":
    if not BOT_TOKEN:
        raise SystemExit("ต้องตั้ง DISCORD_BOT_TOKEN ก่อน")
    bot.run(BOT_TOKEN)
