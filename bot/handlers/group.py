import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext

from bot.access import resolve_scope
from bot.ingest import save_message
from bot.extractors import rich_message_data
from bot.menu import handle_pending

router = Router(name="group")
router.message.filter(F.chat.type.in_({"group", "supergroup"}))


@router.message()
async def handle_group_message(message, state: FSMContext):
    scope = await resolve_scope(
        message.from_user.id if message.from_user else 0, chat_id=message.chat.id, is_group=True
    )
    if scope is None:
        return
    if await state.get_state():
        readable = await resolve_scope(
            message.from_user.id, chat_id=message.chat.id, is_group=True, for_read=True
        )
        if readable:
            await handle_pending(message, state, readable)
        else:
            await state.clear()
            await message.answer("You do not have access to this team database.")
        return
    if message.text or message.caption or message.photo or rich_message_data(message):
        try:
            post, is_new = await save_message(message, scope, require_links=True)
        except Exception:
            logging.getLogger(__name__).exception("Could not save Telegram message")
            await message.answer("Could not save this post. Please try sending it again.")
            return
        if post is not None and is_new:
            await message.reply(
                f"Post #{post.id} saved to the team database. Processing has started.",
                allow_sending_without_reply=True,
            )


@router.edited_message(F.chat.type.in_({"group", "supergroup"}))
async def handle_edited_message(message):
    scope = await resolve_scope(
        message.from_user.id if message.from_user else 0, chat_id=message.chat.id, is_group=True
    )
    if scope is not None:
        await save_message(message, scope, edited=True, require_links=True)
