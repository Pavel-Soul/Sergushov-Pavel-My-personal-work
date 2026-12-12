"""Данные, запуск предобученной ViT и проверка собственных фотографий."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO

import numpy as np
import pandas as pd
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
MODEL = ROOT / 'model'
RESULTS = ROOT / 'results'
APPLE = ['scab', 'black_rot', 'rust', 'healthy']
FIELD = ['healthy', 'mixed', 'rust', 'scab']
RU = dict(scab='Парша', black_rot='Чёрная гниль', rust='Ржавчина',
          healthy='Здоров', mixed='Несколько болезней', other='Другая культура')
FOLDERS = dict(zip(['Apple___Apple_scab', 'Apple___Black_rot',
                    'Apple___Cedar_apple_rust', 'Apple___healthy'], APPLE))


def images():
    """Читаем только яблони. Архив чужих файлов на диск не распаковываем."""
    import pyarrow.parquet as pq

    with ZipFile(DATA / 'repo.zip') as archive:
        for path in sorted(archive.namelist()):
            if '/Computer_vision/combined/' in path and path.lower().endswith('.jpg'):
                folder = Path(path).parent.name
                yield 'GitHub', FOLDERS[folder], folder + '/' + Path(path).name, archive.read(path)

    table = pq.ParquetFile(DATA / 'field.parquet')
    for batch in table.iter_batches(32):
        for row in batch.to_pylist():
            photo = row['image']
            yield 'Field', FIELD[row['label']], photo['path'], photo['bytes']


def rgb(file):
    with Image.open(file) as im:
        return ImageOps.exif_transpose(im).convert('RGB')


def load_model(fast=False):
    import torch
    from transformers import ViTForImageClassification

    torch.set_num_threads(8)
    net = ViTForImageClassification.from_pretrained(MODEL, local_files_only=True)
    labels = net.config.id2label
    assert [labels[i] for i in range(4)] == list(FOLDERS)
    if fast:  # Только для CPU с аппаратной поддержкой BF16.
        return net.eval().to(torch.bfloat16)
    device = 'cuda' if torch.cuda.is_available() else (
        'mps' if torch.backends.mps.is_available() else 'cpu')
    return net.eval().to(device)


def predict(net, photos):
    import torch

    # Параметры из preprocessor_config.json модели ViT.
    batch = np.stack([np.asarray(im.resize((224, 224), Image.Resampling.BILINEAR))
                      for im in photos])
    x = torch.from_numpy(batch).permute(0, 3, 1, 2).float()
    x = (x / 255 - 0.5) / 0.5
    with torch.inference_mode():
        logits = net(pixel_values=x.to(device=net.device, dtype=net.dtype)).logits
    # Сохраняем исходную конкуренцию всех 38 классов.
    probs = logits.float().cpu().softmax(dim=1).numpy()
    output = []
    for p in probs:
        idx = int(p.argmax())
        output.append(dict(pred=APPLE[idx] if idx < 4 else 'other',
                           label38=net.config.id2label[idx], score=float(p[idx]),
                           **{f'p_{name}': float(p[i]) for i, name in enumerate(APPLE)}))
    return output


def evaluate(fast=False, batch_size=24):
    """Формируем таблицу по всем файлам. Истинная метка не участвует в прогнозе."""
    net = load_model(fast)
    rows, photos, info = [], [], []

    def flush():
        for meta, result in zip(info, predict(net, photos)):
            rows.append({**meta, **result})
        photos.clear()
        info.clear()
        if len(rows) % 120 == 0:
            print('Обработано', len(rows), flush=True)

    for source, target, filename, raw in images():
        im = rgb(BytesIO(raw))
        info.append(dict(source=source, filename=filename, target=target,
                         width=im.width, height=im.height, sha256=sha256(raw).hexdigest(),
                         brightness=round(float(np.asarray(im.convert('L').resize((64, 64))).mean()), 2)))
        photos.append(im)
        if len(photos) == batch_size:
            flush()
    if photos:
        flush()
    df = pd.DataFrame(rows)
    assert df.source.value_counts().to_dict() == {'GitHub': 2226, 'Field': 1821}
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / 'predictions.csv', index=False)
    return df
