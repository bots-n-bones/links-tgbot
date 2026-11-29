async def test_collection_cannot_include_other_users_posts(client, other):
    post = (await client.post("/api/posts", json={"text": "Private collection item"})).json()
    body = {"title": "Set", "post_ids": [post["id"]]}
    assert (await other.post("/api/collections", json=body)).status_code == 404
    result = await client.post("/api/collections", json=body)
    assert result.status_code == 201
    assert (await other.get("/api/collections")).json() == []
    assert "Private collection item" in (await client.get("/collections")).text
    assert "Private collection item" not in (await other.get("/collections")).text
    assert (await client.get("/api/digest")).json() == []


async def test_collection_append_idempotent_and_exports(client, other):
    post = (await client.post("/api/posts", json={"text": "Export collection example"})).json()
    collection = (await client.post("/api/collections", json={"title": "Export set"})).json()
    path = f"/api/collections/{collection['id']}/posts/{post['id']}"
    for _ in range(2):
        assert (await client.post(path)).json()["post_ids"] == [post["id"]]
    assert (await other.post(path)).status_code == 404
    for kind in ["md", "csv"]:
        url = f"/collections/{collection['id']}/export/posts.{kind}"
        result = await client.get(url)
        assert result.status_code == 200 and "Export collection example" in result.text
        assert (await other.get(url)).status_code == 404


async def test_team_collection_shared_without_moving_personal_posts(client, other):
    private = (await client.post("/api/posts", json={"text": "Private stays private"})).json()
    await client.post("/api/workspace", json={"name": "Collection team"})
    await client.post("/api/workspace/members", json={"telegram_id": 1002})
    for c in (client, other):
        await c.post("/api/scope", json={"scope": "team"})
    shared = (await client.post("/api/posts", json={"text": "Shared collection material"})).json()
    collection = (
        await client.post(
            "/api/collections", json={"title": "Team kit", "post_ids": [shared["id"]]}
        )
    ).json()
    assert (await other.get("/api/collections")).json()[0]["id"] == collection["id"]
    export = await other.get(f"/collections/{collection['id']}/export/posts.md")
    assert (
        "Shared collection material" in export.text and "Private stays private" not in export.text
    )
    assert (
        await other.post(f"/api/collections/{collection['id']}/posts/{private['id']}")
    ).status_code == 404
