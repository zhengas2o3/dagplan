"""Core DAG validation, topological sorting, CPM forward/backward pass and Mermaid export."""

from __future__ import annotations

from collections import deque
import csv
from dataclasses import dataclass
import json
from typing import Dict, List, Optional, Sequence, Tuple


class DAGError(ValueError):
    """Raised when a task graph has missing dependencies, duplicates or cycles."""


@dataclass(frozen=True)
class TaskInput:
    id: str
    duration: float
    deps: Tuple[str, ...] = ()
    name: str = ""

    @property
    def label(self) -> str:
        return self.name or self.id


@dataclass(frozen=True)
class TaskSchedule:
    id: str
    name: str
    duration: float
    deps: Tuple[str, ...]
    es: float
    ef: float
    ls: float
    lf: float
    total_float: float
    free_float: float
    critical: bool

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "duration": self.duration,
            "deps": list(self.deps),
            "es": self.es,
            "ef": self.ef,
            "ls": self.ls,
            "lf": self.lf,
            "total_float": self.total_float,
            "free_float": self.free_float,
            "critical": self.critical,
        }


@dataclass(frozen=True)
class ScheduleReport:
    makespan: float
    order: Tuple[str, ...]
    tasks: Tuple[TaskSchedule, ...]
    critical_paths: Tuple[Tuple[str, ...], ...]

    def to_dict(self) -> dict:
        return {
            "makespan": self.makespan,
            "topological_order": list(self.order),
            "critical_paths": [list(p) for p in self.critical_paths],
            "tasks": [t.to_dict() for t in self.tasks],
        }


def _fmt(v: float) -> str:
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def load_tasks(path: str) -> List[TaskInput]:
    """Load task definitions from a JSON or CSV file."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read().strip()
    except OSError as exc:
        raise DAGError(f"Cannot read '{path}': {exc}") from exc

    if not text:
        raise DAGError("Empty task file")

    if path.endswith(".json") or text.startswith("[") or text.startswith("{"):
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DAGError(f"Invalid JSON: {exc}") from exc
        if isinstance(raw, dict) and "tasks" in raw:
            raw = raw["tasks"]
        if not isinstance(raw, list):
            raise DAGError("JSON must be a list of task objects (or {'tasks': [...]})")
        out: List[TaskInput] = []
        for idx, item in enumerate(raw):
            if not isinstance(item, dict) or "id" not in item or "duration" not in item:
                raise DAGError(f"Task #{idx} must have 'id' and 'duration'")
            tid = str(item["id"]).strip()
            dur = float(item["duration"])
            deps_raw = item.get("deps") or item.get("depends_on") or []
            if isinstance(deps_raw, str):
                deps = tuple(d.strip() for d in deps_raw.replace(";", " ").split() if d.strip())
            else:
                deps = tuple(str(d).strip() for d in deps_raw if str(d).strip())
            out.append(TaskInput(id=tid, duration=dur, deps=deps, name=str(item.get("name", "")).strip()))
        return out

    reader = csv.DictReader(text.splitlines())
    if not reader.fieldnames or "id" not in reader.fieldnames or "duration" not in reader.fieldnames:
        raise DAGError("CSV must contain 'id' and 'duration' columns")
    out = []
    for row in reader:
        tid = (row.get("id") or "").strip()
        if not tid:
            continue
        dur = float((row.get("duration") or "0").strip())
        deps_raw = (row.get("deps") or row.get("depends_on") or "").strip()
        deps = tuple(d.strip() for d in deps_raw.replace(";", ",").replace(" ", ",").split(",") if d.strip())
        name = (row.get("name") or "").strip()
        out.append(TaskInput(id=tid, duration=dur, deps=deps, name=name))
    return out


def analyze_dag(tasks: Sequence[TaskInput]) -> ScheduleReport:
    """Validate the DAG and compute full CPM schedule, float values and critical paths."""
    if not tasks:
        raise DAGError("No tasks provided")

    by_id: Dict[str, TaskInput] = {}
    for t in tasks:
        if not t.id:
            raise DAGError("Task id must not be empty")
        if t.id in by_id:
            raise DAGError(f"Duplicate task id '{t.id}'")
        if t.duration < 0:
            raise DAGError(f"Task '{t.id}' has negative duration ({t.duration})")
        by_id[t.id] = t

    succ: Dict[str, List[str]] = {t.id: [] for t in tasks}
    in_degree: Dict[str, int] = {t.id: 0 for t in tasks}
    for t in tasks:
        for dep in t.deps:
            if dep not in by_id:
                raise DAGError(f"Task '{t.id}' depends on unknown task '{dep}'")
            if dep == t.id:
                raise DAGError(f"Task '{t.id}' depends on itself")
            succ[dep].append(t.id)
            in_degree[t.id] += 1

    # Kahn topological sort (deterministic tie-breaking by input order)
    queue = deque([t.id for t in tasks if in_degree[t.id] == 0])
    order: List[str] = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in succ[u]:
            in_degree[v] -= 1
            if in_degree[v] == 0:
                queue.append(v)

    if len(order) != len(tasks):
        cyclic = sorted(tid for tid, deg in in_degree.items() if deg > 0)
        raise DAGError(f"Cycle detected involving tasks: {', '.join(cyclic)}")

    # Forward pass: ES, EF
    es: Dict[str, float] = {}
    ef: Dict[str, float] = {}
    for tid in order:
        t = by_id[tid]
        es[tid] = max((ef[d] for d in t.deps), default=0.0)
        ef[tid] = es[tid] + t.duration

    makespan = max(ef.values(), default=0.0)

    # Backward pass: LF, LS
    lf: Dict[str, float] = {}
    ls: Dict[str, float] = {}
    for tid in reversed(order):
        t = by_id[tid]
        lf[tid] = min((ls[s] for s in succ[tid]), default=makespan)
        ls[tid] = lf[tid] - t.duration

    eps = 1e-9
    schedules: List[TaskSchedule] = []
    crit_set = set()
    for tid in order:
        t = by_id[tid]
        t_float = max(0.0, ls[tid] - es[tid])
        if abs(t_float) < eps:
            t_float = 0.0
        if succ[tid]:
            f_float = max(0.0, min(es[s] for s in succ[tid]) - ef[tid])
        else:
            f_float = max(0.0, makespan - ef[tid])
        if abs(f_float) < eps:
            f_float = 0.0
        is_crit = t_float == 0.0
        if is_crit:
            crit_set.add(tid)
        schedules.append(
            TaskSchedule(
                id=tid,
                name=t.label,
                duration=t.duration,
                deps=t.deps,
                es=es[tid],
                ef=ef[tid],
                ls=ls[tid],
                lf=lf[tid],
                total_float=t_float,
                free_float=f_float,
                critical=is_crit,
            )
        )

    # Enumerate critical paths (from zero-ES critical starts to makespan-EF critical ends)
    crit_starts = [tid for tid in order if tid in crit_set and abs(es[tid]) < eps and not any(d in crit_set for d in by_id[tid].deps)]
    paths: List[Tuple[str, ...]] = []

    def _dfs(node: str, cur: List[str]) -> None:
        next_crit = [s for s in succ[node] if s in crit_set and abs(es[s] - ef[node]) < eps]
        if not next_crit:
            if abs(ef[node] - makespan) < eps:
                paths.append(tuple(cur))
            return
        for nxt in next_crit:
            cur.append(nxt)
            _dfs(nxt, cur)
            cur.pop()

    for start in crit_starts:
        _dfs(start, [start])

    return ScheduleReport(
        makespan=makespan,
        order=tuple(order),
        tasks=tuple(schedules),
        critical_paths=tuple(paths),
    )


def render_table(report: ScheduleReport) -> str:
    headers = ("ID", "NAME", "DUR", "ES", "EF", "LS", "LF", "FLOAT", "CRIT")
    rows = [
        (
            t.id,
            t.name,
            _fmt(t.duration),
            _fmt(t.es),
            _fmt(t.ef),
            _fmt(t.ls),
            _fmt(t.lf),
            _fmt(t.total_float),
            "*" if t.critical else "",
        )
        for t in report.tasks
    ]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    fmt_row = lambda cols: "  ".join(c.ljust(w) if i < 2 else c.rjust(w) for i, (c, w) in enumerate(zip(cols, widths)))
    lines = [fmt_row(headers), "  ".join("-" * w for w in widths)]
    lines.extend(fmt_row(r) for r in rows)
    lines.append("")
    lines.append(f"Makespan: {_fmt(report.makespan)}")
    for idx, path in enumerate(report.critical_paths, start=1):
        lines.append(f"Critical path {idx}: {' -> '.join(path)}")
    return "\n".join(lines)


def render_mermaid(report: ScheduleReport) -> str:
    lines = ["flowchart LR"]
    for t in report.tasks:
        label = f"{t.id}: {t.name} ({_fmt(t.duration)})" if t.name != t.id else f"{t.id} ({_fmt(t.duration)})"
        lines.append(f'  {t.id}["{label}"]')
    for t in report.tasks:
        for dep in t.deps:
            lines.append(f"  {dep} --> {t.id}")
    crit_ids = [t.id for t in report.tasks if t.critical]
    if crit_ids:
        lines.append("  classDef critical stroke:#d9534f,stroke-width:2px;")
        lines.append(f"  class {','.join(crit_ids)} critical;")
    return "\n".join(lines)
