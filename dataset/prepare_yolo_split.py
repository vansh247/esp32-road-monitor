from pathlib import Path
import xml.etree.ElementTree as ET
import random
import shutil

source = Path('dataset/archive')
out = Path('dataset/yolo')
images = {p.stem: p for p in (source / 'images').iterdir() if p.is_file()}
annotations = {p.stem: p for p in (source / 'annotations').glob('*.xml')}
paired = sorted(images.keys() & annotations.keys())
if len(paired) != len(images) or len(paired) != len(annotations):
    raise SystemExit('Image and annotation files do not match')
random.Random(42).shuffle(paired)
n = len(paired)
train_n = int(n * 0.70)
val_n = int(n * 0.15)
splits = {'train': paired[:train_n], 'val': paired[train_n:train_n + val_n], 'test': paired[train_n + val_n:]}
for split, stems in splits.items():
    for kind in ('images', 'labels'):
        d = out / kind / split
        d.mkdir(parents=True, exist_ok=True)
        for f in d.iterdir():
            if f.is_file():
                f.unlink()
    for stem in stems:
        im = images[stem]
        shutil.copy2(im, out / 'images' / split / im.name)
        root = ET.parse(annotations[stem]).getroot()
        size = root.find('size')
        w, h = int(size.findtext('width')), int(size.findtext('height'))
        rows = []
        for obj in root.findall('object'):
            b = obj.find('bndbox')
            x1, y1, x2, y2 = [float(b.findtext(k)) for k in ('xmin', 'ymin', 'xmax', 'ymax')]
            x1, x2 = max(0, min(x1, w)), max(0, min(x2, w))
            y1, y2 = max(0, min(y1, h)), max(0, min(y2, h))
            if x2 > x1 and y2 > y1:
                rows.append(f'0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}')
        (out / 'labels' / split / f'{stem}.txt').write_text('\n'.join(rows) + ('\n' if rows else ''), encoding='utf-8')
(out / 'data.yaml').write_text('path: dataset/yolo\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: pothole\n', encoding='utf-8')
for split in splits:
    print(f'{split}: {len(splits[split])} images and {len(list((out / "labels" / split).glob("*.txt")))} labels')

