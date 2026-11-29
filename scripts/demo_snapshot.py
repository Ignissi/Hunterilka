"""Получение проверенного снимка учебной БД при первом запуске из Git."""

import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen


# В уже опубликованном наборе снимок PostgreSQL хранится без повторного сжатия.
# Читаем только его диапазон. Исходники приложения всегда берутся из рабочей копии Git.
URL = ('https://github.com/Ignissi/Hunterilka/releases/download/v2.2-local-20261111/'
       'hunterilka-v2.2-windows-20261111_080916.zip')
ASSET_SIZE = 648435718
OFFSET = 301544748
SIZE = 346873185
SHA256 = '2548c5f9df3bfe9dc97d0a7e09e7960bf3a99e2f8291f49ae4082b187f03446f'


def download_snapshot(destination):
    """Сохраняет только полный снимок с ожидаемой контрольной суммой."""
    end = OFFSET + SIZE - 1
    request = Request(URL, headers={'Range': f'bytes={OFFSET}-{end}', 'Accept-Encoding': 'identity'})
    with urlopen(request, timeout=90) as response:
        if response.status == 206:
            if response.headers.get('Content-Range') != f'bytes {OFFSET}-{end}/{ASSET_SIZE}':
                raise ValueError('Сервер вернул другой диапазон данных демонстрации.')
        elif response.status == 200:
            # Некоторые прокси возвращают целый файл даже при запросе диапазона.
            remaining = OFFSET
            while remaining:
                block = response.read(min(1024 * 1024, remaining))
                if not block:
                    raise EOFError('Получен неполный файл демонстрации.')
                remaining -= len(block)
        else:
            raise ValueError(f'Не удалось получить демонстрацию (HTTP {response.status}).')
        digest = hashlib.sha256()
        remaining = SIZE
        while remaining:
            block = response.read(min(1024 * 1024, remaining))
            if not block:
                raise EOFError('Передача демонстрационной базы прервалась. Повторите запуск.')
            destination.write(block)
            digest.update(block)
            remaining -= len(block)
        if digest.hexdigest() != SHA256:
            raise ValueError('Контрольная сумма демонстрационной базы не совпала. Повторите запуск.')


def cached_snapshot():
    cache = Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    folder = cache / 'Hunterilka' / 'demo'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{SHA256}.dump'
    if path.is_file() and path.stat().st_size == SIZE:
        with path.open('rb') as source:
            if hashlib.file_digest(source, 'sha256').hexdigest() == SHA256:
                return path
    print('Получаю демонстрационную базу с GitHub. Для этого нужен интернет.', flush=True)
    with NamedTemporaryFile(dir=folder, suffix='.part', delete=False) as temp:
        temporary = Path(temp.name)
    try:
        with temporary.open('wb') as out:
            download_snapshot(out)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path
