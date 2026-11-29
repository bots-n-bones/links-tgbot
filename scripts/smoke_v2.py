"""Real HTTP -> Redis -> Celery -> PostgreSQL smoke test, with offline providers."""

import asyncio
import json
import sys
from uuid import uuid4

import httpx


async def smoke(url):
    async with httpx.AsyncClient(base_url=url, timeout=30) as client:
        for _ in range(100):
            try:
                ready = await client.get("/health")
                if ready.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.2)
        else:
            raise AssertionError("API did not become ready")
        assert ready.json()["schema"] == "v2"
        assert (await client.post("/test/login", json={"telegram_id": 1001})).status_code == 200
        marker = uuid4().hex[:10]
        response = await client.post(
            "/api/posts",
            json={"text": f"Queue test {marker} https://example.com/articles/{marker}"},
        )
        assert response.status_code == 201, response.text
        post_id = response.json()["id"]

        async def poll(path, predicate):
            for _ in range(50):
                r = await client.get(path)
                assert r.status_code == 200, r.text
                data = r.json()
                if predicate(data):
                    return data
                await asyncio.sleep(0.2)
            raise AssertionError(f"Worker did not finish {path}")

        posts = await poll(
            "/api/posts",
            lambda rows: any(p["id"] == post_id and p["status"] == "done" for p in rows),
        )
        post = next(p for p in posts if p["id"] == post_id)
        assert post["links"][0]["status"] == "done"
        report = (
            await client.post(f"/api/links/{post_id}/{post['links'][0]['key']}/research")
        ).json()
        await poll(f"/api/research/{report['id']}", lambda r: r["status"] == "done")
        channel = await client.post(
            "/api/channels/parse", json={"channel_username": "testchannel", "post_limit": 3}
        )
        assert channel.status_code == 202, channel.text
        job = await poll(
            f"/api/channels/parse/{channel.json()['id']}/status",
            lambda r: r["status"] in {"done", "failed"},
        )
        assert job["status"] == "done" and job["voice_report_status"] == "done", job
        assert len(job["posts"]) == 3
        assert (
            await client.post("/api/ask", json={"question": "Queue test materials"})
        ).status_code == 200
        assert (await client.post("/api/digest/weekly")).status_code == 200
        print(
            json.dumps(
                {
                    "post_id": post_id,
                    "research_id": report["id"],
                    "job_id": job["id"],
                    "http_redis_celery_postgres": "passed",
                    "external_providers": "offline fakes",
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(smoke(sys.argv[1] if len(sys.argv) > 1 else "http://api:8000"))
