from __future__ import annotations

import re
from google import genai

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def detect_module(komut: str, has_files: bool) -> str:
    t = (komut or "").lower()
    if any(k in t for k in ["monte carlo", "benford", "risk skoru", "olasılık", "olasilik", "simülasyon", "simulasyon"]):
        return "Monte Carlo, Benford & Risk"
    if any(k in t for k in ["191 liste", "indirilecek kdv liste", "c62", "70 karakter", "gib"]):
        return "İndirilecek KDV Listesi (GİB 191)"
    if any(k in t for k in ["karşıt", "karsit", "%80", "pareto"]):
        return "Karşıt İnceleme (%80 Pareto)"
    if any(k in t for k in ["beyanname", "geçici vergi", "gecici vergi"]):
        return "KDV & Geçici Vergi Beyannamesi"
    if any(k in t for k in ["bilanço", "bilanco", "gelir tablosu", "mali tablo", "mizan"]):
        return "Mali Tablo Oluşturucu"
    if any(k in t for k in ["vuk", "kkeg", "temsil", "ters bakiye"]):
        return "VUK Denetimi"
    if any(k in t for k in ["391", "191", "kdv denetim", "kdv mutabakat"]):
        return "KDV Denetimi (191-391)"
    if any(k in t for k in ["xml", "fatura", "alış", "alis", "satış", "satis"]):
        return "XML Alış & Satış Fatura Dönüştürücü"
    if has_files or re.search(r"\b\d{2,3}\b", t):
        return "Veri Çekme & E-Defter Sorgu"
    return "KDV Denetimi (191-391)"


def generate_cfo_and_report(
    api_key: str,
    modul_adi: str,
    komut: str,
    ozet_baglam: str,
    cikti_formati: str = "CFO & Denetim Raporu",
) -> tuple[str, str]:
    if not api_key or not api_key.strip():
        cfo_fallback = (
            "- **Durum:** Gemini API anahtarı girilmediği için sayısal hesaplamalar yerel Python motoru ile tamamlandı.\n"
            "- **Öncelikli Aksiyon:** KDV farkı, ters bakiye, %80 karşıt inceleme ve Benford/Monte Carlo tablolarını inceleyip Excel raporunu indir.\n"
            "- **Yorum Katmanı:** CFO ve mevzuat anlatımı üretmek için sol menüden veya Secrets üzerinden `GEMINI_API_KEY` tanımla."
        )
        rapor_fallback = f"**Modül:** {modul_adi}\n\n{ozet_baglam}"
        return cfo_fallback, rapor_fallback

    client = genai.Client(api_key=api_key.strip())
    prompt = (
        "Sen JustThinkFinance Sanal Mevzuat, Denetim ve CFO Ofisi ekibisin.\n"
        f"Aktif Modül: {modul_adi}\n"
        f"Çıktı Formatı: {cikti_formati}\n"
        "Yanıtını tam olarak şu iki başlıkla ver:\n"
        "### CFO CEVABI\n"
        "Net finansal/vergi karar özeti, risk değerlendirmesi ve 3 maddelik aksiyon planı yaz.\n"
        "### DENETIM RAPORU\n"
        "Sayısal bulguları, mevzuat/denetim kontrol noktalarını ve önerileri maddeler halinde yaz.\n\n"
        f"Kullanıcı Komutu:\n{komut or 'Yüklenen verileri kapsamlı analiz et.'}\n\n"
        f"Hesaplanan Veri Özeti:\n{ozet_baglam}"
    )

    raw = client.models.generate_content(
        model=DEFAULT_MODEL,
        contents=prompt,
    ).text or ""

    m = re.search(
        r"###\s*CFO\s*CEVABI\s*\n(.*?)(?=\n###\s*DENETIM\s*RAPORU|\Z)",
        raw,
        flags=re.S | re.I,
    )
    if m:
        cfo_txt = m.group(1).strip()
        rep_txt = re.sub(
            r"###\s*CFO\s*CEVABI\s*\n.*?(?=\n###\s*DENETIM\s*RAPORU|\Z)",
            "",
            raw,
            flags=re.S | re.I,
        ).strip()
        rep_txt = re.sub(r"^###\s*DENETIM\s*RAPORU\s*\n?", "", rep_txt, flags=re.I).strip()
        return cfo_txt, rep_txt or raw

    return "", raw
