"""Zero-dependency Critical Path Method (CPM) DAG scheduler."""

from .core import (
    DAGError,
    ScheduleReport,
    TaskInput,
    TaskSchedule,
    analyze_dag,
    load_tasks,
    render_mermaid,
    render_table,
)

__all__ = [
    "DAGError",
    "ScheduleReport",
    "TaskInput",
    "TaskSchedule",
    "analyze_dag",
    "load_tasks",
    "render_mermaid",
    "render_table",
]
__version__ = "0.1.0"
