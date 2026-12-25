import argparse
import csv
import json
import re
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
YEAR_PATTERN = re.compile(r'20\d{2}')


def get_column_value(item, key):
    if key is None:
        return ''
    value = item.get(key, '')
    if key != 'services' or not value:
        return value
    return ', '.join(
        service.strip()
        for service in value.split(',')
        if service.strip() and not YEAR_PATTERN.search(service)
    )


CSV_COLUMNS = (
    ('Город', 'city'),
    ('Название', 'name'),
    ('Описание', 'services'),
    ('Тип заведения', 'establishment_type'),
    ('Услуги', 'description'),
    ('Адрес', 'address'),
    ('Номер телефона', 'phone'),
    ('Время работы', 'working_hours'),
    ('Кол-во фото', 'photos_count'),
    ('Ссылка на папку с фото', 'photo_album_url'),
    ('Дата сбора', 'collected_at'),
    ('ID', 'id'),
)


def convert_file(input_path, output_path):
    with input_path.open(encoding='utf-8-sig') as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError('Входной JSON должен содержать список организаций')

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[column for column, _ in CSV_COLUMNS],
            delimiter=';',
            quotechar='"',
            doublequote=True,
            quoting=csv.QUOTE_MINIMAL,
        )
        writer.writeheader()
        for item in data:
            writer.writerow({
                column: get_column_value(item, key)
                for column, key in CSV_COLUMNS
            })

    return len(data)


def main():
    parser = argparse.ArgumentParser(description='Конвертация JSON парсера 2GIS в CSV')
    parser.add_argument('-i', '--input', type=Path, default=BASE_DIR / 'results' / 'parsed-krasnodar-full.json')
    parser.add_argument('-o', '--output', type=Path, default=BASE_DIR / 'results' / 'converted-krasnodar-full.csv')
    args = parser.parse_args()

    count = convert_file(args.input, args.output)
    print(f'Создан {args.output} с {count} записями')


if __name__ == '__main__':
    main()
