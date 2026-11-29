async def test_saved_views_removed(client):
    assert (await client.get("/api/saved-views")).status_code == 404
    assert (await client.post("/api/saved-views", json={"name": "Example", "path": "/posts"})).status_code == 404
