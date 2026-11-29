from pydantic import BaseModel, ConfigDict, Field
from typing import Any, List, Literal, Optional, Dict

ModelType = Literal["ensemble", "holt", "ridge", "random_forest"]
ProjectType = Literal["none", "solar_park", "afforestation", "watershed", "industrial", "smart_agri"]
GrowthStatus = Literal["computed", "estimate_no_trend", "verified_zero", "insufficient_data", "not_reported"]
DayZeroStatus = Literal["projected", "insufficient_data", "not_projected_non_increasing_kikar",
                        "beyond_200_year_horizon", "no_depletion_zero_kikar", "not_assessed_estimate_only"]
DataClass = Literal["measured", "estimate", "zero"]


class Model(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


class PredictionRequest(Model):
    state: str
    year: int = Field(..., ge=2015, le=2050)
    model_type: ModelType = Field(default="ensemble", description="ensemble | holt | ridge | random_forest")
    project_type: Optional[ProjectType] = Field(default="none", description="Accepted for compatibility; no project effect is applied to Kikar parameters")
    project_scale_mw_or_ha: Optional[float] = Field(default=0.0, ge=0.0)
    project_details: Optional[str] = None


class ParameterResult(Model):
    name: str
    plain_name: str
    category: str
    polarity: str
    domain: str
    unit: str
    data_class: DataClass
    reported_value: Optional[float]
    value: Optional[float]
    value_low: Optional[float]
    value_high: Optional[float]
    baseline_2015: Optional[float]
    latest_historical_2025: Optional[float]
    latest_observed_value: Optional[float]
    latest_observed_year: Optional[int]
    cagr_2015_2025_pct: Optional[float]
    change_vs_2025_pct: Optional[float]
    change_vs_latest_pct: Optional[float]
    type: str
    status: str
    measurement_type: str
    model_used: str
    r2_score: Optional[float] = None
    methodology: str
    source: str
    source_url: Optional[str]
    publication_year: Optional[str]
    confidence_range: Optional[List[float]] = None
    project_delta: Optional[float] = 0.0
    n_observed_years: int
    low_sample_warning: bool
    comparability_warning: Optional[str]
    sampling_effort_bias_warning: bool
    note: Optional[str]


class PredictionResponse(Model):
    state: str
    zone: str
    year: int
    is_historical: bool
    historical_range: str
    model_type: str
    project_type: Optional[str] = "none"
    project_scale: Optional[float] = 0.0
    project_effect_status: str
    results: Dict[str, ParameterResult]


class ExtentPoint(Model):
    year: int
    extent_sq_km: float
    measurement_type: str
    source_url: str
    reported_value: Optional[float]


class LinkedValue(Model):
    name: str
    plain_name: str
    value: Optional[float]
    unit: str
    year: Optional[int]
    annual_change: Optional[float]
    measurement_type: str


class Provenance(Model):
    observed_pct: float
    derived_pct: float
    coefficient_pct: float
    interpolated_pct: float
    zero_pct: float
    null_pct: float
    counts: Dict[str, int]
    total_values: int


class GrowthRecord(Model):
    state: str
    zone: str
    data_class: DataClass
    evidence: str
    survey_years: List[int]
    extent_series: List[ExtentPoint]
    n_observed_years: int
    start_year: Optional[int]
    start_extent_sq_km: Optional[float]
    end_year: Optional[int]
    end_extent_sq_km: Optional[float]
    abs_change_sq_km_yr: Optional[float]
    cagr_pct: Optional[float]
    growth_status: GrowthStatus
    low_sample_warning: bool
    comparability_warning: Optional[str]
    provenance: Provenance
    extent_provenance: Provenance
    positive_impacts: Dict[str, LinkedValue]
    negative_impacts: Dict[str, LinkedValue]
    context_impacts: Dict[str, LinkedValue]


class NationalGrowthRecord(GrowthRecord):
    comparable_states: List[str]
    coverage_note: str


class KikarGrowthResponse(Model):
    all_india: NationalGrowthRecord
    states: List[GrowthRecord]
    provenance: Dict[str, Any]


class TrajectoryPoint(Model):
    t: int
    year: int
    extent_sq_km: float
    kikar_draw_bcm: float
    cumulative_excess_bcm: float


class Sensitivity(Model):
    case: str
    water_coefficient_mm: float
    cagr_pct: Optional[float]
    day_zero_status: DayZeroStatus
    years_to_day_zero: Optional[int]
    day_zero_year: Optional[int]
    years_until_kikar_exceeds_net_buffer: Optional[int]
    kikar_draw_bcm: Optional[float]


class DayZeroRecord(Model):
    state: str
    data_class: DataClass
    risk_class: str
    day_zero_status: DayZeroStatus
    years_to_day_zero: Optional[int]
    day_zero_year: Optional[int]
    base_year: Optional[int]
    extent_base_sq_km: Optional[float]
    cagr_pct: Optional[float]
    growth_status: GrowthStatus
    water_coefficient_mm: float
    kikar_draw_bcm: Optional[float]
    r_avail_bcm: Optional[float]
    r_avail_basis: Optional[str]
    kikar_share_of_buffer_pct: Optional[float]
    no_remaining_buffer: bool
    years_until_kikar_exceeds_net_buffer: Optional[int]
    years_to_cumulative_day_zero: Optional[int]
    extent_capped_from_year: Optional[int]
    cgwb_assessment_year: Optional[int]
    annual_extractable_gw_bcm: Optional[float]
    current_annual_extraction_bcm: Optional[float]
    net_gw_availability_future_bcm: Optional[float]
    stage_of_extraction_pct: Optional[float]
    cgwb_source_url: Optional[str]
    low_sample_warning: bool
    comparability_warning: Optional[str]
    sensitivity: List[Sensitivity]
    trajectory: List[TrajectoryPoint]


class SpreadOutcome(Model):
    case: str
    day_zero_status: DayZeroStatus
    years_to_day_zero: Optional[int]
    day_zero_year: Optional[int]


class BaselineCase(SpreadOutcome):
    cagr_pct: Optional[float]


class SpreadCase(SpreadOutcome):
    water_coefficient_mm: float
    year_draw_exceeds_buffer: Optional[int]


class ExpandingState(Model):
    state: str
    cagr_pct: float
    extent_now_sq_km: float
    extent_at_day_zero_sq_km: Optional[float]
    state_area_sq_km: float
    share_of_state_area_at_day_zero_pct: Optional[float]


class UncontrolledSpread(Model):
    day_zero_status: DayZeroStatus
    years_to_day_zero: Optional[int]
    day_zero_year: Optional[int]
    year_draw_exceeds_buffer: Optional[int]
    base_year: int
    extent_now_sq_km: float
    kikar_draw_bcm: float
    r_avail_bcm: float
    annual_extractable_gw_bcm: float
    share_of_spare_used_pct: float
    water_coefficient_mm: float
    expanding_states: List[ExpandingState]
    held_flat_states: List[str]
    assumption: str
    trajectory: List[TrajectoryPoint]
    sensitivity: List[SpreadCase]
    baselines: List[BaselineCase]


class NationalDayZeroRecord(DayZeroRecord):
    comparable_states: List[str]
    coverage_note: str
    uncontrolled_spread: UncontrolledSpread


class DayZeroResponse(Model):
    methodology_and_caveats: Dict[str, Any]
    all_india: NationalDayZeroRecord
    states: List[DayZeroRecord]


ChatTopic = Literal[
    "empty_input", "help", "kikar_info", "scale_units", "day_zero_method", "national_day_zero", "state_day_zero",
    "state_data", "state_summary", "compare", "ranking", "what_if", "project_simulator", "sources", "limitations",
    "out_of_scope_region", "unknown"]


class ChatRequest(Model):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid", strict=True)
    message: str = Field(..., max_length=500)
    state: Optional[str] = Field(default=None, max_length=80, description="Region selected on the dashboard, if any")


class ChatResponse(Model):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid", strict=True)
    answer: str = Field(..., min_length=1)
    matched_topic: ChatTopic
    referenced_entities: List[str]
    suggested_followups: List[str] = Field(..., max_length=4)


class SourceRecord(Model):
    source_id: str
    title: str
    publication_year: int
    url: str
    accessed: str
    access_level: str
    supports: List[str]
    limitations: List[str]
    measurement_types: List[str]


class SourcesResponse(Model):
    edition_comparability: str
    sources: List[SourceRecord]
