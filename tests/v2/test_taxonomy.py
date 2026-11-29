from unittest.mock import AsyncMock

import worker.posts as pipeline
from tests.v2.test_application import add
from worker.llm import FakeLLMClient
from worker.posts import process_post


async def test_post_manual_taxonomy_survives_processing(client, other):
    post = await add(client)
    path = f'/api/posts/{post["id"]}'
    response = await client.patch(
        path, json={"area": "AI", "tags": ["ai", "агенты", "гайд", "n8n", "automation", "ignored"]}
    )
    assert response.status_code == 200
    assert response.json()["tags"] == ["agents", "tutorial", "n8n", "automation"]
    await process_post(post["id"])
    result = (await client.get("/api/posts")).json()[0]
    assert result["area"] == "ai" and result["tags"] == response.json()["tags"]
    assert result["summary"] and set(result["manual_fields"]) == {"tags", "area"}
    assert (await other.patch(path, json={"tags": ["intrusion"]})).status_code == 404
    assert (await client.get("/api/posts?tag=агенты,гайд")).json()[0]["id"] == post["id"]
    assert (await client.get("/api/posts?tag=agents,mobile")).json() == []
    assert (await client.get("/api/posts?tag=agents,tutorial&area=design")).json() == []
    assert len((await client.get("/api/posts?tag=agents,tutorial&area=ai")).json()) == 1


async def test_link_manual_tags_survive_worker_and_scope_filter(client, other):
    post = await add(client)
    key = post["links"][0]["key"]
    path = f'/api/links/{post["id"]}/{key}'
    assert (
        await client.patch(path, json={"area": "Design", "tags": ["design", "онбординг", "mobile"]})
    ).status_code == 200
    await process_post(post["id"])
    link = (await client.get("/api/links")).json()["items"][0]
    assert link["area"] == "design" and link["tags"] == ["onboarding", "mobile"]
    assert (await client.get("/api/links?tag=онбординг,mobile")).json()["total"] == 1
    assert (await client.get("/api/links?tag=onboarding,tutorial")).json()["total"] == 0
    assert (await other.get("/api/links?tag=onboarding,mobile")).json()["total"] == 0


async def test_existing_vocabulary_is_scoped(client, other, monkeypatch):
    hidden = await add(other, "Private material")
    await other.patch(f'/api/posts/{hidden["id"]}', json={"tags": ["secret-other-team"]})
    owned = await add(client, "Personal material")
    await client.patch(f'/api/posts/{owned["id"]}', json={"tags": ["our-vocabulary"]})
    fresh = await add(client, "Classify me")
    llm = FakeLLMClient()
    llm.classify_post = AsyncMock(wraps=llm.classify_post)
    monkeypatch.setattr(pipeline, "get_llm_client", lambda: llm)
    await process_post(fresh["id"])
    vocabulary = llm.classify_post.call_args.kwargs["known_tags"]
    assert "our-vocabulary" in vocabulary and "secret-other-team" not in vocabulary


async def test_post_edit_form_and_filter_state(client):
    post = await add(client, "A tutorial about agents")
    result = await client.post(
        f'/ui/posts/{post["id"]}/taxonomy', data={"area": "ai", "tags": "ИИ, агенты, инструкция"}
    )
    assert result.status_code == 200 and "protected" in result.text
    detail = await client.get(f'/posts/{post["id"]}')
    assert detail.status_code == 200 and 'value="agents, tutorial"' in detail.text
    filtered = await client.get("/posts?area=ai&tag=agents,tutorial&q=агенты")
    assert filtered.status_code == 200 and "A tutorial about agents" in filtered.text
    assert 'value="agents,tutorial"' in filtered.text and "Match all selected tags" in filtered.text
    assert (await client.get("/posts?tag=agents,mobile")).text.count(
        'id="post-' + str(post["id"]) + '"'
    ) == 0


async def test_reprocessing_partial_link_keeps_manual_metadata(client, monkeypatch):
    post = await add(client)
    original_fetch = pipeline.fetch_page
    monkeypatch.setattr(
        pipeline, "fetch_page", AsyncMock(side_effect=RuntimeError("temporary failure"))
    )
    await process_post(post["id"])
    path = f'/api/links/{post["id"]}/{post["links"][0]["key"]}'
    await client.patch(
        path, json={"title": "My title", "area": "marketing", "tags": ["контент", "analytics"]}
    )
    monkeypatch.setattr(pipeline, "fetch_page", original_fetch)
    # Retry only the failed link; successful classification and manual data remain usable.
    await process_post(post["id"])
    link = (await client.get("/api/links")).json()["items"][0]
    assert link["status"] == "done" and link["title"] == "My title"
    assert link["area"] == "marketing" and link["tags"] == ["content", "analytics"]
