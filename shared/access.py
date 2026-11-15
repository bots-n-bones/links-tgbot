"""One allowlist and ownership policy for HTTP, Telegram and background tasks."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert

from db.models import User, Workspace
from shared.config import get_settings


def allowed_id(telegram_id: int) -> bool:
    settings = get_settings()
    return telegram_id in {*settings.allowed_user_id_list, settings.admin_user_id_int}


async def authorize(session, telegram_id: int, **profile) -> User | None:
    if not allowed_id(telegram_id):
        return None
    await session.execute(
        insert(User)
        .values(telegram_id=telegram_id, authorized_at=datetime.now(UTC))
        .on_conflict_do_nothing(index_elements=["telegram_id"])
    )
    user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    default_team = get_settings().default_workspace_id
    if default_team and user.workspace_id is None:
        if await session.get(Workspace, default_team) is None:
            raise RuntimeError("Configured default workspace does not exist")
        user.workspace_id = default_team
        user.role = "member"
        user.joined_at = datetime.now(UTC)
    for key in ("username", "full_name", "avatar_url"):
        if key in profile:
            setattr(user, key, profile[key])
    await session.commit()
    return user


@dataclass(frozen=True)
class Scope:
    user_id: int
    workspace_id: int | None = None

    def where(self, model):
        if self.workspace_id is not None:
            return model.workspace_id == self.workspace_id
        return and_(model.workspace_id.is_(None), model.owner_user_id == self.user_id)

    def values(self):
        return {"owner_user_id": self.user_id, "workspace_id": self.workspace_id}

    def owns(self, obj):
        return (
            obj.workspace_id == self.workspace_id
            if self.workspace_id is not None
            else obj.workspace_id is None and obj.owner_user_id == self.user_id
        )
