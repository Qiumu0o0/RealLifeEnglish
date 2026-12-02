"""Bundle downloaded vocabulary pictures using the previous offline thumbnail format."""
import base64
import io
import json
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / 'data/app/word-images.json').read_text(encoding='utf-8'))
embedded = {}
for source in manifest['images'].values():
    with Image.open(ROOT / source['file']) as original:
        picture = ImageOps.exif_transpose(original).convert('RGBA')
        picture.thumbnail((384, 384), Image.Resampling.LANCZOS)
        background = Image.new('RGB', picture.size, 'white')
        background.paste(picture, mask=picture.getchannel('A'))
        output = io.BytesIO()
        background.save(output, 'JPEG', quality=82, optimize=True)
    embedded[source['file']] = 'data:image/jpeg;base64,' + base64.b64encode(output.getvalue()).decode('ascii')
target = ROOT / 'android/app/build/embedded-images.js'
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text('window.APP_IMAGE_DATA=' + json.dumps(embedded, separators=(',', ':')) + ';\n', encoding='utf-8')
print(f'Embedded {len(embedded)} local pictures: {target.stat().st_size:,} bytes')
