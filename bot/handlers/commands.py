from collections import Counter
from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from sqlalchemy import select

from bot.access import NO_ACCESS_TEXT, is_whitelisted, resolve_scope
from bot.formatting import format_qa_reply_html
from bot.keyboards import main_menu_keyboard
from bot.search import search_reply
from bot.states import MenuState
from db.models import Collection, User
from db.repository import list_posts, query_links
from db.session import get_sessionmaker
from worker.collections import format_digest_text, generate_daily_digest, generate_weekly_digest
from worker.rag import answer_question

router = Router(name="commands")
HELP_TEXT = (
    "BNB Links saves posts containing links. Direct messages use your personal database; "
    "connected groups use the team database.\n/ask — ask about saved materials\n/search — search\n"
    "/collections — list collections\n/collection_create Title — create a collection\n"
    "/collection_add COLLECTION_ID POST_ID — add a post\n/stats — statistics\n"
    "/daily_digest and /weekly_digest — digests\n/register_chat — connect a group (team owner)."
)
START_TEXT = (
    "Hi! I am BNB Links, your knowledge base.\n\n"
    "Send a link or a post containing a link. I will save it and prepare a summary and tags. "
    "Use Search to find materials, Ask to ask about your database, and Daily / Weekly Digest for curated articles.\n\n"
    "Direct messages use your personal database; connected groups use the team database. "
    "/help — commands; /cancel — cancel input."
)

async def message_scope(message):
    if not message.from_user or not await is_whitelisted(message.from_user.id):
        await message.answer(NO_ACCESS_TEXT)
        return None
    scope = await resolve_scope(
        message.from_user.id,
        chat_id=message.chat.id,
        is_group=message.chat.type != "private",
        for_read=True,
    )
    if scope is None:
        await message.answer("This group is not connected to a team.")
    return scope


@router.message(Command("start", "help"))
async def help_command(message, state: FSMContext):
    if await message_scope(message):
        await state.clear()
        await message.answer(
            START_TEXT if (message.text or "").split()[0].split("@")[0] == "/start" else HELP_TEXT,
            reply_markup=main_menu_keyboard(),
        )


@router.message(Command("cancel"))
async def cancel_command(message, state: FSMContext):
    if await message_scope(message):
        await state.clear()
        await message.answer("Input cancelled. Choose an action.", reply_markup=main_menu_keyboard())


@router.message(Command("invite"))
async def invite_removed(message):
    await message.answer(
        "Invitations are no longer supported. The owner adds a registered user "
        "by Telegram ID in Account."
    )


@router.message(Command("register_chat"))
async def register_chat(message):
    from fastapi import HTTPException

    from api.v2 import ChatIn
    from api.v2 import register_chat as register

    if not await is_whitelisted(message.from_user.id):
        await message.answer(NO_ACCESS_TEXT)
        return
    if message.chat.type == "private":
        await message.answer("Run this command inside a group.")
        return
    async with get_sessionmaker()() as s:
        user = await s.scalar(select(User).where(User.telegram_id == message.from_user.id))
    try:
        await register(ChatIn(chat_id=message.chat.id, title=message.chat.title), user)
        await message.answer("Group connected to the team.")
    except HTTPException as exc:
        await message.answer(str(exc.detail))


@router.message(Command("ask", "search"))
async def query_command(message, command: CommandObject, state: FSMContext):
    scope = await message_scope(message)
    if not scope:
        return
    await state.clear()
    if not command.args:
        await state.set_state(
            MenuState.waiting_for_ask if command.command == "ask" else MenuState.waiting_for_search
        )
        await message.answer("Enter your question." if command.command == "ask" else "Enter your search query.")
        return
    if command.command == "ask":
        result = await answer_question(command.args, scope=scope, user_id=scope.user_id)
        reply = format_qa_reply_html(result)
    else:
        reply = await search_reply(command.args, scope)
    await message.answer(reply, parse_mode="HTML", reply_markup=main_menu_keyboard())


async def menu_action(action, scope):
    if action == "stats":
        from shared.statistics import database_stats
        async with get_sessionmaker()() as s:
            stats = await database_stats(s, scope)
        database = "Team" if scope.workspace_id else "Personal"
        tags = Counter(stats['tags'])
        tag_text = "\n".join(f"- {tag}: {count}" for tag, count in tags.most_common(10)) or "No tags yet."
        channels = "\n".join(
            f"@{c['username']}: {c['posts']} posts, {c['links']} unique links; published in the last 7 days: {c['published_last_7_days']}"
            for c in stats['channels']
        ) or "No parsed channels yet."
        return (
            f"Database: {database}\nSaved posts: {stats['posts']}\nUnique links: {stats['links']}\n"
            f"Posts saved in the last 7 days: {stats['posts_saved_last_7_days']}\n\nTop saved-post tags:\n{tag_text}"
            f"\n\nParsed channels (separate from saved materials):\n{channels}"
            "\nRepeated parses of the same channel do not duplicate posts."
        )
    if action in {"daily_digest", "weekly_digest"}:
        theme = "weekly-digest" if action == "weekly_digest" else "daily-digest"
        async with get_sessionmaker()() as session:
            result = await session.scalar(
                select(Collection)
                .where(scope.where(Collection), Collection.theme == theme)
                .order_by(Collection.created_at.desc())
                .limit(1)
            )
        if result is None:
            result = await (
                generate_weekly_digest if action == "weekly_digest" else generate_daily_digest
            )(scope=scope)
        return (
            format_digest_text(result) if result else "No fresh articles with verified publication dates were found. Try again later or run the weekly digest."
        )
    return HELP_TEXT


@router.message(Command("daily_digest", "weekly_digest", "stats"))
async def summary_command(message, command: CommandObject):
    scope = await message_scope(message)
    if scope:
        from shared.text_chunks import text_chunks
        for chunk in text_chunks(await menu_action(command.command, scope)):
            await message.answer(chunk, reply_markup=main_menu_keyboard())


@router.callback_query(F.data.startswith("menu:"))
async def menu_callback(callback, state: FSMContext):
    # Identity comes from the human callback, never from the bot's message.
    if not await is_whitelisted(callback.from_user.id):
        await callback.answer(NO_ACCESS_TEXT, show_alert=True)
        return
    scope = await resolve_scope(
        callback.from_user.id,
        chat_id=callback.message.chat.id,
        is_group=callback.message.chat.type != "private",
        for_read=True,
    )
    if not scope:
        await callback.answer("Group not connected.", show_alert=True)
        return
    action = callback.data.split(":", 1)[1]
    await callback.answer()
    await state.clear()
    if action in {"ask", "search"}:
        await state.set_state(
            MenuState.waiting_for_ask if action == "ask" else MenuState.waiting_for_search
        )
        await callback.message.answer("Enter your question." if action == "ask" else "Enter your search query.")
    else:
        from shared.text_chunks import text_chunks
        for chunk in text_chunks(await menu_action(action, scope)):
            await callback.message.answer(chunk, reply_markup=main_menu_keyboard())


@router.message(Command("collections", "collection_create", "collection_add"))
async def collection_command(message, command: CommandObject):
    from fastapi import HTTPException
    from api.v2 import CollectionIn, collection_add_post, manual_collections, save_collection
    from shared.config import get_settings

    scope = await message_scope(message)
    if scope is None:
        return
    name = (message.text or "").split()[0].split("@")[0]
    try:
        if name == "/collection_create":
            title = (command.args or "").strip()
            if not title or len(title) > 200:
                await message.answer("Use /collection_create Title (up to 200 characters).")
                return
            item = await save_collection(CollectionIn(title=title), scope)
            await message.answer(
                f"Collection #{item['id']} created. Add a post: /collection_add {item['id']} POST_ID"
            )
        elif name == "/collection_add":
            parts = (command.args or "").split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                await message.answer("Use /collection_add COLLECTION_ID POST_ID")
                return
            await collection_add_post(int(parts[0]), int(parts[1]), scope)
            await message.answer("Post added to the collection.")
        else:
            items = await manual_collections(scope)
            base = get_settings().dashboard_url.rstrip("/")
            lines = [
                f"#{item['id']} — {item['title'][:160]} ({len(item['post_ids'])} posts)"
                for item in items[:15]
            ]
            await message.answer(
                ("\n".join(lines) or "No collections yet.")
                + f"\nOpen: {base}/collections\nCreate: /collection_create Title"
            )
    except HTTPException as error:
        await message.answer(
            "The collection or post is not available in this database."
            if error.status_code == 404
            else str(error.detail)
        )
