import argparse
import csv
import hashlib
import io
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

RESEARCH_DOMAINS = {
    "artificial intelligence": ["ai", "machine learning", "deep learning", "neural network", "nlp", "computer vision"],
    "biology": ["biological", "biology", "genomics", "genetics", "molecular", "cell", "organism"],
    "chemistry": ["chemistry", "chemical", "molecular", "compound", "synthesis"],
    "climate science": ["climate", "global warming", "atmospheric", "carbon", "greenhouse"],
    "computer science": ["computing", "software", "algorithm", "programming", "cyber", "data science"],
    "earth science": ["geological", "geophysics", "seismic", "earth", "hydrology"],
    "engineering": ["engineering", "mechanical", "electrical", "civil", "aerospace"],
    "environmental science": ["environmental", "ecology", "ecosystem", "biodiversity", "conservation"],
    "health sciences": ["health", "medical", "clinical", "disease", "therapy", "patient", "biomedical"],
    "mathematics": ["mathematical", "statistics", "computational", "modeling", "quantitative"],
    "physics": ["physics", "quantum", "particle", "astrophysics", "cosmology"],
    "social sciences": ["social", "behavioral", "psychology", "sociology", "economics", "policy"],
}

METHODS_APPROACHES = {
    "computational modeling": ["simulation", "computational", "modeling", "model-based"],
    "data analysis": ["data analysis", "analytics", "statistical analysis", "data-driven"],
    "experimental": ["experimental", "laboratory", "bench", "field study", "empirical"],
    "field research": ["field research", "field study", "survey", "observational"],
    "machine learning": ["machine learning", "ml", "deep learning", "neural network", "ai model"],
    "mixed methods": ["mixed method", "qualitative", "quantitative"],
    "theoretical": ["theoretical", "theory", "conceptual", "framework"],
}

POPULATIONS = {
    "children": ["children", "pediatric", "youth", "adolescent", "child"],
    "communities": ["community", "communities", "population", "public"],
    "elderly": ["elderly", "aging", "geriatric", "older adult", "senior"],
    "general public": ["general public", "citizens", "society"],
    "researchers": ["researcher", "scientist", "investigator", "academic"],
    "students": ["student", "graduate", "undergraduate", "trainee", "fellow"],
    "underserved": ["underrepresented", "minority", "disadvantaged", "underserved", "equity"],
}

SPONSOR_THEMES = {
    "basic research": ["basic research", "fundamental", "foundational", "discovery"],
    "capacity building": ["capacity building", "training", "workforce", "education"],
    "collaboration": ["collaboration", "partnership", "consortium", "cooperative"],
    "diversity equity inclusion": ["diversity", "equity", "inclusion", "dei", "broadening participation"],
    "innovation": ["innovation", "novel", "emerging", "breakthrough", "transformative"],
    "national security": ["defense", "security", "national security", "military"],
    "public benefit": ["public benefit", "societal", "community impact", "public health"],
    "sustainability": ["sustainable", "sustainability", "green", "renewable"],
    "technology transfer": ["commercialization", "technology transfer", "industry", "translation"],
}

TAG_CATEGORIES = {
    "research_domains": RESEARCH_DOMAINS,
    "methods_approaches": METHODS_APPROACHES,
    "populations": POPULATIONS,
    "sponsor_themes": SPONSOR_THEMES,
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

GRANTS_CSV_BASE = "https://simpler.grants.gov/api/search/export"


def _foa_id(url: str, title: str) -> str:
    """Generate a deterministic FOA ID from URL + title."""
    return f"FOA-{hashlib.md5(f'{url}:{title}'.encode()).hexdigest()[:12].upper()}"


def fetch_grants_csv(
    export_url: str, max_foas: int = 0
) -> List[Tuple[Dict[str, Any], Dict[str, List[str]]]]:
    """Download the Simpler.Grants.gov CSV export and return (foa, tags) pairs."""
    print(f"Fetching grants from {export_url} ...")
    resp = requests.get(export_url, headers=HEADERS, timeout=120)
    resp.raise_for_status()

    rows = list(csv.DictReader(io.StringIO(resp.text)))
    print(f"  {len(rows)} opportunities retrieved")
    if max_foas > 0:
        rows = rows[:max_foas]

    results: List[Tuple[Dict[str, Any], Dict[str, List[str]]]] = []
    for i, row in enumerate(rows):
        opp_id = row.get("opportunity_number") or row.get("opportunity_id", "")
        title = row.get("opportunity_title", "")

        # Agency
        agency = row.get("agency_name", "")
        top = row.get("top_level_agency_name", "")
        if top and agency and top != agency:
            agency = f"{agency} ({top})"
        elif top and not agency:
            agency = top

        # Award range
        floor, ceil = row.get("award_floor", ""), row.get("award_ceiling", "")
        award = None
        if ceil and ceil not in ("0", ""):
            award = (f"${int(floor):,} - ${int(ceil):,}"
                     if floor and floor not in ("0", "")
                     else f"Up to ${int(ceil):,}")

        legacy_id = row.get("opportunity_id", "")
        src_url = f"https://simpler.grants.gov/opportunity/{legacy_id}" if legacy_id else export_url

        foa = {
            "foa_id": opp_id or _foa_id(src_url, title),
            "title": title,
            "agency": agency,
            "open_date": row.get("post_date"),
            "close_date": row.get("close_date"),
            "eligibility": row.get("applicant_eligibility_description"),
            "description": row.get("summary_description"),
            "award_range": award,
            "source_url": src_url,
            "opportunity_status": row.get("opportunity_status", ""),
            "funding_categories": row.get("funding_categories", ""),
            "funding_instruments": row.get("funding_instruments", ""),
            "applicant_types": row.get("applicant_types", ""),
            "estimated_total_program_funding": row.get("estimated_total_program_funding", ""),
            "expected_number_of_awards": row.get("expected_number_of_awards", ""),
            "is_cost_sharing": row.get("is_cost_sharing", ""),
            "agency_contact_description": row.get("agency_contact_description", ""),
            "agency_email_address": row.get("agency_email_address", ""),
        }
        results.append((foa, apply_tags(foa)))
        if (i + 1) % 200 == 0:
            print(f"  Processed {i + 1}/{len(rows)} ...")

    print(f"  Done — {len(results)} opportunities processed")
    return results


def apply_tags(foa: Dict[str, Any]) -> Dict[str, List[str]]:
    """Apply keyword-based semantic tags across all ontology categories."""
    text = " ".join(
        (foa.get(f) or "") for f in ("title", "description", "eligibility")
    ).lower()

    tags: Dict[str, List[str]] = {}
    for category, ontology in TAG_CATEGORIES.items():
        matched = []
        for label, keywords in ontology.items():
            if any(kw in text for kw in keywords):
                matched.append(label)
        tags[category] = matched
    return tags


def save_json(results: List[Tuple[Dict, Dict]], path: str):
    payload = {
        "foas": [{"foa": foa, "semantic_tags": tags} for foa, tags in results],
        "metadata": {
            "extraction_timestamp": datetime.now().isoformat(),
            "version": "1.0.0",
            "total_count": len(results),
        },
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"JSON saved to {path}")


def save_csv_file(results: List[Tuple[Dict, Dict]], path: str):
    core = ["foa_id", "title", "agency", "open_date", "close_date",
            "eligibility", "description", "award_range", "source_url"]
    extra = ["opportunity_status", "funding_categories", "funding_instruments",
             "applicant_types", "estimated_total_program_funding",
             "expected_number_of_awards", "is_cost_sharing",
             "agency_contact_description", "agency_email_address"]
    tag_cols = list(TAG_CATEGORIES.keys())

    has_extra = any(foa.get(f) for foa, _ in results for f in extra)
    fields = core + (extra if has_extra else []) + tag_cols

    rows = []
    for foa, tags in results:
        row = {f: foa.get(f, "") or "" for f in core + extra}
        row.update({c: "; ".join(tags.get(c, [])) for c in tag_cols})
        rows.append(row)

    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"CSV saved to {path}")



def ingest(url: str, max_foas: int = 0) -> List[Tuple[Dict, Dict]]:
    """Route *url* to the right scraper and return a list of (foa, tags)."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    path = parsed.path.lower()

    # Simpler.Grants.gov or Grants.gov → CSV export
    if "grants.gov" in domain:
        qs = parsed.query
        qs_parts = [p for p in qs.split("&") if p and not p.startswith("utm_")]
        export_url = GRANTS_CSV_BASE + ("?" + "&".join(qs_parts) if qs_parts else "")
        return fetch_grants_csv(export_url, max_foas)

    raise ValueError(f"Unsupported URL: {url}")



def main():
    ap = argparse.ArgumentParser(description="FOA Ingestion & Semantic Tagging Pipeline")
    ap.add_argument("--url", required=True, help="URL to ingest (Simpler.Grants.gov)")
    ap.add_argument("--out_dir", default="./out", help="Output directory (default: ./out)")
    ap.add_argument("--max_foas", type=int, default=0, help="Max FOAs to fetch (0 = all)")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)

    try:
        results = ingest(args.url, args.max_foas)
        if not results:
            print("No FOAs extracted.")
            raise SystemExit(1)

        save_json(results, os.path.join(args.out_dir, "foa.json"))
        save_csv_file(results, os.path.join(args.out_dir, "foa.csv"))

        print(f"\n{'='*50}")
        print(f"Extracted {len(results)} FOA(s)")
        print(f"{'='*50}")
        for i, (foa, tags) in enumerate(results[: min(len(results), 25)], 1):
            print(f"\n[{i}] {foa.get('foa_id', 'N/A')}")
            print(f"    {(foa.get('title') or 'N/A')[:70]}")
            print(f"    {foa.get('agency', 'N/A')}  |  {foa.get('open_date','?')} -> {foa.get('close_date','?')}")
        if len(results) > 25:
            print(f"\n... and {len(results) - 25} more (see output files)")
        print(f"\n{'='*50}\nDone.\n")

    except requests.RequestException as e:
        print(f"HTTP error: {e}")
        raise SystemExit(1)
    except Exception as e:
        import traceback
        print(f"Error: {e}")
        traceback.print_exc()
        raise SystemExit(1)


if __name__ == "__main__":
    main()

