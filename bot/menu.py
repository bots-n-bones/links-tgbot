from bot.formatting import format_qa_reply_html
from bot.keyboards import main_menu_keyboard
from bot.search import search_reply
from bot.states import MenuState
from worker.rag import answer_question


async def handle_pending(message, state, scope):
    current = await state.get_state()
    if not current:
        return False
    await state.clear()
    text = (message.text or message.caption or "").strip()
    if not text:
        await message.answer("Enter your question or search query.")
        return True
    if current == MenuState.waiting_for_ask.state:
        result = await answer_question(text, scope=scope, user_id=scope.user_id)
        reply = format_qa_reply_html(result)
    else:
        reply = await search_reply(text, scope)
    await message.answer(reply, parse_mode="HTML", reply_markup=main_menu_keyboard())
    return True
