import os
import time
import json
import html
import copy
import re
from urllib.parse import quote
import httpx
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from ddgs import DDGS
from groq import Groq

os.environ["PYTHONUTF8"] = "1"

st.set_page_config(page_title="Smart Travel AI", layout="wide", initial_sidebar_state="collapsed")

CACHE_VERSION = "v21"
MIN_STOPS = 3

LANG = "ar"


def tx(ar, en=None):
    return en if (LANG == "en" and en is not None) else ar


def lang_rule():
    if LANG != "en":
        return ""
    return ("اكتب كل القيم النصية في JSON (الملخص، الأوصاف، الأسباب، الفترات، أسماء بنود الميزانية، الملاحظات، النصائح) باللغة الإنجليزية، "
            "واكتب اسم المكان بالإنجليزية وبجانبه الاسم العربي بين قوسين (هذا يلغي القاعدة 3). "
            "أبقِ قيمة مفتاح 'اليوم' بالعربية حرفياً كما هي، وأبقِ قيمة 'الحالة' بالعربية حرفياً (معتمد أو غير دقيق).\n")


MY_GROQ_KEY = ""


def get_api_keys() -> list:
    keys = [MY_GROQ_KEY.strip()] if MY_GROQ_KEY.strip() else []
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "groq_key.txt"), encoding="utf-8") as f:
            keys += [ln.strip() for ln in f if ln.strip()]
    except OSError:
        pass
    for name in ["GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3", "GROQ_API_KEY_4"]:
        k = os.environ.get(name, "")
        if not k:
            try:
                k = st.secrets[name]
            except Exception:
                k = ""
        if k.strip():
            keys.append(k.strip())
    return keys


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=Inter:wght@400;500;600;700&display=swap');
:root { color-scheme: dark !important; }
html, body, [class*="css"] { font-family: 'IBM Plex Sans Arabic', 'Inter', sans-serif !important; direction: rtl; text-align: right; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stToolbar"] { background-color: #0b0f19 !important; color: #f8fafc !important; }
label, label p, [data-testid="stWidgetLabel"] p, [data-testid="stExpander"] summary p { color: #e2e8f0 !important; font-weight: 600 !important; }
input, select, textarea, [data-baseweb="input"], [data-baseweb="input"] input, [data-baseweb="select"] > div { background-color: #1e293b !important; color: #f8fafc !important; border-color: #334155 !important; }
[data-testid="stNumberInput"] button { background-color: #1e293b !important; color: #f8fafc !important; border-color: #334155 !important; }
[data-testid="stExpander"] { background-color: #111827 !important; border: 1px solid #1f2937 !important; border-radius: 8px !important; }
[data-testid="stForm"] { background-color: #0f172a !important; border: 1px solid #1f2937 !important; border-radius: 10px !important; padding: 1rem !important; }
.stTabs [data-baseweb="tab"] p { color: #cbd5e1 !important; font-weight: 600 !important; }
.stTabs [aria-selected="true"] p { color: #e5c158 !important; }
.formal-header { background: linear-gradient(135deg, #111827 0%, #161f33 100%); border: 1px solid #1f2937; border-left: 4px solid #c59b27; border-radius: 10px; padding: 1.6rem 2rem; margin-bottom: 1.5rem; direction: ltr; text-align: left; font-family: 'Inter', sans-serif !important; }
.formal-header h1 { color: #f8fafc; font-weight: 700; font-size: 1.75rem; margin: 0 0 0.4rem 0; letter-spacing: -0.3px; }
.formal-header p { color: #94a3b8; font-size: 0.95rem; margin: 0; }
.arch-bar { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 1rem; padding-top: 0.9rem; border-top: 1px solid #1f2937; }
.arch-tag { background-color: #0f172a; color: #cbd5e1; border: 1px solid #334155; padding: 4px 12px; border-radius: 6px; font-size: 0.8rem; font-weight: 500; }
.kpi-box { background-color: #111827; border: 1px solid #1f2937; border-radius: 10px; padding: 1.2rem 1.4rem; margin-bottom: 0.8rem; }
.kpi-label { color: #94a3b8; font-size: 0.85rem; margin-bottom: 0.35rem; }
.kpi-num { color: #f8fafc; font-size: 1.55rem; font-weight: 700; }
.kpi-accent { color: #c59b27; }
.exec-summary { background-color: #111827; border: 1px solid #1f2937; border-right: 4px solid #3b82f6; border-radius: 8px; padding: 1.2rem 1.5rem; margin: 1.2rem 0; }
.exec-summary h4 { color: #f8fafc; font-size: 1.05rem; margin: 0 0 0.4rem 0; }
.exec-summary p { color: #cbd5e1; font-size: 0.95rem; line-height: 1.7; margin: 0; }
.timeline-container { border-right: 2px solid #334155; padding-right: 1.4rem; margin-right: 0.6rem; margin-top: 0.6rem; margin-bottom: 1.2rem; }
.timeline-item { position: relative; background-color: #111827; border: 1px solid #1f2937; border-radius: 10px; padding: 1.1rem 1.4rem; margin-bottom: 1rem; }
.timeline-dot { position: absolute; right: -1.85rem; top: 1.35rem; width: 12px; height: 12px; background-color: #c59b27; border: 2px solid #0b0f19; border-radius: 50%; }
.tl-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.45rem; flex-wrap: wrap; gap: 8px; }
.tl-period { background-color: #1e293b; color: #93c5fd; border: 1px solid #334155; padding: 2px 10px; border-radius: 5px; font-size: 0.8rem; font-weight: 600; }
.tl-cost { background-color: rgba(197, 155, 39, 0.12); color: #e5c158; border: 1px solid rgba(197, 155, 39, 0.3); padding: 2px 12px; border-radius: 5px; font-size: 0.82rem; font-weight: 600; }
.tl-place { color: #f8fafc; font-size: 1.1rem; font-weight: 700; margin: 0.25rem 0; }
.tl-desc { color: #94a3b8; font-size: 0.93rem; line-height: 1.65; margin: 0; }
.audit-card { background-color: #111827; border: 1px solid #1f2937; border-right: 3px solid #10b981; border-radius: 8px; padding: 0.9rem 1.2rem; margin-bottom: 0.7rem; }
.audit-card-warn { border-right-color: #ef4444; }
.audit-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.3rem; }
.audit-badge-ok { color: #34d399; background-color: rgba(16, 185, 129, 0.1); border: 1px solid rgba(16, 185, 129, 0.3); padding: 2px 10px; border-radius: 4px; font-size: 0.78rem; font-weight: 600; }
.audit-badge-warn { color: #f87171; background-color: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); padding: 2px 10px; border-radius: 4px; font-size: 0.78rem; font-weight: 600; }
.budget-row-card { background-color: #111827; border: 1px solid #1f2937; border-radius: 8px; padding: 0.85rem 1.1rem; margin-bottom: 0.6rem; display: flex; justify-content: space-between; align-items: center; }
div.stFormSubmitButton > button { background-color: #1e3a8a !important; color: #ffffff !important; border: 1px solid #2563eb !important; border-radius: 8px !important; padding: 0.65rem 1.5rem !important; font-size: 1rem !important; font-weight: 600 !important; }
div.stDownloadButton > button, div.stButton > button { background-color: #111827 !important; color: #f8fafc !important; border: 1px solid #334155 !important; border-radius: 8px !important; }
.advice-panel { background-color: #111827; border: 1px solid #1f2937; border-right: 4px solid #c59b27; border-radius: 8px; padding: 1.2rem 1.5rem; margin-top: 1rem; color: #e2e8f0; line-height: 1.8; font-size: 0.94rem; }
</style>
""", unsafe_allow_html=True)

esc = lambda x: html.escape(str(x))


def safe_json_loads(raw):
    raw = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S).strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw[4:].strip() if raw.startswith("json") else raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        dec = json.JSONDecoder()
        for i, ch in enumerate(raw):
            if ch in "{[":
                try:
                    return dec.raw_decode(raw[i:])[0]
                except json.JSONDecodeError:
                    continue
        raise


@st.cache_data(ttl=3600, show_spinner=False)
def get_active_models(api_key: str) -> list:
    client = Groq(api_key=api_key, max_retries=1, timeout=15)
    blocked = (
        "whisper", "guard", "tts", "vision", "embed", "compound",
        "8192", "gemma", "allam", "orpheus", "canopylabs", "playai", "safeguard"
    )
    models = [m.id for m in client.models.list().data if not any(b in m.id.lower() for b in blocked)]
    priority = ["qwen", "gpt-oss-120b", "gpt-oss-20b", "llama", "deepseek"]
    ordered = [m for p in priority for m in models if p in m.lower()]
    ordered = list(dict.fromkeys(ordered)) + [m for m in models if m not in ordered]
    return ordered


def is_rate_error(e) -> bool:
    m = str(e).lower()
    if m.startswith("all models failed"):
        return False
    return "429" in m or "rate_limit" in m or "rate limit" in m or "too many requests" in m


def explain_error(e) -> str:
    m = str(e)
    w = re.search(r"try again in ([0-9a-z.]+)", m, re.IGNORECASE)
    wait = f" ({w.group(1).rstrip('.')})" if w else ""
    if re.search(r"per day|\bTPD\b|\bRPD\b", m, re.IGNORECASE):
        return tx(f"وصل حساب Groq للحد اليومي المجاني. جرّبي لاحقاً{wait} أو أضيفي مفتاحاً من حساب ثاني.",
                  f"The Groq account reached its free daily limit. Try again later{wait} or add a key from another account.")
    return tx(f"وصلتم لحد الدقيقة في Groq. انتظري قليلاً{wait} وحاولي مرة ثانية.",
              f"The Groq per-minute limit was reached. Please wait a little{wait} and try again.")


@st.cache_resource
def get_model_state() -> dict:
    return {"bad": set(), "good": None}


def _ask(c, name, prompt, use_json):
    kw = {}
    if use_json and "gpt-oss" not in name.lower():
        kw["response_format"] = {"type": "json_object"}
    if "gpt-oss" in name.lower():
        kw["reasoning_effort"] = "low"
    r = c.chat.completions.create(
        model=name,
        temperature=0.2,
        max_tokens=16384,
        messages=[{"role": "user", "content": prompt}],
        **kw
    )
    return r.choices[0].message.content or ""


def call_llm(clients, models, prompt, fast=False):
    if not isinstance(clients, (list, tuple)):
        clients = [clients]
    state = get_model_state()
    models = [m for m in models if m not in state["bad"]] or list(models)
    if fast:
        small = [m for m in models if "8b" in m.lower() or "instant" in m.lower() or "20b" in m.lower()]
        models = small + [m for m in models if m not in small]
    elif state["good"] in models:
        models = [state["good"]] + [m for m in models if m != state["good"]]
    errors = []
    for attempt in range(2):
        errors = []
        for name in models:
            for c in clients:
                err = None
                for use_json in (True, False):
                    try:
                        text = _ask(c, name, prompt, use_json)
                        try:
                            safe_json_loads(text)
                        except Exception:
                            raise ValueError("non-JSON or empty reply: " + re.sub(r"\s+", " ", str(text))[:90])
                        if not fast:
                            state["good"] = name
                        return text, name
                    except Exception as e:
                        err = e
                        m = str(e).lower()
                        if is_rate_error(e) or "request too large" in m or "reduce the length" in m or "context" in m:
                            break
                errors.append((name, err))
                m = str(err).lower()
                if "request too large" in m:
                    state["bad"].add(name)
                    break
                if "reduce the length" in m or "context" in m:
                    break
        busy = [(n, e) for n, e in errors if is_rate_error(e)]
        if attempt == 0 and busy and len(busy) == len(errors):
            time.sleep(6)
            continue
        break
    parts = [f"{n}: " + re.sub(r"\s+", " ", str(e))[:150] for n, e in errors[:8]]
    head = "429 all models busy" if busy and len(busy) == len(errors) else "all models failed"
    raise RuntimeError(f"{head} ({len(errors)} models) | " + " | ".join(parts))


@st.cache_data(ttl=3600, show_spinner=False)
def search_web(query: str) -> str:
    try:
        with DDGS(timeout=8) as d:
            res = list(d.text(query, max_results=4))
        return "\n".join(f"- {r.get('title','')}: {r.get('body','')[:150]}" for r in res) or "لا توجد نتائج."
    except Exception as e:
        return f"Search error: {e}"


def enforce_budget(data: dict, budget: float) -> bool:
    items = data.get("itinerary", [])
    bd = data.get("budget_breakdown", [])
    total = sum(float(b.get("التكلفة", 0) or 0) for b in bd)
    cap = budget * 0.95
    scaled = total > budget
    if scaled and total > 0:
        f = cap / total
        for b in bd:
            b["التكلفة"] = round(float(b.get("التكلفة", 0) or 0) * f)
        for i in items:
            i["التكلفة_التقديرية"] = round(float(i.get("التكلفة_التقديرية", 0) or 0) * f)
        total = sum(b["التكلفة"] for b in bd)
    data["estimated_total_cost"] = total
    return scaled


ORD = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر",
       "الحادي عشر", "الثاني عشر", "الثالث عشر", "الرابع عشر"]


def day_labels(days):
    return [f"اليوم {ORD[i]}" for i in range(days)]


def tr_day(label):
    labels = day_labels(14)
    if LANG == "en" and label in labels:
        return f"Day {labels.index(label) + 1}"
    return label


_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def num(x) -> float:
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    m = re.search(r"\d+(?:\.\d+)?", str(x or "").translate(_DIGITS).replace(",", ""))
    return float(m.group()) if m else 0.0


def canon_day(label):
    t = str(label or "").translate(_DIGITS).strip()
    labels = day_labels(14)
    if t in labels:
        return t
    m = re.search(r"\d+", t)
    if m and 1 <= int(m.group()) <= 14:
        return labels[int(m.group()) - 1]
    return t


def clean_plan(d):
    if isinstance(d, list):
        d = {"itinerary": d}
    if not isinstance(d, dict):
        d = {}
    it = d.get("itinerary")
    d["itinerary"] = [i for i in it if isinstance(i, dict)] if isinstance(it, list) else []
    for i in d["itinerary"]:
        for k in ("الفترة", "المكان", "النشاط", "السبب"):
            if k in i and not isinstance(i[k], str):
                i[k] = str(i[k] or "")
        i["اليوم"] = canon_day(i.get("اليوم"))
        i["التكلفة_التقديرية"] = num(i.get("التكلفة_التقديرية"))
    bd = d.get("budget_breakdown")
    if isinstance(bd, dict):
        bd = [{"البند": k, "التكلفة": v} for k, v in bd.items()]
    d["budget_breakdown"] = [b for b in bd if isinstance(b, dict)] if isinstance(bd, list) else []
    for b in d["budget_breakdown"]:
        b["البند"] = str(b.get("البند", ""))
        b["التكلفة"] = num(b.get("التكلفة"))
    d["summary"] = str(d.get("summary", "") or "")
    d["estimated_total_cost"] = num(d.get("estimated_total_cost"))
    return d


def clean_critique(c):
    if not isinstance(c, dict):
        c = {}
    rv = c.get("reviews")
    c["reviews"] = [r for r in rv if isinstance(r, dict)] if isinstance(rv, list) else []
    for r in c["reviews"]:
        for k in ("اليوم", "المكان", "الحالة", "الملاحظة"):
            r[k] = str(r.get(k, "") or "")
        r["اليوم"] = canon_day(r["اليوم"])
    c["overall_advice"] = str(c.get("overall_advice", "") or "")
    c["has_errors"] = bool(c.get("has_errors"))
    return c


def missing_days(data, days):
    counts = {}
    for i in data.get("itinerary", []):
        d = str(i.get("اليوم", "")).strip()
        counts[d] = counts.get(d, 0) + 1
    return [d for d in day_labels(days) if counts.get(d, 0) < MIN_STOPS]


def make_clients():
    http = httpx.Client(headers={"User-Agent": "TravelAgentApp/2.0"})
    return [Groq(api_key=k, http_client=http, max_retries=0, timeout=45) for k in get_api_keys()]


def collect_texts(data, critique):
    refs = [(data, "summary")]
    for i in data.get("itinerary", []):
        refs += [(i, k) for k in ("الفترة", "النشاط", "السبب")]
    refs += [(b, "البند") for b in data.get("budget_breakdown", [])]
    refs += [(r, "الملاحظة") for r in critique.get("reviews", [])]
    refs.append((critique, "overall_advice"))
    return [(c, k) for c, k in refs if c.get(k)]


def translate_view(res, target):
    cache = res.setdefault("tr", {})
    if target in cache:
        return cache[target]
    clients = make_clients()
    models = get_active_models(clients[0].api_key)
    d, c = copy.deepcopy(res["data"]), copy.deepcopy(res["critique"])
    refs = collect_texts(d, c)
    texts = [obj[k] for obj, k in refs]
    lang_name = "English" if target == "en" else "العربية الفصحى"
    prompt = (f"ترجم كل نص في القائمة التالية إلى {lang_name} بنفس الترتيب، مع الحفاظ على المعنى والأرقام والأسماء، بدون إضافة أي معلومة جديدة. "
              f"أعد JSON فقط بالشكل {{\"t\": [...]}} وعدد عناصره بالضبط {len(texts)}:\n{json.dumps(texts, ensure_ascii=False)}")
    raw_t = safe_json_loads(call_llm(clients, models, prompt)[0])
    out = raw_t.get("t", []) if isinstance(raw_t, dict) else raw_t
    if len(out) != len(texts):
        raise RuntimeError("translation size mismatch")
    for (obj, k), v in zip(refs, out):
        obj[k] = str(v)
    cache[target] = {"data": d, "critique": c}
    return cache[target]


def build_report_html(data, critique, meta):
    cur = tx("ر.س", "SAR")
    its = data.get("itinerary", [])
    body = ""
    for d in dict.fromkeys(i.get("اليوم", "") for i in its):
        body += f"<h2>{esc(tr_day(d))}</h2>"
        for i in [x for x in its if x.get("اليوم") == d]:
            url = maps_url(i.get("المكان", ""), meta["destination"])
            why = f"<p><i>{esc(i.get('السبب', ''))}</i></p>" if i.get("السبب") else ""
            body += (f"<div class='stop'><b>{esc(i.get('الفترة', ''))}</b> — {esc(i.get('المكان', ''))} "
                     f"<span class='c'>{float(i.get('التكلفة_التقديرية', 0) or 0):,.0f} {cur}</span>"
                     f"<p>{esc(i.get('النشاط', ''))}</p>{why}<a href='{esc(url)}'>Google Maps</a></div>")
    rows = "".join(f"<tr><td>{esc(b.get('البند', ''))}</td><td>{float(b.get('التكلفة', 0) or 0):,.0f} {cur}</td></tr>" for b in data.get("budget_breakdown", []))
    return (f"<!doctype html><html dir='{tx('rtl', 'ltr')}' lang='{tx('ar', 'en')}'><head><meta charset='utf-8'><title>{esc(meta['destination'])}</title>"
            "<style>body{font-family:Arial,sans-serif;max-width:800px;margin:2rem auto;color:#1f2937;line-height:1.7}"
            "h1{border-bottom:3px solid #c59b27}.stop{border:1px solid #e5e7eb;border-radius:8px;padding:.7rem 1rem;margin:.6rem 0;page-break-inside:avoid}"
            ".c{float:left;color:#92400e;font-weight:bold}table{width:100%;border-collapse:collapse}td{border:1px solid #e5e7eb;padding:6px}</style></head><body>"
            f"<h1>{esc(meta['destination'])}</h1><p>{meta['days']} {tx('أيام', 'days')} · {meta['people']} {tx('أشخاص', 'travelers')} · "
            f"{tx('الميزانية', 'Budget')}: {meta['budget']:,.0f} {cur} · {tx('التكلفة التقديرية', 'Estimated cost')}: {meta['est']:,.0f} {cur} · "
            f"{tx('للفرد', 'Per person')}: {meta['est'] / meta['people']:,.0f} {cur}</p><p>{esc(data.get('summary', ''))}</p>"
            f"{body}<h2>{tx('الميزانية', 'Budget')}</h2><table>{rows}</table><h2>{tx('التوصيات', 'Recommendations')}</h2><p>{esc(critique.get('overall_advice', ''))}</p></body></html>")


def share_text(data, meta):
    lines = [f"✈️ {meta['destination']} — {meta['days']} {tx('أيام', 'days')} / {meta['people']} {tx('أشخاص', 'travelers')}"]
    its = data.get("itinerary", [])
    for d in dict.fromkeys(i.get("اليوم", "") for i in its):
        lines.append("\n" + tr_day(d))
        lines += [f"• {i.get('الفترة', '')}: {i.get('المكان', '')}" for i in its if i.get("اليوم") == d]
    return "\n".join(lines)[:1200]


def maps_url(place: str, destination: str) -> str:
    clean_place = re.sub(r"\(.*?\)", "", str(place or "")).strip()
    clean_dest = str(destination or "").split("،")[0].split(",")[0].strip()
    return "[https://www.google.com/maps/search/?api=1&query=](https://www.google.com/maps/search/?api=1&query=)" + quote(f"{clean_place} {clean_dest}".strip())


def whatsapp_url(data, meta) -> str:
    return "[https://api.whatsapp.com/send?text=](https://api.whatsapp.com/send?text=)" + quote(share_text(data, meta))


def open_external_button(label: str, url: str):
    payload = json.dumps({"type": "OPEN_EXTERNAL", "url": url})
    components.html(f"""
    <style>
      html, body {{ margin:0; padding:0; background:transparent; font-family:-apple-system,BlinkMacSystemFont,'IBM Plex Sans Arabic',sans-serif; }}
      button {{
        width:100%; height:38px; background:#111827; color:#f8fafc;
        border:1px solid #334155; border-radius:8px; font-size:13.5px;
        font-weight:600; cursor:pointer; display:flex; align-items:center;
        justify-content:center; gap:6px; transition:0.15s;
      }}
      button:hover {{ border-color:#c59b27; color:#e5c158; }}
    </style>
    <button onclick='go()'>{html.escape(label)}</button>
    <script>
      function go() {{
        try {{ window.parent.parent.postMessage({payload}, "*"); }} catch(e) {{}}
        try {{ window.top.postMessage({payload}, "*"); }} catch(e) {{}}
      }}
    </script>
    """, height=42)


def stars_html(r) -> str:
    if not r:
        return ""
    n = round(r)
    return f' <span style="color:#e5c158; font-size:0.85rem;">{"★" * n}{"☆" * (5 - n)} {r:g}</span>'


def valid_rating(r, web: str):
    try:
        v = float(r)
    except (TypeError, ValueError):
        return None
    if not 1 <= v <= 5:
        return None
    if v != int(v):
        pat = rf"(?<![\d.]){re.escape(f'{v:.1f}')}(?![\d])"
    else:
        pat = rf"(?<![\d.]){int(v)}(?:\.0)?\s*(?:/\s*5|stars?|نجوم|نجمة|★)"
    return v if re.search(pat, web, re.IGNORECASE) else None


def ensure_all_days(client, models, data, destination, days, people, budget, web, status):
    for _ in range(2):
        miss = missing_days(data, days)
        if not miss:
            return data
        status.write(tx(f"التحقق من اكتمال الأيام: الأيام الناقصة ({'، '.join(miss)}) يتم استكمالها...", f"Checking completeness: completing {', '.join(tr_day(m) for m in miss)}..."))
        used = [i.get("المكان", "") for i in data.get("itinerary", [])]
        p = (
            f"خطة سفر إلى ({destination}) لعدد ({people}) أشخاص بميزانية كلية ({budget}) ريال، ينقصها الأيام أو المحطات: {miss}. أعد كل يوم منها كاملاً (3 إلى 4 محطات).\n"
            f"أماكن مستخدمة (لا تكررها): {json.dumps(used, ensure_ascii=False)}\n"
            f"استخدم أماكن حقيقية فقط من نتائج البحث:\n{web}\n"
            "لكل يوم ناقص أعد 3 إلى 4 محطات (كافيه ومطعم على الأقل) بتكاليف إجمالية للمجموعة، "
            "في حقل التقييم ضع رقماً فقط إذا ورد صراحة في نتائج البحث وإلا null. "
            "وصف النشاط جملتان بدون أسماء أطباق أو أسعار إلا إذا وردت في نتائج البحث. "
            f"{lang_rule()}"
            "وأعد أيضاً budget_breakdown محدّثاً للرحلة كاملة بحيث لا يتجاوز مجموعه الميزانية.\n"
            f"بنود الميزانية الحالية:\n{json.dumps(data.get('budget_breakdown', []), ensure_ascii=False)}\n"
            'أعد JSON فقط: {"itinerary": [{"اليوم": "", "الفترة": "", "المكان": "", "النشاط": "", "السبب": "", "التقييم": null, "التكلفة_التقديرية": 0}], '
            '"budget_breakdown": [{"البند": "", "التكلفة": 0}]} وفي itinerary الأيام الناقصة فقط.'
        )
        extra = clean_plan(safe_json_loads(call_llm(client, models, p)[0]))
        new_items = [i for i in extra.get("itinerary", []) if i.get("اليوم") in miss]
        if new_items:
            regenerated = {i.get("اليوم") for i in new_items}
            data["itinerary"] = [i for i in data.get("itinerary", []) if i.get("اليوم") not in regenerated] + new_items
        if extra.get("budget_breakdown"):
            data["budget_breakdown"] = extra["budget_breakdown"]
    return data


def critic_prompt(destination, itinerary):
    return (
        f"أنت وكيل تدقيق جودة لخطط السفر في ({destination}). افحص كل مكان وتأكد من وجوده الفعلي وعدم تكراره:\n"
        f"{json.dumps([{'اليوم': i.get('اليوم'), 'المكان': i.get('المكان')} for i in itinerary], ensure_ascii=False)}\n"
        f"{lang_rule()}"
        'أعد JSON فقط: {"has_errors": false, "reviews": [{"اليوم": "", "المكان": "", "الحالة": "معتمد أو غير دقيق", "الملاحظة": ""}], '
        '"overall_advice": "تقييم واقعية الأسعار مع 3 توصيات عملية مختصرة"}'
    )


@st.cache_resource
def get_plan_cache() -> dict:
    return {}


def run_pipeline(client, destination, days, people, budget, prefs, status, style="متوسط"):
    t0 = time.time()
    models = get_active_models((client[0] if isinstance(client, list) else client).api_key)
    if not models:
        raise RuntimeError("لا توجد نماذج متاحة في الحساب.")

    status.write(tx("المرحلة الأولى (Research Agent): جمع بيانات حقيقية عن المطاعم والكافيهات والمعالم...", "Stage 1 (Research Agent): collecting real data on restaurants, cafes and landmarks..."))
    queries = [f"أفضل مطاعم {destination}", f"أشهر كافيهات {destination}",
               f"أماكن سياحية ومولات في {destination}", f"best cafes restaurants landmarks in {destination}"]
    with ThreadPoolExecutor(max_workers=4) as ex:
        r1, r2, r3, r4 = list(ex.map(search_web, queries))
    web = f"مطاعم:\n{r1}\n\nكافيهات:\n{r2}\n\nمعالم:\n{r3}\n\nEnglish:\n{r4}"

    status.write(tx("المرحلة الثانية (Planner Agent): بناء الجدول وتوزيع الميزانية...", "Stage 2 (Planner Agent): building the schedule and allocating the budget..."))
    per_day_cap = budget / days
    prompt = (
        f"أنت وكيل تخطيط سياحي. صمم خطة إلى ({destination}) لمدة ({days}) أيام لعدد ({people}) أشخاص بميزانية إجمالية قصوى ({budget}) ريال للمجموعة كلها "
        f"(حوالي {per_day_cap:,.0f} ريال يومياً)، حسب التفضيلات: ({prefs}).\n\n"
        f"مستوى الرحلة المطلوب: ({style}). اختر الأماكن وقدّر الأسعار بما يناسب هذا المستوى.\n"
        f"يجب أن تحتوي الخطة على كل الأيام التالية بدون استثناء: {'، '.join(day_labels(days))}.\n"
        f"نتائج بحث حقيقية:\n{web}\n\n"
        "القواعد:\n"
        "1. لا تخترع أي مكان غير موجود فعلياً في الوجهة.\n"
        "2. لا تكرر أي مكان.\n"
        f"3. اكتب اسم المكان بالعربية وبجانبه الإنجليزي.\n{lang_rule()}"
        f"4. كل التكاليف إجمالية للمجموعة ({people} أشخاص) وليست للفرد، ومجموعها لا يتجاوز {budget}.\n"
        "5. كل يوم فيه 3 إلى 4 محطات (صباح، ظهر/غداء، عصر، مساء) ويتضمن كافيه ومطعم على الأقل.\n"
        "6. في حقل السبب اكتب جملة واحدة قصيرة تشرح لماذا اخترت هذا المكان بالذات، اعتماداً على نتائج البحث أو تفضيلات المستخدم، "
        "ولا تخترع تقييمات أو أرقاماً أو معلومات غير موجودة في نتائج البحث.\n"
        "7. حقل النشاط وصف مختصر من جملتين: ماذا ستفعلون هناك، ولماذا يناسب التفضيلات، ونصيحة عملية عامة مثل أفضل وقت للزيارة، "
        "بدون ذكر أسماء أطباق أو أسعار أو ساعات عمل محددة إلا إذا وردت في نتائج البحث.\n"
        "8. في حقل التقييم ضع رقماً من 1 إلى 5 فقط إذا ورد تقييم هذا المكان صراحة في نتائج البحث، وإلا اجعله null ولا تخمّن أبداً.\n"
        "9. أسلوب ودي ومختصر. أعد JSON فقط بهذا الشكل:\n"
        '{"summary": "", "estimated_total_cost": 0, '
        '"itinerary": [{"اليوم": "اليوم الأول", "الفترة": "صباحاً", "المكان": "", "النشاط": "", "السبب": "", "التقييم": null, "التكلفة_التقديرية": 0}], '
        '"budget_breakdown": [{"البند": "الإقامة", "التكلفة": 0}, {"البند": "المطاعم والمقاهي", "التكلفة": 0}, '
        '{"البند": "الأنشطة والتسوق", "التكلفة": 0}, {"البند": "المواصلات", "التكلفة": 0}]}'
    )
    raw, used = call_llm(client, models, prompt)
    data = clean_plan(safe_json_loads(raw))
    data = ensure_all_days(client, models, data, destination, days, people, budget, web, status)

    status.write(tx("حارس الميزانية (Budget Guardrail): مطابقة التكاليف مع الميزانية...", "Budget Guardrail: matching costs to the budget..."))
    scaled = enforce_budget(data, budget)

    status.write(tx("المرحلة الثالثة (Critic Agent): فحص الأسماء والتكرار...", "Stage 3 (Critic Agent): checking names and duplicates..."))
    critique = clean_critique(safe_json_loads(call_llm(client, models, critic_prompt(destination, data.get("itinerary", [])), fast=True)[0]))
    flagged = {r.get("المكان", "") for r in critique.get("reviews", []) if "غير دقيق" in r.get("الحالة", "")}
    seen, kept, dupes = set(), [], []
    for i in data.get("itinerary", []):
        name = i.get("المكان", "")
        if name in flagged:
            continue
        if name in seen:
            dupes.append(name)
            continue
        seen.add(name)
        kept.append(i)
    removed = sorted(flagged | set(dupes))
    fixed = bool(removed)
    if fixed:
        status.write(tx("المرحلة الرابعة (Self-Correction Loop): استبعاد الأماكن المشكوك فيها أو المكررة...", "Stage 4 (Self-Correction Loop): removing doubtful or duplicate places..."))
        data["itinerary"] = kept
        critique["reviews"] = [r for r in critique.get("reviews", []) if r.get("المكان", "") not in flagged]
        data = ensure_all_days(client, models, data, destination, days, people, budget, web, status)
        scaled = enforce_budget(data, budget) or scaled

    for i in data.get("itinerary", []):
        i["رابط_الخريطة"] = maps_url(i.get("المكان", ""), destination)
        i["التقييم"] = valid_rating(i.get("التقييم"), web)

    return {"data": data, "critique": critique, "removed": removed, "lang": LANG, "style": style, "secs": round(time.time() - t0), "model": used, "scaled": scaled, "fixed": fixed,
            "destination": destination, "days": days, "people": people, "budget": budget}


st.markdown(
    '<div class="formal-header">'
    '<h1>Smart Travel AI</h1>'
    '<p>Autonomous Multi-Agent System for Real-Time Tourism Research, Budget Guardrails, and Self-Correction Quality Verification</p>'
    '<div class="arch-bar">'
    '<span class="arch-tag">1. Research Agent</span><span class="arch-tag">2. Planner Agent</span>'
    '<span class="arch-tag">3. Budget Guardrail</span><span class="arch-tag">4. Self-Correction Critic</span>'
    '</div></div>', unsafe_allow_html=True)

st.markdown("""<style>
[data-testid="stButtonGroup"] button, div[data-testid="stRadio"] label[data-baseweb="radio"] { border-radius: 999px !important; }
[data-testid="stButtonGroup"] button { background: #111827 !important; border: 1px solid #334155 !important; color: #cbd5e1 !important; padding: 0.35rem 1.4rem !important; font-weight: 600 !important; }
[data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] { background: #c59b27 !important; border-color: #c59b27 !important; color: #0b0f19 !important; }
div[data-testid="stRadio"] div[role="radiogroup"] { background: #111827; border: 1px solid #334155; border-radius: 999px; padding: 4px; width: fit-content; gap: 0; }
div[data-testid="stRadio"] label[data-baseweb="radio"] { margin: 0; padding: 6px 22px; cursor: pointer; }
div[data-testid="stRadio"] label[data-baseweb="radio"] > div:first-child { display: none; }
div[data-testid="stRadio"] label[data-baseweb="radio"] p { color: #cbd5e1; font-weight: 600; }
div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) { background: #c59b27; }
div[data-testid="stRadio"] label[data-baseweb="radio"]:has(input:checked) p { color: #0b0f19; }
</style>""", unsafe_allow_html=True)
if hasattr(st, "segmented_control"):
    lang_choice = st.segmented_control("Language", ["العربية", "English"], default="العربية", key="lang_choice",
                                       label_visibility="collapsed") or "العربية"
else:
    lang_choice = st.radio("Language", ["العربية", "English"], horizontal=True, key="lang_choice", label_visibility="collapsed")
LANG = "en" if lang_choice == "English" else "ar"
if LANG == "en":
    st.markdown("""<style>
html, body, [class*="css"], .stApp { direction: ltr; text-align: left; }
.timeline-container { border-right: 0; border-left: 2px solid #334155; padding-right: 0; padding-left: 1.4rem; margin-right: 0; margin-left: 0.6rem; }
.timeline-dot { right: auto; left: -1.85rem; }
.exec-summary { border-right-width: 1px; border-left: 4px solid #3b82f6; }
.advice-panel { border-right-width: 1px; border-left: 4px solid #c59b27; }
.audit-card { border-right-width: 1px; border-left: 3px solid #10b981; }
.audit-card-warn { border-left-color: #ef4444; }
</style>""", unsafe_allow_html=True)

with st.form("travel_form"):
    c1, c2, c3, c4 = st.columns([2, 1, 1, 1.5])
    destination = c1.text_input(tx("الوجهة السياحية", "Destination"), value=tx("الخرج، السعودية", "Al-Kharj, Saudi Arabia"))
    days = c2.number_input(tx("مدة الرحلة (أيام)", "Trip length (days)"), min_value=1, max_value=14, value=3)
    people = c3.number_input(tx("عدد الأشخاص", "Travelers"), min_value=1, max_value=20, value=2)
    budget = c4.number_input(tx("الميزانية المعتمدة (ريال سعودي)", "Total budget (SAR)"), min_value=500, max_value=200000, value=3000, step=500)
    c5, c6 = st.columns([3, 1.2])
    style = c6.selectbox(tx("مستوى الرحلة", "Trip style"), ["اقتصادي", "متوسط", "فاخر"], index=1,
                         format_func=lambda x: x if LANG == "ar" else {"اقتصادي": "Budget", "متوسط": "Standard", "فاخر": "Luxury"}[x])
    prefs = c5.text_input(tx("تفضيلات البرنامج السياحي", "Trip preferences"), value=tx("مقاهي مختصة، مطاعم محلية، مراكز تسوق، ومعالم ثقافية", "specialty cafes, local restaurants, shopping malls, cultural landmarks"))
    submitted = st.form_submit_button(tx("إنشاء خطة السفر المعتمدة", "Generate verified travel plan"), use_container_width=True)

with st.expander(tx("فحص النماذج والمفتاح", "Check models and key")):
    if st.button(tx("اختبري النماذج المتاحة في حسابك", "Test the models available in your account")):
        _clients = make_clients()
        if not _clients:
            st.error(tx("ما لقيت مفتاح Groq.", "No Groq key found."))
        else:
            rows = []
            for _m in get_active_models(_clients[0].api_key):
                try:
                    _kw = {"reasoning_effort": "low"} if "gpt-oss" in _m.lower() else {}
                    _clients[0].chat.completions.create(model=_m, max_tokens=64, messages=[{"role": "user", "content": "hi"}], **_kw)
                    rows.append({"model": _m, "status": "OK"})
                except Exception as _e:
                    rows.append({"model": _m, "status": re.sub(r"\s+", " ", str(_e))[:200]})
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

if submitted:
    keys = get_api_keys()
    if not keys:
        st.error(tx("لم يتم العثور على مفتاح Groq. ضعيه في Secrets باسم GROQ_API_KEY.", "Groq API key not found. Put it in Secrets as GROQ_API_KEY."))
        st.stop()
    http = httpx.Client(headers={"User-Agent": "TravelAgentApp/2.0"})
    client = [Groq(api_key=k, http_client=http, max_retries=0, timeout=45) for k in keys]
    with st.status(tx("جاري معالجة الطلب عبر منظومة الوكلاء...", "Processing your request with the agent system..."), expanded=True) as status:
        try:
            key = (CACHE_VERSION, destination.strip(), int(days), int(people), float(budget), prefs.strip(), style)
            cache = get_plan_cache()
            if key in cache:
                status.write(tx("تم استرجاع خطة جاهزة لنفس المدخلات.", "Loaded a ready plan for identical inputs."))
            else:
                cache[key] = run_pipeline(client, destination, int(days), int(people), float(budget), prefs, status, style)
            st.session_state["result"] = cache[key]
            status.update(label=tx(f"اكتمل إعداد ومراجعة الخطة (النموذج: {st.session_state['result']['model']})", f"Plan prepared and reviewed (model: {st.session_state['result']['model']})"), state="complete", expanded=False)
        except Exception as e:
            status.update(label=tx("تعذر إكمال المعالجة", "Could not complete processing"), state="error")
            if is_rate_error(e):
                st.warning(explain_error(e))
                st.caption(str(e)[:900])
            else:
                st.error(tx(f"تفاصيل الخطأ: {str(e)[:900]}", f"Error details: {str(e)[:900]}"))
            st.stop()

res = st.session_state.get("result")
if res:
    data, critique = res["data"], res["critique"]
    if res.get("lang", "ar") != LANG:
        try:
            with st.spinner(tx("جاري ترجمة الخطة...", "Translating the plan...")):
                view = translate_view(res, LANG)
            data, critique = view["data"], view["critique"]
        except Exception:
            st.warning(tx("تعذرت الترجمة الآن، تُعرض الخطة بلغتها الأصلية.", "Translation failed for now; showing the original language."))
    destination, days, people, budget = res["destination"], res["days"], res["people"], res["budget"]
    est_cost = float(data.get("estimated_total_cost", 0))
    itinerary_list = data.get("itinerary", [])
    if res["scaled"]:
        st.info(tx("حارس الميزانية: تم تخفيض التكاليف تلقائياً لتتوافق مع الميزانية المعتمدة.", "Budget guardrail: costs were reduced automatically to fit your budget."))

    st.markdown(f'<div class="exec-summary"><h4>{tx("الملخص التنفيذي للبرنامج السياحي", "Executive summary")} — {esc(destination)}</h4><p>{esc(data.get("summary", ""))}</p></div>', unsafe_allow_html=True)

    present_days = {i.get("اليوم", "") for i in itinerary_list}
    unique_days = [d for d in day_labels(days) if d in present_days] + sorted(present_days - set(day_labels(days)))
    day_costs = {d: sum(float(i.get("التكلفة_التقديرية", 0) or 0) for i in itinerary_list if i.get("اليوم") == d) for d in unique_days}
    top_day = max(day_costs, key=day_costs.get) if day_costs else "-"
    CUR = tx("ر.س", "SAR")
    kpis = [
        (tx("الميزانية المعتمدة", "Approved budget"), f"{budget:,.0f} {CUR}", ""),
        (tx("التكلفة التقديرية الإجمالية", "Total estimated cost"), f"{est_cost:,.0f} {CUR}", "kpi-accent"),
        (tx("تكلفة الفرد الواحد", "Cost per person"), f"{est_cost / people:,.0f} {CUR}", "kpi-accent"),
        (tx("الفائض المتبقي", "Remaining budget"), f"{budget - est_cost:,.0f} {CUR}", ""),
        (tx("تكلفة الفرد يومياً", "Per person per day"), f"{est_cost / people / days:,.0f} {CUR}", ""),
        (tx("نسبة استهلاك الميزانية", "Budget used"), f"{est_cost / budget * 100:.0f}%", ""),
        (tx("أعلى الأيام تكلفة", "Most expensive day"), esc(tr_day(top_day)), ""),
        (tx("عدد المحطات", "Number of stops"), f"{len(itinerary_list)} ({people} {tx('أشخاص', 'travelers')})", ""),
    ]
    for row in (kpis[:4], kpis[4:]):
        for col, (lb, v, cl) in zip(st.columns(4), row):
            col.markdown(f'<div class="kpi-box"><div class="kpi-label">{lb}</div><div class="kpi-num {cl}">{v}</div></div>', unsafe_allow_html=True)

    st.progress(min(est_cost / budget, 1.0), text=tx(f"استهلاك الميزانية: {est_cost / budget * 100:.0f}%", f"Budget used: {est_cost / budget * 100:.0f}%"))
    meta = {"destination": destination, "days": days, "people": people, "budget": budget, "est": est_cost}
    tab1, tab2, tab3 = st.tabs([tx("المسار الزمني للرحلة (Timeline)", "Trip timeline"), tx("التحليل المالي وتوزيع الميزانية", "Budget analysis"), tx("تقرير التدقيق وضمان الجودة", "Quality audit report")])

    with tab1:
        for idx, day_label in enumerate(unique_days):
            day_items = [i for i in itinerary_list if i.get("اليوم") == day_label]
            with st.expander(f"{tr_day(day_label)} — ({len(day_items)} {tx('محطات', 'stops')} | {tx('التكلفة التقديرية', 'Estimated cost')}: {day_costs[day_label]:,.0f} {CUR})", expanded=(idx == 0)):
                cards = "".join(
                    f'<div class="timeline-item"><div class="timeline-dot"></div>'
                    f'<div class="tl-top"><span class="tl-period">{esc(i.get("الفترة", ""))}</span>'
                    f'<span class="tl-cost">{tx("التكلفة التقديرية", "Estimated cost")}: {float(i.get("التكلفة_التقديرية", 0) or 0):,.0f} {CUR}</span></div>'
                    f'<div class="tl-place">{esc(i.get("المكان", ""))}{stars_html(i.get("التقييم"))}</div><p class="tl-desc">{esc(i.get("النشاط", ""))}</p>'
                    + (f'<p class="tl-desc" style="color:#e5c158; margin-top:0.45rem;">{tx("لماذا هذا المكان؟", "Why this place?")} {esc(i.get("السبب", ""))}</p>' if i.get("السبب") else "")
                    + '</div>'
                    for i in day_items)
                st.markdown(f'<div class="timeline-container">{cards}</div>', unsafe_allow_html=True)
                if day_items:
                    cols = st.columns(len(day_items))
                    for col, i in zip(cols, day_items):
                        place_short = re.sub(r"\(.*?\)", "", str(i.get("المكان", ""))).strip()[:22] or tx("الموقع", "Location")
                        with col:
                            open_external_button(f"📍 {place_short}", maps_url(i.get("المكان", ""), destination))
        d1, d2, d3 = st.columns(3)
        d1.download_button(tx("تصدير CSV", "Export CSV"), pd.DataFrame(itinerary_list).to_csv(index=False).encode("utf-8-sig"),
                           file_name="travel_itinerary.csv", mime="text/csv", use_container_width=True)
        d2.download_button(tx("تحميل التقرير (للطباعة / PDF)", "Download report (print / PDF)"), build_report_html(data, critique, meta).encode("utf-8"),
                           file_name="trip_report.html", mime="text/html", use_container_width=True)
        with d3:
            open_external_button(f"💬 {tx('مشاركة عبر واتساب', 'Share on WhatsApp')}", whatsapp_url(data, meta))

    with tab2:
        breakdown_list = data.get("budget_breakdown", [])
        breakdown_df = pd.DataFrame(breakdown_list)
        col_cards, col_chart = st.columns([1, 1.3])
        with col_cards:
            st.subheader(tx("تفصيل بنود الصرف", "Spending breakdown"))
            for b in breakdown_list:
                b_cost = float(b.get("التكلفة", 0) or 0)
                pct = b_cost / est_cost * 100 if est_cost > 0 else 0
                st.markdown(
                    f'<div class="budget-row-card"><div><div style="color:#f8fafc; font-weight:600;">{esc(b.get("البند", ""))}</div>'
                    f'<div style="color:#94a3b8; font-size:0.8rem;">{tx("يمثل", "Represents")} {pct:.1f}% {tx("من الإجمالي | للفرد:", "of total | per person:")} {b_cost / people:,.0f} {CUR}</div></div>'
                    f'<div style="color:#c59b27; font-weight:700; font-size:1.1rem;">{b_cost:,.0f} {CUR}</div></div>', unsafe_allow_html=True)
        with col_chart:
            st.subheader(tx("التوزيع البياني للتكاليف", "Cost distribution"))
            if not breakdown_df.empty:
                st.bar_chart(breakdown_df.set_index("البند")["التكلفة"], color="#c59b27")
            st.subheader(tx("الصرف حسب اليوم", "Spending by day"))
            if day_costs:
                st.bar_chart(pd.Series({tr_day(k): v for k, v in day_costs.items()}), color="#3b82f6")

    with tab3:
        st.subheader(tx("نتائج الفحص الآلي للمواقع (Critic Agent Verification)", "Automated place verification (Critic Agent)"))
        for rev in critique.get("reviews", []):
            st_txt = rev.get("الحالة", "معتمد")
            ok = "معتمد" in st_txt
            st.markdown(
                f'<div class="{"audit-card" if ok else "audit-card audit-card-warn"}"><div class="audit-header">'
                f'<span style="color:#f8fafc; font-weight:600;">{esc(rev.get("المكان", ""))} — <span style="color:#94a3b8; font-weight:400;">{esc(tr_day(rev.get("اليوم", "")))}</span></span>'
                f'<span class="{"audit-badge-ok" if ok else "audit-badge-warn"}">{esc(tx(st_txt, "Approved" if ok else "Unverified"))}</span></div>'
                f'<div style="color:#94a3b8; font-size:0.9rem;">{esc(rev.get("الملاحظة", ""))}</div></div>', unsafe_allow_html=True)
        if res.get("removed"):
            st.warning(tx("تم استبعاد أماكن تعذّر التحقق منها من الخطة: ", "Places that could not be verified were removed: ") + ", ".join(res["removed"]))
        st.markdown(f'<div class="advice-panel"><strong>{tx("التوصيات التنفيذية وملاحظات الجودة:", "Recommendations and quality notes:")}</strong><br><br>{esc(critique.get("overall_advice", ""))}</div>', unsafe_allow_html=True)
        st.caption(tx(f"تصحيح ذاتي: {'تم تنفيذه' if res['fixed'] else 'لم تكن هناك حاجة'}", f"Self-correction: {'applied' if res['fixed'] else 'not needed'}"))
        st.caption(f"⏱ {res.get('secs', '?')} s")
