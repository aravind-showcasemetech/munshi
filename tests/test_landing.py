import pytest
from fastapi.testclient import TestClient

from munshi.landing import DemoVideo, parse_demo_video, render_landing

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "value",
    [
        VID,
        f"https://www.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/watch?v={VID}&t=12s",
        f"https://youtu.be/{VID}?si=abc",
        f"https://www.youtube.com/shorts/{VID}",
        f"https://www.youtube.com/embed/{VID}",
        f"https://www.youtube-nocookie.com/embed/{VID}",
        f"https://m.youtube.com/watch?v={VID}",
    ],
)
def test_youtube_links_in_every_usual_shape(value):
    assert parse_demo_video(value) == DemoVideo("youtube", VID)


@pytest.mark.parametrize(
    "value",
    ["https://storage.googleapis.com/munshi/demo.mp4", "/static/demo.webm"],
)
def test_video_files_over_https_or_from_static(value):
    assert parse_demo_video(value) == DemoVideo("file", value)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "http://www.youtube.com/watch?v=" + VID,  # not https
        "https://evil.example/watch?v=" + VID,  # not YouTube
        "https://www.youtube.com/watch?v=short",  # not an id
        "https://www.youtube.com/@channel",
        "javascript:alert(1)",
        "http://example.com/demo.mp4",
        "https://example.com/demo.mov",
        '/static/x.mp4" onerror="alert(1)',
        "../demo.mp4",
    ],
)
def test_anything_else_shows_no_demo(value):
    assert parse_demo_video(value) is None


def test_without_a_video_the_page_has_no_demo_and_keeps_its_links():
    page = render_landing("")
    assert 'id="demo"' not in page and 'href="#demo"' not in page
    assert 'href="/shop/demo"' in page and 'href="/app?shop=demo"' in page


def test_a_youtube_video_adds_the_section_and_the_links_but_loads_nothing_up_front():
    page = render_landing(f"https://youtu.be/{VID}")
    assert page.count('id="demo"') == 1
    assert f'data-youtube="{VID}"' in page
    assert '<li><a href="#demo">Demo</a></li>' in page
    assert "Watch the demo" in page
    assert "<iframe" not in page  # the player is created only when the visitor presses play
    assert 'href="/shop/demo"' in page  # still linked from the closing section
    assert "\u2014" not in page  # house style: no em dashes in text people read


def test_a_video_file_plays_in_a_video_element():
    page = render_landing("https://storage.googleapis.com/munshi/demo.mp4")
    assert (
        '<video class="player-video" src="https://storage.googleapis.com/munshi/demo.mp4"' in page
    )


def test_the_server_reads_the_setting(monkeypatch):
    from munshi.server import app

    client = TestClient(app)
    monkeypatch.setenv("MUNSHI_DEMO_VIDEO", VID)
    assert 'id="demo"' in client.get("/").text
    monkeypatch.setenv("MUNSHI_DEMO_VIDEO", "")
    assert 'id="demo"' not in client.get("/").text


def test_the_published_demo_plays_unless_the_setting_says_otherwise(monkeypatch):
    from munshi.server import app

    client = TestClient(app)
    monkeypatch.delenv("MUNSHI_DEMO_VIDEO", raising=False)
    assert 'data-youtube="aesHbXrYzHI"' in client.get("/").text
