#!/usr/bin/env python3
"""
Space Journey — 3-Day Editorial Knowledge & Open-Data Sync (v2.0)
Fetches all published Editorial Space Journey guides (with _sj_editorial_* REST meta) and:
  1. Exports rich structured JSON index (data/editorial_guides_index.json) for GitHub & Space Journey Engine MCP
     (destination, pillar, ISO countries, Wikidata QID, clean AEO summary, cover URL, personalized WhatsApp Concierge AI link).
  2. Exports clean JSONL dataset (data/editorial_guides.jsonl) and uploads to Hugging Face Hub
     (spacejourney/editorial-travel-guides) when HF_TOKEN is configured.
"""
import argparse
import html
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "data" / "editorial_guides_index.json"
OUT_JSONL = ROOT / "data" / "editorial_guides.jsonl"
UA = "SpaceJourneyKnowledgeSync/2.0 (https://spacejourney.app)"


def fetch_published_posts():
    url = (
        "https://spacejourney.app/wp-json/wp/v2/posts"
        "?per_page=100&status=publish&_fields=id,slug,link,date,modified,title,excerpt,meta"
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def clean_text(s):
    no_tags = re.sub(r"<[^>]+>", " ", s or "")
    unescaped = html.unescape(no_tags)
    return re.sub(r"\s+", " ", unescaped).strip()


def extract_wikidata_qid(about_raw):
    if not about_raw:
        return ""
    try:
        obj = json.loads(about_raw) if isinstance(about_raw, str) else about_raw
        for u in (obj.get("sameAs") or []):
            m = re.search(r"wikidata\.org/wiki/(Q\d+)", str(u))
            if m:
                return m.group(1)
    except Exception:
        pass
    return ""


def main():
    parser = argparse.ArgumentParser(description="Sync Editorial guides to GitHub, MCP & Hugging Face")
    parser.add_argument("--push-hf", action="store_true")
    args = parser.parse_args()

    posts = fetch_published_posts()
    records = []
    for p in posts:
        meta = p.get("meta") if isinstance(p.get("meta"), dict) else {}
        if str(meta.get("_sj_editorial_v1", "")) != "1":
            continue
        title = clean_text(p["title"]["rendered"])
        dest = (meta.get("_sj_editorial_dest_name") or "").strip() or title
        pillar = (meta.get("_sj_editorial_pillar") or "").strip()
        countries = (meta.get("_sj_editorial_countries") or "").strip()
        aeo_lead = clean_text(meta.get("_sj_editorial_aeo_lead") or p["excerpt"]["rendered"])
        cover_url = (meta.get("_sj_editorial_cover_url") or "").strip()
        qid = extract_wikidata_qid(meta.get("_sj_editorial_about"))
        guide_url = p["link"]

        wa_msg = f"Hola Juno AI, estoy explorando la guía de {dest} en Space Journey ({guide_url}) y quiero armar mi ruta."
        wa_link = "https://wa.me/15168815121?text=" + urllib.parse.quote(wa_msg, safe="")

        records.append({
            "id": p["id"],
            "slug": p["slug"],
            "title": title,
            "destination": dest,
            "pillar": pillar,
            "iso_countries": countries,
            "wikidata_qid": qid,
            "summary": aeo_lead,
            "url": guide_url,
            "cover_url": cover_url,
            "date_published": p["date"],
            "date_modified": p["modified"],
            "publisher": "Editorial Space Journey",
            "whatsapp_concierge": wa_link,
        })

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "2.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_guides": len(records),
        "source": "https://spacejourney.app/editorial/",
        "license": "CC-BY-4.0",
        "guides": records,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    with OUT_JSONL.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"[SYNC v2 OK] Exported {len(records)} Editorial guides with personalized WhatsApp links & Wikidata QIDs")

    if args.push_hf:
        hf_token = os.environ.get("HF_TOKEN", "").strip()
        if not hf_token:
            print("[SKIP HF] HF_TOKEN not set")
            return
        from huggingface_hub import HfApi
        api = HfApi(token=hf_token)
        repo_id = "spacejourney/editorial-travel-guides"
        api.create_repo(repo_id=repo_id, repo_type="dataset", exist_ok=True)
        api.upload_file(
            path_or_fileobj=str(OUT_JSONL),
            path_in_repo="data/editorial_guides.jsonl",
            repo_id=repo_id,
            repo_type="dataset",
            commit_message=f"v2.0 sync: {len(records)} guides with destination, Wikidata QID & personalized WhatsApp Concierge",
        )
        print(f"[HF SYNC OK] Uploaded v2.0 to https://huggingface.co/datasets/{repo_id}")


if __name__ == "__main__":
    main()
