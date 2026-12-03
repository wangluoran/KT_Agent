"""Explicit execution contracts; all persisted values must be JSON serializable."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol


@dataclass(frozen=True)
class Action:
    key: str
    tool: str
    arguments: dict = field(default_factory=dict)
    continue_on_error: bool = False


@dataclass(frozen=True)
class Finish:
    result: dict


@dataclass(frozen=True)
class Policy:
    allowed_tools: tuple[str, ...]
    max_steps: int = 40
    max_calls: int = 60
    max_attempts: int = 2
    max_seconds: int = 1800

    def __post_init__(self):
        if any(v < 1 for v in (self.max_steps, self.max_calls, self.max_attempts, self.max_seconds)):
            raise ValueError("Execution budgets must be positive")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    handler: Callable
    input_model: type | None = None
    replay_safe: bool = True
    version: str = "1"

    def arguments(self, value: dict) -> dict:
        if not isinstance(value, dict):
            raise ValueError("Tool arguments must be an object")
        if self.input_model:
            return self.input_model.model_validate(value).model_dump(mode="json")
        return value

    def descriptor(self) -> dict:
        return {"name": self.name, "description": self.description, "version": self.version,
                "replay_safe": self.replay_safe,
                "input_schema": self.input_model.model_json_schema() if self.input_model else {"type": "object"}}


class Workflow(Protocol):
    name: str
    version: str

    def next(self, task: dict) -> Action | Finish:
        """Choose the next action using committed observations, or finish."""
        ...
