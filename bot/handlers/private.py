import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext

from bot.access import NO_ACCESS_TEXT, resolve_scope
from bot.ingest import save_message
from bot.extractors import message_text, rich_message_data
from bot.keyboards import main_menu_keyboard
from bot.menu import handle_pending

router = Router(name="private")
router.message.filter(F.chat.type == "private")


@router.message()
async def handle_private_message(message, state: FSMContext):
    scope = await resolve_scope(message.from_user.id)
    if scope is None:
        await message.answer(NO_ACCESS_TEXT)
        return
    text = message_text(message).strip()
    if await handle_pending(message, state, scope):
        return
    if not text and not message.photo and not rich_message_data(message):
        await message.answer("Send text, a post, a photo or a link. /help — available features.")
        return
    try:
        post, is_new = await save_message(message, scope, require_links=True)
    except Exception:
        logging.getLogger(__name__).exception("Could not save Telegram message")
        await message.answer("Could not save this post. Please try sending it again.")
        return
    if post is None:
        await message.answer("Only posts containing links are saved. Send a URL or a post with a clickable link.")
        return
    await message.answer(
        (
            f"Post #{post.id} saved to the {'team' if scope.workspace_id else 'personal'} database. Processing has started."
            if is_new
            else f"Post #{post.id} is already saved."
        ),
        reply_markup=main_menu_keyboard(),
    )


@router.edited_message(F.chat.type == "private")
async def handle_edited_message(message):
    scope = await resolve_scope(message.from_user.id if message.from_user else 0)
    if scope is not None:
        await save_message(message, scope, edited=True, require_links=True)
