# -*- coding: utf-8 -*-
"""
Headless report formatting shared identically by v1 (Tk) and v2 (Qt).
"""
import math


def format_volume_report(r: dict, app_title: str) -> str:
    """Format calculation results dict into the standard user-facing text report."""
    is_tin = bool(r.get("custom_tin", False))
    method_line = (
        f"• Метод:                  {'TIN (прямой)':>16}\n"
        f"• Активных треугольников: {int(r.get('num_triangles', 0)):>10d}\n"
        if is_tin else
        f"• Метод:                  {'Интерполяция на сетке':>16}\n"
        f"• Расчетных узлов сетки:  {int(r.get('num_grid_points', 0)):>10d}\n"
        f"• Шаг сетки:              {float(r.get('grid_resolution', 0)):>10.3f} м\n"
    )

    area_label = "Площадь контура (2D):"
    if r["area_2d"] != r.get("boundary_area_2d", r["area_2d"]):
        area_label = "Площадь расчёта (2D):"
    overlap_note = ""
    raw_ratio = r.get("overlap_ratio", 1.0)
    try:
        overlap_ratio = float(raw_ratio)
    except (TypeError, ValueError):
        overlap_ratio = 1.0
    if not math.isfinite(overlap_ratio):
        overlap_ratio = 1.0

    if r.get("extrapolated", False):
        strict_area = float(r.get("strict_overlap_area_2d", r.get("area_2d", 0.0)))
        bnd_area = float(r.get("boundary_area_2d", r.get("area_2d", 0.0)))
        strict_v = r.get("strict_v_net")
        strict_v_line = (
            f"• Строгий объём (без экстр.): {float(strict_v):>9.3f} м³\n"
            if strict_v is not None else ""
        )
        overlap_note = (
            f"\n[!] Экстраполяция краёв (смещённые грани)\n"
            f"• Перекрытие (строго):    {overlap_ratio * 100:>9.1f} %\n"
            f"• Общая область (2D):     {strict_area:>10.3f} / {bnd_area:.3f} м²\n"
            + strict_v_line
        )
    elif overlap_ratio < 0.9999:
        bnd_area = float(r.get("boundary_area_2d", r.get("area_2d", 0.0)))
        overlap_note = (
            f"\n[!] Расчёт только в области перекрытия\n"
            f"• Перекрытие (строго):    {overlap_ratio * 100:>9.1f} %\n"
            f"• Площадь контура (2D):   {bnd_area:>10.3f} м²\n"
        )

    return (
        f"=== {app_title} ===\n"
        f"=== РЕЗУЛЬТАТЫ РАСЧЕТА ОБЪЕМА ===\n"
        f"• Объем насыпи (Fill):    {r['v_fill']:>10.3f} м³\n"
        f"• Объем выемки (Cut):     {r['v_cut']:>10.3f} м³\n"
        f"------------------------------------\n"
        f"• ИТОГОВЫЙ ОБЪЕМ (Net):   {r['v_net']:>10.3f} м³\n\n"
        f"• {area_label:<24}{r['area_2d']:>10.3f} м²\n"
        f"• Площадь верха (3D):     {r['top_area_3d']:>10.3f} м²\n"
        f"• Площадь низа (3D):      {r['bot_area_3d']:>10.3f} м²\n\n"
        f"• Средняя мощность слоя:  {r['avg_thickness']:>10.3f} м\n"
        f"• Макс. мощность слоя:    {r['max_thickness']:>10.3f} м\n"
        f"• Мин. мощность слоя:     {r['min_thickness']:>10.3f} м\n"
        + method_line
        + overlap_note
    )
