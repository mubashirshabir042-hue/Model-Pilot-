"""Request bodies (input validation). Responses are plain dicts from SQL rows."""
from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator


class ProjectIn(BaseModel):
    owner_id: int
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None


class TaskIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = None
    output_type: Literal["text", "json", "code", "label"] = "text"


class AgentIn(BaseModel):
    task_id: int | None = None  # None = general-purpose agent that can join any task's benchmark
    created_by: int
    name: str = Field(min_length=2, max_length=100)
    provider: str = Field(min_length=1, max_length=100)
    description: str | None = None


class VersionIn(BaseModel):
    version_label: str = Field(min_length=1, max_length=30)
    adapter_type: Literal["simulated", "recorded", "http", "llm", "openai_compatible"]
    endpoint_url: HttpUrl | None = None
    model_name: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    # write-only: typed in the Register form, saved in config.api_key, never sent back by the API
    api_key: str | None = Field(None, max_length=400, pattern=r"^\S*$")
    cost_per_1k_input_tokens: float = Field(0, ge=0)
    cost_per_1k_output_tokens: float = Field(0, ge=0)
    is_active: bool = True

    @model_validator(mode="after")
    def check_adapter(self):
        if self.adapter_type == "http" and not self.endpoint_url:
            raise ValueError("http agents need an endpoint_url")
        if self.adapter_type == "llm" and not self.model_name:
            raise ValueError("llm agents need a model_name")
        if self.model_name:
            self.model_name = self.model_name.strip()
        if self.adapter_type == "openai_compatible":
            from .engine.adapters import valid_key_name
            if not self.endpoint_url or not self.model_name:
                raise ValueError("openai_compatible agents need an API URL and a model name")
            if self.api_key:
                self.config = {**self.config, "api_key": self.api_key.strip()}
                self.api_key = None
            if not valid_key_name(self.config.get("api_key_env")):
                raise ValueError("API key name must look like GROQ_API_KEY (letters, digits, _ ; "
                                 "ending in _API_KEY, _KEY or _TOKEN)")
        return self


class AgentWithVersionIn(AgentIn):
    version: VersionIn


class VersionPatch(BaseModel):
    is_active: bool


class BenchmarkIn(BaseModel):
    project_id: int
    task_id: int
    name: str = Field(min_length=2, max_length=120)
    goal: str | None = None
    repetitions: int = Field(1, ge=1, le=10)
    timeout_seconds: int = Field(30, gt=0)


class BenchmarkStatusIn(BaseModel):
    status: Literal["draft", "active", "archived"]


class TestCaseIn(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    input_payload: dict[str, Any]
    expected_notes: str | None = None
    difficulty: Literal["easy", "medium", "hard"] = "medium"


class CriterionIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = None
    weight: float = Field(gt=0, le=1)
    min_score: float = 0
    max_score: float = 10
    scoring_method: Literal["auto", "human", "hybrid"] = "auto"

    @model_validator(mode="after")
    def check_scale(self):
        if self.max_score <= self.min_score:
            raise ValueError("max_score must be greater than min_score")
        return self


class ParticipantIn(BaseModel):
    version_id: int


class RunIn(BaseModel):
    benchmark_id: int
    user_id: int
    notes: str | None = Field(None, max_length=500)


class Weights(BaseModel):
    quality: float = Field(0.4, ge=0, le=1)
    cost: float = Field(0.2, ge=0, le=1)
    latency: float = Field(0.2, ge=0, le=1)
    success: float = Field(0.2, ge=0, le=1)

    @model_validator(mode="after")
    def not_all_zero(self):
        if self.quality + self.cost + self.latency + self.success <= 0:
            raise ValueError("At least one weight must be above zero")
        return self


class CompareIn(BaseModel):
    user_id: int
    weights: Weights = Field(default_factory=Weights)


class HumanScoreIn(BaseModel):
    criterion_id: int
    score: float
    scorer_user_id: int
    comment: str | None = Field(None, max_length=500)
