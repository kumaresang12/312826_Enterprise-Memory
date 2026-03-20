from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    milvus: str


class EmbeddingRequest(BaseModel):
    texts: list[str]
    model: str | None = None


class EmbeddingResponse(BaseModel):
    embeddings: list[list[float]]
    model: str
    dimensions: int


class PreparedChunk(BaseModel):
    chunk_id: str  # "{nid}_{section_type}_{idx}"
    nid: int
    bundle: str  # "method" or "deliverable"
    title: str
    text: str  # Cleaned text for dense embedding
    section_type: str  # "what_is_it", "key_considerations", etc.
    method_group: str  # From graph (methods only, "" for deliverables)
    is_variant: bool
    parent_nid: int  # 0 for base entities
    standard_approaches: list[str]
    upstream_method_ids: list[int]  # Methods only
    downstream_method_ids: list[int]  # Methods only
    is_cross_cutting: bool  # Methods only
    placement_detail: list[dict]  # [{sa, phase, stage}]
    url: str


class IngestionSummary(BaseModel):
    methods_parsed: int
    deliverables_parsed: int
    method_chunks: int
    deliverable_chunks: int
    graph_nodes: int
    graph_edges: int
    staging_files: list[str]


# ---------------------------------------------------------------------------
# Expansion models
# ---------------------------------------------------------------------------


class ExpansionStep(BaseModel):
    """One method in the expansion output with full provenance."""

    nid: int
    title: str
    method_group: str
    expansion_phase: str  # "root", "bfs", "cross_group", "gap"
    added_reason: str  # Human-readable reason for inclusion
    depth: int = 0  # BFS depth from root
    dependency_chain: list[int] = Field(default_factory=list)  # nid path to root
    creates_deliverables: list[int] = Field(default_factory=list)
    requires_deliverables: list[int] = Field(default_factory=list)
    is_variant: bool = False
    parent_nid: int = 0
    is_cross_cutting: bool = False
    phase_placement: str = ""  # Phase name from SA placement, if known


class ExpansionResult(BaseModel):
    """Full output of the expansion engine."""

    query: str
    selected_groups: list[str]
    steps: list[ExpansionStep]
    cross_group_deps_resolved: int = 0
    cross_group_rounds: int = 0
    gap_methods_added: int = 0
    unresolved_deliverables: list[int] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)

    @property
    def method_nids(self) -> set[int]:
        return {s.nid for s in self.steps}

    @property
    def method_count(self) -> int:
        return len(self.steps)


class ExpansionRequest(BaseModel):
    """API input for expansion."""

    query: str
    method_groups: list[str] | None = None  # Override auto-scoping
    decider: str = "llm"  # "llm", "accept_all", "keyword", "ground_truth"
    sa_title: str | None = None  # Required if decider="ground_truth"
    expansion_mode: str | None = None  # "forward", "backward", "hybrid", or None for auto
    target_deliverable_nid: int | None = None  # Required for backward/hybrid modes
    use_hyde: bool = False  # Enable HyDE query transformation
    use_descriptions: bool = True  # Use group descriptions in LLM scoping


class RAGExpansionRequest(BaseModel):
    """API input for RAG-first expansion pipeline."""

    query: str
    top_n: int = 30
    use_hyde: bool = False
    max_completion_hops: int = 3
    sa_title: str | None = None  # Required for evaluation endpoint


class ExpansionResponse(BaseModel):
    """API output for expansion."""

    result: ExpansionResult
    decider_used: str


# ---------------------------------------------------------------------------
# Evaluation models
# ---------------------------------------------------------------------------


class EvaluationMetrics(BaseModel):
    """Metrics for a single SA evaluation."""

    method_precision: float = 0.0
    method_recall: float = 0.0
    method_f1: float = 0.0
    method_group_precision: float = 0.0
    method_group_recall: float = 0.0
    phase_accuracy: float = 0.0
    cross_cutting_recall: float = 0.0
    dependency_completeness: float = 0.0
    variant_accuracy: float = 0.0
    methods_in_result: int = 0
    methods_in_truth: int = 0
    methods_correct: int = 0
    methods_extra: int = 0
    methods_missing: int = 0
    groups_in_truth: int = 0
    groups_in_result: int = 0
    groups_correct: int = 0


class EvaluationResponse(BaseModel):
    """Evaluation result for a single SA."""

    sa_title: str
    metrics: EvaluationMetrics
    missing_methods: list[dict] = Field(default_factory=list)  # [{nid, title}]
    extra_methods: list[dict] = Field(default_factory=list)  # [{nid, title}]
    decider_used: str = ""


# ---------------------------------------------------------------------------
# Journey Plan models
# ---------------------------------------------------------------------------


class PlanStep(BaseModel):
    """One step in a journey plan phase."""

    step_number: int
    method_nid: int
    method_title: str
    method_group: str
    description: str
    key_deliverables: list[str] = Field(default_factory=list)
    required_inputs: list[str] = Field(default_factory=list)


class GovernanceMethod(BaseModel):
    """Cross-cutting governance method that spans all phases."""

    method_nid: int
    method_title: str
    description: str
    applies_to_phases: list[str] = Field(default_factory=list)


class PlanPhase(BaseModel):
    """One phase in a journey plan."""

    phase_name: str
    phase_description: str
    steps: list[PlanStep] = Field(default_factory=list)


class JourneyPlan(BaseModel):
    """Complete journey plan output from synthesis."""

    plan_title: str
    plan_summary: str
    phases: list[PlanPhase] = Field(default_factory=list)
    governance_methods: list[GovernanceMethod] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Deterministic Plan models (Phase 6 redesign)
# ---------------------------------------------------------------------------


class DeterministicPlanStep(BaseModel):
    """One method in a deterministic plan phase."""

    step_number: int
    nid: int
    title: str
    method_group: str
    phase: str
    description: str
    creates_deliverables: list[str] = Field(default_factory=list)  # deliverable titles
    requires_deliverables: list[str] = Field(default_factory=list)  # deliverable titles
    is_variant: bool = False
    expansion_phase: str = ""  # root/bfs/cross_group/gap


class DeterministicPlanPhase(BaseModel):
    """One phase in a deterministic plan."""

    phase_name: str
    phase_order: int
    steps: list[DeterministicPlanStep] = Field(default_factory=list)


class GovernanceMethodEntry(BaseModel):
    """Cross-cutting governance method in deterministic plan."""

    nid: int
    title: str
    description: str


class DeterministicPlan(BaseModel):
    """Complete deterministic plan — structure from graph, not LLM."""

    query: str
    method_count: int
    phases: list[DeterministicPlanPhase] = Field(default_factory=list)
    governance_methods: list[GovernanceMethodEntry] = Field(default_factory=list)
    ordering_algorithm: str = "topological_sort_deliverable_dag"
    phase_source: str = "graph_in_phase_edges"


class PlanValidation(BaseModel):
    """Structural validation of a deterministic plan."""

    is_valid: bool
    method_completeness: float  # expansion methods in plan / total
    ordering_violations: int = 0
    groundedness_score: float = 0.0
    cycle_count: int = 0
    sa_alignment: dict = Field(default_factory=dict)
    detail: dict = Field(default_factory=dict)


class PlanBuildResult(BaseModel):
    """Complete output of PlanBuilder.build()."""

    plan: DeterministicPlan
    flat_plan: list[dict] = Field(default_factory=list)  # spike goal format
    validation: PlanValidation
    description_source: str  # "raw_content" or "llm_contextualized"


# ---------------------------------------------------------------------------
# Comparison models
# ---------------------------------------------------------------------------


class ComparisonResult(BaseModel):
    """Side-by-side grounded (deterministic) vs ungrounded synthesis result."""

    query: str
    grounded_plan: DeterministicPlan
    ungrounded_plan: JourneyPlan
    grounded_validation: PlanValidation
    metrics: dict = Field(default_factory=dict)
