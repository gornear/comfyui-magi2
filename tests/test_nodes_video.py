from nodes import nodes_video


def _params(**overrides):
    """The full parameter set a generation node passes to run_generation."""
    params = {
        "api_key_name": "default",
        "model": "magi-2-5",
        "prompt": "hi",
        "duration": 5,
        "aspect_ratio": "16:9",
        "resolution": "1080p",
        "enhance_prompt": None,
        "generate_audio": True,
        "seed": -1,
        "watermark": False,
        "safety_identifier": "",
        "non_blocking": False,
        "storage_dir": "",
        "timeout": 1800,
        "poll_interval": 5,
    }
    params.update(overrides)
    return params


def test_reference_node_uses_magi2_5_limits():
    schema = nodes_video.Magi2ReferenceToVideo.define_schema()
    by_name = {i.id: i for i in schema.inputs}
    assert by_name["model"].default == "magi-2-5"
    assert by_name["duration"].min == 4
    assert by_name["reference_images"].template.max == 50
    assert by_name["reference_videos"].template.max == 10
    assert by_name["reference_audios"].template.max == 10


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
        "magi-2-5",
        [{"type": "text", "text": "hi"}],
        {"duration": 5, "aspect_ratio": "16:9", "resolution": "1080p", "seed": -1,
         "enhance_prompt": None, "generate_audio": True, "watermark": False,
         "safety_identifier": ""},
    )
    assert body["model"] == "magi-2-5"
    assert body["duration"] == 5
    assert body["aspectRatio"] == "16:9"
    assert body["resolution"] == "1080p"
    assert "seed" not in body  # -1 means random, so it is omitted
    assert body["generateAudio"] is True
    assert "enhancePrompt" not in body  # None means model default
    assert "safetyIdentifier" not in body  # empty means omitted


def test_build_body_includes_seed_when_set():
    body = nodes_video.build_body(
        "magi-2-5", [{"type": "text", "text": "hi"}],
        {"duration": 5, "aspect_ratio": "adaptive", "resolution": "1080p", "seed": 42,
         "enhance_prompt": True, "generate_audio": False, "watermark": True,
         "safety_identifier": "user-1"},
    )
    assert body["seed"] == 42
    assert body["enhancePrompt"] is True
    assert body["watermark"] is True
    assert body["safetyIdentifier"] == "user-1"


def test_run_generation_returns_task_id_when_wait_times_out(monkeypatch):
    import asyncio

    from comfy_execution.graph_utils import ExecutionBlocker

    async def fake_create(api_key, body):
        return "t1"

    async def fake_wait(api_key, task_id, timeout, poll_interval):
        return {"status": "running"}

    monkeypatch.setattr(nodes_video.client, "create_generation", fake_create)
    monkeypatch.setattr(nodes_video.client, "wait_for_generation", fake_wait)
    monkeypatch.setattr(nodes_video.config, "get_api_key", lambda name: "k")

    out = asyncio.run(nodes_video.run_generation("magi-2-5", _params(timeout=1800)))
    assert isinstance(out.result[0], ExecutionBlocker)
    assert out.result[1] == "t1"
    assert out.result[2] == "running"
    assert out.result[3] == -1


def test_run_generation_non_blocking_blocks_video(monkeypatch):
    import asyncio

    from comfy_execution.graph_utils import ExecutionBlocker

    async def fake_create(api_key, body):
        return "t1"

    monkeypatch.setattr(nodes_video.client, "create_generation", fake_create)
    monkeypatch.setattr(nodes_video.config, "get_api_key", lambda name: "k")

    out = asyncio.run(nodes_video.run_generation("magi-2-5", _params(non_blocking=True)))
    assert isinstance(out.result[0], ExecutionBlocker)
    assert out.result[1] == "t1"
