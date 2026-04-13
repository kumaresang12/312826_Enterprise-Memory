"""Load all source data files into memory for document and companion generation."""

import csv
import logging
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

# Some CSVs contain very large HTML fields; raise the limit to handle them.
csv.field_size_limit(sys.maxsize)

import pandas as pd

from config import (
    ASSET_DESCRIPTION_CSV,
    ASSET_DETAILS_CSV,
    ASSET_EXTRACT_XLSX,
    BPM_CSV,
    CLIENT_JOURNEY_CSV,
    CLIENT_STORIES_CSV,
    COMPONENTS_CSV,
    CSUITE_CSV,
    CUSTOM_CSV,
    ECOSYSTEM_CSV,
    EXPERTS_CSV,
    FEATURED_XLSX,
    MAPPING_XLSX,
    NARRATIVE_CSV,
    PROD_READY_CSV,
    SOLUTION_COMPONENT_CSV,
    ST360_CSV,
    SUSTAINABILITY_CSV,
    THOUGHT_LEADERSHIP_CSV,
    USP_CSV,
)
from html_utils import fix_mojibake, parse_asset_links

log = logging.getLogger(__name__)


def _load_csv_by_uid(filepath: Path) -> dict[str, dict]:
    """Load a satellite CSV into a dict keyed by UId (first row per UId wins)."""
    data: dict[str, dict] = {}
    with open(filepath, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            uid = row["UId"]
            if uid not in data:
                data[uid] = row
    return data


def _load_csv_all_by_uid(filepath: Path) -> dict[str, list[dict]]:
    """Load a satellite CSV returning ALL rows per UId."""
    data: dict[str, list[dict]] = defaultdict(list)
    with open(filepath, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            data[row["UId"]].append(row)
    return dict(data)


def _load_solution_components() -> dict[str, list[dict]]:
    """Load SolutionComponent.csv -> {BriefcaseUId: [asset_info, ...]}."""
    data: dict[str, list[dict]] = defaultdict(list)
    with open(SOLUTION_COMPONENT_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            data[row["BriefcaseUId"]].append({
                "name": row["AssetName"],
                "asset_uid": row["AssetUId"],
                "root_category": row["AssetRootCategoryName"],
                "sub_category": row["AssetSubCategoryName"] if row["AssetSubCategoryName"] not in ("", "NULL") else None,
                "journey_title": row["JourneyTitle"],
            })
    return dict(data)


def _load_asset_details() -> dict[tuple[str, str], dict]:
    """Load AssetDetails.csv -> {(BriefcaseUId, AssetUId): detail_dict}."""
    details: dict[tuple[str, str], dict] = {}
    with open(ASSET_DETAILS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["BriefcaseUId"], row["AssetUId"])
            details[key] = {
                "description": fix_mojibake((row.get("AssetDescription") or "").strip()),
                "challenge": fix_mojibake((row.get("ChallengeDescription") or "").strip()),
                "outcome": fix_mojibake((row.get("OutcomeDescription") or "").strip()),
                "links": parse_asset_links(row.get("Links") or ""),
                "is_genai": row.get("IsGenAI", "").strip().lower() == "true",
            }
    return details


def _load_featured_assets() -> dict[tuple[str, str], bool]:
    """Load Featured_Asset_Extract.xlsx -> {(BriefcaseUId, AssetUId): True}."""
    df = pd.read_excel(FEATURED_XLSX)
    featured: dict[tuple[str, str], bool] = {}
    for _, row in df.iterrows():
        key = (str(row["BriefcaseUId"]), str(row["AssetUId"]))
        featured[key] = True
    return featured


def _load_offerings() -> dict[str, list[dict]]:
    """Load offerings from Mapping Excel SolutionComponent tab."""
    df = pd.read_excel(MAPPING_XLSX, sheet_name="SolutionComponent")
    offerings: dict[str, list[dict]] = defaultdict(list)
    for _, row in df.iterrows():
        offerings[str(row["BriefcaseUId"])].append({
            "asset_uid": str(row["AssetUId"]),
            "offering_name": str(row["OfferingName"]) if pd.notna(row["OfferingName"]) else None,
        })
    return dict(offerings)


_DOMAIN_LABELS = {
    "kxdocuments.accenture.com": "KX Document",
    "mediaexchange.accenture.com": "Demo Video",
    "youtube.com": "Demo Video",
    "www.youtube.com": "Demo Video",
    "youtu.be": "Demo Video",
    "bpmnavigator.accenture.com": "BPM Navigator",
    "collections.accenture.com": "Collection",
    "wspresentations.reinventionconsole.accenture.com": "Presentation",
    "myconcerto.accenture.com": "myConcerto Portal",
    "cdi.accenture.com": "CDI Tool",
    "cdi-insights.accenture.com": "CDI Tool",
}

_CONSOLE_PATH_LABELS = {
    "assetdatahub": "Asset Data Hub",
    "genusecase": "GenAI Use Case",
    "explore/asset-details": "Asset Detail Page",
    "console/explore": "Asset Detail Page",
}


def _label_url(url: str) -> str:
    """Derive a human-readable label from a URL's domain and path."""
    parsed = urlparse(url)
    netloc = parsed.netloc.lower()
    path = parsed.path.lower()

    if netloc in _DOMAIN_LABELS:
        return _DOMAIN_LABELS[netloc]

    if netloc == "reinventionconsole.accenture.com":
        for fragment, label in _CONSOLE_PATH_LABELS.items():
            if fragment in path:
                return label
        return "Reinvention Console"

    return netloc


def _split_and_label_urls(raw: str) -> list[dict]:
    """Split a semicolon-delimited URL string and label each URL by domain.

    Returns a list of {"label": str, "url": str} dicts.
    Returns an empty list if raw is None/empty/nan.
    """
    if not raw or str(raw) == "nan":
        return []

    parts = re.split(r";(?=https?://)", raw)
    result = []
    for part in parts:
        part = part.strip()
        if part.startswith("http"):
            result.append({"label": _label_url(part), "url": part})

    return result


def _load_asset_extract() -> dict[str, dict]:
    """Load asset attribute extract -> {AssetUId: aggregated_asset_dict}.

    Deduplicates: aggregates benefits, client stories into lists.
    All other fields take the first row's value (they are 100% consistent).
    """
    df = pd.read_excel(ASSET_EXTRACT_XLSX)
    assets: dict[str, dict] = {}

    for _, row in df.iterrows():
        uid = str(row["AssetUId"])
        if uid not in assets:
            assets[uid] = {
                "name": str(row["AssetName"]),
                "uid": uid,
                "version_uid": str(row["AssetVersionUId"]),
                "platform": str(row["PlatformName"]) if pd.notna(row["PlatformName"]) else None,
                "is_genai": bool(row["IsGenAI"]) if pd.notna(row["IsGenAI"]) else False,
                "is_monetized": bool(row["IsMonetized"]) if pd.notna(row["IsMonetized"]) else False,
                "is_catalogued": bool(row["IsCatalogued"]) if pd.notna(row["IsCatalogued"]) else False,
                "is_demo": bool(row["IsDemo"]) if pd.notna(row["IsDemo"]) else False,
                "onboarding_status": str(row["AssetOnboardingStatus"]) if pd.notna(row["AssetOnboardingStatus"]) else None,
                "asset_type": str(row["AssetType"]) if pd.notna(row["AssetType"]) else None,
                "asset_sub_type": str(row["AssetSubType"]) if pd.notna(row["AssetSubType"]) else None,
                "owner": str(row["AssetOwner"]) if pd.notna(row["AssetOwner"]) else None,
                "poc": str(row["AssetPOC"]) if pd.notna(row["AssetPOC"]) else None,
                "sponsor": str(row["AssetSponsor"]) if pd.notna(row["AssetSponsor"]) else None,
                "industries": [s.strip() for s in str(row["TargetIndustry"]).split(";")] if pd.notna(row["TargetIndustry"]) else [],
                "services": [s.strip() for s in str(row["Service"]).split(";")] if pd.notna(row["Service"]) else [],
                "short_description": str(row["AssetVersionShortDescription"]) if pd.notna(row["AssetVersionShortDescription"]) else "",
                "description": str(row["AssetVersionDescription"]) if pd.notna(row["AssetVersionDescription"]) else "",
                "use_case": fix_mojibake(str(row["UseCase"])) if pd.notna(row["UseCase"]) else "",
                "links": {
                    "direct_links": _split_and_label_urls(str(row["Direct Url"]) if pd.notna(row["Direct Url"]) else ""),
                    "demo_videos": _split_and_label_urls(str(row["demo video url"]) if pd.notna(row["demo video url"]) else ""),
                    "microsite": str(row["microsite url"]) if pd.notna(row["microsite url"]) else None,
                    "press_release": str(row["PressRelease"]) if pd.notna(row["PressRelease"]) else None,
                    "product_roadmap": str(row["Product Roadmap"]) if pd.notna(row["Product Roadmap"]) else None,
                    "additional_docs": str(row["Additional Documents"]) if pd.notna(row["Additional Documents"]) else None,
                },
                "benefits": [],
                "client_stories": [],
            }

        benefit = str(row["benefit"]).strip() if pd.notna(row["benefit"]) else ""
        if benefit and benefit not in [b for b in assets[uid]["benefits"]]:
            assets[uid]["benefits"].append(benefit)

        client_name = str(row["Client Story-ClientName"]).strip() if pd.notna(row["Client Story-ClientName"]) else ""
        if client_name:
            story = {
                "client_name": client_name,
                "title": str(row["ClientStory Title"]).strip() if pd.notna(row["ClientStory Title"]) else "",
                "description": str(row["ClientStory Description"]).strip() if pd.notna(row["ClientStory Description"]) else "",
                "url": str(row["ClientStory URL"]).strip() if pd.notna(row["ClientStory URL"]) else "",
            }
            existing = [(s["client_name"], s["title"]) for s in assets[uid]["client_stories"]]
            if (story["client_name"], story["title"]) not in existing:
                assets[uid]["client_stories"].append(story)

    return assets


def _load_solution_descriptions() -> dict[str, str]:
    """Load solution-level asset overview descriptions."""
    descriptions: dict[str, str] = {}
    with open(ASSET_DESCRIPTION_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["Type"] == "AssetsandPlatforms_Description":
                value = row.get("Value") or ""
                clean = fix_mojibake(value.strip())
                if clean:
                    descriptions[row["SolutionTabletUId"]] = clean
    return descriptions


def load_all_data() -> dict:
    """Load all source data into a single dict for downstream generators."""
    log.info("Loading master solutions...")
    master: list[dict] = []
    with open(PROD_READY_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            master.append(row)
    log.info("Loaded %d master solutions", len(master))

    log.info("Loading satellite CSVs...")
    satellite_files = {
        "narrative": NARRATIVE_CSV,
        "csuite": CSUITE_CSV,
        "usp": USP_CSV,
        "components": COMPONENTS_CSV,
        "ecosystem": ECOSYSTEM_CSV,
        "sustainability": SUSTAINABILITY_CSV,
        "st360": ST360_CSV,
        "client_stories": CLIENT_STORIES_CSV,
        "thought_leadership": THOUGHT_LEADERSHIP_CSV,
        "bpm": BPM_CSV,
        "client_journey": CLIENT_JOURNEY_CSV,
        "custom": CUSTOM_CSV,
        "experts": EXPERTS_CSV,
    }
    satellites = {}
    satellites_all = {}
    for name, filepath in satellite_files.items():
        satellites[name] = _load_csv_by_uid(filepath)
        satellites_all[name] = _load_csv_all_by_uid(filepath)
        log.info("  %s: %d solutions", name, len(satellites[name]))

    log.info("Loading asset data...")
    solution_components = _load_solution_components()
    asset_details = _load_asset_details()
    featured_assets = _load_featured_assets()
    offerings = _load_offerings()
    asset_extract = _load_asset_extract()
    solution_descriptions = _load_solution_descriptions()

    log.info(
        "Loaded: %d solution-asset pairs, %d asset details, %d featured pairs, %d unique assets in extract",
        sum(len(v) for v in solution_components.values()),
        len(asset_details),
        len(featured_assets),
        len(asset_extract),
    )

    return {
        "master_solutions": master,
        "satellites": satellites,
        "satellites_all": satellites_all,
        "solution_components": solution_components,
        "asset_details": asset_details,
        "featured_assets": featured_assets,
        "offerings": offerings,
        "asset_extract": asset_extract,
        "solution_descriptions": solution_descriptions,
    }
