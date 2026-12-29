# ruff: noqa: E501, RUF001 (page text and CSS read better unwrapped)
"""Builds the one-page Sampati PDF in English and Gujarati. Run: py sales/one-pager/build.py

Needs Microsoft Edge and the website folder (../sampati) for the logo, fonts, QR code and drawn scenes.
"""

import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[2] / "sampati" / "assets"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PHONE = "+91 96649 11105"

TEXT = {
    "en": {
        "file": "Sampati-one-page-English.pdf",
        "tag": "For chemical plants and factories",
        "h1": "Your cameras record everything. <em>Who is watching?</em>",
        "sub": "Sampati watches the areas that matter, on the cameras you already have. When something is wrong, "
        "your supervisor gets an alert with a picture on the phone.",
        "p_title": "Three things it can watch for you",
        "cards": [
            ("permit", "Work without a permit", "Someone is in the panel room and no permit is open."),
            ("boiler", "A post left empty", "The boiler house has nobody for longer than the time you set."),
            ("nightstore", "Entry at night", "Someone is in the store after closing time."),
        ],
        "h_title": "How it works",
        "steps": [
            ("Mark the area", "We draw it on your camera picture."),
            ("Set the rule", "In plain words, like “nobody here after 8 pm”."),
            ("Get the alert", "With a picture, so someone can act."),
        ],
        "t_title": "Good to know",
        "trust": [
            "Video is checked on a PC at your site. Only the alert goes out.",
            "No face recognition. No scores for workers.",
            "If a camera goes blind, it says “Can’t see”. It never says all is well.",
            "Works with fixed IP cameras. We check yours before you pay.",
        ],
        "cta": "Free check of 3 cameras",
        "cta_sub": "We visit for 45 minutes and tell you honestly what is possible. If it fits, we do a paid trial, "
        "with the target and the price in writing before we start.",
        "call": "Call or WhatsApp",
        "scan": "Scan to WhatsApp",
        "note": "Pictures are drawn examples, not real sites. Sampati is an extra pair of eyes. It does not replace "
        "guards, fire alarms or certified safety systems.",
        "by": "Sampati by Aivaura, Bhavnagar, Gujarat",
    },
    "gu": {
        "file": "Sampati-one-page-Gujarati.pdf",
        "tag": "કેમિકલ પ્લાન્ટ અને ફેક્ટરી માટે",
        "h1": "તમારા કેમેરા બધું રેકોર્ડ કરે છે. <em>પણ જુએ છે કોણ?</em>",
        "sub": "Sampati તમારા હાલના કેમેરાથી જ મહત્વની જગ્યાઓ પર નજર રાખે છે. કંઈ ખોટું થાય તો તમારા સુપરવાઇઝરને "
        "ફોન પર ફોટા સાથે એલર્ટ મળે છે.",
        "p_title": "આ ત્રણ બાબતો પર નજર રાખી શકે છે",
        "cards": [
            ("permit", "પરમિટ વગર કામ", "પેનલ રૂમમાં કોઈ છે અને પરમિટ ખુલ્લી નથી."),
            ("boiler", "ખાલી પડેલી જગ્યા", "બોઈલર હાઉસમાં તમે નક્કી કરેલા સમય કરતાં વધુ વાર કોઈ નથી."),
            ("nightstore", "રાત્રે પ્રવેશ", "સ્ટોર બંધ થયા પછી અંદર કોઈ છે."),
        ],
        "h_title": "કેવી રીતે કામ કરે છે",
        "steps": [
            ("જગ્યા નક્કી કરો", "અમે તમારા કેમેરાના ચિત્ર પર તે દોરીએ છીએ."),
            ("નિયમ નક્કી કરો", "સાદા શબ્દોમાં, જેમ કે “રાત્રે 8 પછી અહીં કોઈ નહીં”."),
            ("એલર્ટ મેળવો", "ફોટા સાથે, જેથી તરત પગલાં લઈ શકાય."),
        ],
        "t_title": "જાણવા જેવું",
        "trust": [
            "વિડિયો તમારી સાઇટના PC પર જ તપાસાય છે. ફક્ત એલર્ટ બહાર જાય છે.",
            "ચહેરાની ઓળખ નહીં. કામદારોને કોઈ સ્કોર નહીં.",
            "કેમેરો બંધ થાય તો “દેખાતું નથી” કહે છે. બધું બરાબર છે એમ ક્યારેય નથી કહેતું.",
            "ફિક્સ્ડ IP કેમેરા સાથે કામ કરે છે. પૈસા આપો તે પહેલાં અમે તમારા કેમેરા તપાસીએ છીએ.",
        ],
        "cta": "3 કેમેરાની મફત તપાસ",
        "cta_sub": "અમે 45 મિનિટ માટે આવીશું અને શું શક્ય છે તે સાચું કહીશું. યોગ્ય લાગે તો પેઇડ ટ્રાયલ કરીશું. "
        "લક્ષ્ય અને કિંમત શરૂ કરતાં પહેલાં લેખિતમાં આપીશું.",
        "call": "કૉલ અથવા WhatsApp",
        "scan": "WhatsApp માટે સ્કેન કરો",
        "note": "ચિત્રો દોરેલા ઉદાહરણ છે, સાચી સાઇટના નથી. Sampati વધારાની નજર છે. તે ગાર્ડ, ફાયર એલાર્મ કે "
        "પ્રમાણિત સેફ્ટી સિસ્ટમની જગ્યા લેતું નથી.",
        "by": "Sampati by Aivaura, ભાવનગર, ગુજરાત",
    },
}

CSS = """
@font-face{font-family:IS;font-weight:400 700;src:url(FONT) format("woff2")}
@page{size:A4;margin:0}*{box-sizing:border-box;margin:0;padding:0}
body{width:210mm;height:296.5mm;display:flex;flex-direction:column;overflow:hidden;background:#f3f5f9;color:#0b1426;
font:10.5pt/1.45 IS,"Nirmala UI",sans-serif;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.hero{background:#0b1426;color:#fff;padding:9mm 15mm 9mm}
.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:7mm;color:#c9d3e3}
.brand{display:flex;align-items:center;gap:3mm;font-size:16pt;font-weight:600;color:#fff}.brand img{height:7mm}
h1{font-size:28pt;line-height:1.12;font-weight:700;letter-spacing:-.02em;max-width:165mm}
:lang(gu) h1{font-size:25pt;line-height:1.25;letter-spacing:0}
em{font-style:normal;display:block;color:#6ea8ff}.hero p{font-size:12.5pt;color:#c9d3e3;margin-top:4mm;max-width:165mm}
main{flex:1;display:flex;flex-direction:column;justify-content:space-between;padding:7mm 15mm 5mm}
h2{font-size:14pt;font-weight:700;margin-bottom:3mm}h3{font-size:12pt;font-weight:700;line-height:1.3;margin-bottom:1mm}
.g{display:grid;grid-template-columns:repeat(3,1fr);gap:5mm}
.card{background:#fff;border:1px solid #e2e7ef;border-radius:3mm;overflow:hidden}
.card img{display:block;width:100%}.card div{padding:3mm 4mm}.card p,.step p{color:#55627a}
.step{border-top:.6mm solid #2f6bff;padding-top:3mm}
ul{list-style:none;display:grid;grid-template-columns:1fr 1fr;gap:2.5mm 8mm}
li{padding-left:5mm;position:relative}
li:before{content:"";position:absolute;left:0;top:2mm;width:2mm;height:2mm;border-radius:50%;background:#2f6bff}
.cta{background:#0b1426;color:#fff;border-radius:3mm;padding:5mm 7mm;display:flex;gap:8mm;align-items:center}
.cta h2{font-size:18pt;margin-bottom:2mm}.cta p{color:#c9d3e3}.cta b{display:block;font-size:14pt;margin-top:2mm}
.cta b span{font-size:10.5pt;font-weight:400;color:#c9d3e3}
.qr{flex:none;width:31mm;text-align:center;font-size:8pt;color:#c9d3e3}
.qr img{width:25mm;background:#fff;border-radius:2mm;padding:1.5mm;display:block;margin:0 auto 1.5mm}
footer{padding:0 15mm 7mm;font-size:8pt;color:#55627a;display:flex;justify-content:space-between;gap:10mm}
footer span:last-child{flex:none}
"""


def page(lang: str) -> str:
    """One A4 page as HTML."""
    t = TEXT[lang]
    img = (SITE / "img").as_uri()
    font = (SITE / "fonts" / "instrument-sans-latin-wght-normal.woff2").as_uri()
    cards = "".join(
        f'<div class="card"><img src="{img}/scenes/{s}.jpg"><div><h3>{h}</h3><p>{p}</p></div></div>'
        for s, h, p in t["cards"]
    )
    steps = "".join(
        f'<div class="step"><h3>{i}. {h}</h3><p>{p}</p></div>' for i, (h, p) in enumerate(t["steps"], 1)
    )
    trust = "".join(f"<li>{x}</li>" for x in t["trust"])
    return f"""<!DOCTYPE html><html lang="{lang}"><meta charset="utf-8"><title>Sampati</title>
<style>{CSS.replace("FONT", font)}</style><body>
<div class="hero"><div class="top"><div class="brand"><img src="{img}/logo-mark-white.svg">Sampati</div><span>{t["tag"]}</span></div>
<h1>{t["h1"]}</h1><p>{t["sub"]}</p></div>
<main><section><h2>{t["p_title"]}</h2><div class="g">{cards}</div></section>
<section><h2>{t["h_title"]}</h2><div class="g">{steps}</div></section>
<section><h2>{t["t_title"]}</h2><ul>{trust}</ul></section>
<div class="cta"><div><h2>{t["cta"]}</h2><p>{t["cta_sub"]}</p><b><span>{t["call"]}</span> {PHONE}</b></div>
<div class="qr"><img src="{img}/qr-whatsapp.svg">{t["scan"]}</div></div></main>
<footer><span>{t["note"]}</span><span>{t["by"]}</span></footer></body></html>"""


def main() -> None:
    """Prints both languages at the same time."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        jobs = []
        for lang, t in TEXT.items():
            src = Path(tmp) / f"{lang}.html"
            src.write_text(page(lang), encoding="utf-8")
            args = [
                EDGE,
                "--headless",
                "--disable-gpu",
                "--allow-file-access-from-files",
                "--no-pdf-header-footer",
            ]
            args += [f"--user-data-dir={tmp}/{lang}", f"--print-to-pdf={HERE / t['file']}", src.as_uri()]
            jobs.append(subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        for job in jobs:
            job.wait(timeout=50)


if __name__ == "__main__":
    main()
