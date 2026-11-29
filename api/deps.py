from fastapi import HTTPException, Request

from db.models import User
from db.session import get_sessionmaker
from shared.access import Scope, allowed_id, authorize
from shared.config import get_settings


def local_admin_login_enabled(request: Request) -> bool:
    settings = get_settings()
    return (
        settings.local_admin_auto_login
        and settings.env == "dev"
        and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
        and bool(settings.admin_user_id_int)
    )


async def get_current_user(request: Request):
    user_id = request.session.get("user_id")
    if user_id is None:
        if not local_admin_login_enabled(request):
            return None
        async with get_sessionmaker()() as session:
            user = await authorize(session, get_settings().admin_user_id_int)
            if user is None:
                return None
            if not (user.full_name or user.username):
                user.full_name = "Administrator"
                await session.commit()
        request.session["user_id"] = user.id
        request.session["scope"] = "team" if user.workspace_id else "personal"
        return user
    async with get_sessionmaker()() as s:
        user = await s.get(User, user_id)
    if not user or not allowed_id(user.telegram_id):
        return None
    async with get_sessionmaker()() as s:
        user = await authorize(s, user.telegram_id)
    return user


async def require_user(request: Request):
    user = await get_current_user(request)
    if user is None:
        raise HTTPException(401, "Not logged in or access denied")
    return user


async def get_scope(request: Request):
    user = await require_user(request)
    selected = request.query_params.get("scope") or request.session.get("scope", "team" if user.workspace_id else "personal")
    if selected not in {"personal", "team"}:
        raise HTTPException(422, "scope must be personal or team")
    if selected == "team" and user.workspace_id is None:
        raise HTTPException(403, "No team assigned")
    return Scope(user.id, user.workspace_id if selected == "team" else None)


async def get_current_workspace_id(request: Request):
    return (await get_scope(request)).workspace_id
