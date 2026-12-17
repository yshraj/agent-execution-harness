"""Policy models and JSON loader. Unknown fields are rejected so typos fail at startup."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class PolicyError(ValueError):
    """Raised when a policy file or object is invalid. The harness refuses to start."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolConstraints(_Strict):
    """Per-tool argument constraints. A list left empty means nothing is allowed."""

    allowed_collections: list[str] = Field(default_factory=list)  # read_document
    allowed_tables: list[str] = Field(default_factory=list)  # search_database
    allowed_recipients: list[str] = Field(default_factory=list)  # send_email: address or "@domain"
    allowed_commands: list[str] = Field(default_factory=list)  # execute_command: exact strings
    allowed_services: list[str] = Field(default_factory=list)  # external_api


class RoleConfig(_Strict):
    description: str = ""
    tools: dict[str, ToolConstraints] = Field(default_factory=dict)  # default-deny


class AgentConfig(_Strict):
    role: str
    tenant: str | None = None


class Settings(_Strict):
    timeout_seconds: float = Field(default=1.0, gt=0, le=60)
    max_output_bytes: int = Field(default=4096, gt=0)
    lockout_threshold: int = Field(default=3, ge=1)
    internal_domains: list[str] = Field(default_factory=lambda: ["corp.example"])
    confidential_markers: list[str] = Field(default_factory=lambda: ["CONFIDENTIAL"])
    confidential_patterns: list[str] = Field(default_factory=list)  # regexes (e.g. SSN)


class Policy(_Strict):
    version: str = "1"
    settings: Settings = Field(default_factory=Settings)
    roles: dict[str, RoleConfig]
    agents: dict[str, AgentConfig]

    @model_validator(mode="after")
    def _agents_reference_known_roles(self) -> "Policy":
        for agent_id, cfg in self.agents.items():
            if cfg.role not in self.roles:
                raise ValueError(f"agent '{agent_id}' references unknown role '{cfg.role}'")
        return self

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Policy":
        try:
            return cls.model_validate(data)
        except ValidationError as exc:
            raise PolicyError(f"invalid policy: {exc}") from exc

    @classmethod
    def from_file(cls, path: str | Path) -> "Policy":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PolicyError(f"cannot read policy {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise PolicyError("policy must be a JSON object")
        return cls.from_dict(data)
