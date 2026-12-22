"""Rule engine (blueprint 4.3). Fires once per episode, honours cooldown, Unknown never counts."""

from __future__ import annotations

import logging
import operator
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from contracts.rules import Compare, Firing, RuleDef
from vision.clock import Clock
from vision.measures import MeasureInput, get_measure

log = logging.getLogger(__name__)

# Real schedules arrive in P4-03; until then both names mean always (docs/DECISIONS.md).
SUPPORTED_SCHEDULES = frozenset({"always", "every_shift"})

_OPS: dict[Compare, Callable[[float, float], bool]] = {
    Compare.LT: operator.lt,
    Compare.LTE: operator.le,
    Compare.GT: operator.gt,
    Compare.GTE: operator.ge,
    Compare.EQ: operator.eq,
}


@dataclass
class _State:
    condition_since: datetime | None = None
    fired_in_episode: bool = False
    last_fired_at: datetime | None = None


def validate_rule(rule: RuleDef) -> None:
    """Raise ValueError when the rule cannot run. Unknown measure names raise at load."""
    get_measure(rule.measure)
    if rule.schedule not in SUPPORTED_SCHEDULES:
        raise ValueError(f"unsupported schedule: {rule.schedule}")


class RuleEngine:
    def __init__(self, rules: Sequence[RuleDef], clock: Clock) -> None:
        self._clock = clock
        self._rules: tuple[RuleDef, ...] = ()
        self._state: dict[tuple[str, str], _State] = {}
        self.replace_rules(rules)

    @property
    def rules(self) -> tuple[RuleDef, ...]:
        return self._rules

    def replace_rules(self, rules: Sequence[RuleDef]) -> None:
        for rule in rules:
            validate_rule(rule)
        old = {r.rule_id: r.version for r in self._rules}
        keep = {r.rule_id for r in rules if old.get(r.rule_id) == r.version}
        self._state = {k: v for k, v in self._state.items() if k[0] in keep}
        self._rules = tuple(rules)

    def evaluate(self, inp: MeasureInput) -> list[Firing]:
        now = self._clock.now()
        out: list[Firing] = []
        for rule in self._rules:
            measure = get_measure(rule.measure)
            for subject in measure.subjects(rule):
                value = measure.value(rule, subject, inp)
                firing = self._step(rule, subject, value, now)
                if firing is not None:
                    out.append(firing)
        return out

    def cleared(self, inp: MeasureInput) -> list[tuple[str, str]]:
        """(rule_id, subject) pairs whose value is known and no longer meets the condition.

        Unknown is never "cleared": a camera that cannot see must not close an incident.
        """
        out: list[tuple[str, str]] = []
        for rule in self._rules:
            measure = get_measure(rule.measure)
            for subject in measure.subjects(rule):
                value = measure.value(rule, subject, inp)
                if value is not None and not _OPS[rule.compare](value, rule.value):
                    out.append((rule.rule_id, subject))
        return out

    def _step(self, rule: RuleDef, subject: str, value: float | None, now: datetime) -> Firing | None:
        st = self._state.setdefault((rule.rule_id, subject), _State())
        if value is None or not _OPS[rule.compare](value, rule.value):
            st.condition_since = None
            st.fired_in_episode = False
            return None
        if st.condition_since is None:
            st.condition_since = now
        if st.fired_in_episode:
            return None
        if (now - st.condition_since).total_seconds() < rule.for_seconds:
            return None
        if st.last_fired_at is not None and (now - st.last_fired_at).total_seconds() < rule.cooldown_seconds:
            return None
        st.fired_in_episode = True
        st.last_fired_at = now
        log.info("rule %s v%d fired for %s", rule.rule_id, rule.version, subject)
        return Firing(
            rule_id=rule.rule_id,
            rule_version=rule.version,
            subject_id=subject,
            measure=rule.measure,
            value=value,
            compare=rule.compare,
            threshold=rule.value,
            condition_since=st.condition_since,
            fired_at=now,
            severity=rule.severity,
        )
