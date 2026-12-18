import html
import os
import re
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, jsonify, request, send_from_directory

try:
    from deep_translator import GoogleTranslator
except ImportError:
    GoogleTranslator = None

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

BOILERPLATE_STARTS = (
    "read more",
    "also read",
    "subscribe",
    "sign up",
    "follow us",
    "copyright",
    "all rights reserved",
)

FAKE_KEYWORDS = (
    "miracle cure",
    "100% cure",
    "guaranteed cure",
    "share before deleted",
    "forwarded as received",
    "doctors hate",
    "secret government",
    "aliens confirmed",
    "instant wealth",
    "microchip in vaccine",
)

CLICKBAIT_KEYWORDS = (
    "shocking",
    "you won't believe",
    "unbelievable",
    "what happened next",
    "mind blowing",
    "secret trick",
    "gone wrong",
    "must watch",
    "exposed",
)

VERDICT_TAMIL = {
    "REAL": "உண்மை",
    "FAKE": "பொய்",
    "CLICKBAIT": "க்ளிக்பெய்ட்",
    "ERROR": "பிழை",
}

ALLOWED_LANGS = {
    "ta", "en", "hi", "ml", "te", "kn", "bn", "mr",
    "gu", "pa", "ur", "fr", "es", "de", "ar", "ja", "ko", "zh-CN",
}
ALLOWED_LANGS_MAP = {code.lower(): code for code in ALLOWED_LANGS}

SAMPLE_RESULTS = {
    "https://example.com/fake-health-cure": {
        "verdict": "FAKE",
        "confidence": 0.91,
        "reason": (
            "மாதிரி முடிவு: உறுதிப்படுத்தப்படாத 'அதிசய மருந்து' போன்ற கூற்றுகள் "
            "கண்டறியப்பட்டுள்ளன (அடிப்படை விதி-அடிப்படையிலான சோதனை; BERT மாடல் இன்னும் இணைக்கப்படவில்லை)."
        ),
        "lines": [
            "ஒரே ஒரு சமையலறை பொருள் கடுமையான நோய்களை ஒரே இரவில் குணமாக்கும் என்று இந்தக் கூற்று கூறுகிறது.",
            "ஆய்வு செய்யப்பட்ட மருத்துவ இதழ், மருத்துவமனை அல்லது மருத்துவர் ஆதாரம் எதுவும் குறிப்பிடப்படவில்லை.",
            "நீக்கப்படுவதற்கு முன்பே உடனடியாகப் பகிருமாறு அவசரப்படுத்தும் வார்த்தைகள் பயன்படுத்தப்பட்டுள்ளன.",
            "மருத்துவப் பரிசோதனை ஆதாரம் இல்லாத இத்தகைய மருத்துவக் கூற்றுகள் பொதுவாகத் தவறான தகவல்களாகும்.",
            "உடல்நல ஆலோசனைகளை எப்போதும் நம்பகமான மருத்துவ அமைப்புகளில் சரிபார்க்கவும்.",
        ],
    },
    "https://example.com/misleading-headline": {
        "verdict": "FAKE",
        "confidence": 0.78,
        "reason": (
            "மாதிரி முடிவு: பழைய அல்லது பகுதி அறிக்கையைத் தவறான கோணத்தில் "
            "தலைப்புச் செய்தி மாற்றிச் சொல்கிறது (அடிப்படை சோதனை; BERT மாடல் இன்னும் இணைக்கப்படவில்லை)."
        ),
        "lines": [
            "உறுதிப்படுத்தப்படாத வதந்தியை அதிகாரப்பூர்வ விதி போலத் தலைப்புச் செய்தி காட்டுகிறது.",
            "முக்கியமான தேதிகளும் அதிகாரப்பூர்வ மூல அறிக்கையும் இதில் இல்லை.",
            "பழைய தொடர்பில்லாத மேற்கோள்களை இணைத்து புதிய அறிவிப்பு போலக் கட்டுரை காட்டுகிறது.",
            "அங்கீகரிக்கப்பட்ட செய்தி நிறுவனங்கள் அல்லது அதிகாரிகள் இதனை உறுதிப்படுத்தவில்லை.",
            "பகிர்வதற்கு முன்பு வெளியான தேதியையும் முதல் அதிகாரப்பூர்வ அறிவிப்பையும் சரிபார்க்கவும்.",
        ],
    },
    "https://example.com/shocking-clickbait": {
        "verdict": "CLICKBAIT",
        "confidence": 0.85,
        "reason": (
            "மாதிரி முடிவு: வாசகர்களைக் கிளிக் செய்யத் தூண்டும் மிகைப்படுத்தப்பட்ட "
            "வார்த்தைகள் பயன்படுத்தப்பட்டுள்ளன (அடிப்படை சோதனை; BERT மாடல் இன்னும் இணைக்கப்படவில்லை)."
        ),
        "lines": [
            "'அதிர்ச்சி' போன்ற மிகைப்படுத்தப்பட்ட வார்த்தைகளை மட்டுமே நம்பி, உண்மையான விஷயத்தைத் தலைப்பு மறைக்கிறது.",
            "முக்கிய உண்மைகளைச் சொல்வதற்குப் பதிலாகத் தலைப்பையே அறிமுகத்தில் பலமுறை திரும்பத் திரும்பக் கூறுகிறது.",
            "கட்டுரையின் இறுதியில் உள்ள உண்மையான தகவல் தலைப்பு சொல்வதை விட மிகச் சிறியதாகவே உள்ளது.",
            "அதிக உணர்ச்சிவசப்பட்ட வார்த்தைகளும் ஆச்சரியக்குறிகளும் க்ளிக்பெய்ட் (clickbait) அறிகுறிகளாகும்.",
            "யார், என்ன, எங்கே, எப்போது என்பதைத் தெளிவாகக் கூறும் நடுநிலையான தலைப்புகளைத் தேர்ந்தெடுக்கவும்.",
        ],
    },
}


def is_mostly_tamil(text):
    if not text:
        return False
    tamil_chars = sum(1 for ch in text if "\u0B80" <= ch <= "\u0BFF")
    return tamil_chars > max(1, len(text) * 0.25)


def translate_via_requests(text, target="ta"):
    url = "https://translate.googleapis.com/translate_a/single"
    params = {
        "client": "gtx",
        "sl": "auto",
        "tl": target,
        "dt": "t",
        "q": text[:4000],
    }
    resp = requests.get(url, params=params, headers=REQUEST_HEADERS, timeout=8)
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, list) and data and isinstance(data[0], list):
        return "".join(chunk[0] for chunk in data[0] if chunk and chunk[0]).strip()
    return ""


def to_lang(text, target="ta"):
    if not text or not text.strip():
        return text
    if target == "ta" and is_mostly_tamil(text):
        return text

    try:
        translated = translate_via_requests(text, target)
        if translated:
            return translated
    except Exception as e:
        print(f"TRANSLATE ERROR (gtx {target}):", repr(e))

    if GoogleTranslator is not None:
        try:
            translated = GoogleTranslator(source="auto", target=target).translate(text[:4000])
            if translated:
                return translated
        except Exception as e:
            print(f"TRANSLATE ERROR (deep_translator {target}):", repr(e))

    return text


def to_tamil(text):
    return to_lang(text, "ta")


def translate_lines_to(lines, target="ta"):
    if not lines:
        return []
    if target == "ta" and all(is_mostly_tamil(line) for line in lines):
        return lines

    joined = "\n".join(lines)
    if len(joined) <= 3500:
        translated = to_lang(joined, target)
        if translated == joined:
            return lines
        parts = [p.strip() for p in translated.split("\n") if p.strip()]
        if len(parts) == len(lines):
            return parts

    return [to_lang(line, target) for line in lines]


def translate_lines(lines):
    return translate_lines_to(lines, "ta")


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


def extract_lines_from_url(url, max_lines=8):
    response = requests.get(url, headers=REQUEST_HEADERS, timeout=12)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    headline = ""
    if soup.find("h1"):
        headline = re.sub(r"\s+", " ", soup.find("h1").get_text()).strip()
    elif soup.title:
        headline = re.sub(r"\s+", " ", soup.title.get_text()).strip()

    article = soup.find("article")
    containers = [article, soup] if article else [soup]
    lines = []
    for container in containers:
        lines = []
        for p in container.find_all("p"):
            text = re.sub(r"\s+", " ", p.get_text()).strip()
            if len(text) > 50 and not text.lower().startswith(BOILERPLATE_STARTS):
                lines.append(text)
            if len(lines) == max_lines:
                break
        if len(lines) >= 3:
            break

    return headline, lines


def extract_lines_from_text(raw_text, max_lines=8):
    cleaned = re.sub(r"\s+", " ", raw_text).strip()
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if len(s.strip()) > 25]
    if not parts and cleaned:
        parts = [cleaned]
    headline = parts[0] if parts else ""
    return headline, parts[:max_lines]


def analyze_text(headline, lines):
    combined = f"{headline} {' '.join(lines)}".lower()

    fake_hits = [w for w in FAKE_KEYWORDS if w in combined]
    clickbait_hits = [w for w in CLICKBAIT_KEYWORDS if w in combined]
    exclamations = headline.count("!")

    if fake_hits:
        matched = ", ".join(fake_hits[:3])
        return (
            "FAKE",
            min(0.65 + 0.1 * len(fake_hits), 0.92),
            f"சந்தேகத்திற்குரிய வார்த்தைகள் கண்டறியப்பட்டுள்ளன ({matched}). இது அடிப்படை விதி-அடிப்படையிலான சோதனை மட்டுமே (BERT மாடல் இன்னும் இணைக்கப்படவில்லை).",
        )

    if clickbait_hits or exclamations >= 2:
        matched = ", ".join(clickbait_hits[:3]) if clickbait_hits else "அதிக ஆச்சரியக்குறிகள் (!)"
        return (
            "CLICKBAIT",
            min(0.60 + 0.08 * len(clickbait_hits), 0.88),
            f"மிகைப்படுத்தப்பட்ட / க்ளிக்பெய்ட் வார்த்தைகள் கண்டறியப்பட்டுள்ளன ({matched}). இது அடிப்படை விதி-அடிப்படையிலான சோதனை மட்டுமே (BERT மாடல் இன்னும் இணைக்கப்படவில்லை).",
        )

    return (
        "REAL",
        0.62,
        "வெளிப்படையான வதந்தி அல்லது க்ளிக்பெய்ட் வார்த்தைகள் எதுவும் கண்டறியப்படவில்லை. இது அடிப்படை விதி-அடிப்படையிலான சோதனை மட்டுமே (BERT மாடல் இன்னும் இணைக்கப்படவில்லை) — நம்பகமான செய்தி ஆதாரங்களில் சரிபார்க்கவும்.",
    )


def format_summary(lines):
    return "<br><br>".join(
        f"{idx}. {html.escape(line)}" for idx, line in enumerate(lines, start=1)
    )


@app.route("/")
@app.route("/index.html")
def serve_home():
    return send_from_directory(BASE_DIR, "index.html")


@app.route("/about.html")
def serve_about():
    return send_from_directory(BASE_DIR, "about.html")


@app.route("/eagle.png")
def serve_logo():
    return send_from_directory(BASE_DIR, "eagle.png")


@app.route("/script.js")
def serve_script():
    return send_from_directory(BASE_DIR, "script.js")


@app.route("/style.css")
def serve_style():
    return send_from_directory(BASE_DIR, "style.css")


@app.route("/predict", methods=["POST", "OPTIONS"])
def predict():
    if request.method == "OPTIONS":
        return ("", 204)

    data = request.get_json(silent=True) or {}
    raw_input = (data.get("text") or data.get("url") or "").strip()
    input_type = (data.get("type") or "url").strip().lower()

    if not raw_input:
        return jsonify({
            "verdict": VERDICT_TAMIL["ERROR"],
            "confidence": None,
            "reason": "முதலில் ஒரு செய்தி இணைப்பு (link) அல்லது செய்தி உரையை (text) ஒட்டவும்.",
            "summary": "",
        })

    normalized = raw_input.lower().rstrip("/")
    if normalized in SAMPLE_RESULTS:
        sample = SAMPLE_RESULTS[normalized]
        return jsonify({
            "verdict": VERDICT_TAMIL.get(sample["verdict"], sample["verdict"]),
            "confidence": sample["confidence"],
            "reason": html.escape(sample["reason"]),
            "summary": format_summary(sample["lines"]),
        })

    try:
        parsed = urlparse(raw_input)
        is_valid_url = parsed.scheme in ("http", "https") and bool(parsed.netloc)

        if input_type == "url" and is_valid_url:
            headline, lines = extract_lines_from_url(raw_input, max_lines=8)
            if not lines:
                return jsonify({
                    "verdict": VERDICT_TAMIL["ERROR"],
                    "confidence": None,
                    "reason": "இந்த இணைப்பிலிருந்து செய்தி வரிகளை எடுக்க முடியவில்லை (தளம் தடுத்திருக்கலாம்). 'Site block pannucha?' கிளிக் செய்து செய்தி உரையை ஒட்டி முயற்சிக்கவும்.",
                    "summary": "",
                })
        elif input_type == "text" or (not is_valid_url and len(raw_input) > 40):
            headline, lines = extract_lines_from_text(raw_input, max_lines=8)
        else:
            return jsonify({
                "verdict": VERDICT_TAMIL["ERROR"],
                "confidence": None,
                "reason": "சரியான http/https செய்தி இணைப்பைப் போடவும், அல்லது 'Site block pannucha?' கிளிக் செய்து செய்தி உரையை ஒட்டி முயற்சிக்கவும்.",
                "summary": "",
            })

        verdict, confidence, reason = analyze_text(headline, lines)
        tamil_lines = translate_lines(lines)
        return jsonify({
            "verdict": VERDICT_TAMIL.get(verdict, verdict),
            "confidence": confidence,
            "reason": html.escape(reason),
            "summary": format_summary(tamil_lines),
        })

    except Exception as e:
        return jsonify({
            "verdict": VERDICT_TAMIL["ERROR"],
            "confidence": None,
            "reason": html.escape(
                f"இந்த தளத்தைத் திறக்க முடியவில்லை ({str(e)}). செய்தி உரையை நேராக ஒட்டி முயற்சிக்கவும்."
            ),
            "summary": "",
        })


@app.route("/translate", methods=["POST", "OPTIONS"])
def translate_result():
    if request.method == "OPTIONS":
        return ("", 204)

    data = request.get_json(silent=True) or {}
    raw_target = (data.get("target") or "ta").strip().lower()
    target = ALLOWED_LANGS_MAP.get(raw_target)
    if not target:
        return jsonify({"error": "Unsupported language"}), 400

    verdict = (data.get("verdict") or "").strip()
    reason = (data.get("reason") or "").strip()
    raw_lines = data.get("lines") or []
    clean_lines = [str(line).strip() for line in raw_lines if str(line).strip()]

    return jsonify({
        "verdict": to_lang(verdict, target) if verdict else "",
        "reason": to_lang(reason, target) if reason else "",
        "lines": translate_lines_to(clean_lines, target) if clean_lines else [],
    })


@app.route("/check", methods=["POST", "OPTIONS"])
def check_news():
    if request.method == "OPTIONS":
        return ("", 204)

    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "சரியான செய்தி இணைப்பை ஒட்டவும்."}), 400

    try:
        _, lines = extract_lines_from_url(url, max_lines=5)
        if not lines:
            return jsonify({
                "error": "இந்த இணைப்பிலிருந்து 5 வரிகளை எடுக்க முடியவில்லை (தளம் தடுத்திருக்கலாம்)."
            }), 400
        return jsonify({"lines": translate_lines(lines)})
    except Exception as e:
        return jsonify({"error": f"தகவலை எடுக்க முடியவில்லை: {str(e)}"}), 500


if __name__ == "__main__":
    print("=== TRUTH LENS MULTI-LANGUAGE MODE ACTIVE ===")
    app.run(debug=True, port=5000)