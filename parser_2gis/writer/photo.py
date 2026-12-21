from __future__ import annotations

import os
import re
import unicodedata
from typing import Optional

import requests

from ..logger import logger

# User-Agent для скачивания фото с серверов 2GIS
_PHOTO_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://2gis.ru/',
}

# Таблица транслитерации кириллицы → латиница (ГОСТ-ish / оба варианта)
_CYRILLIC_TO_LATIN = {
    'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
    'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
    'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
    'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
    'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya',
    'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'E',
    'Ж': 'Zh', 'З': 'Z', 'И': 'I', 'Й': 'Y', 'К': 'K', 'Л': 'L', 'М': 'M',
    'Н': 'N', 'О': 'O', 'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U',
    'Ф': 'F', 'Х': 'Kh', 'Ц': 'Ts', 'Ч': 'Ch', 'Ш': 'Sh', 'Щ': 'Shch',
    'Ъ': '', 'Ы': 'Y', 'Ь': '', 'Э': 'E', 'Ю': 'Yu', 'Я': 'Ya',
}


def translit(text: str) -> str:
    """Транслитерирует кириллицу в латиницу.

    Простая замена посимвольно без внешних зависимостей.
    """
    result = []
    for ch in text:
        result.append(_CYRILLIC_TO_LATIN.get(ch, ch))
    return ''.join(result)


def slugify(text: str, max_len: int = 60) -> str:
    """Превращает строку в безопасное имя папки.

    - Транслитерирует кириллицу
    - Оставляет только буквы, цифры, подчёркивание, дефис
    - Сжимает подряд идущие разделители
    - Обрезает до max_len символов
    """
    text = translit(text)
    # Заменяем всё, что не буква/цифра, на _
    text = re.sub(r'[^A-Za-z0-9_.-]', '_', text)
    # Сжимаем múltiрованные _
    text = re.sub(r'_+', '_', text)
    text = text.strip('_')
    return text[:max_len] or 'firma'


def unique_folder(base_dir: str, folder_name: str) -> str:
    """Возвращает уникальный путь к папке.

    Если `folder_name` уже существует, добавляет суффикс _1, _2 и т.д.
    """
    candidate = os.path.join(base_dir, folder_name)
    if not os.path.exists(candidate):
        return candidate

    counter = 1
    while True:
        candidate = os.path.join(base_dir, f'{folder_name}_{counter}')
        if not os.path.exists(candidate):
            return candidate
        counter += 1


class PhotoDownloader:
    """Скачивает фотографии организаций и сохраняет в отдельные папки.

    Структура: <output_dir>/<Город>_<Организация_транслит>[_N]/<фото>

    Args:
        output_dir: Базовая папка (рядом с файлом результата / парсером).
        photos_root: Имя корневой папки для всех фото (например 'photos').
    """

    def __init__(self, output_dir: str, photos_root: str = 'photos') -> None:
        self._output_dir = output_dir
        self._photos_root = photos_root
        self._abs_photos_root = os.path.join(output_dir, photos_root)
        os.makedirs(self._abs_photos_root, exist_ok=True)
        self._session = requests.Session()
        self._session.headers.update(_PHOTO_HEADERS)

    def download(self, photo_url: Optional[str],
                 city: Optional[str],
                 org_name: Optional[str],
                 firm_id: str) -> Optional[str]:
        """Скачивает фото и сохраняет в папку <Город>_<Организация>.

        Args:
            photo_url: URL фотографии.
            city: Город организации (для имени папки).
            org_name: Название организации (для имени папки).
            firm_id: Идентификатор филиала (для имени файла).

        Returns:
            Относительный путь к папке с фото (от output_dir) или None.
        """
        if not photo_url:
            return None

        # Формируем имя папки: Город_Организация
        city_slug = slugify(city or 'noname')
        org_slug = slugify(org_name or 'firm')
        folder_name = f'{city_slug}_{org_slug}'

        # Уникальная папка (обработка коллизий _1, _2 ...)
        folder_path = unique_folder(self._abs_photos_root, folder_name)
        os.makedirs(folder_path, exist_ok=True)

        # Скачиваем фото
        try:
            resp = self._session.get(photo_url, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.error('Не удалось скачать фото %s: %s', photo_url, e)
            return None

        content_type = resp.headers.get('Content-Type', '')
        if not content_type.startswith('image/'):
            logger.warning('URL %s вернул не изображение (Content-Type: %s), пропуск.',
                           photo_url, content_type)
            return None

        ext = self._guess_extension(photo_url)
        filename = f'{firm_id}{ext}'
        file_path = os.path.join(folder_path, filename)

        # Если файл уже есть — не перезаписываем
        if os.path.isfile(file_path):
            logger.debug('Фото уже существует: %s', file_path)
            return os.path.relpath(folder_path, self._output_dir)

        try:
            with open(file_path, 'wb') as f:
                f.write(resp.content)
        except OSError as e:
            logger.error('Не удалось сохранить фото %s: %s', file_path, e)
            return None

        logger.info('Фото скачано: %s -> %s', photo_url, file_path)
        return os.path.relpath(folder_path, self._output_dir)

    @staticmethod
    def _guess_extension(url: str) -> str:
        """Угадывает расширение файла по URL (по умолчанию .jpg)."""
        for ext in ('.jpg', '.jpeg', '.png', '.webp', '.gif'):
            if ext.lower() in url.lower():
                return ext
        return '.jpg'

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> 'PhotoDownloader':
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()