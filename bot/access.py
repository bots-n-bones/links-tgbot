from sqlalchemy import select

from db.models import User, Workspace
from db.session import get_sessionmaker
from shared.access import Scope, allowed_id, authorize

NO_ACCESS_TEXT = "Access denied. Ask an administrator to allow your Telegram ID."


async def resolve_scope(
    telegram_id: int, *, chat_id: int | None = None, is_group=False, for_read=False
):
    async with get_sessionmaker()() as s:
        if not is_group:
            user = await authorize(s, telegram_id)
            return Scope(user.id, user.workspace_id) if user else None
        # Unregistered chats must never fall back to a global/default workspace.
        workspaces = (await s.scalars(select(Workspace))).all()
        team = next((w for w in workspaces if any(c["chat_id"] == chat_id for c in w.chats)), None)
        if not team:
            return None
        if for_read:
            user = await authorize(s, telegram_id)
            return Scope(user.id, team.id) if user and user.workspace_id == team.id else None
        owner = await s.scalar(
            select(User).where(User.workspace_id == team.id, User.role == "owner")
        )
        return Scope(owner.id, team.id) if owner and allowed_id(owner.telegram_id) else None


async def is_whitelisted(telegram_id):
    return telegram_id is not None and await resolve_scope(telegram_id) is not None
