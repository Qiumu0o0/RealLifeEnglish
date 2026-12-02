"""Check local Commons assets, attribution metadata, mappings and SHA-256 hashes.

Requires Pillow: python -m pip install Pillow
Run from any directory: python scripts/verify-images.py
"""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
records = json.loads((ROOT / "images/sources.json").read_text(encoding="utf-8"))
mapping = json.loads((ROOT / "images/word-map.json").read_text(encoding="utf-8"))
files, keys = set(), set()
for record in records:
    key, filename = record["key"], record["file"]
    assert re.fullmatch(r"[a-z-]+", key), key
    assert filename == f"images/{key}.jpg", filename
    assert key not in keys and filename not in files, key
    keys.add(key)
    files.add(filename)
    assert urlparse(record["source_url"]).hostname == "commons.wikimedia.org", key
    assert urlparse(record["image_url"]).hostname in {"upload.wikimedia.org", "thumb.wikimedia.org"}, key
    assert record["license"] in {"CC0", "Public domain"} or re.fullmatch(r"CC BY(?:-SA)? [1-4]\.0|CC BY(?:-SA)? 2\.5", record["license"]), key
    license_url = urlparse(record["license_url"])
    assert license_url.hostname == "creativecommons.org", key
    assert license_url.path.startswith(("/licenses/by/", "/licenses/by-sa/", "/publicdomain/")), key
    assert record["author"] and record["search_query"] and record["retrieved_at"], key
    assert record["changes"] and record["title"] and record["attribution_html"], key
    path = ROOT / filename
    assert hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"], filename
    with Image.open(path) as image:
        assert image.format == "JPEG" and min(image.size) >= 100, filename
        image.verify()
assert files == {p.relative_to(ROOT).as_posix() for p in (ROOT / "images").glob("*.jpg")}
assert set(mapping.values()) <= files, "Missing mapped image"
assert not re.search(r"coles", json.dumps(records), re.I), "Old image source remains"
credits = (ROOT / "images/CREDITS.md").read_text(encoding="utf-8")
for record in records:
    assert record["source_url"] in credits and record["author"] in credits, record["key"]
print(f"Verified {len(files)} JPEGs, licenses, credits, hashes and {len(mapping)} word mappings.")
