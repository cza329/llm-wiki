import json
import pytest
from pathlib import Path
from wiki_preprocessor.cache import CaptionCache, compute_hash


def test_cache_miss(tmp_path):
    cache = CaptionCache(tmp_path / "cache.json")
    assert cache.get("abc123") is None


def test_cache_put_and_get(tmp_path):
    cache = CaptionCache(tmp_path / "cache.json")
    cache.put("abc123", "A description of the image.")
    assert cache.get("abc123") == "A description of the image."


def test_cache_persists_to_disk(tmp_path):
    cache_file = tmp_path / "cache.json"
    cache = CaptionCache(cache_file)
    cache.put("hash1", "caption1")
    cache.put("hash2", "caption2")

    cache2 = CaptionCache(cache_file)
    assert cache2.get("hash1") == "caption1"
    assert cache2.get("hash2") == "caption2"


def test_cache_overwrite(tmp_path):
    cache = CaptionCache(tmp_path / "cache.json")
    cache.put("abc", "old caption")
    cache.put("abc", "new caption")
    assert cache.get("abc") == "new caption"


def test_compute_file_hash(tmp_path):
    f = tmp_path / "test.bin"
    f.write_bytes(b"hello world")
    h1 = compute_hash(f)
    h2 = compute_hash(f)
    assert h1 == h2
    assert len(h1) == 64
