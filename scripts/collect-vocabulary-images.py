"""Collect free Commons candidates via Wikipedia topics, with resumable API caches.

Candidates require review before the publish stage can include them in the catalog.
Uses curl on Windows and Pillow for decoded-image verification and review sheets.
"""
import argparse
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import urlencode, urlparse

from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'tmp/vocabulary-images'
CACHE.mkdir(parents=True, exist_ok=True)
sys.stdout.reconfigure(encoding='utf-8')
API_LOCKS = {}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + '.part')
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for attempt in range(20):
        try:
            pending.replace(path)
            break
        except PermissionError:
            if attempt == 19: raise
            time.sleep(.1)


def request(url, target):
    arguments = ['curl.exe', '-L', '--compressed', '--fail', '--silent', '--show-error',
                             '--user-agent', 'RealLifeEnglish/1.0 (educational vocabulary; https://github.com/Qiumu0o0/RealLifeEnglish)',
                             '--connect-timeout', '10', '--max-time', '45', url, '-o', str(target)]
    result = subprocess.run(arguments, capture_output=True)
    if result.returncode in {28, 35, 56}:
        time.sleep(2)
        result = subprocess.run(arguments, capture_output=True)
    if result.returncode:
        target.unlink(missing_ok=True)
        raise RuntimeError(result.stderr.decode(errors='replace').strip())


def api(host, params):
    url = f'https://{host}/w/api.php?' + urlencode(dict(action='query', format='json', **params))
    target = CACHE / ('api-' + hashlib.sha256(url.encode()).hexdigest() + '.json')
    with API_LOCKS.setdefault(url, threading.Lock()):
        return cached_api(url, target)


def cached_api(url, target):
    if not target.exists():
        request(url, target)
        time.sleep(1)
    data = read(target)
    if 'error' in data:
        raise RuntimeError(str(data['error']))
    return data.get('query', {})


def plain(value):
    return html.unescape(re.sub('<[^>]*>', '', value)).strip()


def previous_sources():
    records = read(ROOT / 'images/sources.json')
    published = ROOT / 'data/app/word-images.json'
    if published.exists(): records += list(read(published)['images'].values())
    return records


def licensed(page):
    if not page.get('imageinfo'):
        return None
    info = page['imageinfo'][0]
    meta = info.get('extmetadata', {})
    get = lambda name: meta.get(name, {}).get('value', '')
    license = get('LicenseShortName')
    if not (license in {'CC0', 'Public domain'} or re.fullmatch(r'CC BY(?:-SA)? [1-4]\.0|CC BY(?:-SA)? 2\.5', license)
            or (page['title'] == 'File:Tin vienna bread.jpg' and license == 'GFDL 1.2')):
        return None
    author = plain(get('Artist'))
    if page['title'] == 'File:Tin vienna bread.jpg': author = 'Fir0002/Flagstaffotos'
    if not author or get('Restrictions') not in {'', 'trademarked'} or not info['url'].split('?')[0].lower().endswith(('.jpg', '.jpeg', '.png', '.svg')):
        return None
    license_url = get('LicenseUrl').replace('http:', 'https:')
    if not license_url and license == 'Public domain':
        license_url = 'https://creativecommons.org/publicdomain/mark/1.0/'
    if urlparse(license_url).hostname != 'creativecommons.org' and not (license == 'GFDL 1.2' and urlparse(license_url).hostname == 'www.gnu.org'):
        return None
    url = info.get('thumburl', info['url']).split('?')[0]
    return dict(title=page['title'], source_url=info['descriptionurl'], image_url=url,
                original_url=info['url'].split('?')[0], author=author,
                attribution_html=author if license == 'GFDL 1.2' else get('Attribution') or get('Artist'), license=license,
                license_url=license_url, description=plain(get('ImageDescription')),
                retrieved_at=date.today().isoformat(), restrictions=get('Restrictions'), changes='Wikimedia-generated thumbnail; no additional edits.')


def pinned():
    pins = read(ROOT / 'data/app/image-pins.json')
    candidates = read(CACHE / 'candidates.json')
    for record in previous_sources():
        candidates[record['title']] = record
    titles = sorted(set(pins.values()) - set(candidates))
    for start in range(0, len(titles), 40):
        data = api('commons.wikimedia.org', dict(titles='|'.join(titles[start:start+40]), prop='imageinfo', iiprop='url|extmetadata', iiurlwidth=480))
        for page in data.get('pages', {}).values():
            candidate = licensed(page)
            if candidate: candidates[page['title']] = candidate
    write(CACHE / 'candidates.json', candidates)
    print('Pinned images available', sum(title in candidates for title in pins.values()), '/', len(pins))


def recover():
    """Re-index all cached metadata without any network requests."""
    candidates = read(CACHE / 'candidates.json')
    for file in CACHE.glob('api-*.json'):
        for page in read(file).get('query', {}).get('pages', {}).values():
            candidate = licensed(page)
            if candidate and not candidates.get(page['title'], {}).get('file'):
                candidates[page['title']] = candidate
    write(CACHE / 'candidates.json', candidates)
    print('Cached licensed candidates', len(candidates))


def topics():
    config = read(ROOT / 'data/app/image-queries.json')
    return sorted({v['topic'] for group in config.values() for v in group.values()})


def wikipedia():
    selected = read(CACHE / 'topics.json') if (CACHE / 'topics.json').exists() else {}
    pending = [t for t in topics() if t not in selected]
    for start in range(0, len(pending), 40):
        batch = pending[start:start + 40]
        data = api('en.wikipedia.org', dict(titles='|'.join(batch), redirects=1, prop='pageimages', piprop='name', pilicense='free'))
        aliases = {r['from']: r['to'] for field in ['normalized', 'redirects'] for r in data.get(field, [])}
        pages = {p['title']: p for p in data.get('pages', {}).values()}
        for topic in batch:
            title = topic
            for _ in range(10):
                if title not in aliases: break
                title = aliases[title]
            page = pages.get(title, {})
            selected[topic] = {'wikipedia_title': title, 'file_title': 'File:' + page['pageimage'].replace('_', ' ') if page.get('pageimage') else None}
        write(CACHE / 'topics.json', selected)
        print('Wikipedia topics', min(start + 40, len(pending)), '/', len(pending), flush=True)


def metadata():
    selected = read(CACHE / 'topics.json')
    pins = read(ROOT / 'data/app/image-pins.json') if (ROOT / 'data/app/image-pins.json').exists() else {}
    titles = sorted({v['file_title'] for v in selected.values() if v.get('file_title')} | set(pins.values()))
    candidates = read(CACHE / 'candidates.json') if (CACHE / 'candidates.json').exists() else {}
    for record in previous_sources():
        candidates[record['title']] = record
    for start in range(0, len(titles), 40):
        data = api('commons.wikimedia.org', dict(titles='|'.join(titles[start:start + 40]), prop='imageinfo', iiprop='url|extmetadata', iiurlwidth=480))
        for page in data.get('pages', {}).values():
            candidate = licensed(page)
            if candidate:
                existing = candidates.get(page['title'], {})
                candidates[page['title']] = existing if existing.get('file') else candidate
        write(CACHE / 'candidates.json', candidates)
        print('Commons metadata', min(start + 40, len(titles)), '/', len(titles), flush=True)


def search():
    selected = read(CACHE / 'topics.json')
    candidates = read(CACHE / 'candidates.json')
    searches = read(CACHE / 'searches.json') if (CACHE / 'searches.json').exists() else {}
    forced = read(ROOT / 'data/app/image-search-overrides.json')
    pins = read(ROOT / 'data/app/image-pins.json') if (ROOT / 'data/app/image-pins.json').exists() else {}
    queries = read(CACHE / 'search-queries.json') if (CACHE / 'search-queries.json').exists() else {}
    limited = threading.Event()
    def one(topic):
        if limited.is_set() or pins.get(topic) in candidates: return None
        query = forced.get(topic, topic)
        if topic in searches and queries.get(topic) == query: return None
        if topic not in forced and selected[topic].get('file_title') in candidates: return None
        try:
            terms = query.replace('"', '').split()
            phrase = ' '.join(terms[:2])
            search_query = 'intitle:"' + phrase + '" ' + ' '.join(terms[2:]) + ' filetype:bitmap'
            params = dict(generator='search', gsrsearch=search_query, gsrnamespace=6, gsrlimit=8, prop='imageinfo', iiprop='url|extmetadata', iiurlwidth=480)
            data = api('commons.wikimedia.org', params)
            if not data.get('pages'):
                params['gsrsearch'] = query + ' filetype:bitmap'
                data = api('commons.wikimedia.org', params)
            found = []
            additional = {}
            for page in sorted(data.get('pages', {}).values(), key=lambda p: p.get('index', 0)):
                candidate = licensed(page)
                if candidate:
                    additional[page['title']] = candidate
                    found.append(page['title'])
            return topic, query, found, additional
        except RuntimeError as error:
            print(topic, str(error), flush=True)
            if '429' in str(error): limited.set()
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(one, topics()):
            if result is None: continue
            topic, query, found, additional = result
            searches[topic] = found
            queries[topic] = query
            candidates.update(additional)
            write(CACHE / 'search-queries.json', queries)
            write(CACHE / 'searches.json', searches)
            write(CACHE / 'candidates.json', candidates)
            print(topic, found[:2], flush=True)


def download():
    selected = read(CACHE / 'topics.json')
    candidates = read(CACHE / 'candidates.json')
    searches = read(CACHE / 'searches.json') if (CACHE / 'searches.json').exists() else {}
    overrides = read(CACHE / 'selections.json') if (CACHE / 'selections.json').exists() else {}
    forced = read(ROOT / 'data/app/image-search-overrides.json')
    pins = read(ROOT / 'data/app/image-pins.json') if (ROOT / 'data/app/image-pins.json').exists() else {}
    results = read(CACHE / 'downloads.json') if (CACHE / 'downloads.json').exists() else {}
    lock = threading.Lock()
    limited = threading.Event()
    def one(topic):
        if limited.is_set(): return
        title = overrides.get(topic) or pins.get(topic) or (next(iter(searches.get(topic, [])), None) if topic in forced else selected[topic].get('file_title'))
        if title not in candidates:
            title = next(iter(searches.get(topic, [])), None)
        if not title or title not in candidates: return
        candidate = candidates[title]
        key = hashlib.sha256(title.encode()).hexdigest()[:20]
        extension = '.png' if candidate['original_url'].lower().endswith(('.png', '.svg')) else '.jpg'
        file = candidate.get('file') or f'images/vocabulary/{key}{extension}'
        target = ROOT / file
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            try:
                request(candidate['image_url'], target)
                with Image.open(target) as picture: picture.verify()
                time.sleep(1)
            except (RuntimeError, OSError) as error:
                target.unlink(missing_ok=True)
                print('DOWNLOAD FAILED', topic, str(error), flush=True)
                if '429' in str(error): limited.set()
                return
        with lock:
            record = dict(candidate, file=file, sha256=hashlib.sha256(target.read_bytes()).hexdigest())
            if results.get(topic) == record: return
            changed = results.get(topic, {}).get('title') != title
            results[topic] = record
            write(CACHE / 'downloads.json', results)
            if changed: print('Image', len(results), topic, title, flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one, topics()))
    print('Downloaded topic records', len(results))


def sheets():
    results = read(CACHE / 'downloads.json')
    items = sorted(results.items())
    for start in range(0, len(items), 50):
        sheet = Image.new('RGB', (1200, 1100), 'white')
        draw = ImageDraw.Draw(sheet)
        for offset, (topic, record) in enumerate(items[start:start + 50]):
            x, y = offset % 6 * 200, offset // 6 * 122
            with Image.open(ROOT / record['file']) as picture:
                rgba = picture.convert('RGBA')
                background = Image.new('RGBA', rgba.size, 'white')
                background.alpha_composite(rgba)
                thumb = ImageOps.contain(background.convert('RGB'), (190, 95))
                sheet.paste(thumb, (x + (200 - thumb.width) // 2, y))
            draw.text((x + 3, y + 96), str(start + offset) + ' ' + topic[:27], fill='black')
        sheet.save(CACHE / f'review-{start//50:02d}.jpg')
    print('Review sheets', (len(items) + 49) // 50)


def publish():
    """Publish only explicitly reviewed and fully covered topic selections."""
    config = read(ROOT / 'data/app/image-queries.json')
    reviewed = read(ROOT / 'data/app/image-review.json')
    downloads = read(CACHE / 'downloads.json')
    images, words = {}, {}
    for category, phrases in config.items():
        words[category] = {}
        for phrase, query in phrases.items():
            topic = query['topic']
            record = downloads.get(topic)
            if not record or reviewed.get(topic) != record['title']:
                raise RuntimeError('Missing or unreviewed image: ' + topic)
            file = ROOT / record['file']
            if hashlib.sha256(file.read_bytes()).hexdigest() != record['sha256']:
                raise RuntimeError('Image hash mismatch: ' + topic)
            key = hashlib.sha256(record['title'].encode()).hexdigest()[:20]
            images[key] = dict(record, attribution=plain(record['attribution_html']))
            words[category][phrase] = key
    write(ROOT / 'data/app/word-images.json', dict(schemaVersion=1, images=images, words=words))
    credits = ['# 全词库图片来源与署名', '',
               '所有图片均为词义参考图，可能共用同一素材，不表示对应品牌或具体商品的实拍图。每张图的原作品、作者、许可和修改说明如下。', '',
               '图片保留各自许可；CC BY-SA 图片及其改编需遵守相同方式共享要求。来源和作者信息以获取时 Commons 文件页为依据。', '',
               '| 本地文件 | 作品及来源 | 署名 | 许可证 | 修改说明 |',
               '| --- | --- | --- | --- | --- |']
    cell = lambda s: s.replace('|', '\\|').replace('\n', ' ')
    for record in sorted(images.values(), key=lambda r: r['file']):
        file = Path(record['file']).relative_to('images').as_posix()
        credits.append(f'| [{file}]({file}) | [{cell(record["title"])}]({record["source_url"]}) | {cell(record["attribution"])} | [{record["license"]}]({record["license_url"]}) | {cell(record["changes"])} |')
    (ROOT / 'images/VOCABULARY-CREDITS.md').write_text('\n'.join(credits) + '\n', encoding='utf-8')
    print('Published', sum(len(v) for v in words.values()), 'phrase mappings,', len(images), 'distinct images')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['wikipedia', 'metadata', 'pinned', 'recover', 'search', 'download', 'sheets', 'publish'])
    globals()[parser.parse_args().stage]()
