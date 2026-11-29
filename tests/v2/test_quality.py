async def test_quality_view_only_shows_current_database(client, other):
    response = await client.post("/api/posts", json={"text": "Quality unique source"})
    page = await client.get("/quality")
    assert page.status_code == 200
    assert "Quality unique source" in page.text and "No tags" in page.text
    assert "Quality unique source" not in (await other.get("/quality")).text
