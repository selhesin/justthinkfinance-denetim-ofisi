from __future__ import annotations

import numpy as np
import pandas as pd

BENFORD_EXPECTED = {
    d: float(np.log10(1.0 + 1.0 / d) * 100.0) for d in range(1, 10)
}


def run_monte_carlo_cashflow(
    baslangic_nakit: float = 1_000_000.0,
    aylik_giris: float = 650_000.0,
    aylik_cikis: float = 550_000.0,
    oynaklik_oran: float = 0.20,
    ay_sayisi: int = 6,
    simulasyon_sayisi: int = 2000,
    seed: int = 42,
) -> dict[str, object]:
    n_sim = max(200, min(int(simulasyon_sayisi), 10000))
    n_ay = max(1, min(int(ay_sayisi), 24))
    rng = np.random.default_rng(seed)

    giris_mat = rng.normal(
        loc=aylik_giris,
        scale=max(0.0, aylik_giris * oynaklik_oran),
        size=(n_sim, n_ay),
    )
    cikis_mat = rng.normal(
        loc=aylik_cikis,
        scale=max(0.0, aylik_cikis * (oynaklik_oran * 0.75)),
        size=(n_sim, n_ay),
    )

    net_aylik = giris_mat - cikis_mat
    nakit_yol = np.column_stack([
        np.full(n_sim, float(baslangic_nakit)),
        float(baslangic_nakit) + np.cumsum(net_aylik, axis=1),
    ])

    son_nakit = nakit_yol[:, -1]
    negatif_olasilik = float((nakit_yol.min(axis=1) < 0).mean() * 100.0)

    yol_df = pd.DataFrame({
        "Ay": [f"Ay {i}" for i in range(0, n_ay + 1)],
        "P10_Kotumser": np.percentile(nakit_yol, 10, axis=0).round(2),
        "P50_Medyan": np.percentile(nakit_yol, 50, axis=0).round(2),
        "P90_Iyimser": np.percentile(nakit_yol, 90, axis=0).round(2),
    })

    return {
        "p10_final": float(np.percentile(son_nakit, 10)),
        "p50_final": float(np.percentile(son_nakit, 50)),
        "p90_final": float(np.percentile(son_nakit, 90)),
        "negatif_olasilik_pct": round(negatif_olasilik, 2),
        "yol_df": yol_df,
    }


def run_benford_analysis(series: pd.Series) -> pd.DataFrame:
    vals = pd.to_numeric(series, errors="coerce").dropna().abs()
    vals = vals[vals >= 1.0]

    digits = []
    for v in vals:
        s = f"{v:.10f}".lstrip("0").lstrip(".")
        if s and s[0] in "123456789":
            digits.append(int(s[0]))

    total = len(digits)
    rows = []
    for d in range(1, 10):
        obs_cnt = digits.count(d)
        obs_pct = (obs_cnt / total * 100.0) if total > 0 else 0.0
        exp_pct = BENFORD_EXPECTED[d]
        diff_pp = obs_pct - exp_pct
        rows.append({
            "IlkRakam": d,
            "GozlenenAdet": obs_cnt,
            "GozlenenPct": round(obs_pct, 2),
            "BeklenenBenfordPct": round(exp_pct, 2),
            "SapmaPuan": round(diff_pp, 2),
        })

    return pd.DataFrame(rows)


def run_composite_risk(
    vuk_bulgu_sayisi: int,
    benford_df: pd.DataFrame,
    mc_negatif_pct: float,
    kdv_fark_tl: float,
) -> dict[str, object]:
    max_sapma = float(benford_df["SapmaPuan"].abs().max()) if not benford_df.empty else 0.0

    puan = 15.0
    puan += min(30.0, vuk_bulgu_sayisi * 10.0)
    puan += min(25.0, max_sapma * 1.8)
    puan += min(20.0, mc_negatif_pct * 0.4)
    if abs(kdv_fark_tl) > 0:
        puan += 10.0

    skor = round(min(100.0, max(0.0, puan)), 1)
    if skor >= 70:
        seviye = "Yüksek Risk"
    elif skor >= 40:
        seviye = "Orta Risk"
    else:
        seviye = "Düşük Risk"

    return {
        "risk_skoru": skor,
        "risk_seviyesi": seviye,
        "max_benford_sapma": round(max_sapma, 2),
    }
