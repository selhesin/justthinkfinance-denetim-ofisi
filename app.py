from __future__ import annotations

import pandas as pd
import streamlit as st

from engines import (
    build_191_gib_list,
    build_excel_dashboard,
    build_financial_statements,
    build_loaded_vat_comparison,
    build_pareto_80_counterparty,
    build_tax_return_worksheets,
    build_uploaded_inventory,
    detect_module,
    generate_cfo_and_report,
    load_uploaded_files,
    query_journal_entries,
    query_ledger_accounts,
    run_benford_analysis,
    run_composite_risk,
    run_monte_carlo_cashflow,
    run_vuk_audit,
    run_vat_191_391_audit,
)

st.set_page_config(
    page_title="JustThinkFinance | Denetim, Mevzuat & CFO Merkezi",
    layout="wide",
)

st.markdown(
    """
    <style>
    .stApp {
        background-color: #F4F9FF;
        color: #0B132B;
    }
    [data-testid="stSidebar"] {
        background-color: #E6F0FA;
        border-right: 1px solid #C8DDF2;
    }
    .jtf-header {
        background: linear-gradient(120deg, #0B132B 0%, #162854 100%);
        color: #FFFFFF;
        padding: 18px 22px;
        border-radius: 14px;
        margin-bottom: 14px;
        border-bottom: 4px solid #10B981;
    }
    .jtf-header p {
        margin: 4px 0 0 0;
        color: #DCE9F9;
        font-size: 0.92rem;
    }
    .cfo-card {
        background: #FFFFFF;
        border: 1px solid #BFD4EA;
        border-left: 6px solid #D97706;
        border-radius: 12px;
        padding: 16px 18px;
        margin: 12px 0 16px 0;
    }
    .cfo-tag {
        display: inline-block;
        background: #0B132B;
        color: #10B981;
        font-weight: 700;
        font-size: 0.78rem;
        padding: 3px 9px;
        border-radius: 6px;
        margin-bottom: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

MODULLER = [
    "KDV Denetimi (191-391)",
    "Yüklenen KDV & Alış/Satış",
    "Karşıt İnceleme (%80 Pareto)",
    "XML Alış & Satış Fatura Dönüştürücü",
    "İndirilecek KDV Listesi (GİB 191)",
    "Veri Çekme & E-Defter Sorgu",
    "Yevmiye Sorgu Ekranı",
    "Yüklenenler Listesi",
    "VUK Denetimi",
    "Mali Tablo Oluşturucu",
    "KDV & Geçici Vergi Beyannamesi",
    "Monte Carlo, Benford & Risk",
]


def _df_to_prompt_text(df: pd.DataFrame, max_rows: int = 30) -> str:
    if not isinstance(df, pd.DataFrame) or df.empty:
        return "Kayıt yok."
    sample = df.head(max_rows)
    try:
        return sample.to_markdown(index=False)
    except Exception:
        return sample.to_string(index=False)


with st.sidebar:
    st.markdown("### JustThinkFinance Kontrol")
    secili_modul = st.radio("Denetim / Üretim Modülü", MODULLER, index=0)
    st.divider()

    yuklenen = st.file_uploader(
        "E-Defter / Fatura / Tablo Yükle",
        type=["xml", "zip", "csv", "xlsx", "xls"],
        accept_multiple_files=True,
    )

    secret_key = ""
    try:
        secret_key = str(st.secrets.get("GEMINI_API_KEY", ""))
    except Exception:
        secret_key = ""

    api_key_input = st.text_input(
        "Gemini API Key (Secrets yoksa)",
        type="password",
        placeholder="AIza...",
    )
    aktif_api_key = (api_key_input or secret_key).strip()

    cikti_formati = st.selectbox(
        "Rapor Tonu",
        ["CFO & Denetim Raporu", "Müşteri Bilgi Notu (Sirküler)", "Yönetim Kurulu Özeti"],
    )

    with st.expander("Yevmiye Filtreleri"):
        f_yevmiye_no = st.text_input("Yevmiye No / Parçası", placeholder="Örn: 105 veya -Y-")
        f_hesap_kodu = st.text_input("Hesap Kodu (virgülle ayır)", placeholder="Örn: 120, 320, 770")
        f_aciklama = st.text_input("Açıklama / Hesap Adı Ara", placeholder="Örn: kira, temsil, fatura")

    with st.expander("Monte Carlo & Vergi Parametreleri"):
        mc_nakit = st.number_input("Başlangıç Nakit (TL)", value=1_000_000.0, step=50_000.0)
        mc_giris = st.number_input("Aylık Ortalama Giriş (TL)", value=650_000.0, step=25_000.0)
        mc_cikis = st.number_input("Aylık Ortalama Çıkış (TL)", value=550_000.0, step=25_000.0)
        mc_vol = st.slider("Oynaklık Oranı", min_value=0.05, max_value=0.80, value=0.20, step=0.05)
        mc_ay = st.slider("Projeksiyon Süresi (Ay)", min_value=1, max_value=12, value=6)
        mc_sim = st.slider("Simülasyon Adedi", min_value=500, max_value=5000, value=2000, step=500)
        kkeg_oran = st.number_input("Tahmini KKEG Oranı (%)", value=5.0, min_value=0.0, max_value=100.0, step=1.0)
        gecici_oran = st.number_input("Geçici Vergi Oranı (%)", value=25.0, min_value=0.0, max_value=50.0, step=1.0)

st.markdown(
    """
    <div class="jtf-header">
        <h2>JustThinkFinance | Denetim, Mevzuat & CFO Merkezi</h2>
        <p>e-Defter & XML Fatura • 191/391 KDV & Yüklenen KDV • %80 Karşıt İnceleme • GİB 191 Listesi • VUK & Mali Tablolar • Beyanname Taslağı • Monte Carlo & Benford</p>
    </div>
    """,
    unsafe_allow_html=True,
)

data = load_uploaded_files(yuklenen)
for err in data.get("errors", []):
    st.warning(err)

yuklenen_liste_df = build_uploaded_inventory(yuklenen, data)
if not yuklenen_liste_df.empty:
    with st.expander("Yüklenen Dosyalar & Kayıt Listesi", expanded=True):
        st.dataframe(yuklenen_liste_df, use_container_width=True, hide_index=True)

komut = st.text_input(
    "Komut / Sorgu Yaz (örn: '120 ve 320 bakiyeleri nedir?', 'yüklenen kdv hesapla', 'yevmiye 12 hareketleri'):",
    placeholder="Komut yaz veya sol menüden modül seçip 'Analizi Başlat' butonuna bas...",
)

calistir = st.button("Analizi Başlat", type="primary")

if calistir:
    yonlendirilen = detect_module(komut, bool(yuklenen))
    aktif_modul = yonlendirilen if komut.strip() else secili_modul
    st.info(f"Aktif Modül: **{aktif_modul}**")

    df_inv = data["invoices"]
    df_lines = data["invoice_lines"]
    df_j = data["journal"]
    df_tab = data["tables"]

    vat_res = run_vat_191_391_audit(data)
    yuklenen_kdv_df = build_loaded_vat_comparison(data)
    pareto_df = build_pareto_80_counterparty(data)
    gib_191_df = build_191_gib_list(data)
    tax_sheets = build_tax_return_worksheets(
        data,
        kkeg_oran=kkeg_oran,
        gecici_oran=gecici_oran / 100.0,
    )
    stmts = build_financial_statements(df_j)
    vuk_df = run_vuk_audit(df_j, df_inv)
    yevmiye_sorgu_df = query_journal_entries(
        df_j=df_j,
        soru=komut,
        yevmiye_no=f_yevmiye_no,
        hesap_kodu=f_hesap_kodu,
        aciklama_ara=f_aciklama,
    )

    benford_series = pd.Series(dtype=float)
    if not df_j.empty and "Borc" in df_j.columns:
        benford_series = df_j["Borc"]
    elif not df_inv.empty and "Matrah" in df_inv.columns:
        benford_series = df_inv["Matrah"]
    elif not df_tab.empty and "Matrah" in df_tab.columns:
        benford_series = df_tab["Matrah"]

    benford_df = run_benford_analysis(benford_series)
    mc_res = run_monte_carlo_cashflow(
        baslangic_nakit=mc_nakit,
        aylik_giris=mc_giris,
        aylik_cikis=mc_cikis,
        oynaklik_oran=mc_vol,
        ay_sayisi=mc_ay,
        simulasyon_sayisi=mc_sim,
    )
    risk_res = run_composite_risk(
        vuk_bulgu_sayisi=len(vuk_df[vuk_df["Oncelik"] == "Yuksek"]) if not vuk_df.empty else 0,
        benford_df=benford_df,
        mc_negatif_pct=mc_res["negatif_olasilik_pct"],
        kdv_fark_tl=vat_res["fark"],
    )

    toplam_yuklenen_kdv = (
        float(yuklenen_kdv_df["YuklenenKDV_CikanKadar"].sum())
        if not yuklenen_kdv_df.empty and "YuklenenKDV_CikanKadar" in yuklenen_kdv_df.columns
        else 0.0
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("191 İndirilecek KDV", f"{vat_res['ind_191']:,.2f} TL")
    k2.metric("391 Hesaplanan KDV", f"{vat_res['calc_391']:,.2f} TL")
    k3.metric("Çıkan Kadar Yüklenen KDV", f"{toplam_yuklenen_kdv:,.2f} TL", delta=vat_res["durum"])
    k4.metric("Bileşik Risk Skoru", f"{risk_res['risk_skoru']} / 100", delta=risk_res["risk_seviyesi"])

    if aktif_modul == "Yüklenenler Listesi":
        st.subheader("Yüklenenler Listesi")
        st.dataframe(yuklenen_liste_df, use_container_width=True, hide_index=True)

    if aktif_modul in ("Veri Çekme & E-Defter Sorgu", "Yevmiye Sorgu Ekranı", "Mali Tablo Oluşturucu"):
        if not yevmiye_sorgu_df.empty:
            st.subheader("Yevmiye Sorgu Ekranı")
            yc1, yc2, yc3 = st.columns(3)
            yc1.metric("Süzülen Borç", f"{yevmiye_sorgu_df['Borc'].sum():,.2f} TL")
            yc2.metric("Süzülen Alacak", f"{yevmiye_sorgu_df['Alacak'].sum():,.2f} TL")
            yc3.metric("Süzülen Net", f"{yevmiye_sorgu_df['Net'].sum():,.2f} TL")
            st.dataframe(yevmiye_sorgu_df, use_container_width=True, hide_index=True)

        sorgu_df = query_ledger_accounts(df_j, komut)
        if not sorgu_df.empty:
            st.subheader("Hesap Bazlı Özet")
            st.dataframe(sorgu_df, use_container_width=True, hide_index=True)

        if aktif_modul == "Mali Tablo Oluşturucu":
            if not stmts["mizan"].empty:
                st.subheader("Mizan")
                st.dataframe(stmts["mizan"], use_container_width=True, hide_index=True)
            if not stmts["bilanco"].empty:
                st.subheader("Bilanço Taslağı")
                st.dataframe(stmts["bilanco"], use_container_width=True, hide_index=True)
            if not stmts["gelir_tablosu"].empty:
                st.subheader("Gelir Tablosu Taslağı")
                st.dataframe(stmts["gelir_tablosu"], use_container_width=True, hide_index=True)

    if aktif_modul in (
        "KDV Denetimi (191-391)",
        "Yüklenen KDV & Alış/Satış",
        "Karşıt İnceleme (%80 Pareto)",
        "XML Alış & Satış Fatura Dönüştürücü",
        "İndirilecek KDV Listesi (GİB 191)",
    ):
        st.subheader("191 / 391 KDV Özeti")
        st.dataframe(vat_res["summary_df"], use_container_width=True, hide_index=True)
        if not yuklenen_kdv_df.empty:
            st.subheader("Alış / Satış Karşılaştırma & Çıkan Kadar Yüklenen KDV")
            st.dataframe(yuklenen_kdv_df, use_container_width=True, hide_index=True)
        if not df_inv.empty:
            st.subheader("XML Fatura Başlıkları")
            st.dataframe(df_inv, use_container_width=True, hide_index=True)
        if not df_lines.empty:
            st.subheader("XML Fatura Kalemleri")
            st.dataframe(df_lines, use_container_width=True, hide_index=True)
        if not pareto_df.empty:
            st.subheader("Karşıt İnceleme (%80 Pareto)")
            st.dataframe(pareto_df, use_container_width=True, hide_index=True)
        if not gib_191_df.empty:
            st.subheader("İndirilecek KDV Listesi (GİB 191 Format Taslağı)")
            st.dataframe(gib_191_df, use_container_width=True, hide_index=True)

    if aktif_modul == "VUK Denetimi":
        st.subheader("VUK & Denetim Kontrol Bulguları")
        st.dataframe(vuk_df, use_container_width=True, hide_index=True)

    if aktif_modul == "KDV & Geçici Vergi Beyannamesi":
        st.subheader("KDV Beyannamesi Çalışma Kağıdı")
        st.dataframe(tax_sheets["kdv_beyanname"], use_container_width=True, hide_index=True)
        st.subheader("Geçici Vergi Beyannamesi Çalışma Kağıdı")
        st.dataframe(tax_sheets["gecici_vergi"], use_container_width=True, hide_index=True)

    if aktif_modul == "Monte Carlo, Benford & Risk":
        st.subheader("Monte Carlo Nakit Akışı Projeksiyonu")
        mc_c1, mc_c2, mc_c3, mc_c4 = st.columns(4)
        mc_c1.metric("P10 Kötümser Final", f"{mc_res['p10_final']:,.2f} TL")
        mc_c2.metric("P50 Medyan Final", f"{mc_res['p50_final']:,.2f} TL")
        mc_c3.metric("P90 İyimser Final", f"{mc_res['p90_final']:,.2f} TL")
        mc_c4.metric("Negatif Nakit Olasılığı", f"%{mc_res['negatif_olasilik_pct']:.2f}")
        st.line_chart(mc_res["yol_df"].set_index("Ay"))
        st.dataframe(mc_res["yol_df"], use_container_width=True, hide_index=True)

        st.subheader("Benford Kanunu (İlk Rakam Dağılımı)")
        st.dataframe(benford_df, use_container_width=True, hide_index=True)

    ozet_baglam = (
        f"191 KDV: {vat_res['ind_191']:,.2f} TL | 391 KDV: {vat_res['calc_391']:,.2f} TL | "
        f"Çıkan Kadar Yüklenen KDV: {toplam_yuklenen_kdv:,.2f} TL | "
        f"KDV Farkı: {vat_res['fark']:,.2f} TL ({vat_res['durum']})\n"
        f"Risk Skoru: {risk_res['risk_skoru']}/100 ({risk_res['risk_seviyesi']}) | "
        f"Max Benford Sapma: {risk_res['max_benford_sapma']} puan\n"
        f"Monte Carlo P50 Nakit: {mc_res['p50_final']:,.2f} TL | Negatif Olasılık: %{mc_res['negatif_olasilik_pct']:.2f}\n"
        f"VUK Bulguları:\n{_df_to_prompt_text(vuk_df)}"
    )

    cfo_yanit, rapor_yanit = generate_cfo_and_report(
        api_key=aktif_api_key,
        modul_adi=aktif_modul,
        komut=komut,
        ozet_baglam=ozet_baglam,
        cikti_formati=cikti_formati,
    )

    if cfo_yanit:
        st.markdown(
            '<div class="cfo-card"><div class="cfo-tag">CFO CEVABI & KARAR ÖZETİ</div>',
            unsafe_allow_html=True,
        )
        st.markdown(cfo_yanit)
        st.markdown("</div>", unsafe_allow_html=True)

    st.subheader("Denetim & Analiz Raporu")
    st.markdown(rapor_yanit)

    kpi_rows = [
        {"Metrik": "Aktif Modül", "Deger": aktif_modul},
        {"Metrik": "191 İndirilecek KDV (TL)", "Deger": round(vat_res["ind_191"], 2)},
        {"Metrik": "391 Hesaplanan KDV (TL)", "Deger": round(vat_res["calc_391"], 2)},
        {"Metrik": "Çıkan Kadar Yüklenen KDV (TL)", "Deger": round(toplam_yuklenen_kdv, 2)},
        {"Metrik": "KDV Farkı (391-191) (TL)", "Deger": round(vat_res["fark"], 2)},
        {"Metrik": "Bileşik Risk Skoru (0-100)", "Deger": risk_res["risk_skoru"]},
        {"Metrik": "Risk Seviyesi", "Deger": risk_res["risk_seviyesi"]},
        {"Metrik": "Monte Carlo P50 Nakit (TL)", "Deger": round(mc_res["p50_final"], 2)},
        {"Metrik": "Negatif Nakit Olasılığı (%)", "Deger": mc_res["negatif_olasilik_pct"]},
    ]

    excel_sheets = {
        "Yuklenen_Liste": yuklenen_liste_df,
        "Yevmiye_Sorgu": yevmiye_sorgu_df,
        "Yuklenen_KDV": yuklenen_kdv_df,
        "KDV_191_391": vat_res["summary_df"],
        "Pareto_80": pareto_df,
        "GIB_191_Liste": gib_191_df,
        "KDV_Beyanname": tax_sheets["kdv_beyanname"],
        "Gecici_Vergi": tax_sheets["gecici_vergi"],
        "Mizan": stmts["mizan"],
        "Bilanco": stmts["bilanco"],
        "Gelir_Tablosu": stmts["gelir_tablosu"],
        "VUK_Kontrol": vuk_df,
        "Monte_Carlo": mc_res["yol_df"],
        "Benford": benford_df,
    }

    excel_bytes = build_excel_dashboard(kpi_rows=kpi_rows, sheets_map=excel_sheets)
    st.download_button(
        label="Excel Dashboard Raporunu İndir (.xlsx)",
        data=excel_bytes,
        file_name="JustThinkFinance_Denetim_Dashboard.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
