from html.parser import HTMLParser

from worker.channels_v2 import parse_job


class HelpParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.triggers = []
        self.tooltips = []
        self.charts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "button" and "metric-help-trigger" in attrs.get("class", ""):
            self.triggers.append(attrs)
        if attrs.get("role") == "tooltip":
            self.tooltips.append(attrs)
        if "data-chart-id" in attrs:
            self.charts.append(attrs["data-chart-id"])


async def test_ready_report_exposes_accessible_help_without_losing_charts(client, other):
    response = await client.post("/channels/parse", data={
        "channel_input": "@sample_channel", "post_limit": "10",
        "min_text_length": "0", "voice_dna": "on",
    })
    path = response.headers["location"]
    await parse_job(int(path.rsplit("/", 1)[1]))
    response = await client.get(path + "/report")
    assert response.status_code == 200
    parser = HelpParser()
    parser.feed(response.text)
    assert len(parser.charts) == 13
    assert len(parser.triggers) == 20
    ids = [item["id"] for item in parser.tooltips]
    assert len(ids) == len(set(ids)) == 20
    assert {item["aria-describedby"] for item in parser.triggers} == set(ids)
    assert all("hidden" in item for item in parser.tooltips)
    assert all(item.get("type") == "button" and item.get("aria-label") for item in parser.triggers)
    assert "AI-assisted" in response.text and "AI estimate" in response.text
    assert "σ" in response.text and "8" in response.text and "25" in response.text
    assert (await other.get(path + "/report")).status_code == 404
    for asset in ("/static/js/metric-help.js", "/static/css/metric-help.css"):
        assert (await client.get(asset)).status_code == 200
