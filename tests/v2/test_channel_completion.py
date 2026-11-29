from worker.channels_v2 import parse_job


async def test_collection_finishes_below_requested_limit_before_voice(client, monkeypatch):
    seen = []

    async def voice(job_id):
        data = (await client.get(f"/api/channels/parse/{job_id}/status")).json()
        seen.append(data)

    monkeypatch.setattr("worker.voice_dna.analyze_voice_dna", voice)
    response = await client.post(
        "/api/channels/parse",
        json={"channel_username": "kyloai", "post_limit": 1000, "voice_dna": True},
    )
    job_id = response.json()["id"]
    await parse_job(job_id)
    assert seen[0]["status"] == "done"
    assert seen[0]["progress_current"] == seen[0]["progress_total"] == 3
    assert seen[0]["progress_pct"] == 100
    assert seen[0]["voice_report_status"] == "analyzing"
    page = await client.get("/channels")
    assert "In progress…" not in page.text


async def test_empty_filtered_collection_is_done(client):
    response = await client.post(
        "/api/channels/parse",
        json={"channel_username": "kyloai", "post_limit": 1000, "only_links": True},
    )
    job_id = response.json()["id"]
    await parse_job(job_id)
    data = (await client.get(f"/api/channels/parse/{job_id}/status")).json()
    assert data["status"] == "done" and data["progress_pct"] == 100 and data["posts_count"] == 0
