from datetime import datetime, timedelta, timezone

from pymongo import AsyncMongoClient, ReturnDocument


VALID_DAYS = 5


def new_expiry():
    return datetime.now(timezone.utc) + timedelta(days=VALID_DAYS)


class Database:
    def __init__(self, uri: str, name: str):
        self.client = AsyncMongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=8000)
        self.passports = self.client[name]["passports"]

    async def connect(self):
        await self.client.admin.command("ping")
        await self.passports.create_index([("guild_id", 1), ("user_id", 1)], unique=True)

    async def get_or_create(self, guild_id: int, user_id: int, joined_at=None, start=False) -> dict:
        update = {"$setOnInsert": {"issued_at": datetime.now(timezone.utc), "stamped": False}}
        if joined_at:  # أقدم تاريخ انضمام يبقى حتى لو خرج ورجع
            update["$min"] = {"first_joined_at": joined_at}
        if start:  # العد يبدأ من أول استلام للجواز
            await self.passports.update_one(
                {"guild_id": guild_id, "user_id": user_id}, update, upsert=True)
            await self.passports.update_one(
                {"guild_id": guild_id, "user_id": user_id, "expires_at": None},
                {"$set": {"expires_at": new_expiry(), "expiry_notified": False}})
        return await self.passports.find_one_and_update(
            {"guild_id": guild_id, "user_id": user_id},
            update,
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )

    async def stamp(self, guild_id: int, user_id: int, owner_id: int, years: list[int]) -> dict | None:
        """ختم ذري: يرجع None إذا كان الجواز مختوما أو غير موجود."""
        return await self.passports.find_one_and_update(
            {"guild_id": guild_id, "user_id": user_id, "stamped": False},
            {"$set": {"stamped": True, "years": years, "stamped_by": owner_id,
                      "stamped_at": datetime.now(timezone.utc)}},
            return_document=ReturnDocument.AFTER,
        )

    async def set_job(self, guild_id: int, user_id: int, job: str | None):
        await self.passports.update_one(
            {"guild_id": guild_id, "user_id": user_id}, {"$set": {"job": job}})

    async def stamp_supporter(self, guild_id: int, user_id: int) -> dict | None:
        return await self.passports.find_one_and_update(
            {"guild_id": guild_id, "user_id": user_id, "supporter": {"$ne": True}},
            {"$set": {"supporter": True}}, return_document=ReturnDocument.AFTER)

    async def renew(self, guild_id: int, user_id: int) -> bool:
        result = await self.passports.update_one(
            {"guild_id": guild_id, "user_id": user_id},
            {"$set": {"expires_at": new_expiry(), "expiry_notified": False}})
        return result.matched_count > 0

    async def claim_expired(self) -> dict | None:
        return await self.passports.find_one_and_update(
            {"expires_at": {"$lte": datetime.now(timezone.utc)}, "expiry_notified": False},
            {"$set": {"expiry_notified": True}})

    async def add_event(self, guild_id: int, user_id: int, event: dict):
        await self.passports.update_one(
            {"guild_id": guild_id, "user_id": user_id}, {"$push": {"events": event}})

    async def close(self):
        await self.client.close()
