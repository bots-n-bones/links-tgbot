async def test_link_form_accepts_domain_and_rejects_invalid_without_saving(client):
    response = await client.post('/links/add', data={'url': 'example.com/article'})
    assert response.status_code == 200
    assert response.headers['hx-trigger'] == 'materialAdded'
    posts = (await client.get('/api/posts')).json()
    assert len(posts) == 1 and posts[0]['links'][0]['url'] == 'https://example.com/article'
    for url in ['', 'not a website', 'https://[broken', 'ftp://example.com', 'https://user:secret@example.com']:
        response = await client.post('/links/add', data={'url': url})
        assert response.status_code == 422
    assert len((await client.get('/api/posts')).json()) == 1


async def test_queue_failure_does_not_report_saved_link_as_failed(client, monkeypatch):
    from worker.tasks import process_post_task
    def unavailable(*args, **kwargs):
        raise ConnectionError('test broker unavailable')
    monkeypatch.setattr(process_post_task, 'apply_async', unavailable)
    response = await client.post('/links/add', data={'url': 'https://example.com/article'})
    assert response.status_code == 200 and 'Saved.' in response.text
    posts = (await client.get('/api/posts')).json()
    assert len(posts) == 1 and posts[0]['status'] == 'pending'
