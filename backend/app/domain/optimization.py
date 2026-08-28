"""Interfaces for the optimization layer."""

from typing import Protocol

from app.domain.models import OptimizationProblem, OptimizationResult


class OptimizationEngine(Protocol):
    name: str

    def solve(self, problem: OptimizationProblem) -> OptimizationResult:
        """Return a feasible assignment plan. Must not call an LLM."""
        ...
