from nodes import constants


def test_magi2_model_spec():
    spec = constants.MODELS["magi-2"]
    assert spec.model_id == "magi-2"
    assert spec.resolutions == ["1080p"]
    assert spec.max_images == 10
    assert spec.max_videos == 5
    assert spec.max_audios == 5
    assert spec.max_parts == 21


def test_aspect_ratios_include_adaptive():
    assert "adaptive" in constants.ASPECT_RATIOS
    assert "16:9" in constants.ASPECT_RATIOS


def test_retry_backoff_is_capped_at_60():
    assert constants.RETRY_BACKOFF == [10, 20, 40, 60]
