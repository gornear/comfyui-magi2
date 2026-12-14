from nodes import nodes_video


def test_build_parts_text_only():
    parts = nodes_video.build_parts("hello", [], [], [])
    assert parts == [{"type": "text", "text": "hello"}]


def test_build_parts_orders_references_after_text():
    parts = nodes_video.build_parts(
        "hello",
        ["asset://1"],
        ["asset://2"],
        ["asset://3"],
    )
    assert parts == [
        {"type": "text", "text": "hello"},
        {"type": "reference_image", "image": {"assetId": "1"}},
        {"type": "reference_video", "video": {"assetId": "2"}},
        {"type": "reference_audio", "audio": {"assetId": "3"}},
    ]


def test_build_parts_passes_public_url_through():
    parts = nodes_video.build_parts("hi", ["https://x/y.png"], [], [])
    assert parts[1] == {"type": "reference_image", "image": {"url": "https://x/y.png"}}


def test_build_body_has_required_fields():
    body = nodes_video.build_body(
        "magi-2",
        [{"type": "text", "text": "hi"}],
        {"duration": 5, "aspect_ratio": "16:9", "resolution": "1080p", "seed": -1,
         "enhance_prompt": None, "generate_audio": True, "watermark": False,
         "safety_identifier": ""},
    )
    assert body["model"] == "magi-2"
    assert body["duration"] == 5
    assert body["aspectRatio"] == "16:9"
    assert body["resolution"] == "1080p"
    assert "seed" not in body  # -1 means random, so it is omitted
    assert body["generateAudio"] is True
    assert "enhancePrompt" not in body  # None means model default
    assert "safetyIdentifier" not in body  # empty means omitted


def test_build_body_includes_seed_when_set():
    body = nodes_video.build_body(
        "magi-2", [{"type": "text", "text": "hi"}],
        {"duration": 5, "aspect_ratio": "adaptive", "resolution": "1080p", "seed": 42,
         "enhance_prompt": True, "generate_audio": False, "watermark": True,
         "safety_identifier": "user-1"},
    )
    assert body["seed"] == 42
    assert body["enhancePrompt"] is True
    assert body["watermark"] is True
    assert body["safetyIdentifier"] == "user-1"
