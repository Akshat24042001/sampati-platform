"""Rule engine (blueprint 4.3). Fires once per episode, honours cooldown, Unknown never counts."""

from __future__ import annotations

import logging
import operator
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

from contracts.rules import Compare, Firing, RuleDef
from vision.clock import Clock
from vision.measures import MeasureInput, get_measure
from vision.rules.window import in_window

log = logging.getLogger(__name__)

# Old schedule names, both mean always. Time windows are `RuleDef.window` (D42).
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
    def __init__(self, rules: Sequence[RuleDef], clock: Clock, tz: tzinfo = UTC) -> None:
        self._clock = clock
        self._tz = tz
        self._permits: frozenset[str] = frozenset()
        self._rules: tuple[RuleDef, ...] = ()
        self._state: dict[tuple[str, str], _State] = {}
        self.replace_rules(rules)

    def set_timezone(self, tz: tzinfo) -> None:
        """The site time zone that rule windows are read in (D42)."""
        self._tz = tz

    def set_open_permits(self, zone_ids: Iterable[str]) -> None:
        """Zones with an open permit to work right now (D43). Read on every config poll."""
        self._permits = frozenset(zone_ids)

    def is_on(self, rule: RuleDef, subject: str, now: datetime) -> bool:
        """False outside the rule's time window or when its permit condition is not met.

        An off rule behaves as if its condition became false: the episode ends and an open
        incident resolves the normal way.
        """
        if not in_window(rule.window, now.astimezone(self._tz)):
            return False
        if rule.permit == "with":
            return subject in self._permits
        if rule.permit == "without":
            return subject not in self._permits
        return True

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
                if not self.is_on(rule, subject, now):
                    self._end(rule, subject)
                    continue
                value = measure.value(rule, subject, inp)
                firing = self._step(rule, subject, value, now)
                if firing is not None:
                    out.append(firing)
        return out

    def cleared(self, inp: MeasureInput) -> list[tuple[str, str]]:
        """(rule_id, subject) pairs whose value is known and no longer meets the condition.

        Unknown is never "cleared": a camera that cannot see must not close an incident. A rule that
        is off (outside its window or permit condition) is cleared, whatever the camera sees.
        """
        out: list[tuple[str, str]] = []
        now = self._clock.now()
        for rule in self._rules:
            measure = get_measure(rule.measure)
            for subject in measure.subjects(rule):
                if not self.is_on(rule, subject, now):
                    out.append((rule.rule_id, subject))
                    continue
                value = measure.value(rule, subject, inp)
                if value is not None and not _OPS[rule.compare](value, rule.value):
                    out.append((rule.rule_id, subject))
        return out

    def _end(self, rule: RuleDef, subject: str) -> None:
        st = self._state.get((rule.rule_id, subject))
        if st is not None:
            st.condition_since = None
            st.fired_in_episode = False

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
