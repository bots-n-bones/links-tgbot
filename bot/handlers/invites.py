"""Explain stale invite buttons from the previous application."""

from aiogram import F, Router

router = Router()


@router.callback_query(F.data.startswith("invite:"))
async def removed_invitation(callback):
    await callback.answer("Invitations are no longer supported. Contact the team owner.", show_alert=True)
