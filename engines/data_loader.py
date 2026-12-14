from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

import pandas as pd
import streamlit as st

NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "gl-cor": "http://www.xbrl.org/2003/linkbase",
    "gl-bus": "http://www.xbrl.org/int/gl/bus/2006-10-25",
    "gl-muc": "http://www.xbrl.org/int/gl/muc/2006-10-25",
}


def _to_float(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val) if pd.notna(val) else 0.0
    s = str(val).strip()
    if not s:
        return 0.0
    s = re.sub(r"[^\d,.-]", "", s)
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _parse_single_xml(raw_bytes: bytes, file_name: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    root = ET.fromstring(raw_bytes)
    root_tag = root.tag.split("}")[-1].lower()

    # UBL-TR Fatura (e-Fatura / e-Arşiv)
    if "invoice" in root_tag:
        inv_id = (root.findtext(".//cbc:ID", namespaces=NS) or file_name).strip()
        issue_date = (root.findtext(".//cbc:IssueDate", namespaces=NS) or "").strip()
        inv_type = (root.findtext(".//cbc:InvoiceTypeCode", namespaces=NS) or "SATIS").strip()
        currency = (root.findtext(".//cbc:DocumentCurrencyCode", namespaces=NS) or "TRY").strip()

        supplier_name = (
            root.findtext(".//cac:AccountingSupplierParty//cac:PartyName//cbc:Name", namespaces=NS)
            or root.findtext(".//cac:AccountingSupplierParty//cac:PartyLegalEntity//cbc:RegistrationName", namespaces=NS)
            or ""
        ).strip()
        supplier_vkn = (
            root.findtext(".//cac:AccountingSupplierParty//cac:PartyIdentification//cbc:ID", namespaces=NS)
            or ""
        ).strip()

        customer_name = (
            root.findtext(".//cac:AccountingCustomerParty//cac:PartyName//cbc:Name", namespaces=NS)
            or root.findtext(".//cac:AccountingCustomerParty//cac:PartyLegalEntity//cbc:RegistrationName", namespaces=NS)
            or ""
        ).strip()
        customer_vkn = (
            root.findtext(".//cac:AccountingCustomerParty//cac:PartyIdentification//cbc:ID", namespaces=NS)
            or ""
        ).strip()

        matrah = _to_float(root.findtext(".//cac:LegalMonetaryTotal//cbc:TaxExclusiveAmount", namespaces=NS))
        kdv_tutar = _to_float(root.findtext(".//cac:TaxTotal//cbc:TaxAmount", namespaces=NS))
        genel_toplam = _to_float(root.findtext(".//cac:LegalMonetaryTotal//cbc:TaxInclusiveAmount", namespaces=NS))
        if genel_toplam == 0.0 and (matrah != 0.0 or kdv_tutar != 0.0):
            genel_toplam = matrah + kdv_tutar

        yon = "ALIS" if any(k in file_name.lower() for k in ["alis", "alış", "purchase", "191"]) else "SATIS"

        inv_row = {
            "Dosya": file_name,
            "Yon": yon,
            "BelgeNo": inv_id,
            "Tarih": issue_date,
            "Tur": inv_type,
            "ParaBirimi": currency,
            "Satici": supplier_name,
            "SaticiVKN": supplier_vkn,
            "Alici": customer_name,
            "AliciVKN": customer_vkn,
            "Matrah": matrah,
            "KDV": kdv_tutar,
            "GenelToplam": genel_toplam,
        }

        line_rows: list[dict[str, Any]] = []
        for idx, line in enumerate(root.findall(".//cac:InvoiceLine", namespaces=NS), start=1):
            item_name = (
                line.findtext(".//cac:Item//cbc:Name", namespaces=NS)
                or line.findtext(".//cac:Item//cbc:Description", namespaces=NS)
                or ""
            ).strip()
            qty = _to_float(line.findtext(".//cbc:InvoicedQuantity", namespaces=NS))
            unit_code = (line.find(".//cbc:InvoicedQuantity", namespaces=NS).attrib.get("unitCode") if line.find(".//cbc:InvoicedQuantity", namespaces=NS) is not None else "") or "C62"
            line_amt = _to_float(line.findtext(".//cbc:LineExtensionAmount", namespaces=NS))
            vat_pct = _to_float(line.findtext(".//cac:TaxTotal//cac:TaxSubtotal//cbc:Percent", namespaces=NS))
            line_vat = _to_float(line.findtext(".//cac:TaxTotal//cac:TaxSubtotal//cbc:TaxAmount", namespaces=NS))
            line_rows.append({
                "Dosya": file_name,
                "Yon": yon,
                "BelgeNo": inv_id,
                "Tarih": issue_date,
                "Satici": supplier_name,
                "SaticiVKN": supplier_vkn,
                "Alici": customer_name,
                "Sira": idx,
                "Aciklama70": item_name[:70],
                "Miktar": qty,
                "BirimKod": unit_code,
                "SatirMatrah": line_amt,
                "KDV_Oran": vat_pct,
                "SatirKDV": line_vat,
            })
        return [inv_row], line_rows, []

    # e-Defter Yevmiye / Defter-i Kebir XML
    journal_rows: list[dict[str, Any]] = []
    for entry in root.iter():
        if entry.tag.split("}")[-1].lower() in ("entryheader",):
            continue
        if entry.tag.split("}")[-1].lower() in ("entrydetail",):
            acc_id = ""
            acc_name = ""
            amount = 0.0
            dc = ""
            desc = ""
            post_date = ""
            for child in entry.iter():
                tag = child.tag.split("}")[-1].lower()
                txt = (child.text or "").strip()
                if tag in ("accountmainid", "accountsubid") and txt and not acc_id:
                    acc_id = txt
                elif tag in ("accountmaindescription", "accountsubdescription") and txt and not acc_name:
                    acc_name = txt
                elif tag == "amount" and txt:
                    amount = _to_float(txt)
                elif tag in ("debitcreditcode", "drcr") and txt:
                    dc = txt.upper()
                elif tag in ("detailcomment", "lineexplanation", "description") and txt and not desc:
                    desc = txt
                elif tag in ("postingdate", "entrydate") and txt and not post_date:
                    post_date = txt

            if acc_id or amount != 0.0:
                borc = amount if dc in ("D", "DEBIT", "B", "BORC") else (amount if amount > 0 and dc == "" else 0.0)
                alacak = amount if dc in ("C", "CREDIT", "A", "ALACAK") else (abs(amount) if amount < 0 and dc == "" else 0.0)
                journal_rows.append({
                    "Dosya": file_name,
                    "Tarih": post_date,
                    "YevmiyeNo": re.sub(r"\D", "", file_name) or file_name,
                    "HesapKodu": acc_id,
                    "HesapAdi": acc_name,
                    "Aciklama": desc,
                    "Borc": borc,
                    "Alacak": alacak,
                    "Net": borc - alacak,
                })

    return [], [], journal_rows


def _normalize_tabular_df(df: pd.DataFrame, file_name: str) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(c).strip() for c in out.columns]
    col_map = {c.lower(): c for c in out.columns}

    def pick(*candidates: str) -> str | None:
        for cand in candidates:
            for k, orig in col_map.items():
                if cand in k:
                    return orig
        return None

    c_acc = pick("hesap kod", "hesapkodu", "hesap_kodu", "account", "kod")
    c_acc_name = pick("hesap ad", "hesapadi", "hesap_adi", "unvan", "firma", "satıcı", "satici")
    c_borc = pick("borç", "borc", "debit")
    c_alacak = pick("alacak", "credit")
    c_matrah = pick("matrah", "tutar", "net")
    c_kdv = pick("kdv", "vat")
    c_aciklama = pick("açıklama", "aciklama", "description", "kalem")
    c_tarih = pick("tarih", "date")
    c_belge = pick("fatura", "belge", "yevmiye", "fiş", "fis")

    if c_borc:
        out["Borc"] = out[c_borc].apply(_to_float)
    elif c_matrah:
        out["Borc"] = out[c_matrah].apply(_to_float)
    else:
        out["Borc"] = 0.0

    if c_alacak:
        out["Alacak"] = out[c_alacak].apply(_to_float)
    else:
        out["Alacak"] = 0.0

    out["Net"] = out["Borc"] - out["Alacak"]
    out["Matrah"] = out[c_matrah].apply(_to_float) if c_matrah else out["Borc"]
    out["KDV"] = out[c_kdv].apply(_to_float) if c_kdv else 0.0
    out["HesapKodu"] = out[c_acc].astype(str).str.strip() if c_acc else ""
    out["HesapAdi"] = out[c_acc_name].astype(str).str.strip() if c_acc_name else ""
    out["Aciklama"] = out[c_aciklama].astype(str).str.strip() if c_aciklama else ""
    out["Tarih"] = out[c_tarih].astype(str).str.strip() if c_tarih else ""
    out["BelgeNo"] = out[c_belge].astype(str).str.strip() if c_belge else ""
    out["KaynakDosya"] = file_name
    return out


@st.cache_data(show_spinner=False)
def _load_cached_payload(file_items: tuple[tuple[str, bytes], ...]) -> dict[str, Any]:
    invoices: list[dict[str, Any]] = []
    invoice_lines: list[dict[str, Any]] = []
    journal_frames: list[pd.DataFrame] = []
    raw_tables: list[pd.DataFrame] = []
    errors: list[str] = []

    def process_bytes(name: str, content: bytes) -> None:
        lname = name.lower()
        if lname.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as zf:
                    for info in zf.infolist():
                        if not info.is_dir():
                            process_bytes(f"{name}/{info.filename}", zf.read(info.filename))
            except Exception as exc:
                errors.append(f"ZIP okuma hatası ({name}): {exc}")
        elif lname.endswith(".xml"):
            try:
                inv_r, line_r, jour_r = _parse_single_xml(content, name)
                invoices.extend(inv_r)
                invoice_lines.extend(line_r)
                if jour_r:
                    journal_frames.append(pd.DataFrame(jour_r))
            except Exception as exc:
                errors.append(f"XML okuma hatası ({name}): {exc}")
        elif lname.endswith(".csv"):
            try:
                df_c = pd.read_csv(io.BytesIO(content))
                norm = _normalize_tabular_df(df_c, name)
                raw_tables.append(norm)
                if norm["HesapKodu"].str.len().gt(0).any():
                    journal_frames.append(norm)
            except Exception as exc:
                errors.append(f"CSV okuma hatası ({name}): {exc}")
        elif lname.endswith(".xlsx") or lname.endswith(".xls"):
            try:
                df_x = pd.read_excel(io.BytesIO(content))
                norm = _normalize_tabular_df(df_x, name)
                raw_tables.append(norm)
                if norm["HesapKodu"].str.len().gt(0).any():
                    journal_frames.append(norm)
            except Exception as exc:
                errors.append(f"Excel okuma hatası ({name}): {exc}")

    for fname, blob in file_items:
        process_bytes(fname, blob)

    df_invoices = pd.DataFrame(invoices)
    df_lines = pd.DataFrame(invoice_lines)
    df_journal = pd.concat(journal_frames, ignore_index=True) if journal_frames else pd.DataFrame()
    df_tables = pd.concat(raw_tables, ignore_index=True) if raw_tables else pd.DataFrame()

    if not df_journal.empty:
        for col in ("Borc", "Alacak", "Net"):
            if col not in df_journal.columns:
                df_journal[col] = 0.0
            df_journal[col] = pd.to_numeric(df_journal[col], errors="coerce").fillna(0.0)
        df_journal["Net"] = df_journal["Borc"] - df_journal["Alacak"]
        if "HesapKodu" not in df_journal.columns:
            df_journal["HesapKodu"] = ""
        df_journal["HesapKodu"] = df_journal["HesapKodu"].astype(str).str.strip()

    return {
        "invoices": df_invoices,
        "invoice_lines": df_lines,
        "journal": df_journal,
        "tables": df_tables,
        "errors": errors,
    }


def load_uploaded_files(uploaded_files: list[Any] | None) -> dict[str, Any]:
    if not uploaded_files:
        return {
            "invoices": pd.DataFrame(),
            "invoice_lines": pd.DataFrame(),
            "journal": pd.DataFrame(),
            "tables": pd.DataFrame(),
            "errors": [],
        }
    payload = tuple((f.name, f.getvalue()) for f in uploaded_files)
    return _load_cached_payload(payload)
def build_uploaded_inventory(
    uploaded_files: list[Any] | None,
    data: dict[str, Any],
) -> pd.DataFrame:
    if not uploaded_files:
        return pd.DataFrame()

    df_inv = data.get("invoices", pd.DataFrame())
    df_lines = data.get("invoice_lines", pd.DataFrame())
    df_j = data.get("journal", pd.DataFrame())
    df_tab = data.get("tables", pd.DataFrame())
    errors = data.get("errors", [])

    rows: list[dict[str, Any]] = []
    for idx, f in enumerate(uploaded_files, start=1):
        fname = getattr(f, "name", f"dosya_{idx}")
        raw_bytes = f.getvalue() if hasattr(f, "getvalue") else b""
        size_kb = round(len(raw_bytes) / 1024.0, 2)
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""

        inv_cnt = int(df_inv["Dosya"].astype(str).str.contains(fname, regex=False).sum()) if not df_inv.empty and "Dosya" in df_inv.columns else 0
        line_cnt = int(df_lines["Dosya"].astype(str).str.contains(fname, regex=False).sum()) if not df_lines.empty and "Dosya" in df_lines.columns else 0

        j_cnt = 0
        borc_sum = 0.0
        alacak_sum = 0.0
        if not df_j.empty:
            j_mask = pd.Series(False, index=df_j.index)
            if "Dosya" in df_j.columns:
                j_mask = j_mask | df_j["Dosya"].astype(str).str.contains(fname, regex=False)
            if "KaynakDosya" in df_j.columns:
                j_mask = j_mask | df_j["KaynakDosya"].astype(str).eq(fname)
            sub_j = df_j[j_mask]
            j_cnt = int(len(sub_j))
            if not sub_j.empty:
                borc_sum = round(float(pd.to_numeric(sub_j.get("Borc", 0.0), errors="coerce").fillna(0.0).sum()), 2)
                alacak_sum = round(float(pd.to_numeric(sub_j.get("Alacak", 0.0), errors="coerce").fillna(0.0).sum()), 2)

        matrah_sum = 0.0
        kdv_sum = 0.0
        if not df_inv.empty and "Dosya" in df_inv.columns:
            sub_inv = df_inv[df_inv["Dosya"].astype(str).str.contains(fname, regex=False)]
            if not sub_inv.empty:
                matrah_sum = round(float(pd.to_numeric(sub_inv.get("Matrah", 0.0), errors="coerce").fillna(0.0).sum()), 2)
                kdv_sum = round(float(pd.to_numeric(sub_inv.get("KDV", 0.0), errors="coerce").fillna(0.0).sum()), 2)

        tab_cnt = int(df_tab["KaynakDosya"].astype(str).eq(fname).sum()) if not df_tab.empty and "KaynakDosya" in df_tab.columns else 0
        has_err = any(fname in str(e) for e in errors)

        rows.append({
            "Sira": idx,
            "DosyaAdi": fname,
            "Tur": ext.upper(),
            "Boyut_KB": size_kb,
            "FaturaAdet": inv_cnt,
            "KalemSatir": line_cnt,
            "YevmiyeSatir": j_cnt,
            "TabloSatir": tab_cnt,
            "Matrah_TL": matrah_sum,
            "KDV_TL": kdv_sum,
            "Borc_TL": borc_sum,
            "Alacak_TL": alacak_sum,
            "Durum": "Uyarili" if has_err else "Yuklendi",
        })

    return pd.DataFrame(rows)
