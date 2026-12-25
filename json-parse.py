import argparse
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DAY_ORDER = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
CYRILLIC_TO_LATIN = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'j', 'к': 'k', 'л': 'l', 'м': 'm',
    'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'h', 'ц': 'c', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
}


def transliterate_slug(value, fallback):
    value = unicodedata.normalize('NFKC', value or '')
    value = ''.join(CYRILLIC_TO_LATIN.get(char.lower(), char) for char in value)
    value = re.sub(r'[^a-zA-Z0-9]+', '_', value).strip('_').lower()
    return value or fallback


def get_local_photo_path(item, filename='main_photo.jpg'):
    city = transliterate_slug(get_city(item), 'unknown_city')
    name_source = (item.get('name_ex') or {}).get('primary') or item.get('name')
    name = transliterate_slug(name_source, 'unknown_name')
    address = transliterate_slug(item.get('address_name'), 'unknown_address')
    return Path('photos') / city / name / address / filename


def get_city(item):
    for division in item.get('adm_div') or []:
        if division.get('type') == 'city':
            return division.get('city_alias') or division.get('name') or ''
    return item.get('city_alias') or ''


def get_phone(item):
    for group in item.get('contact_groups') or []:
        for contact in group.get('contacts') or []:
            if contact.get('type') == 'phone':
                return contact.get('value') or contact.get('text') or contact.get('print_text') or ''

    phones = item.get('phones') or []
    if phones:
        phone = phones[0]
        if isinstance(phone, dict):
            return phone.get('value') or phone.get('text') or ''
        return str(phone)
    return ''


def get_schedule(item):
    schedule = item.get('schedule') or {}
    if not isinstance(schedule, dict):
        return ''

    parts = []
    ordered_days = DAY_ORDER + tuple(day for day in schedule if day not in DAY_ORDER)
    for day in ordered_days:
        day_data = schedule.get(day)
        if not isinstance(day_data, dict):
            continue
        intervals = []
        for hours in day_data.get('working_hours') or []:
            from_time = hours.get('from', '')
            to_time = hours.get('to', '')
            if from_time or to_time:
                intervals.append(f'{from_time}-{to_time}')
        if intervals:
            parts.append(f'{day}: {", ".join(intervals)}')
    return '; '.join(parts)


def get_photo_album(item, subtype='common'):
    albums = [
        content for content in item.get('external_content') or []
        if content.get('type') == 'photo_album'
    ]
    album = next((album for album in albums if album.get('subtype') == subtype), None)
    if album is None and subtype == 'common':
        return albums[0] if albums else {}
    return album or {}


def get_photos_count(item, album):
    if album.get('count') is not None:
        return album['count']
    photos = item.get('photos') or item.get('images') or []
    return len(photos)


def convert_item(item, collection_date):
    album = get_photo_album(item)
    view_album = get_photo_album(item, 'view')
    firm_id = item.get('id') or ''
    page_link = f'https://2gis.com/firm/{firm_id}' if firm_id else ''
    rubrics = '; '.join(rubric.get('name', '') for rubric in item.get('rubrics') or [] if rubric.get('name'))
    services = ', '.join(
        attribute.get('name', '')
        for group in item.get('attribute_groups') or []
        for attribute in group.get('attributes') or []
        if attribute.get('name')
    )
    main_photo_url = album.get('main_photo_url') or item.get('main_photo_url') or ''

    return {
        'id': firm_id,
        'city': get_city(item),
        'name': (item.get('name_ex') or {}).get('primary') or item.get('name') or '',
        'description': rubrics,
        'establishment_type': item.get('poi_category') or '',
        'services': services,
        'address': item.get('address_name') or '',
        'phone': get_phone(item),
        'working_hours': get_schedule(item),
        'photos_count': get_photos_count(item, album),
        'main_photo_url': main_photo_url,
        'view_photo_url': view_album.get('main_photo_url') or '',
        'photo_album_url': get_local_photo_path(item).as_posix(),
        'view_photo_album_url': get_local_photo_path(item, 'view_photo.jpg').as_posix(),
        'page_url': page_link,
        'collected_at': collection_date,
    }


def convert_file(input_path, output_path):
    with input_path.open(encoding='utf-8-sig') as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError('Входной JSON должен содержать список организаций')

    collection_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    new_data = [convert_item(item, collection_date) for item in data]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', encoding='utf-8-sig') as file:
        json.dump(new_data, file, ensure_ascii=False, indent=2)

    return len(new_data)


def main():
    parser = argparse.ArgumentParser(description='Преобразование JSON парсера 2GIS в целевой формат')
    parser.add_argument('-i', '--input', type=Path, default=BASE_DIR / 'results' / 'chelyabinskaya_oblast.json')
    parser.add_argument('-o', '--output', type=Path, default=BASE_DIR / 'results' / 'parsed-chelyabinskaya_oblast-full.json')
    args = parser.parse_args()

    count = convert_file(args.input, args.output)
    print(f'Создан {args.output} с {count} записями')


if __name__ == '__main__':
    main()
