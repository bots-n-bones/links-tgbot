"""Split plain Telegram messages by UTF-16 units without truncating content."""
def text_chunks(text, limit=3500):
    while text:
        units = 0
        end = 0
        for char in text:
            width = 2 if ord(char) > 0xFFFF else 1
            if units + width > limit:
                break
            units += width
            end += 1
        if end < len(text):
            boundary = text.rfind('\n', 0, end)
            if boundary > end // 2:
                end = boundary + 1
        yield text[:end]
        text = text[end:]
