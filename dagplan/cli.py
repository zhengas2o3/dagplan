"""Command-line interface for dagplan."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from .core import DAGError, analyze_dag, load_tasks, render_mermaid, render_table


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dagplan",
        description="Critical Path Method (CPM) scheduler for directed acyclic task graphs.",
    )
    parser.add_argument("--version", action="version", version=f"dagplan {__version__}")
    parser.add_argument("--json", action="store_true", help="Output JSON")

    sub = parser.add_subparsers(dest="command", required=True)

    for cmd, help_txt in (
        ("analyze", "Compute full CPM table, makespan and critical paths"),
        ("critical", "Print only the critical path(s) and total makespan"),
        ("mermaid", "Export the task DAG as a Mermaid flowchart"),
        ("validate", "Validate that the task graph is acyclic and well-formed"),
    ):
        sp = sub.add_parser(cmd, help=help_txt)
        sp.add_argument("file", help="Path to JSON or CSV task file")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        tasks = load_tasks(args.file)
        report = analyze_dag(tasks)

        if args.command == "analyze":
            if args.json:
                print(json.dumps(report.to_dict(), indent=2))
            else:
                print(render_table(report))
            return 0

        if args.command == "critical":
            if args.json:
                print(
                    json.dumps(
                        {
                            "makespan": report.makespan,
                            "critical_paths": [list(p) for p in report.critical_paths],
                        },
                        indent=2,
                    )
                )
            else:
                print(f"makespan: {report.makespan:g}")
                for path in report.critical_paths:
                    print(" -> ".join(path))
            return 0

        if args.command == "mermaid":
            diagram = render_mermaid(report)
            if args.json:
                print(json.dumps({"mermaid": diagram}, indent=2))
            else:
                print(diagram)
            return 0

        if args.command == "validate":
            if args.json:
                print(json.dumps({"valid": True, "task_count": len(report.tasks), "makespan": report.makespan}))
            else:
                print(f"OK: {len(report.tasks)} tasks, acyclic, makespan={report.makespan:g}")
            return 0

    except DAGError as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
