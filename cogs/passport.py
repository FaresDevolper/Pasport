import asyncio
import io
import logging
import re

import discord
from discord.ext import commands, tasks
from pymongo.errors import PyMongoError

import config
from renderer import COLORS, PassportData, render, to_png
from stamp import build_video

log = logging.getLogger("rav.passport")


KINDS = {"2026": ("2026", [2026]), "both": ("متواجد 2025-2026", [2025, 2026]),
         "vip": ("داعم", ["vip"])}
EVENT_COMMAND = re.compile(r"^ختم\s+(.+?)\s*<@!?(\d+)>$")
RENEW_COMMAND = re.compile(r"^تجديد\s+<@!?(\d+)>$")
EXPIRED_TEXT = "انتهت صلاحية جوازك، يرجى فتح تذكرة وتجديد الجواز (30 نقطة)"
JOB_COMMAND = re.compile(r"^وظيف[ةه]\s+<@!?(\d+)>\s*(.*)$", re.S)

ISSUE_COMMAND = re.compile(r"^جواز\s+<@!?(\d+)>$")


def is_expired(record: dict) -> bool:
    expires = record.get("expires_at")
    return bool(expires and expires <= discord.utils.utcnow())


def stamped_years(record: dict) -> list:
    if is_expired(record):  # الأختام محفوظة لكنها تختفي حتى التجديد
        return ["expired"]
    years = record.get("years", [2026]) if record["stamped"] else []
    return (["vip"] if record.get("supporter") else []) + years + record.get("events", [])[-3:]


def make_view(record: dict, user_id: int) -> discord.ui.View | None:
    if is_expired(record):
        return None
    view = discord.ui.View(timeout=None)
    for kind in KINDS:
        done = record.get("supporter") if kind == "vip" else record["stamped"]
        if not done:
            view.add_item(SealButton(kind, user_id))
    return view if view.children else None


async def read_asset(asset: discord.Asset | None) -> bytes | None:
    if asset is None:
        return None
    try:
        return await asset.read()
    except (discord.HTTPException, discord.NotFound):
        return None


async def collect(bot: commands.Bot, member: discord.Member, record: dict) -> PassportData:
    try:
        user = await bot.fetch_user(member.id)  # البنر لا يظهر إلا بالجلب المباشر
    except discord.HTTPException:
        user = member._user
    guild_tag = getattr(user, "primary_guild", None)
    tag = guild_tag.tag if guild_tag and guild_tag.identity_enabled else None
    avatar = member.display_avatar.replace(size=512, static_format="png")
    banner = user.banner.replace(size=1024, static_format="png") if user.banner else None
    avatar_bytes, banner_bytes = await asyncio.gather(read_asset(avatar), read_asset(banner))
    return PassportData(
        user_id=member.id, username=member.name, display_name=member.display_name,
        joined_at=record.get("first_joined_at") or member.joined_at, job=record.get("job"), expires_at=record.get("expires_at"), tag=tag, issued_at=record["issued_at"],
        avatar=avatar_bytes, banner=banner_bytes,
    )


class SealButton(discord.ui.DynamicItem[discord.ui.Button], template=r"rav:seal:(?P<kind>2026|both|vip):(?P<uid>\d+)"):
    """زر دائم يعمل حتى بعد إعادة تشغيل البوت."""

    def __init__(self, kind: str, user_id: int):
        super().__init__(discord.ui.Button(
            label=KINDS[kind][0], style=discord.ButtonStyle.secondary,
            custom_id=f"rav:seal:{kind}:{user_id}"))
        self.years = KINDS[kind][1]
        self.user_id = user_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["kind"], int(match["uid"]))

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        if guild is None or interaction.user.id != guild.owner_id:
            await interaction.response.send_message("الختم خاص بمالك السيرفر فقط", ephemeral=True)
            return
        await interaction.response.defer()
        db = interaction.client.db
        try:
            member = await guild.fetch_member(self.user_id)
            record = await db.get_or_create(guild.id, self.user_id, member.joined_at)
            if is_expired(record):
                await interaction.message.edit(view=None)
                await interaction.followup.send("الجواز منتهي، جدده أولا", ephemeral=True)
                return
            vip = self.years == ["vip"]
            if record.get("supporter") if vip else record["stamped"]:
                await interaction.message.edit(view=make_view(record, self.user_id))
                await interaction.followup.send("هذا الجواز مختوم مسبقا", ephemeral=True)
                return
            # نجهز المقطع قبل الحفظ حتى لا يحفظ ختم لم يظهر بسبب خطأ
            new = self.years
            future = dict(record)
            if vip:
                future["supporter"] = True
            else:
                future.update(stamped=True, years=self.years)
            marks = stamped_years(future)
            data = await collect(interaction.client, member, record)
            card = await asyncio.to_thread(render, data, [])
            indexes = [marks.index(m) for m in new]
            video = await asyncio.to_thread(build_video, card, marks, indexes)
            if vip:
                updated = await db.stamp_supporter(guild.id, self.user_id)
            else:
                updated = await db.stamp(guild.id, self.user_id, interaction.user.id, self.years)
            if not updated:
                await interaction.followup.send("هذا الجواز مختوم مسبقا", ephemeral=True)
                return
            final = await asyncio.to_thread(render, data, stamped_years(updated))
            await interaction.message.edit(
                attachments=[discord.File(to_png(final), "passport.png")],
                view=make_view(updated, self.user_id))
            await interaction.followup.send(file=discord.File(io.BytesIO(video), "stamp.mp4"))
        except discord.NotFound:
            await interaction.followup.send("العضو أو الرسالة غير موجودة", ephemeral=True)
        except PyMongoError:
            log.exception("database error")
            await interaction.followup.send("تعذر الاتصال بقاعدة البيانات، حاول لاحقا", ephemeral=True)
        except discord.HTTPException:
            log.exception("discord error")
            await interaction.followup.send("حدث خطأ من Discord، اكتب جوازي للتأكد من الحالة", ephemeral=True)


class Passport(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.cooldown = commands.CooldownMapping.from_cooldown(1, 10, commands.BucketType.member)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        job = JOB_COMMAND.match(message.content.strip())
        if job:
            await self.set_job(message, int(job[1]), job[2].strip()[:30])
            return
        issue = ISSUE_COMMAND.match(message.content.strip())
        event = EVENT_COMMAND.match(message.content.strip())
        if event:
            await self.event_stamp(message, event[1], int(event[2]))
            return
        renew = RENEW_COMMAND.match(message.content.strip())
        if renew:
            await self.renew(message, int(renew[1]))
            return
        if issue and message.author.id != message.guild.owner_id:
            await self.safe_send(message, "إصدار جواز لغيرك خاص بمالك السيرفر")
            return
        if not issue and message.content.strip() != config.TRIGGER:
            return
        if not issue and self.cooldown.get_bucket(message).update_rate_limit():
            return
        try:
            async with message.channel.typing():
                member = message.author
                if issue:
                    member = await message.guild.fetch_member(int(issue[1]))
                elif not isinstance(member, discord.Member):
                    member = await message.guild.fetch_member(member.id)
                record = await self.bot.db.get_or_create(message.guild.id, member.id, member.joined_at, start=True)
                data = await collect(self.bot, member, record)
                card = await asyncio.to_thread(render, data, stamped_years(record))
                kwargs = {"file": discord.File(to_png(card), "passport.png"), "mention_author": False}
                view = make_view(record, member.id)
                if view:
                    kwargs["view"] = view
                await message.reply(**kwargs)
        except PyMongoError:
            log.exception("database error")
            await self.safe_send(message, "تعذر الاتصال بقاعدة البيانات، حاول لاحقا")
        except discord.HTTPException:
            log.exception("discord error")
            await self.safe_send(message, "تعذر إرسال الجواز، تأكد من صلاحيات البوت")

    async def set_job(self, message: discord.Message, user_id: int, job: str):
        if message.author.id != message.guild.owner_id:
            await self.safe_send(message, "أمر الوظيفة خاص بمالك السيرفر فقط")
            return
        try:
            member = await message.guild.fetch_member(user_id)
            await self.bot.db.get_or_create(message.guild.id, user_id, member.joined_at)
            await self.bot.db.set_job(message.guild.id, user_id, job or None)
            await self.safe_send(message, "تم تحديث الوظيفة" if job else "تم حذف الوظيفة")
        except discord.HTTPException:
            await self.safe_send(message, "لم أستطع الوصول إلى العضو")
        except PyMongoError:
            log.exception("database error")
            await self.safe_send(message, "تعذر الاتصال بقاعدة البيانات، حاول لاحقا")

    async def renew(self, message: discord.Message, user_id: int):
        if message.author.id != message.guild.owner_id:
            await self.safe_send(message, "التجديد خاص بمالك السيرفر")
            return
        try:
            done = await self.bot.db.renew(message.guild.id, user_id)
            await self.safe_send(message, "تم تجديد الجواز 5 أيام" if done else "لا يوجد جواز لهذا العضو")
        except PyMongoError:
            log.exception("database error")
            await self.safe_send(message, "تعذر الاتصال بقاعدة البيانات، حاول لاحقا")

    async def cog_load(self):
        self.check_expired.start()

    async def cog_unload(self):
        self.check_expired.cancel()

    @tasks.loop(minutes=1)
    async def check_expired(self):
        try:
            while record := await self.bot.db.claim_expired():
                await self.notify(record)
        except PyMongoError:
            log.exception("database error")

    @check_expired.before_loop
    async def before_check(self):
        await self.bot.wait_until_ready()

    async def notify(self, record: dict):
        uid = record["user_id"]
        video = await self.expired_video(record)

        def files():
            return [discord.File(io.BytesIO(video), "expired.mp4")] if video else []

        try:
            user = await self.bot.fetch_user(uid)
            await user.send(EXPIRED_TEXT, files=files())
        except discord.HTTPException:
            log.warning("could not DM %s", uid)
        channel = self.bot.get_channel(config.NOTIFY_CHANNEL_ID)
        if channel and channel.guild.id == record["guild_id"]:
            try:
                await channel.send(f"<@{uid}> {EXPIRED_TEXT}", files=files())
            except discord.HTTPException:
                log.exception("notify channel error")

    async def expired_video(self, record: dict) -> bytes | None:
        try:
            guild = self.bot.get_guild(record["guild_id"])
            if guild is None:
                return None
            member = await guild.fetch_member(record["user_id"])
            data = await collect(self.bot, member, record)
            card = await asyncio.to_thread(render, data, [])
            return await asyncio.to_thread(build_video, card, ["expired"], [0])
        except Exception:  # لا يتوقف التنبيه إذا خرج العضو أو فشل الرسم
            log.warning("no expired video for %s", record["user_id"], exc_info=True)
            return None

    async def event_stamp(self, message: discord.Message, text: str, user_id: int):
        if message.author.id != message.guild.owner_id:
            await self.safe_send(message, "أمر الختم خاص بمالك السيرفر")
            return
        words = text.split()
        color = words.pop() if len(words) > 1 and words[-1] in COLORS else "سماوي"
        event = {"name": " ".join(words)[:20], "color": color}
        try:
            async with message.channel.typing():
                member = await message.guild.fetch_member(user_id)
                record = await self.bot.db.get_or_create(
                    message.guild.id, user_id, member.joined_at, start=True)
                if is_expired(record):
                    await self.safe_send(message, "الجواز منتهي، جدده أولا")
                    return
                future = dict(record, events=record.get("events", []) + [event])
                marks = stamped_years(future)
                data = await collect(self.bot, member, record)
                card = await asyncio.to_thread(render, data, [])
                video = await asyncio.to_thread(build_video, card, marks, [len(marks) - 1])
                await self.bot.db.add_event(message.guild.id, user_id, event)
                final = await asyncio.to_thread(render, data, marks)
                await message.reply(files=[discord.File(io.BytesIO(video), "stamp.mp4"),
                                           discord.File(to_png(final), "passport.png")],
                                    mention_author=False)
        except PyMongoError:
            log.exception("database error")
            await self.safe_send(message, "تعذر الاتصال بقاعدة البيانات، حاول لاحقا")
        except Exception:
            log.exception("event stamp error")
            await self.safe_send(message, "تعذر تنفيذ الختم")

    async def safe_send(self, message, text):
        try:
            await message.channel.send(text)
        except discord.HTTPException:
            pass


async def setup(bot: commands.Bot):
    bot.add_dynamic_items(SealButton)
    await bot.add_cog(Passport(bot))
