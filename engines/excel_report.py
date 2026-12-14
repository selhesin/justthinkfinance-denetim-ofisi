from __future__ import annotations

import io
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


def _write_df_sheet(wb: Workbook, title: str, df: pd.DataFrame, header_fill: PatternFill, header_font: Font) -> None:
    ws = wb.create_sheet(title=title[:31])
    if df is None or df.empty:
        ws.append(["Veri bulunamadı"])
        return

    ws.append(list(df.columns))
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for _, row in df.iterrows():
        ws.append([None if pd.isna(v) else v for v in row.tolist()])

    for col in ws.columns:
        col_letter = col[0].column_letter
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 42)


def build_excel_dashboard(
    kpi_rows: list[dict[str, object]],
    sheets_map: dict[str, pd.DataFrame],
) -> bytes:
    wb = Workbook()
    navy_fill = PatternFill(start_color="0B132B", end_color="0B132B", fill_type="solid")
    ice_fill = PatternFill(start_color="E6F0FA", end_color="E6F0FA", fill_type="solid")
    white_bold = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=14, bold=True, color="0B132B")
    bold_font = Font(name="Calibri", size=11, bold=True, color="0B132B")

    ws_dash = wb.active
    ws_dash.title = "Dashboard_Ozet"
    ws_dash["A1"] = "JustThinkFinance - Denetim, KDV & Risk Dashboard"
    ws_dash["A1"].font = title_font

    ws_dash["A3"] = "Gösterge / Metrik"
    ws_dash["B3"] = "Değer"
    for cell in (ws_dash["A3"], ws_dash["B3"]):
        cell.fill = navy_fill
        cell.font = white_bold

    r_idx = 4
    for item in kpi_rows:
        ws_dash.cell(row=r_idx, column=1, value=str(item.get("Metrik", ""))).font = bold_font
        ws_dash.cell(row=r_idx, column=2, value=item.get("Deger", ""))
        if r_idx % 2 == 0:
            ws_dash.cell(row=r_idx, column=1).fill = ice_fill
            ws_dash.cell(row=r_idx, column=2).fill = ice_fill
        r_idx += 1

    ws_dash.column_dimensions["A"].width = 38
    ws_dash.column_dimensions["B"].width = 24

    for sheet_name, df in sheets_map.items():
        _write_df_sheet(wb, sheet_name, df, navy_fill, white_bold)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
