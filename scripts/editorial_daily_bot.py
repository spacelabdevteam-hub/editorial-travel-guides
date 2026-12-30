#!/usr/bin/env python3
"""
Space Journey — Autonomous Daily Editorial Bot (v1.1 — DeepSeek + Gemini auto-detect)
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKLOG_PATH = ROOT / "data" / "editorial_backlog_es_2027.json"
UA = "SpaceJourneyEditorialBot/1.0 (https://spacejourney.app; editorial@spacejourney.app)"

BANNED_AI_PHRASES = [
    "—", "«", "»",
    "en el dinámico mundo", "sumérgete en", "un tapiz de",
    "joya escondida", "sin lugar a dudas", "en conclusión,",
    "te invitamos a descubrir", "una experiencia inolvidable",
]


def http_json(url, headers=None, data=None, method="GET", timeout=25):
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def lookup_wikidata(term):
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbsearchentities", "search": term, "language": "es", "limit": 1, "format": "json"
    })
    hits = http_json(url).get("search", [])
    if not hits:
        return None
    qid = hits[0]["id"]
    time.sleep(0.4)
    u2 = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
        "action": "wbgetentities", "ids": qid, "props": "sitelinks", "sitefilter": "eswiki|enwiki", "format": "json"
    })
    sl = http_json(u2).get("entities", {}).get(qid, {}).get("sitelinks", {})
    same_as = [f"https://www.wikidata.org/wiki/{qid}"]
    if "eswiki" in sl:
        same_as.append("https://es.wikipedia.org/wiki/" + urllib.parse.quote(sl["eswiki"]["title"].replace(" ", "_")))
    if "enwiki" in sl:
        same_as.append("https://en.wikipedia.org/wiki/" + urllib.parse.quote(sl["enwiki"]["title"].replace(" ", "_")))
    return {"name": hits[0].get("label", term), "qid": qid, "sameAs": same_as}


def search_wikimedia_photos(query, orientation="portrait", limit=8):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": query, "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "format": "json"
    })
    pages = http_json(url).get("query", {}).get("pages", {})
    out = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        w, h = ii.get("width", 0), ii.get("height", 0)
        if "jpeg" not in ii.get("mime", "") or w < 1200 or h < 800:
            continue
        if orientation == "portrait" and h < w * 0.9:
            continue
        if orientation == "landscape" and w < h * 1.1:
            continue
        meta = ii.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        if not any(ok in lic for ok in ("CC0", "CC BY", "Public domain")):
            continue
        art = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "Wikimedia Commons")).strip()[:50]
        out.append({"url": ii["url"].split("?")[0], "w": w, "h": h, "license": lic, "credit": f"Foto: {art} (Wikimedia Commons, {lic})"})
    return out


def qa_gate(title, html_body, aeo_lead):
    errors = []
    combined = f"{title}\n{aeo_lead}\n{html_body}".lower()
    for bad in BANNED_AI_PHRASES:
        if bad in combined:
            errors.append(f"Banned AI token found: {bad!r}")
    words = len(re.sub(r"<[^>]+>", " ", html_body).split())
    if words < 650:
        errors.append(f"Article too short ({words} words; minimum 650)")
    if "[sj_editorial_earth" in html_body.lower():
        errors.append("Duplicate [sj_editorial_earth] shortcode in post_content")
    if "573150735802" in html_body:
        errors.append("Wrong legacy +57 WhatsApp number detected")
    return errors


def call_gemini_article(item, entities):
    """Generate structured JSON editorial guide via DeepSeek (sk-...) or Gemini (AIza...)."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY / DEEPSEEK_API_KEY environment variable")
    prompt = f"""Eres el editor jefe de Editorial Space Journey (https://spacejourney.app).
Escribe una guía editorial en español de 950 a 1.200 palabras sobre: "{item['keyword']}" (destino: {item['destination']}, pilar: {item['pillar']}).

REGLAS INQUEBRANTABLES:
- Ritmo humano irregular (frases cortas mezcladas con medias), estilo revista de viajes (Monocle / National Geographic), tono cercano y contemplativo.
- CERO guiones largos (—), CERO comillas angulares (« »), CERO guiones bajos, CERO clichés IA ("en el dinámico mundo", "sumérgete en", "joya escondida", "tapiz de").
- Sentence case estricto en el título (<= 60 caracteres) y en todos los H2.
- Incluye 3-4 H2 prácticos, enlaces naturales a Space Journey (/planificador-de-viajes/, /earth/, /ciudades/) y un shortcode [sj_editorial_cta tool="planner"] antes del último H2.
- NO incluyas [sj_editorial_earth] en el texto.

Devuelve SOLO JSON válido con esta estructura:
{{
  "title": "...",
  "slug": "...",
  "aeo_lead": "Respuesta directa factual de 45-60 palabras para Google AI Overviews.",
  "cover_caption": "1 frase práctica para el pie de portada.",
  "html_body": "<p>...</p><h2>...</h2>...",
  "faqs": [{{"q": "...", "a": "..."}}, {{"q": "...", "a": "..."}}, {{"q": "...", "a": "..."}}]
}}"""

    if api_key.startswith("sk-"):
        payload = json.dumps({
            "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
            "messages": [
                {"role": "system", "content": "Responde exclusivamente con JSON válido sin bloques markdown."},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.65,
        }).encode("utf-8")
        res = http_json(
            "https://api.deepseek.com/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            data=payload,
            method="POST",
            timeout=90,
        )
        raw_text = res["choices"][0]["message"]["content"]
        return json.loads(raw_text)

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.65}
    }).encode("utf-8")
    res = http_json(url, headers={"Content-Type": "application/json"}, data=payload, method="POST", timeout=90)
    raw_text = res["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(raw_text)


def main():
    parser = argparse.ArgumentParser(description="Space Journey Daily Editorial Bot")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--status", choices=["draft", "publish"], default="draft")
    args = parser.parse_args()

    if not BACKLOG_PATH.exists():
        print(f"ERROR: Backlog not found at {BACKLOG_PATH}", file=sys.stderr)
        sys.exit(1)

    backlog = json.loads(BACKLOG_PATH.read_text(encoding="utf-8"))
    next_item = next((x for x in backlog if x.get("status") == "pending"), None)
    if not next_item:
        print("All backlog items already processed!")
        return

    print(f"[NEXT] #{next_item['id']} | {next_item['keyword']} | {next_item['pillar']} | ISO={next_item['countries']}")
    ent = lookup_wikidata(next_item.get("wikidata_query", next_item["destination"]))
    covers = search_wikimedia_photos(next_item.get("photo_query", next_item["destination"]), orientation="portrait")
    inlines = search_wikimedia_photos(next_item.get("photo_query", next_item["destination"]), orientation="landscape")
    if args.dry_run:
        print(f"[DRY-RUN OK] wikidata={ent} portrait={len(covers)} landscape={len(inlines)}")
        return

    article = call_gemini_article(next_item, ent)
    errs = qa_gate(article["title"], article["html_body"], article["aeo_lead"])
    if errs:
        print("[QA GATE FAILED] Saving as draft with warnings:", errs)
        args.status = "draft"

    wp_user = os.environ.get("WP_APP_USER", "")
    wp_pass = os.environ.get("WP_APP_PASS", "")
    if not wp_user or not wp_pass:
        raise RuntimeError("Missing WP_APP_USER / WP_APP_PASS")

    auth = base64.b64encode(f"{wp_user}:{wp_pass}".encode()).decode()
    cover_url = covers[0]["url"] if covers else "https://spacejourney.app/favicon-192.png"
    inline_urls = [x["url"] for x in inlines[:2]]
    gallery = [cover_url] + inline_urls

    post_payload = {
        "title": article["title"],
        "slug": article["slug"],
        "content": article["html_body"],
        "status": args.status,
        "meta": {
            "_sj_editorial_v1": "1",
            "_sj_editorial_pillar": next_item["pillar"],
            "_sj_editorial_dest_name": next_item["destination"],
            "_sj_editorial_countries": next_item["countries"],
            "_sj_editorial_earth_source": next_item.get("audio_source", "radio"),
            "_sj_editorial_aeo_lead": article["aeo_lead"],
            "_sj_editorial_cover_url": cover_url,
            "_sj_editorial_cover_caption": article.get("cover_caption", ""),
            "_sj_editorial_cover_credit": covers[0]["credit"] if covers else "",
            "_sj_editorial_gallery": gallery,
            "_sj_editorial_faq": json.dumps(article.get("faqs", []), ensure_ascii=False),
            "_sj_editorial_about": json.dumps({"type": "Place", "name": ent["name"], "sameAs": ent["sameAs"]}, ensure_ascii=False) if ent else "",
        },
    }
    created = http_json(
        "https://spacejourney.app/wp-json/wp/v2/posts",
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
        data=json.dumps(post_payload).encode("utf-8"),
        method="POST",
    )
    next_item["status"] = args.status
    next_item["wp_post_id"] = created.get("id")
    next_item["published_url"] = created.get("link")
    next_item["updated_at"] = datetime.now(timezone.utc).isoformat()
    BACKLOG_PATH.write_text(json.dumps(backlog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[CREATED] ID={created.get('id')} status={args.status} url={created.get('link')}")


if __name__ == "__main__":
    main()
