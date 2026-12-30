from nodes import constants


def test_magi2_5_model_spec():
    spec = constants.MODELS["magi-2-5"]
    assert spec.model_id == "magi-2-5"
    assert spec.resolutions == ["1080p"]
    assert spec.duration_min == 4
    assert spec.duration_max == 30
    assert spec.max_images == 50
    assert spec.max_videos == 10
    assert spec.max_audios == 10
    assert spec.max_parts == 71
    assert "magi-2" not in constants.MODELS


def test_aspect_ratios_include_adaptive():
    assert "adaptive" in constants.ASPECT_RATIOS
    assert "16:9" in constants.ASPECT_RATIOS


def test_retry_backoff_is_capped_at_60():
    assert constants.RETRY_BACKOFF == [10, 20, 40, 60]
