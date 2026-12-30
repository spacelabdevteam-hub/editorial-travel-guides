# Editorial Space Journey — Open Travel Guides & Autonomous Publishing Engine

Official open-data index and autonomous GitHub Actions publishing pipeline for **[Editorial Space Journey](https://spacejourney.app/editorial/)**.

## Live Ecosystem
- **Editorial Hub:** https://spacejourney.app/editorial/
- **Hugging Face Dataset (synced every 3 days):** https://huggingface.co/datasets/spacejourney/editorial-travel-guides
- **Sensory Earth 3D (227 territories):** https://spacejourney.app/earth/
- **Cultural Grounding Benchmark:** https://spacejourney.app/standards/cultural-grounding-benchmark/
- **WhatsApp Concierge AI:** https://wa.me/15168815121

## Autonomous Workflows (Off-Peak Valley Schedules)
1. **Daily Editorial Publisher (`23 11 * * *` UTC / 06:23 COL):** Generates 1 Spanish editorial guide/day from `data/editorial_backlog_es_2027.json` with verified Wikidata QIDs, 3 real photos (1 vertical `1200×1600` + 2 inline `1200×800`), strict Anti-AI QA Gate, and WordPress REST publishing.
2. **3-Day Knowledge Sync (`47 13 */3 * *` UTC / 08:47 COL):** Syncs newly published guides to `data/editorial_guides_index.json`, `data/editorial_guides.jsonl`, and Hugging Face Hub (`spacejourney/editorial-travel-guides`), feeding the Space Journey Engine MCP, Juno AI, and WhatsApp Concierge AI.

## License
Dataset & index licensed under **CC BY 4.0** by [Space Journey](https://spacejourney.app/).
