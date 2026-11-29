from pydantic import BaseModel, Field
from typing import List, Literal, Optional, Dict

ModelType = Literal["ensemble", "holt", "ridge", "random_forest"]
ProjectType = Literal["none", "solar_park", "afforestation", "watershed", "industrial", "smart_agri"]

class PredictionRequest(BaseModel):
    state: str
    year: int = Field(..., ge=2015, le=2050)
    model_type: ModelType = Field(default="ensemble", description="ensemble | holt | ridge | random_forest")
    project_type: Optional[ProjectType] = Field(default="none", description="none | solar_park | afforestation | watershed | industrial | smart_agri")
    project_scale_mw_or_ha: Optional[float] = Field(default=0.0, ge=0.0)
    project_details: Optional[str] = None

    model_config = {
        "protected_namespaces": ()
    }

class ParameterResult(BaseModel):
    name: str
    category: str
    domain: str
    unit: str
    value: float
    baseline_2015: float
    latest_historical_2025: float
    cagr_2015_2025_pct: float
    change_vs_2025_pct: float
    type: str
    model_used: str
    r2_score: Optional[float] = None
    methodology: str
    source: str
    confidence_range: Optional[List[float]] = None
    project_delta: Optional[float] = 0.0

    model_config = {
        "protected_namespaces": ()
    }

class PredictionResponse(BaseModel):
    state: str
    zone: str
    year: int
    is_historical: bool
    historical_range: str
    model_type: str
    project_type: Optional[str] = "none"
    project_scale: Optional[float] = 0.0
    results: Dict[str, ParameterResult]

    model_config = {
        "protected_namespaces": ()
    }
