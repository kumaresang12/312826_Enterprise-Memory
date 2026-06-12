"""Code impact analysis and fix-plan endpoints via upstream proxy."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from .. import store
from ..backends import BackendError
from ..upstream import get_upstream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["code-search"])


class ImpactTarget(BaseModel):
    type: str = Field(..., description="One of: file, symbol")
    value: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def _validate_type(self) -> "ImpactTarget":
        t = self.type.strip().lower()
        if t not in {"file", "symbol"}:
            raise ValueError("target.type must be either 'file' or 'symbol'")
        self.type = t
        self.value = self.value.strip()
        return self


class LegacyImpactTarget(BaseModel):
    file: str | None = None
    symbol: str | None = None
    description: str | None = None


class ImpactedFile(BaseModel):
    file: str
    hit_count: int = 1
    min_distance: int = 1


class ImpactedSymbol(BaseModel):
    symbol: str
    file: str | None = None
    distance: int = 0


class ImpactRequestBody(BaseModel):
    collection_id: str | None = Field(default=None)
    dataset: str | None = Field(default=None)
    target: ImpactTarget | LegacyImpactTarget
    depth: int = Field(default=3, ge=1, le=8)
    max_nodes: int = Field(default=50, ge=5, le=200)


class ImpactAnalysisResponse(BaseModel):
    dataset: str
    target: ImpactTarget
    impacted_files: list[ImpactedFile] = Field(default_factory=list)
    impacted_symbols: list[ImpactedSymbol] = Field(default_factory=list)
    impact_summary: str


class FixPlanRequestBody(BaseModel):
    collection_id: str | None = Field(default=None)
    dataset: str | None = Field(default=None)
    target: ImpactTarget | LegacyImpactTarget | None = Field(default=None)
    file: str | None = Field(default=None)
    symbol: str | None = Field(default=None)
    intent: str = Field(..., min_length=3, max_length=4000)
    depth: int = Field(default=3, ge=1, le=8)
    max_nodes: int = Field(default=50, ge=5, le=200)


class FixPlanSeed(BaseModel):
    file: str
    action: str
    source_preview: str | None = None


class FixPlanContext(BaseModel):
    impacted_files: list[ImpactedFile] = Field(default_factory=list)
    impacted_symbols: list[ImpactedSymbol] = Field(default_factory=list)


class FixPlanResponseBody(BaseModel):
    dataset: str
    intent: str
    seeds: list[FixPlanSeed] = Field(default_factory=list)
    related_context: FixPlanContext = Field(default_factory=FixPlanContext)
    plan: dict[str, Any] = Field(default_factory=dict)


async def _require_by_id(collection_id: str) -> dict[str, Any]:
    rec = await store.get_by_id(collection_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"collection id {collection_id!r} not found")
    return rec


async def _resolve_dataset_name(dataset: str | None, collection_id: str | None) -> str:
    if dataset and dataset.strip():
        return dataset.strip()
    if collection_id and collection_id.strip():
        rec = await _require_by_id(collection_id.strip())
        return str(rec["name"])

    rows = await store.list_all()
    if not rows:
        raise HTTPException(status_code=400, detail="no collection/dataset provided")
    ranked = sorted(
        rows,
        key=lambda r: (r.get("updated_at") or r.get("created_at") or ""),
        reverse=True,
    )
    name = str(ranked[0].get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="could not resolve dataset")
    return name


def _target_to_upstream(target: ImpactTarget | LegacyImpactTarget) -> dict[str, Any]:
    if isinstance(target, LegacyImpactTarget):
        if target.file:
            return {"file": target.file}
        if target.symbol:
            return {"symbol": target.symbol}
        if target.description:
            return {"description": target.description}
        return {}
    if target.type == "file":
        return {"file": target.value}
    return {"symbol": target.value}


def _target_for_response(target: ImpactTarget | LegacyImpactTarget) -> ImpactTarget:
    if isinstance(target, ImpactTarget):
        return target
    if target.file:
        return ImpactTarget(type="file", value=target.file)
    if target.symbol:
        return ImpactTarget(type="symbol", value=target.symbol)
    if target.description:
        return ImpactTarget(type="symbol", value=target.description)
    raise HTTPException(status_code=400, detail="target must include file, symbol, or description")


def _derive_impacted_symbols(result: dict[str, Any]) -> list[ImpactedSymbol]:
    subgraph = result.get("subgraph") if isinstance(result, dict) else None
    if not isinstance(subgraph, dict):
        return []
    nodes = subgraph.get("nodes")
    if not isinstance(nodes, list):
        return []
    out: list[ImpactedSymbol] = []
    seen: set[tuple[str, str | None]] = set()
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if str(n.get("role") or "").lower() == "seed":
            continue
        name = n.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        file_path = n.get("file_path")
        file_norm = file_path if isinstance(file_path, str) and file_path.strip() else None
        key = (name.strip(), file_norm)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            ImpactedSymbol(
                symbol=name.strip(),
                file=file_norm,
                distance=int(n.get("distance") or 0),
            )
        )
    return out


def _derive_impacted_files(result: dict[str, Any]) -> list[ImpactedFile]:
    files = result.get("impacted_files") if isinstance(result, dict) else None
    if not isinstance(files, list):
        return []
    out: list[ImpactedFile] = []
    for item in files:
        if not isinstance(item, dict):
            continue
        path = item.get("file_path") or item.get("file")
        if not isinstance(path, str) or not path.strip():
            continue
        out.append(
            ImpactedFile(
                file=path.strip(),
                hit_count=int(item.get("hit_count") or 1),
                min_distance=int(item.get("min_distance") or 1),
            )
        )
    return out


def _build_impact_summary(dataset: str, target: ImpactTarget, impacted_files: list[ImpactedFile], impacted_symbols: list[ImpactedSymbol]) -> str:
    return (
        f"Impact analysis for {target.type} '{target.value}' in dataset '{dataset}' "
        f"found {len(impacted_files)} impacted file(s) and "
        f"{len(impacted_symbols)} impacted symbol(s)."
    )


def _derive_fix_plan_seeds(result: dict[str, Any]) -> list[FixPlanSeed]:
    seeds = result.get("seeds") if isinstance(result, dict) else None
    if not isinstance(seeds, list):
        return []
    out: list[FixPlanSeed] = []
    for s in seeds:
        if not isinstance(s, dict):
            continue
        file_path = s.get("file_path")
        if not isinstance(file_path, str) or not file_path.strip():
            continue
        out.append(
            FixPlanSeed(
                file=file_path.strip(),
                action="review and update dependent code",
                source_preview=(s.get("source_preview") if isinstance(s.get("source_preview"), str) else None),
            )
        )
    return out


def _has_upstream_seeds(result: dict[str, Any]) -> bool:
    seeds = result.get("seeds") if isinstance(result, dict) else None
    if not isinstance(seeds, list):
        return False
    return len(seeds) > 0


@router.post("/impact-analysis", response_model=ImpactAnalysisResponse)
async def impact_analysis(payload: ImpactRequestBody) -> ImpactAnalysisResponse:
    dataset_name = await _resolve_dataset_name(payload.dataset, payload.collection_id)
    response_target = _target_for_response(payload.target)

    try:
        result = await get_upstream().code_impact(
            dataset_name=dataset_name,
            target=_target_to_upstream(payload.target),
            depth=payload.depth,
            max_nodes=payload.max_nodes,
        )
    except BackendError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc

    impacted_files = _derive_impacted_files(result)
    impacted_symbols = _derive_impacted_symbols(result)

    if not impacted_files and not impacted_symbols and not _has_upstream_seeds(result):
        raise HTTPException(
            status_code=404,
            detail=(
                f"target {response_target.type}='{response_target.value}' "
                f"not found in dataset '{dataset_name}'"
            ),
        )

    return ImpactAnalysisResponse(
        dataset=dataset_name,
        target=response_target,
        impacted_files=impacted_files,
        impacted_symbols=impacted_symbols,
        impact_summary=_build_impact_summary(
            dataset_name,
            response_target,
            impacted_files,
            impacted_symbols,
        ),
    )


@router.post("/fix-plan", response_model=FixPlanResponseBody)
async def fix_plan(payload: FixPlanRequestBody) -> FixPlanResponseBody:
    dataset_name = await _resolve_dataset_name(payload.dataset, payload.collection_id)

    upstream_target: dict[str, Any] | None = None
    if payload.target is not None:
        upstream_target = _target_to_upstream(payload.target)
    elif payload.file or payload.symbol:
        upstream_target = {}
        if payload.file:
            upstream_target["file"] = payload.file
        if payload.symbol:
            upstream_target["symbol"] = payload.symbol

    try:
        result = await get_upstream().code_fix_plan(
            dataset_name=dataset_name,
            target=upstream_target,
            intent=payload.intent,
            depth=payload.depth,
            max_nodes=payload.max_nodes,
        )
    except BackendError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc

    seeds = _derive_fix_plan_seeds(result)
    impacted_files = _derive_impacted_files(result)
    impacted_symbols = _derive_impacted_symbols(result)

    return FixPlanResponseBody(
        dataset=dataset_name,
        intent=payload.intent,
        seeds=seeds,
        related_context=FixPlanContext(
            impacted_files=impacted_files,
            impacted_symbols=impacted_symbols,
        ),
        plan=(result.get("plan") if isinstance(result, dict) and isinstance(result.get("plan"), dict) else {}),
    )


@router.post("/collections/{collection_id}/impact")
async def impact(collection_id: str, payload: ImpactRequestBody) -> dict[str, Any]:
    request = ImpactRequestBody(
        collection_id=collection_id,
        dataset=payload.dataset,
        target=payload.target,
        depth=payload.depth,
        max_nodes=payload.max_nodes,
    )
    result = await impact_analysis(request)
    return {
        "id": collection_id,
        "collection": result.dataset,
        "impacted_files": [f.model_dump() for f in result.impacted_files],
        "impacted_symbols": [s.model_dump() for s in result.impacted_symbols],
        "impact_summary": result.impact_summary,
    }


@router.post("/collections/{collection_id}/fix-plan")
async def fix_plan_by_collection(collection_id: str, payload: FixPlanRequestBody) -> dict[str, Any]:
    request = FixPlanRequestBody(
        collection_id=collection_id,
        dataset=payload.dataset,
        target=payload.target,
        file=payload.file,
        symbol=payload.symbol,
        intent=payload.intent,
        depth=payload.depth,
        max_nodes=payload.max_nodes,
    )
    result = await fix_plan(request)
    return {
        "id": collection_id,
        "collection": result.dataset,
        "intent": result.intent,
        "seeds": [s.model_dump() for s in result.seeds],
        "related_context": result.related_context.model_dump(),
        "plan": result.plan,
    }
