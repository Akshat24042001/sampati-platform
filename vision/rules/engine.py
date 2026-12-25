"""Rule engine (blueprint 4.3). Fires once per episode, honours cooldown, Unknown never counts.

Alert limits (D45): once a rule has fired, its episode ends only after the condition has been false
for `clear_after_seconds`, so a short flicker never opens a second incident. A new episode inside the
quiet time (`cooldown_seconds`) or over `max_per_hour` new incidents in the last hour comes out as a
repeat: it is counted on the last incident, not opened as a new one.

Condition times (A-10): a fired episode reports once when its condition ended, either when it turned
false (the start of the clear time) or when the camera went Unknown. A gap never counts as going on.
"""

from __future__ import annotations

import logging
import operator
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from pydantic import TypeAdapter

from contracts.rules import Compare, Firing, RuleDef
from vision.clock import Clock
from vision.measures import MeasureInput, get_measure
from vision.rules.window import in_window

log = logging.getLogger(__name__)

# Old schedule names, both mean always. Time windows are `RuleDef.window` (D42).
SUPPORTED_SCHEDULES = frozenset({"always", "every_shift"})
CAP_PERIOD = timedelta(hours=1)  # `max_per_hour` counts new incidents in this rolling period
END_CLEARED = "cleared"  # the condition stopped being true, or the rule turned off
END_UNKNOWN = "unknown"  # the camera could not see, so nothing is known after this time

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
    # When the condition last turned false inside a fired episode (D45).
    false_since: datetime | None = None
    # The last new incident (repeats not counted) and the new incidents of the last hour.
    last_fired_at: datetime | None = None
    fired_times: deque[datetime] = field(default_factory=deque)
    # The end of the fired episode's condition was already reported.
    end_sent: bool = False


_STATE = TypeAdapter(_State)


@dataclass(frozen=True, slots=True)
class ConditionEnd:
    """When a fired rule's condition stopped, and why: `cleared` or `unknown`."""

    rule_id: str
    subject_id: str
    ended_at: datetime
    reason: str


@dataclass(frozen=True, slots=True)
class Waiting:
    """A rule whose condition holds and whose wait time is still running."""

    rule_id: str
    subject_id: str
    since: datetime
    wait_seconds: float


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
        self._ends: list[ConditionEnd] = []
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
        if not rule.enabled or not in_window(rule.window, now.astimezone(self._tz)):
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

    def take_ends(self) -> list[ConditionEnd]:
        """Condition ends found since the last call, each reported once per fired episode."""
        ends, self._ends = self._ends, []
        return ends

    def waiting(self) -> list[Waiting]:
        """Rules whose wait time is running now (not fired yet), for the picture strip (A-11)."""
        rules = {r.rule_id: r for r in self._rules}
        return [
            Waiting(key[0], key[1], st.condition_since, rules[key[0]].for_seconds)
            for key, st in self._state.items()
            if st.condition_since is not None and not st.fired_in_episode and key[0] in rules
        ]

    def dump_state(self) -> list[dict[str, Any]]:
        """What each rule remembers, as plain JSON, so a catch-up can carry on from here later (D53)."""
        version = {r.rule_id: r.version for r in self._rules}
        return [
            {
                "rule": key[0],
                "subject": key[1],
                "version": version[key[0]],
                "state": _STATE.dump_python(st, mode="json"),
            }
            for key, st in self._state.items()
            if key[0] in version
        ]

    def load_state(self, saved: Iterable[dict[str, Any]]) -> set[tuple[str, str]]:
        """Take back a dumped state. A rule that changed since starts afresh. Returns what is going on."""
        version = {r.rule_id: r.version for r in self._rules}
        for item in saved:
            if version.get(item["rule"]) == item["version"]:
                self._state[(item["rule"], item["subject"])] = _STATE.validate_python(item["state"])
        return {key for key, st in self._state.items() if st.fired_in_episode}

    def _report_end(self, rule: RuleDef, subject: str, st: _State, at: datetime, reason: str) -> None:
        if st.fired_in_episode and not st.end_sent:
            st.end_sent = True
            self._ends.append(ConditionEnd(rule.rule_id, subject, at, reason))

    def evaluate(self, inp: MeasureInput) -> list[Firing]:
        now = self._clock.now()
        out: list[Firing] = []
        for rule in self._rules:
            measure = get_measure(rule.measure)
            for subject in measure.subjects(rule):
                if not self.is_on(rule, subject, now):
                    self._end(rule, subject, now)
                    continue
                value = measure.value(rule, subject, inp)
                firing = self._step(rule, subject, value, now)
                if firing is not None:
                    out.append(firing)
        return out

    def cleared(self, inp: MeasureInput) -> list[tuple[str, str]]:
        """(rule_id, subject) pairs whose value is known and whose episode is over.

        Unknown is never "cleared": a camera that cannot see must not close an incident. A fired
        episode is over only after `clear_after_seconds` of false (D45); `evaluate` runs first. A rule
        that is off (outside its window or permit condition) is cleared, whatever the camera sees.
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
                if value is None or _OPS[rule.compare](value, rule.value):
                    continue
                if self._over(rule, self._state.get((rule.rule_id, subject)), now):
                    out.append((rule.rule_id, subject))
        return out

    @staticmethod
    def _over(rule: RuleDef, st: _State | None, now: datetime) -> bool:
        """The condition is false now: is the episode over, or still inside `clear_after_seconds`?"""
        if st is None or not st.fired_in_episode:
            return True
        wait = rule.clear_after_seconds or 0
        return wait == 0 or (st.false_since is not None and (now - st.false_since).total_seconds() >= wait)

    def _end(self, rule: RuleDef, subject: str, now: datetime) -> None:
        st = self._state.get((rule.rule_id, subject))
        if st is not None:
            self._report_end(rule, subject, st, st.false_since or now, END_CLEARED)
            st.condition_since = None
            st.fired_in_episode = False
            st.false_since = None
            st.end_sent = False

    def _falling(self, rule: RuleDef, subject: str, st: _State, now: datetime) -> None:
        """The condition is false. Before firing the timer restarts; after, it must stay false a while."""
        if not st.fired_in_episode:
            st.condition_since = None
            return
        if st.false_since is None:
            st.false_since = now
        if self._over(rule, st, now):
            self._end(rule, subject, now)

    def _held(self, rule: RuleDef, st: _State, now: datetime) -> bool:
        """True when a new incident now would be inside the quiet time or over the hourly cap."""
        while st.fired_times and now - st.fired_times[0] >= CAP_PERIOD:
            st.fired_times.popleft()
        cooldown = rule.cooldown_seconds or 0
        if st.last_fired_at is not None and (now - st.last_fired_at).total_seconds() < cooldown:
            return True
        return rule.max_per_hour is not None and len(st.fired_times) >= rule.max_per_hour

    def _step(self, rule: RuleDef, subject: str, value: float | None, now: datetime) -> Firing | None:
        st = self._state.setdefault((rule.rule_id, subject), _State())
        if value is None:  # Unknown: a waiting timer restarts, a fired episode is kept as it is
            if not st.fired_in_episode:
                st.condition_since = None
            if st.false_since is not None:  # it had already stopped before the camera lost sight
                self._report_end(rule, subject, st, st.false_since, END_CLEARED)
            else:
                self._report_end(rule, subject, st, now, END_UNKNOWN)
            return None
        if not _OPS[rule.compare](value, rule.value):
            self._falling(rule, subject, st, now)
            return None
        st.false_since = None
        if st.condition_since is None:
            st.condition_since = now
        if st.fired_in_episode:
            return None
        if (now - st.condition_since).total_seconds() < rule.for_seconds:
            return None
        st.fired_in_episode = True
        repeat = self._held(rule, st, now)
        if not repeat:
            st.last_fired_at = now
            st.fired_times.append(now)
        log.info(
            "rule %s v%d %s for %s", rule.rule_id, rule.version, "repeated" if repeat else "fired", subject
        )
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
            repeat=repeat,
        )
