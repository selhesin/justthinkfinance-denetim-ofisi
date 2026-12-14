from __future__ import annotations

import pandas as pd


def run_vat_191_391_audit(data: dict[str, pd.DataFrame]) -> dict[str, object]:
    df_inv = data.get("invoices", pd.DataFrame())
    df_j = data.get("journal", pd.DataFrame())

    ind_191 = 0.0
    calc_391 = 0.0
    matrah_191 = 0.0
    matrah_391 = 0.0

    if not df_j.empty and "HesapKodu" in df_j.columns:
        s191 = df_j[df_j["HesapKodu"].str.startswith("191")]
        s391 = df_j[df_j["HesapKodu"].str.startswith("391")]
        ind_191 = float(s191["Borc"].sum() - s191["Alacak"].sum())
        calc_391 = float(s391["Alacak"].sum() - s391["Borc"].sum())

    if not df_inv.empty:
        alis = df_inv[df_inv["Yon"] == "ALIS"]
        satis = df_inv[df_inv["Yon"] == "SATIS"]
        if ind_191 == 0.0 and not alis.empty:
            ind_191 = float(alis["KDV"].sum())
        matrah_191 = float(alis["Matrah"].sum()) if not alis.empty else 0.0
        if calc_391 == 0.0 and not satis.empty:
            calc_391 = float(satis["KDV"].sum())
        matrah_391 = float(satis["Matrah"].sum()) if not satis.empty else 0.0

    fark = calc_391 - ind_191
    durum = "Ödenecek KDV Taslağı" if fark > 0 else "Devreden KDV Taslağı"

    summary_df = pd.DataFrame([
        {"Kalem": "191 İndirilecek KDV", "Matrah": matrah_191, "KDV_Tutar": ind_191},
        {"Kalem": "391 Hesaplanan KDV", "Matrah": matrah_391, "KDV_Tutar": calc_391},
        {"Kalem": "Net Fark (391 - 191)", "Matrah": matrah_391 - matrah_191, "KDV_Tutar": fark},
    ])

    return {
        "ind_191": ind_191,
        "calc_391": calc_391,
        "fark": fark,
        "durum": durum,
        "summary_df": summary_df,
    }


def build_pareto_80_counterparty(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    df_inv = data.get("invoices", pd.DataFrame())
    if df_inv.empty:
        return pd.DataFrame()

    grouped = (
        df_inv.groupby(["Yon", "SaticiVKN", "Satici"], dropna=False, as_index=False)
        .agg(
            FaturaAdet=("BelgeNo", "nunique"),
            ToplamMatrah=("Matrah", "sum"),
            ToplamKDV=("KDV", "sum"),
            GenelToplam=("GenelToplam", "sum"),
        )
        .sort_values("ToplamKDV", ascending=False)
        .reset_index(drop=True)
    )

    total_vat = float(grouped["ToplamKDV"].sum())
    if total_vat <= 0:
        grouped["KDV_Pay_Pct"] = 0.0
        grouped["Kumulatif_Pct"] = 0.0
        grouped["Pareto_80"] = "Diger"
        return grouped

    grouped["KDV_Pay_Pct"] = (grouped["ToplamKDV"] / total_vat) * 100.0
    grouped["Kumulatif_Pct"] = grouped["KDV_Pay_Pct"].cumsum()
    grouped["Pareto_80"] = grouped["Kumulatif_Pct"].apply(
        lambda x: "Oncelikli (%80)" if x <= 82.0 else "Kuyruk"
    )
    return grouped


def build_191_gib_list(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    df_inv = data.get("invoices", pd.DataFrame())
    df_lines = data.get("invoice_lines", pd.DataFrame())

    if df_inv.empty:
        return pd.DataFrame()

    alis = df_inv[df_inv["Yon"] == "ALIS"].copy()
    if alis.empty:
        alis = df_inv.copy()

    if not df_lines.empty:
        lines_sub = df_lines[df_lines["Yon"] == "ALIS"]
        if lines_sub.empty:
            lines_sub = df_lines
        desc_map = (
            lines_sub.groupby("BelgeNo", as_index=False)
            .agg(
                KalemAciklama70=("Aciklama70", lambda s: " / ".join([x for x in s if x])[:70]),
                ToplamMiktar=("Miktar", "sum"),
                BirimKod=("BirimKod", lambda s: s.iloc[0] if len(s) else "C62"),
            )
        )
        merged = alis.merge(desc_map, on="BelgeNo", how="left")
    else:
        merged = alis.copy()
        merged["KalemAciklama70"] = merged["Satici"].astype(str).str[:70]
        merged["ToplamMiktar"] = 1.0
        merged["BirimKod"] = "C62"

    merged["BelgeNo_Temiz"] = merged["BelgeNo"].astype(str).str.strip()
    is_efatura = ~merged["BelgeNo_Temiz"].str.upper().str.startswith("GIN")

    efat_df = merged[is_efatura].copy()
    other_df = merged[~is_efatura].copy()

    if not efat_df.empty:
        efat_agg = efat_df.groupby(["BelgeNo_Temiz", "SaticiVKN", "Satici"], as_index=False).agg(
            Tarih=("Tarih", "min"),
            Matrah=("Matrah", "sum"),
            KDV=("KDV", "sum"),
            ToplamMiktar=("ToplamMiktar", "sum"),
            BirimKod=("BirimKod", "first"),
            KalemAciklama70=("KalemAciklama70", "first"),
        )
    else:
        efat_agg = pd.DataFrame()

    if not other_df.empty:
        other_agg = pd.DataFrame({
            "BelgeNo_Temiz": other_df["BelgeNo_Temiz"],
            "SaticiVKN": other_df["SaticiVKN"],
            "Satici": other_df["Satici"],
            "Tarih": other_df["Tarih"],
            "Matrah": other_df["Matrah"],
            "KDV": other_df["KDV"],
            "ToplamMiktar": other_df["ToplamMiktar"],
            "BirimKod": other_df["BirimKod"],
            "KalemAciklama70": other_df["KalemAciklama70"],
        })
    else:
        other_agg = pd.DataFrame()

    combined = pd.concat([efat_agg, other_agg], ignore_index=True)
    if combined.empty:
        return combined

    combined.insert(0, "SiraNo", range(1, len(combined) + 1))
    combined["SiraKod3"] = combined["SiraNo"].apply(lambda i: f"191-{i:03d}")
    combined["BirimKod"] = combined["BirimKod"].fillna("C62").replace("", "C62")
    combined["KalemAciklama70"] = combined["KalemAciklama70"].fillna("").astype(str).str[:70]
    combined["Matrah"] = combined["Matrah"].round(2)
    combined["KDV"] = combined["KDV"].round(2)
    combined["ToplamMiktar"] = combined["ToplamMiktar"].round(2)

    return combined[[
        "SiraNo",
        "SiraKod3",
        "Tarih",
        "BelgeNo_Temiz",
        "SaticiVKN",
        "Satici",
        "KalemAciklama70",
        "ToplamMiktar",
        "BirimKod",
        "Matrah",
        "KDV",
    ]]


def build_tax_return_worksheets(data: dict[str, pd.DataFrame], kkeg_oran: float = 0.0, gecici_oran: float = 0.25) -> dict[str, pd.DataFrame]:
    vat_res = run_vat_191_391_audit(data)
    df_j = data.get("journal", pd.DataFrame())

    kdv_df = pd.DataFrame([
        {"Satir": "Hesaplanan KDV (391)", "Tutar": round(float(vat_res["calc_391"]), 2)},
        {"Satir": "İndirilecek KDV (191)", "Tutar": round(float(vat_res["ind_191"]), 2)},
        {"Satir": "Ödenecek / Devreden KDV Farkı (391 - 191)", "Tutar": round(float(vat_res["fark"]), 2)},
    ])

    gelir = 0.0
    gider = 0.0
    if not df_j.empty and "HesapKodu" in df_j.columns:
        s6 = df_j[df_j["HesapKodu"].str.startswith("6")]
        s7 = df_j[df_j["HesapKodu"].str.startswith("7")]
        gelir = float((s6["Alacak"] - s6["Borc"]).sum())
        gider = float((s7["Borc"] - s7["Alacak"]).sum())

    ticari_kar = gelir - gider
    kkeg_tutar = gider * (kkeg_oran / 100.0)
    mali_kar = max(0.0, ticari_kar + kkeg_tutar)
    gecici_vergi = mali_kar * gecici_oran

    gecici_df = pd.DataFrame([
        {"Satir": "6xx Brüt/Net Satış ve Gelir Toplamı", "Tutar": round(gelir, 2)},
        {"Satir": "7xx Faaliyet Giderleri Toplamı", "Tutar": round(gider, 2)},
        {"Satir": "Ticari Kâr / (Zarar)", "Tutar": round(ticari_kar, 2)},
        {"Satir": f"Tahmini KKEG İlavesi (%{kkeg_oran:.1f})", "Tutar": round(kkeg_tutar, 2)},
        {"Satir": "Geçici Vergi Matrahı (Taslak)", "Tutar": round(mali_kar, 2)},
        {"Satir": f"Hesaplanan Geçici Vergi (%{gecici_oran*100:.0f} Taslak)", "Tutar": round(gecici_vergi, 2)},
    ])

    return {"kdv_beyanname": kdv_df, "gecici_vergi": gecici_df}
