#!/usr/bin/env python3
"""
Space Journey — 3-Day Editorial Knowledge & Open-Data Sync (v1.0)
"""
import argparse
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "data" / "editorial_guides_index.json"
OUT_JSONL = ROOT / "data" / "editorial_guides.jsonl"
UA = "SpaceJourneyKnowledgeSync/1.0 (https://spacejourney.app)"


def fetch_published_posts():
    url = "https://spacejourney.app/wp-json/wp/v2/posts?per_page=100&status=publish&_fields=id,slug,link,date,modified,title,excerpt"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def strip_html(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--push-hf", action="store_true")
    args = parser.parse_args()

    posts = fetch_published_posts()
    records = []
    for p in posts:
        records.append({
            "id": p["id"],
            "slug": p["slug"],
            "title": strip_html(p["title"]["rendered"]),
            "summary": strip_html(p["excerpt"]["rendered"]),
            "url": p["link"],
            "date_published": p["date"],
            "date_modified": p["modified"],
            "publisher": "Editorial Space Journey",
            "whatsapp_concierge": "https://wa.me/15168815121",
        })

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0",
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

    print(f"[SYNC OK] Exported {len(records)} published guides")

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
            commit_message=f"Auto-sync {len(records)} Space Journey Editorial guides",
        )
        print(f"[HF SYNC OK] Uploaded to https://huggingface.co/datasets/{repo_id}")


if __name__ == "__main__":
    main()
