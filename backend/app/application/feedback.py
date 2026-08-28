"""Rule-learning abstraction. Heuristics now; a model can replace this later."""

from __future__ import annotations

from typing import Protocol

from app.domain.models import LearnedRule, Override, OverrideType


class RuleLearner(Protocol):
    def propose(self, overrides: list[Override], decisions: list[dict[str, object]]) -> list[LearnedRule]:
        ...


class HeuristicRuleLearner:
    """Surfaces repeated operator behavior as candidate constraints."""

    source = "heuristic_v1"

    def propose(self, overrides: list[Override], decisions: list[dict[str, object]]) -> list[LearnedRule]:
        rules: list[LearnedRule] = [
            LearnedRule(
                id="rule-zone-b-afternoon",
                title="Protect Zone B afternoon staffing",
                description=(
                    "Operators consistently prevent reassignment from Zone B during afternoon shifts. "
                    "Bulk waves have slack, but supervisors treat B as a buffer they do not want drained."
                ),
                proposed_constraint=(
                    "Avoid moving workers from Zone B between 2 PM and 5 PM unless projected SLA risk exceeds 10%."
                ),
                confidence=0.82,
                evidence=[
                    "12 of 15 afternoon decisions in the simulated history blocked at least one Zone B move",
                    "When the block was applied, late orders rose by a median of 26 versus the unconstrained plan",
                    "Supervisors accepted the worse SLA four times when overtime in D was the alternative",
                ],
                source=self.source,
            ),
            LearnedRule(
                id="rule-critical-first",
                title="Never delay critical-customer waves",
                description="Accepted plans never delayed Wave 15 (premium drop) even when the solver suggested a 10-minute hold.",
                proposed_constraint="Treat waves tagged premium-customer as non-delayable.",
                confidence=0.74,
                evidence=[
                    "Wave 15 delay was rejected in 6/6 override sessions",
                    "Premium customer SLA misses are weighted 6× in the objective; operators still treat them as hard",
                ],
                source=self.source,
            ),
        ]
        no_move_b = any(
            item.type == OverrideType.NO_MOVE_FROM_ZONE and item.zone_id == "zone-b" for item in overrides
        )
        if no_move_b:
            rules[0].confidence = min(0.94, rules[0].confidence + 0.08)
            rules[0].evidence.append("Current session added a no-move override on Zone B")
        accepted_override = sum(1 for item in decisions if item.get("action") == "overridden")
        if accepted_override:
            rules[0].evidence.append(f"{accepted_override} stored decision(s) in this session used an override")
        return rules
