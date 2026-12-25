# -*- coding: utf-8 -*-
"""
Создание релизного zip-архива дистрибутива GeoVolumePro.
Формат имени архива: GeoVolumePro_v{VERSION}_win64.zip
"""
import os
import re
import shutil
import tempfile
import zipfile
from typing import Optional


def get_app_version(base_dir: Optional[str] = None) -> str:
    """Извлекает номер версии из app_utils.py."""
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    app_utils_path = os.path.join(base_dir, "app_utils.py")
    if os.path.exists(app_utils_path):
        with open(app_utils_path, "r", encoding="utf-8") as f:
            match = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', f.read())
            if match:
                return match.group(1)
    return "1.0.0"


def create_dist_archive(base_dir: Optional[str] = None, dist_dir: Optional[str] = None) -> Optional[str]:
    """
    Создает релизный zip-архив в папке dist:
    dist/GeoVolumePro_v{VERSION}_win64.zip
    содержит корневую папку GeoVolumePro со всеми исполняемыми файлами и ресурсами.
    """
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    if dist_dir is None:
        dist_dir = os.path.join(base_dir, "dist")

    app_dir = os.path.join(dist_dir, "GeoVolumePro")
    if not os.path.isdir(app_dir):
        print(f"Директория приложения не найдена: {app_dir}")
        return None

    version = get_app_version(base_dir)
    archive_basename = f"GeoVolumePro_v{version}_win64"
    zip_path = os.path.join(dist_dir, f"{archive_basename}.zip")

    # Собираем новый архив во временной директории на том же диске,
    # проверяем целостность и только потом атомарно заменяем прежний релиз.
    tmp_dir = tempfile.mkdtemp(prefix=".pkg_tmp_", dir=dist_dir)
    try:
        tmp_base = os.path.join(tmp_dir, archive_basename)
        out_tmp = shutil.make_archive(tmp_base, "zip", root_dir=dist_dir, base_dir="GeoVolumePro")
        if not os.path.isfile(out_tmp):
            return None

        with zipfile.ZipFile(out_tmp, "r") as zf:
            file_entries = [info for info in zf.infolist() if not info.is_dir()]
            if not file_entries:
                raise ValueError("Сформированный релизный архив не содержит файлов")
            if not all(info.filename.startswith("GeoVolumePro/") for info in file_entries):
                raise ValueError("Нарушена корневая структура релизного архива (ожидается GeoVolumePro/)")
            exe_entries = [info for info in file_entries if info.filename == "GeoVolumePro/GeoVolumePro.exe" and info.file_size > 0]
            if not exe_entries:
                raise ValueError("В релизном архиве отсутствует или пуст обязательный файл GeoVolumePro/GeoVolumePro.exe")
            bad_entry = zf.testzip()
            if bad_entry is not None:
                raise zipfile.BadZipFile(f"Поврежденный файл в новом архиве: {bad_entry}")

        os.replace(out_tmp, zip_path)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    if os.path.exists(zip_path):
        size_mb = os.path.getsize(zip_path) / (1024 * 1024)
        print(f"Создан релизный архив: {zip_path} ({size_mb:.1f} МБ)")
        return zip_path
    return None


if __name__ == "__main__":
    create_dist_archive()
