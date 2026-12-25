import argparse
import json
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
CYRILLIC_TO_LATIN = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'j', 'к': 'k', 'л': 'l', 'м': 'm',
    'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'h', 'ц': 'c', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}
CONTENT_TYPE_EXTENSIONS = {
    'image/jpeg': '.jpg',
    'image/png': '.png',
    'image/webp': '.webp',
    'image/gif': '.gif',
}
REQUEST_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    ),
    'Referer': 'https://2gis.ru/',
}
PHOTO_SOURCES = (
    ('main_photo_url', 'main_photo'),
    ('view_photo_url', 'view_photo'),
)


def transliterate_slug(value, fallback):
    value = unicodedata.normalize('NFKC', value or '')
    value = ''.join(CYRILLIC_TO_LATIN.get(char.lower(), char) for char in value)
    value = re.sub(r'[^a-zA-Z0-9]+', '_', value).strip('_').lower()
    return value or fallback


def get_photo_directory(item, output_root):
    city = transliterate_slug(item.get('city'), 'unknown_city')
    name = transliterate_slug(item.get('name'), 'unknown_name')
    address = transliterate_slug(item.get('address'), 'unknown_address')
    return output_root / city / name / address


def detect_extension(content, content_type):
    extension = CONTENT_TYPE_EXTENSIONS.get(content_type)
    if extension:
        return extension
    if content.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if content.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if content.startswith(b'RIFF') and content[8:12] == b'WEBP':
        return '.webp'
    if content.startswith((b'GIF87a', b'GIF89a')):
        return '.gif'
    raise ValueError(f'Сервер вернул неподдерживаемый тип изображения: {content_type}')


def download_photo(url, directory, filename, overwrite=False):
    if not url:
        raise ValueError('URL фотографии пустой')

    existing = next(directory.glob(f'{filename}.*'), None) if directory.is_dir() else None
    if existing and not overwrite:
        return existing, False

    request = urllib.request.Request(url, headers=REQUEST_HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read()
        content_type = response.headers.get_content_type()

    extension = detect_extension(content, content_type)
    destination = directory / f'{filename}{extension}'
    directory.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.part')
    temporary.write_bytes(content)
    temporary.replace(destination)
    return destination, True


def main():
    parser = argparse.ArgumentParser(description='Загрузка главных фотографий организаций 2GIS')
    parser.add_argument('-i', '--input', type=Path, default=BASE_DIR / 'results' / 'parsed-chelyabinskaya_oblast-full.json')
    parser.add_argument('-o', '--output-dir', type=Path, default=BASE_DIR / 'photos')
    parser.add_argument('--overwrite', action='store_true', help='Повторно загрузить существующие фотографии')
    args = parser.parse_args()

    with args.input.open(encoding='utf-8-sig') as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError('Входной JSON должен содержать список организаций')

    downloaded = 0
    skipped = 0
    failed = 0
    for item in data:
        directory = get_photo_directory(item, args.output_dir)
        for url_field, filename in PHOTO_SOURCES:
            url = item.get(url_field)
            if not url:
                skipped += 1
                print(f'[пропущено] {item.get("name", "Без названия")}: поле {url_field} пустое')
                continue

            try:
                destination, was_downloaded = download_photo(url, directory, filename, args.overwrite)
            except (OSError, ValueError) as error:
                failed += 1
                print(f'[ошибка] {item.get("name", "Без названия")} ({url_field}): {error}', file=sys.stderr)
                continue

            if was_downloaded:
                downloaded += 1
                print(f'[загружено] {destination}')
            else:
                skipped += 1
                print(f'[пропущено] {destination}')

    print(f'Загружено: {downloaded}; пропущено: {skipped}; ошибок: {failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
