# -*- coding: utf-8 -*-
"""
Модуль для парсинга геодезических координат.

Правила автоматического распознавания:
1) Координата X (Север) — ровно 6 знаков до десятичного разделителя (например 439007.646).
2) Координата Y (Восток) — ровно 7 знаков до десятичного разделителя (например 2281305.861).
3) Высота Z / H — 3 или меньше знаков до разделителя, идет сразу после пары координат (может быть отрицательной).
4) Поддержка пользовательского переопределения колонок (column_mapping).
"""

import csv
import math
from dataclasses import dataclass
from typing import List, Optional, Tuple, Dict, Any

def _parse_finite_float(val_str: str) -> float:
    """Преобразует строку в конечный float (поддерживает десятичную запятую). Отклоняет NaN/Inf и пустые строки."""
    s = val_str.strip()
    if not s:
        raise ValueError("Пустое числовое значение")
    val = float(s.replace(',', '.'))
    if not math.isfinite(val):
        raise ValueError(f"Неконечное числовое значение: {val_str!r}")
    return val

def _split_survey_line(line: str) -> List[str]:
    """Определяет основной разделитель полей и разбивает строку с сохранением пустых колонок."""
    if '\t' in line:
        return [p.strip().lstrip('\ufeff') for p in next(csv.reader([line], delimiter='\t'))]
    if ';' in line:
        return [p.strip().lstrip('\ufeff') for p in next(csv.reader([line], delimiter=';'))]
    if ',' in line:
        ws_parts = line.split()
        # Пробелы как разделитель полей, а запятая — десятичный разделитель (напр. "1 439007,646 2281305,861 198,5")
        if len(ws_parts) >= 3 and not any(tok.endswith(',') or tok.startswith(',') for tok in ws_parts) and '"' not in line:
            return [p.strip().lstrip('\ufeff') for p in ws_parts]
        return [p.strip().lstrip('\ufeff') for p in next(csv.reader([line], delimiter=','))]
    return [p.strip().lstrip('\ufeff') for p in line.split()]

@dataclass
class GeoPoint:
    id: str
    x: float  # Север X (6 знаков до точки)
    y: float  # Восток Y (7 знаков до точки)
    h: float  # Высота Z/H (<= 3 знаков до точки)
    raw_line: str = ""
    surface_type: str = "auto"  # "top", "bottom", "boundary", "auto"

def _get_integer_digits_count(val_str: str) -> int:
    """Возвращает количество цифр в целой части числа (до точки или запятой).
    Обрабатывает научную нотацию (e.g. 1.25e+06 → 7 цифр)."""
    s = val_str.strip().lstrip('+-')
    # Научная нотация → вычисляем реальное кол-во знаков
    if 'e' in s.lower():
        try:
            num = abs(float(s.replace(',', '.')))
            if num == 0:
                return 1
            s = f"{num:.0f}"
            return len(s)
        except ValueError:
            pass
    # Обычное число: находим разделитель целой/дробной части
    for sep in ('.', ','):
        pos = s.find(sep)
        if pos != -1:
            return sum(c.isdigit() for c in s[:pos])
    return sum(c.isdigit() for c in s)

def parse_line(line: str, column_mapping: Optional[Dict[str, int]] = None) -> Optional[GeoPoint]:
    line = line.rstrip('\r\n').lstrip('\ufeff')
    if not line.strip():
        return None
    stripped_l = line.lstrip()
    if stripped_l.startswith('#') or stripped_l.startswith('//'):
        return None

    try:
        parts = _split_survey_line(line)
    except Exception:
        return None

    if not parts or all(p == "" for p in parts):
        return None

    # Если задан явный маппинг колонок от пользователя:
    if column_mapping:
        try:
            id_idx = column_mapping.get("id", 0)
            x_idx = column_mapping.get("x", 1)
            y_idx = column_mapping.get("y", 2)
            z_idx = column_mapping.get("z", 3)

            if x_idx < 0 or y_idx < 0 or z_idx < 0:
                return None
            x_val = _parse_finite_float(parts[x_idx])
            y_val = _parse_finite_float(parts[y_idx])
            z_val = _parse_finite_float(parts[z_idx])
            pt_id = parts[id_idx] if 0 <= id_idx < len(parts) and parts[id_idx] else str(1)
            return GeoPoint(id=str(pt_id), x=x_val, y=y_val, h=z_val, raw_line=line)
        except (IndexError, ValueError, KeyError):
            return None

    # Автоматическое распознавание по правилам знаков до разделителя
    numbers_with_indices = []
    for i, p in enumerate(parts):
        if not p or ':' in p:
            continue
        p_norm = p.strip().replace(',', '.')
        try:
            raw_val = float(p_norm)
        except ValueError:
            continue
        if not math.isfinite(raw_val):
            # Строка содержит явное NaN/Inf значение — отклоняем целиком, чтобы не подхватить ID как высоту
            return None
        digits_before = _get_integer_digits_count(p)
        numbers_with_indices.append((i, raw_val, digits_before, p))

    if len(numbers_with_indices) < 3:
        return None

    x_val = None
    y_val = None
    h_val = None
    x_idx = -1
    y_idx = -1

    # Один проход: ищем X (6 цифр), Y (7 цифр) по правилам разрядности
    for idx, num, digits, _ in numbers_with_indices:
        if digits == 6 and x_val is None:
            x_val, x_idx = num, idx
        elif digits == 7 and y_val is None:
            y_val, y_idx = num, idx

    # Ищем Z/H: <=3 цифр, после координат; не подхватываем числовой ID (idx == 0) как высоту
    if x_val is not None and y_val is not None:
        max_coord_idx = max(x_idx, y_idx)
        min_coord_idx = min(x_idx, y_idx)
        id_like_first = (min_coord_idx >= 1) and (
            len(parts) >= 4
            or ('.' not in parts[0] and ',' not in parts[0])
        )
        for idx, num, digits, _ in numbers_with_indices:
            if idx > max_coord_idx and digits <= 3:
                h_val = num
                break
        if h_val is None:
            for idx, num, digits, _ in numbers_with_indices:
                if idx != x_idx and idx != y_idx and digits <= 3:
                    if id_like_first and idx == 0:
                        continue
                    h_val = num
                    break

    # Резервный поиск по диапазону значений, если знаки нестандартные
    if x_val is None or y_val is None or h_val is None:
        for idx, num, digits, _ in numbers_with_indices:
            if x_val is None and idx != y_idx and (100000 <= abs(num) < 1000000 or digits == 6):
                x_val, x_idx = num, idx
            elif y_val is None and idx != x_idx and (abs(num) >= 1000000 or digits == 7):
                y_val, y_idx = num, idx
        if x_val is not None and y_val is not None and h_val is None:
            min_coord_idx = min(x_idx, y_idx)
            id_like_first = (min_coord_idx >= 1) and (
                len(parts) >= 4
                or ('.' not in parts[0] and ',' not in parts[0])
            )
            for idx, num, digits, _ in numbers_with_indices:
                if idx != x_idx and idx != y_idx:
                    if id_like_first and idx == 0:
                        continue
                    h_val = num
                    break

    if x_val is None or y_val is None or h_val is None:
        return None

    pt_id = parts[0]
    if len(parts) > 1 and 0 < x_idx and 0 < y_idx:
        min_c_idx = min(x_idx, y_idx)
        if min_c_idx >= 2 and not parts[1].replace('.', '').replace('-', '').isdigit() and ':' not in parts[1]:
            pt_id = f"{parts[0]}_{parts[1]}"

    if not (math.isfinite(x_val) and math.isfinite(y_val) and math.isfinite(h_val)):
        return None

    return GeoPoint(id=str(pt_id), x=float(x_val), y=float(y_val), h=float(h_val), raw_line=line)

def read_text_auto_encoding(filepath: str, encoding: Optional[str] = None) -> str:
    """Читает текстовый файл со строгим автоопределением кодировки (UTF-8 BOM / UTF-16 BOM / UTF-8 / CP1251)."""
    with open(filepath, 'rb') as bf:
        raw = bf.read()

    if encoding is not None:
        return raw.decode(encoding)
    if raw.startswith(b'\xef\xbb\xbf'):
        return raw.decode('utf-8-sig')
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        return raw.decode('utf-16')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp1251')

def load_points_from_file(filepath: str,
                          column_mapping: Optional[Dict[str, int]] = None,
                          encoding: Optional[str] = None) -> List[GeoPoint]:
    text = read_text_auto_encoding(filepath, encoding=encoding)

    points = []
    for line in text.splitlines():
        pt = parse_line(line, column_mapping=column_mapping)
        if pt:
            points.append(pt)
    return points

