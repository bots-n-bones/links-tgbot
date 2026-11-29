"""Send ten visible formatting examples to the existing BNB Links group."""
import asyncio
import sys

from aiogram import Bot
from aiogram.types import LinkPreviewOptions
from sqlalchemy import select

from db.models import Post
from db.session import get_sessionmaker
from shared.config import get_settings
from shared.telegram_markdown import render_telegram_markdown

EXAMPLES = [
    ('01 · Скрытая ссылка', '[Открыть GitHub](https://github.com/zhuyansen/awesome-claude-video-skills)'),
    ('02 · Жирный', '**Жирный текст** и обычный текст рядом.'),
    ('03 · Курсив', '*Курсив звёздочками* и _курсив подчёркиваниями_.'),
    ('04 · Смешанные стили', '**Жирный с *курсивом внутри***. [**Жирная ссылка**](https://example.com)'),
    ('05 · Зачёркивание', '~~Старый вариант~~ → **Новый вариант**.'),
    ('06 · Код в строке', 'Команда: `print("<hello> & **world**")` — символы внутри кода не форматируются.'),
    ('07 · Блок кода', '```python\nif value < 10:\n    print("A & B")\n```'),
    ('08 · Цитата и заголовок', '## Заголовок\n\n> Цитата с **жирным** и *курсивом*.\n> Вторая строка цитаты.'),
    ('09 · Списки', '1. Первый пункт\n2. Второй пункт\n\n- Элемент **жирным**\n- Элемент со [ссылкой](https://example.com)'),
    ('10 · Спецсимволы и дополнительные стили', '🧪 Emoji, <текст>, A & B, a_b, 2 * 3. [URL со скобками](https://en.wikipedia.org/wiki/Function_(mathematics))'),
]


async def main():
    async with get_sessionmaker()() as session:
        posts = list((await session.scalars(select(Post).order_by(Post.id.desc()).limit(200))).all())
    source = next(p.source for p in posts if p.source.get('chat_title', '').lower() == 'bnb links')
    chat_id = int(source['chat_id'])
    async with Bot(get_settings().bot_token) as bot:
        chat = await bot.get_chat(chat_id)
        assert (chat.title or '').lower() == 'bnb links', 'Unexpected destination'
        print(f'Destination verified: {chat.title}', flush=True)
        if '--send' not in sys.argv:
            return
        for title, markdown in EXAMPLES:
            text = f'<b>Тест {title}</b>\n\n{render_telegram_markdown(markdown)}'
            if title.startswith('10'):
                text += '\n\n<u>Подчёркнутый текст</u> · <tg-spoiler>Спойлер: нажмите, чтобы раскрыть</tg-spoiler>'
            message = await bot.send_message(chat_id, text, parse_mode='HTML', link_preview_options=LinkPreviewOptions(is_disabled=True))
            print(f'{title}: message_id={message.message_id}; entities={sorted({str(e.type) for e in message.entities or []})}', flush=True)
            await asyncio.sleep(1.2)


if __name__ == '__main__':
    asyncio.run(main())
