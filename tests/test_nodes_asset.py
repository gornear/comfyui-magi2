import pytest
from nodes import nodes_asset


def test_build_asset_uri_plain_id():
    assert nodes_asset.build_asset_uri("123") == "asset://123"


def test_build_asset_uri_keeps_existing_scheme():
    assert nodes_asset.build_asset_uri("asset://123") == "asset://123"


def test_build_asset_uri_rejects_empty():
    with pytest.raises(ValueError):
        nodes_asset.build_asset_uri("  ")


def test_asset_manager_node_exists():
    assert nodes_asset.Magi2AssetManager is not None
