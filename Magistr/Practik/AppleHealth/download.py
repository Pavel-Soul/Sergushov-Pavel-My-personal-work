"""Загрузка фиксированных версий модели и двух наборов для полного пересчёта."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
from time import sleep
import ssl

import certifi

ROOT = Path(__file__).resolve().parent
HF = 'https://huggingface.co/'
VIT = HF + 'asafe51/plantvillage-disease-classifier/resolve/ec73f025b13fc06b94f8d45cec2e43186a0ebb74/'
FIELD_URL = (HF + 'datasets/InriaXagriscienceFM/apple_plant_pathology_2020_fgvc7_classification/'
             'resolve/7635bc2638ff7b7ab056c8111744810f7d38f6d0/data/train-00000-of-00001.parquet')
REPO = ('https://codeload.github.com/Pavel-Soul/Sergushov-Pavel-My-personal-work/'
        'zip/3b489f6525a4c25609c90057801fb6de3731abda')
HASHES = {
    'model.safetensors': '555c371f11199c7498a855c9cc463fda5c09a4f25b2e45f4dc5876e41e3244a8',
    'config.json': '38903aa7755088affacd52dfdd335f73f1a3aacd0dbc112ad9638cf1ada04e42',
    'preprocessor_config.json': 'a34861a24e781942424ad790b82bc99348404a2e64ea882de88c40905851698d',
    'field.parquet': 'b3298770d70c98b55efa63b1bbf3e3a8a13356f48047dbb7ad5e908545239f01'
}


def fetch(url, dest):
    dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        return
    # Добавляем корневые сертификаты certifi к доверенным сертификатам Python.
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    temp = dest.with_suffix('.part')
    for attempt in range(3):
        try:
            print('Загрузка', dest.name, flush=True)
            digest = sha256()
            with urlopen(url, timeout=120, context=context) as response, temp.open('wb') as stream:
                while chunk := response.read(1024 * 1024):
                    stream.write(chunk)
                    digest.update(chunk)
            if dest.name in HASHES:
                if digest.hexdigest() != HASHES[dest.name]:
                    raise ValueError(f'Неверная контрольная сумма {dest.name}')
            else:
                with ZipFile(temp) as archive:
                    if not any('/Computer_vision/combined/' in p for p in archive.namelist()):
                        raise ValueError('Нет папки с листьями')
            temp.replace(dest)
            return
        except Exception:
            temp.unlink(missing_ok=True)
            if attempt == 2:
                raise
            sleep(2)


def prepare(full=False):
    for name in ['config.json', 'preprocessor_config.json', 'model.safetensors']:
        fetch(VIT + name, ROOT / 'model' / name)
    if full:
        fetch(REPO, ROOT / 'data/repo.zip')
        fetch(FIELD_URL, ROOT / 'data/field.parquet')


if __name__ == '__main__':
    prepare(full=True)
