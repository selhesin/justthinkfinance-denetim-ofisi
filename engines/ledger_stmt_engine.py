from __future__ import annotations

import re
import pandas as pd


def query_ledger_accounts(df_j: pd.DataFrame, soru: str) -> pd.DataFrame:
    if df_j.empty:
        return pd.DataFrame()

    codes = re.findall(r"\b\d{2,3}\b", soru or "")
    work = df_j.copy()
    if codes:
        mask = pd.Series(False, index=work.index)
        for c in codes:
            mask = mask | work["HesapKodu"].astype(str).str.startswith(c)
        if mask.any():
            work = work[mask]

    grp = (
        work.groupby(["HesapKodu", "HesapAdi"], dropna=False, as_index=False)
        .agg(
            KayitAdet=("Borc", "count"),
            Borc=("Borc", "sum"),
            Alacak=("Alacak", "sum"),
        )
    )
    grp["Net"] = grp["Borc"] - grp["Alacak"]
    return grp.sort_values("Borc", ascending=False).reset_index(drop=True)


def run_vuk_audit(df_j: pd.DataFrame, df_inv: pd.DataFrame) -> pd.DataFrame:
    findings: list[dict[str, str]] = []

    if not df_j.empty and "HesapKodu" in df_j.columns:
        grp = query_ledger_accounts(df_j, "")
        for _, row in grp.iterrows():
            code = str(row["HesapKodu"])
            net = float(row["Net"])
            # Aktif hesapların (1xx-2xx) negatif neti veya pasif hesapların (3xx-4xx) pozitif neti
            if code.startswith(("1", "2")) and net < -0.01:
                findings.append({
                    "Kontrol": "Ters Bakiye (Aktif Hesap)",
                    "Hesap": f"{code} - {row['HesapAdi']}",
                    "Bulgu": f"Aktif hesapta alacak yönlü net bakiye ({net:,.2f} TL) tespit edildi.",
                    "Oncelik": "Yuksek",
                })
            elif code.startswith(("3", "4")) and net > 0.01:
                findings.append({
                    "Kontrol": "Ters Bakiye (Pasif Hesap)",
                    "Hesap": f"{code} - {row['HesapAdi']}",
                    "Bulgu": f"Pasif hesapta borç yönlü net bakiye ({net:,.2f} TL) tespit edildi.",
                    "Oncelik": "Yuksek",
                })

        missing_desc = df_j[df_j["Aciklama"].astype(str).str.strip().eq("")]
        if len(missing_desc) > 0:
            findings.append({
                "Kontrol": "VUK Belge / Açıklama Düzeni",
                "Hesap": "Yevmiye Kayıtları",
                "Bulgu": f"{len(missing_desc)} yevmiye satırında açıklama alanı boş görünüyor.",
                "Oncelik": "Orta",
            })

    if not df_inv.empty:
        bad_math = df_inv[
            ((df_inv["Matrah"] + df_inv["KDV"]) - df_inv["GenelToplam"]).abs() > 1.0
        ]
        if len(bad_math) > 0:
            findings.append({
                "Kontrol": "Fatura Tutar Tutarlılığı",
                "Hesap": "XML Faturalar",
                "Bulgu": f"{len(bad_math)} faturada Matrah + KDV ile Genel Toplam arasında 1 TL üzeri fark var.",
                "Oncelik": "Yuksek",
            })

    if not findings:
        findings.append({
            "Kontrol": "Genel Kontrol",
            "Hesap": "Tüm Kayıtlar",
            "Bulgu": "Yüklenen verilerde kritik otomatik ters bakiye veya tutar sapması saptanmadı.",
            "Oncelik": "Dusuk",
        })

    return pd.DataFrame(findings)


def build_financial_statements(df_j: pd.DataFrame) -> dict[str, pd.DataFrame]:
    mizan = query_ledger_accounts(df_j, "")
    if mizan.empty:
        return {"mizan": pd.DataFrame(), "bilanco": pd.DataFrame(), "gelir_tablosu": pd.DataFrame()}

    aktif = mizan[mizan["HesapKodu"].str.startswith(("1", "2"))][["HesapKodu", "HesapAdi", "Net"]].copy()
    aktif["TabloGrubu"] = "Aktif"

    pasif = mizan[mizan["HesapKodu"].str.startswith(("3", "4", "5"))][["HesapKodu", "HesapAdi", "Net"]].copy()
    pasif["Net"] = pasif["Net"].abs()
    pasif["TabloGrubu"] = "Pasif / Özkaynak"

    bilanco = pd.concat([aktif, pasif], ignore_index=True)
    gelir = mizan[mizan["HesapKodu"].str.startswith(("6", "7"))][["HesapKodu", "HesapAdi", "Borc", "Alacak", "Net"]].copy()

    return {"mizan": mizan, "bilanco": bilanco, "gelir_tablosu": gelir}
def query_journal_entries(
    df_j: pd.DataFrame,
    soru: str = "",
    yevmiye_no: str = "",
    hesap_kodu: str = "",
    aciklama_ara: str = "",
    max_rows: int = 500,
) -> pd.DataFrame:
    if df_j is None or df_j.empty:
        return pd.DataFrame()

    work = df_j.copy()
    for col in ("Tarih", "YevmiyeNo", "HesapKodu", "HesapAdi", "Aciklama"):
        if col not in work.columns:
            work[col] = ""
        work[col] = work[col].astype(str).str.strip()

    for col in ("Borc", "Alacak", "Net"):
        if col not in work.columns:
            work[col] = 0.0
        work[col] = pd.to_numeric(work[col], errors="coerce").fillna(0.0)
    work["Net"] = work["Borc"] - work["Alacak"]

    if yevmiye_no.strip():
        yn = yevmiye_no.strip().lower()
        work = work[work["YevmiyeNo"].str.lower().str.contains(yn, na=False)]

    if hesap_kodu.strip():
        kodlar = [k.strip() for k in re.split(r"[,\s;]+", hesap_kodu.strip()) if k.strip()]
        if kodlar:
            mask_kod = pd.Series(False, index=work.index)
            for k in kodlar:
                mask_kod = mask_kod | work["HesapKodu"].str.startswith(k)
            work = work[mask_kod]

    if aciklama_ara.strip():
        ak = aciklama_ara.strip().lower()
        work = work[
            work["Aciklama"].str.lower().str.contains(ak, na=False)
            | work["HesapAdi"].str.lower().str.contains(ak, na=False)
        ]

    if not hesap_kodu.strip() and not aciklama_ara.strip() and (soru or "").strip():
        kod_adaylari = re.findall(r"\b\d{2,3}\b", soru)
        if kod_adaylari:
            mask_s = pd.Series(False, index=work.index)
            for k in kod_adaylari:
                mask_s = mask_s | work["HesapKodu"].str.startswith(k)
            if mask_s.any():
                work = work[mask_s]

    cols = ["Tarih", "YevmiyeNo", "HesapKodu", "HesapAdi", "Aciklama", "Borc", "Alacak", "Net"]
    existing_cols = [c for c in cols if c in work.columns]
    return work[existing_cols].head(max_rows).reset_index(drop=True)
