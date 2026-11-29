from shared.telegram_markdown import render_telegram_markdown as render


def test_styles_and_nested_link():
    result = render('**Жирный** и *курсив*; [**ссылка**](https://example.com/a_(b))')
    assert '<b>Жирный</b>' in result
    assert '<i>курсив</i>' in result
    assert '<a href="https://example.com/a_(b)"><b>ссылка</b></a>' in result


def test_html_and_unsafe_urls_are_not_injected():
    result = render('<script>x</script>\n\n[x](javascript:alert%281%29)')
    assert '<script>' not in result
    assert '&lt;script&gt;' in result
    assert 'href="javascript:' not in result


def test_code_does_not_interpret_markdown_and_lists_have_no_html_list_tags():
    result = render('`**literal**`\n\n```python\nx < 3\n```\n\n1. one\n2. two')
    assert '<code>**literal**</code>' in result
    assert '<pre>x &lt; 3\n</pre>' in result
    assert '1. one\n2. two' in result
    assert '<ol>' not in result
