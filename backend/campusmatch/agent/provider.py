"""Adapter contract shared by scripted, recorded, and native providers."""

from collections.abc import Callable, Sequence
from typing import Any, Protocol

from pydantic import BaseModel

from campusmatch.agent.service import Result
from campusmatch.search.contracts import Criteria


class AgentProvider(Protocol):
    def run(
        self,
        message: str,
        criteria: Criteria,
        history: Sequence[Any],
        execute: Callable[[str, BaseModel], Result],
    ) -> Result: ...
