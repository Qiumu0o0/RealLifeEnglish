"""Verify full vocabulary image coverage, local content and commercial license metadata."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
read = lambda name: json.loads((ROOT / name).read_text(encoding='utf-8'))
manifest = read('data/app/word-images.json')
index = read('data/app/index.json')
queries = read('data/app/image-queries.json')
reviewed = read('data/app/image-review.json')
credits = (ROOT / 'images/VOCABULARY-CREDITS.md').read_text(encoding='utf-8')
used, total = set(), 0
for category in index['categories']:
    words = read('data/app/' + category['vocabulary'])
    expected = {w['english'] + '::' + w['chinese'] for w in words}
    mapping = manifest['words'][category['category']]
    assert set(mapping) == expected, category['category']
    for phrase in expected:
        image_id = mapping[phrase]
        source = manifest['images'][image_id]
        topic = queries[category['category']][phrase]['topic']
        assert reviewed[topic] == source['title'], (category['category'], phrase)
        used.add(image_id)
    total += len(words)
assert used == set(manifest['images']), 'Unused or missing manifest images'
for image_id, source in manifest['images'].items():
    relative = Path(source['file'])
    assert relative.parts[0] == 'images' and '..' not in relative.parts and not relative.is_absolute()
    file = ROOT / relative
    assert file.resolve().is_relative_to((ROOT / 'images').resolve())
    assert hashlib.sha256(file.read_bytes()).hexdigest() == source['sha256'], file
    with Image.open(file) as image:
        assert image.format in {'JPEG', 'PNG'} and min(image.size) >= 50, file
        image.verify()
    assert re.fullmatch(r'CC BY(?:-SA)? (?:[1-4]\.0|2\.5)', source['license']) or source['license'] in {'CC0', 'Public domain', 'GFDL 1.2'}
    page = urlparse(source['source_url'])
    assert page.hostname == 'commons.wikimedia.org' or (page.hostname == 'github.com' and page.path.startswith('/twitter/twemoji/blob/v14.0.2/assets/'))
    assert urlparse(source['license_url']).hostname in {'creativecommons.org', 'www.gnu.org'}
    if source['license'] == 'GFDL 1.2':
        assert (ROOT / 'images/licenses/GFDL-1.2.txt').is_file()
    assert all(source.get(field) for field in ['author', 'attribution', 'changes', 'retrieved_at'])
    assert source['source_url'] in credits and source['attribution'].replace('|', '\\|').replace('\n', ' ') in credits
print(f'Full coverage: {total}/{total} vocabulary records, {len(used)} verified local images with credits and licenses.')
