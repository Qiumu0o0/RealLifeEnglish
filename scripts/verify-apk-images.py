"""Check the shipped APK's embedded picture data and attribution files."""
import base64
import io
import json
import zipfile
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / 'data/app/word-images.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(root / 'downloads/RealLifeEnglish.apk') as package:
    html = package.read('assets/index.html').decode('utf-8')
    tested = Path((root / 'android/app/build/apk-assets-path.txt').read_text(encoding='utf-8').strip())
    assert package.read('assets/index.html') == tested.read_bytes(), 'APK differs from tested page'
    embedded, _ = json.JSONDecoder().raw_decode(html.split('window.APP_IMAGE_DATA=', 1)[1])
    assert set(embedded) == {source['file'] for source in manifest['images'].values()}
    for file, data in embedded.items():
        assert data.startswith('data:image/jpeg;base64,'), file
        binary = base64.b64decode(data.split(',', 1)[1], validate=True)
        with Image.open(io.BytesIO(binary)) as picture:
            picture.load()
            assert picture.mode == 'RGB' and max(picture.size) <= 384, file
    for credit in ['VOCABULARY-CREDITS.md', 'licenses/GFDL-1.2.txt']:
        assert package.read('assets/images/' + credit) == (root / 'images' / credit).read_bytes()
    assert not any(name.startswith('assets/images/') and name.endswith(('.jpg', '.png')) for name in package.namelist())
print(f'APK: {len(embedded)} embedded pictures decoded; tested page and license files match; no image path dependency.')
