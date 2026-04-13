"""Generate structured companion JSON files and cross-entity indexes."""

import json
import logging
from collections import defaultdict
from pathlib import Path

from config import (
    ASSET_CATALOG_PATH,
    ASSET_FILES_DIR,
    COMPANIONS_DIR,
    CONSOLE_BASE_URL,
    INDEXES_DIR,
)
from em_ingestor import _asset_source_id
from html_utils import extract_kx_links, fix_mojibake
from slugify import slugify

log = logging.getLogger(__name__)


def _filter_links(links: dict) -> dict:
    """Filter out empty/nan link values, handling both string and list types."""
    result = {}
    for k, v in links.items():
        if isinstance(v, list):
            if v:  # non-empty list
                result[k] = v
        elif v and str(v) != "nan":
            result[k] = v
    return result


def _fix_briefcase_url(url: str) -> str:
    """Insert /digitalbriefcase into reinventionconsole briefcase URLs if missing."""
    if url and "/new/briefcase/" in url and "/digitalbriefcase/" not in url:
        return url.replace("/new/briefcase/", "/digitalbriefcase/new/briefcase/")
    return url


def _collect_kx_links(uid: str, satellites: dict) -> list[dict]:
    """Collect and deduplicate KX links from satellite HTML content."""
    all_links: list[dict] = []
    seen_urls: set[str] = set()

    source_map = {
        "narrative": "STSolutionNarrative",
        "csuite": "STCSuite",
        "usp": "STUSP",
        "components": "STSolutionComponents",
        "ecosystem": "STEcoSystem",
    }

    for key, source_name in source_map.items():
        row = satellites.get(key, {}).get(uid)
        if not row:
            continue
        for field in ("Description", "Content"):
            text = row.get(field, "")
            for link in extract_kx_links(text):
                if link["url"] not in seen_urls:
                    seen_urls.add(link["url"])
                    all_links.append({**link, "source": source_name})

    return all_links


def generate_solution_companions(data: dict, output_dir: Path | None = None) -> dict[str, Path]:
    """Generate per-solution companion JSON files.

    Returns {slug: file_path}.
    """
    out = output_dir or COMPANIONS_DIR
    out.mkdir(parents=True, exist_ok=True)

    result: dict[str, Path] = {}

    for sol in data["master_solutions"]:
        uid = sol["UId"]
        name = sol["EntityName"]
        slug = slugify(name)

        # Deep link
        deep_link_template = sol.get("DeepLink", "")
        deep_link = deep_link_template.replace("{0}", CONSOLE_BASE_URL) if deep_link_template else ""
        deep_link = _fix_briefcase_url(deep_link)

        # Offerings
        offerings_raw = data["offerings"].get(uid, [])
        unique_offerings = sorted({o["offering_name"] for o in offerings_raw if o["offering_name"]})

        # Build offering lookup per asset
        offering_map: dict[str, list[str]] = defaultdict(list)
        for o in offerings_raw:
            if o["offering_name"]:
                if o["offering_name"] not in offering_map[o["asset_uid"]]:
                    offering_map[o["asset_uid"]].append(o["offering_name"])

        # Assets with solution-specific data
        components = data["solution_components"].get(uid, [])
        details = data["asset_details"]
        featured = data["featured_assets"]

        assets_json = []
        category_counts: dict[str, int] = defaultdict(int)
        genai_count = 0
        featured_count = 0

        for asset in components:
            key = (uid, asset["asset_uid"])
            detail = details.get(key, {})
            is_featured = key in featured
            asset_offerings = offering_map.get(asset["asset_uid"], [])

            if is_featured:
                featured_count += 1
            if detail.get("is_genai"):
                genai_count += 1
            category_counts[asset["root_category"]] += 1

            # Enrich with catalog-level asset data from asset_extract
            extract_entry = data["asset_extract"].get(asset["asset_uid"], {})

            # catalog_links: link fields filtered for empty/None/nan
            catalog_links = _filter_links(extract_entry.get("links", {}))

            # client_stories: list of {client_name, title, description, url}
            client_stories = [
                {
                    "client_name": s.get("client_name"),
                    "title": s.get("title"),
                    "description": s.get("description"),
                    "url": s.get("url"),
                }
                for s in extract_entry.get("client_stories", [])
                if isinstance(s, dict)
            ]

            # contacts: owner, poc, sponsor — filtered for None/nan
            def _contact_val(key: str) -> str | None:
                val = extract_entry.get(key)
                return val if val and str(val) != "nan" else None

            contacts = {
                "owner": _contact_val("owner"),
                "poc": _contact_val("poc"),
                "sponsor": _contact_val("sponsor"),
            }

            assets_json.append({
                "name": asset["name"],
                "uid": asset["asset_uid"],
                "category": asset["root_category"],
                "sub_category": asset["sub_category"],
                "is_featured": is_featured,
                "offerings": asset_offerings,
                "links": detail.get("links", {}),
                "catalog_links": catalog_links,
                "client_stories": client_stories,
                "contacts": contacts,
                "is_demo": extract_entry.get("is_demo", False),
            })

        # Experts
        experts_rows = data["satellites_all"].get("experts", {}).get(uid, [])
        experts: list[str] = []
        experts_deep_link = ""
        seen_expert_tokens: set[str] = set()
        for row in experts_rows:
            if row.get("ElementName", "") == "Experts":
                content = row.get("Content", "")
                if content:
                    for token in content.split():
                        # Dotted-name tokens: contain ".", not a URL, no digits
                        if "." in token and "://" not in token and not any(c.isdigit() for c in token):
                            # Validate: all parts split by "." are alphabetic and non-empty
                            parts = token.split(".")
                            if all(p.isalpha() and p for p in parts):
                                email = f"{token}@accenture.com"
                                if email not in seen_expert_tokens:
                                    seen_expert_tokens.add(email)
                                    experts.append(email)
                # Build deep link from DeepLink field
                if not experts_deep_link:
                    deep_link_template = row.get("DeepLink", "")
                    if deep_link_template:
                        experts_deep_link = deep_link_template.replace("{0}", CONSOLE_BASE_URL)
                        experts_deep_link = _fix_briefcase_url(experts_deep_link)

        # KX documents
        kx_docs = _collect_kx_links(uid, data["satellites"])

        # Industries and services (aggregate from asset extract for this solution's assets)
        solution_industries: set[str] = set()
        solution_services: set[str] = set()
        for asset in components:
            extract_entry = data["asset_extract"].get(asset["asset_uid"])
            if extract_entry:
                solution_industries.update(i for i in extract_entry.get("industries", []) if i and i != "nan")
                solution_services.update(s for s in extract_entry.get("services", []) if s and s != "nan")

        companion = {
            "slug": slug,
            "name": name,
            "uid": uid,
            "deep_link": deep_link,
            "last_modified": sol.get("LastModifiedDate", ""),
            "journey_title": components[0]["journey_title"] if components else "",
            "industries": sorted(solution_industries),
            "services": sorted(solution_services),
            "offerings": unique_offerings,
            "experts": experts,
            "experts_deep_link": experts_deep_link,
            "kx_documents": kx_docs,
            "asset_summary": {
                "total": len(components),
                "by_category": dict(category_counts),
                "genai_count": genai_count,
                "featured_count": featured_count,
            },
            "assets": assets_json,
        }

        filepath = out / f"{slug}.json"
        filepath.write_text(json.dumps(companion, indent=2, ensure_ascii=False), encoding="utf-8")
        result[slug] = filepath

    log.info("Generated %d solution companion JSONs", len(result))
    return result


def generate_asset_catalog(data: dict, output_path: Path | None = None) -> Path:
    """Generate the deduplicated asset catalog JSON.

    Returns path to the generated file.
    """
    out = output_path or ASSET_CATALOG_PATH
    out.parent.mkdir(parents=True, exist_ok=True)

    extract = data["asset_extract"]
    components = data["solution_components"]

    # Build asset -> solutions mapping
    asset_solutions: dict[str, list[str]] = defaultdict(list)
    for sol in data["master_solutions"]:
        uid = sol["UId"]
        slug = slugify(sol["EntityName"])
        for asset in components.get(uid, []):
            if slug not in asset_solutions[asset["asset_uid"]]:
                asset_solutions[asset["asset_uid"]].append(slug)

    catalog = {}
    for uid, asset in extract.items():
        asset_slug = slugify(asset["name"])
        # Compute the EM source_id that the ingestor will use — this is what
        # retrieval chunks will carry, so the selection service needs it for lookup.
        em_source_id = _asset_source_id(f"asset--{asset_slug}")
        # The slug as it appears after stripping the "asset." prefix from source_id
        em_slug = em_source_id.replace("asset.", "", 1)
        links = _filter_links(asset.get("links", {}))

        catalog[uid] = {
            "name": asset["name"],
            "slug": asset_slug,
            "em_slug": em_slug,
            "platform": asset.get("platform") if asset.get("platform") != "nan" else None,
            "is_genai": asset.get("is_genai", False),
            "onboarding_status": asset.get("onboarding_status"),
            "asset_type": asset.get("asset_type"),
            "industries": [i for i in asset.get("industries", []) if i and i != "nan"],
            "services": [s for s in asset.get("services", []) if s and s != "nan"],
            "is_monetized": asset.get("is_monetized", False),
            "is_catalogued": asset.get("is_catalogued", False),
            "links": links,
            "solutions": asset_solutions.get(uid, []),
            "owner": asset.get("owner") if asset.get("owner") and str(asset.get("owner")) != "nan" else None,
            "poc": asset.get("poc") if asset.get("poc") and str(asset.get("poc")) != "nan" else None,
        }

    out.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    log.info("Generated asset catalog with %d entries at %s", len(catalog), out)
    return out


def generate_asset_files(data: dict, output_dir: Path | None = None) -> dict[str, Path]:
    """Generate one JSON file per unique asset at output_dir/{slug}.json.

    Returns {slug: file_path}.
    """
    out = output_dir or ASSET_FILES_DIR
    out.mkdir(parents=True, exist_ok=True)

    extract = data["asset_extract"]
    components = data["solution_components"]

    # Build asset -> solutions mapping (same as generate_asset_catalog)
    asset_solutions: dict[str, list[str]] = defaultdict(list)
    for sol in data["master_solutions"]:
        uid = sol["UId"]
        sol_slug = slugify(sol["EntityName"])
        for asset in components.get(uid, []):
            if sol_slug not in asset_solutions[asset["asset_uid"]]:
                asset_solutions[asset["asset_uid"]].append(sol_slug)

    result: dict[str, Path] = {}

    for uid, asset in extract.items():
        asset_slug = slugify(asset["name"])
        em_source_id = _asset_source_id(f"asset--{asset_slug}")
        em_slug = em_source_id.replace("asset.", "", 1)

        # Catalog links — filter out empty/None/nan
        links = _filter_links(asset.get("links", {}))

        # Client stories — pass through as-is (list of dicts)
        raw_stories = asset.get("client_stories", [])
        client_stories = [
            {
                "client_name": s.get("client_name"),
                "title": fix_mojibake(s.get("title", "") or ""),
                "description": fix_mojibake(s.get("description", "") or ""),
                "url": s.get("url"),
            }
            for s in raw_stories
            if isinstance(s, dict)
        ]

        # Benefits — list of strings
        benefits = [fix_mojibake(b) for b in asset.get("benefits", []) if b and str(b) != "nan"]

        # Contacts — None when missing/nan
        def _contact(key: str) -> str | None:
            val = asset.get(key)
            return val if val and str(val) != "nan" else None

        asset_json = {
            # Base fields
            "name": asset["name"],
            "slug": asset_slug,
            "em_slug": em_slug,
            # Catalog links section
            "catalog_links": links,
            # Client stories section
            "client_stories": client_stories,
            # Benefits section
            "benefits": benefits,
            # Description section
            "description": {
                "description": fix_mojibake(asset.get("description", "") or ""),
                "short_description": fix_mojibake(asset.get("short_description", "") or ""),
                "use_case": fix_mojibake(asset.get("use_case", "") or ""),
            },
            # Contacts section
            "contacts": {
                "owner": _contact("owner"),
                "poc": _contact("poc"),
                "sponsor": _contact("sponsor"),
            },
            # Solutions section
            "solutions": asset_solutions.get(uid, []),
            # Metadata section
            "metadata": {
                "platform": asset.get("platform") if asset.get("platform") and str(asset.get("platform")) != "nan" else None,
                "asset_type": asset.get("asset_type"),
                "asset_sub_type": asset.get("asset_sub_type"),
                "is_genai": asset.get("is_genai", False),
                "is_demo": asset.get("is_demo", False),
                "is_monetized": asset.get("is_monetized", False),
                "is_catalogued": asset.get("is_catalogued", False),
                "onboarding_status": asset.get("onboarding_status"),
                "version_uid": asset.get("version_uid"),
            },
        }

        filepath = out / f"{asset_slug}.json"
        filepath.write_text(json.dumps(asset_json, indent=2, ensure_ascii=False), encoding="utf-8")
        result[asset_slug] = filepath

    log.info("Generated %d asset JSON files in %s", len(result), out)
    return result


def generate_indexes(data: dict, output_dir: Path | None = None) -> dict[str, Path]:
    """Generate cross-entity index files.

    Returns {index_name: file_path}.
    """
    out = output_dir or INDEXES_DIR
    out.mkdir(parents=True, exist_ok=True)

    extract = data["asset_extract"]
    components = data["solution_components"]

    # Industry index: industry -> [solution slugs]
    industry_solutions: dict[str, set[str]] = defaultdict(set)
    for sol in data["master_solutions"]:
        uid = sol["UId"]
        slug = slugify(sol["EntityName"])
        for asset in components.get(uid, []):
            asset_data = extract.get(asset["asset_uid"])
            if asset_data:
                for industry in asset_data.get("industries", []):
                    if industry and industry != "nan":
                        industry_solutions[industry].add(slug)

    industry_index = {k: sorted(v) for k, v in sorted(industry_solutions.items())}
    industry_path = out / "industry_index.json"
    industry_path.write_text(json.dumps(industry_index, indent=2), encoding="utf-8")

    # Platform index: platform -> [{asset_uid, asset_name, solutions}]
    platform_assets: dict[str, list[dict]] = defaultdict(list)
    asset_solutions_map: dict[str, list[str]] = defaultdict(list)
    for sol in data["master_solutions"]:
        uid = sol["UId"]
        slug = slugify(sol["EntityName"])
        for asset in components.get(uid, []):
            if slug not in asset_solutions_map[asset["asset_uid"]]:
                asset_solutions_map[asset["asset_uid"]].append(slug)

    seen_platform_assets: dict[str, set[str]] = defaultdict(set)
    for uid, asset in extract.items():
        platform = asset.get("platform")
        if platform and platform != "nan" and uid not in seen_platform_assets.get(platform, set()):
            seen_platform_assets.setdefault(platform, set()).add(uid)
            platform_assets[platform].append({
                "asset_uid": uid,
                "asset_name": asset["name"],
                "solutions": asset_solutions_map.get(uid, []),
            })

    platform_index = dict(sorted(platform_assets.items()))
    platform_path = out / "platform_index.json"
    platform_path.write_text(json.dumps(platform_index, indent=2), encoding="utf-8")

    log.info("Generated industry index (%d industries) and platform index (%d platforms)", len(industry_index), len(platform_index))
    return {"industry_index": industry_path, "platform_index": platform_path}


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from data_loader import load_all_data

    data = load_all_data()
    companions = generate_solution_companions(data)
    asset_files = generate_asset_files(data)
    indexes = generate_indexes(data)

    print(f"\nGenerated {len(companions)} companion JSONs in {COMPANIONS_DIR}")
    print(f"Generated {len(asset_files)} individual asset files in {ASSET_FILES_DIR}")
    print(f"Indexes: {', '.join(str(p) for p in indexes.values())}")


if __name__ == "__main__":
    main()
