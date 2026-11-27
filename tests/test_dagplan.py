import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from dagplan.cli import main
from dagplan.core import DAGError, TaskInput, analyze_dag, render_mermaid


class TestDAGPlan(unittest.TestCase):
    def test_cpm_critical_path_and_float(self) -> None:
        tasks = [
            TaskInput("A", 3, (), "Spec"),
            TaskInput("B", 4, ("A",), "Backend"),
            TaskInput("C", 2, ("A",), "Docs"),
            TaskInput("D", 5, ("B", "C"), "Integration"),
        ]
        rep = analyze_dag(tasks)
        self.assertEqual(rep.makespan, 12.0)
        self.assertEqual(rep.critical_paths, (("A", "B", "D"),))
        by_id = {t.id: t for t in rep.tasks}
        self.assertEqual(by_id["C"].total_float, 2.0)
        self.assertEqual(by_id["C"].free_float, 2.0)
        self.assertFalse(by_id["C"].critical)
        self.assertTrue(by_id["B"].critical)
        self.assertIn("classDef critical", render_mermaid(rep))

    def test_cycle_detection(self) -> None:
        tasks = [TaskInput("A", 1, ("B",)), TaskInput("B", 1, ("A",))]
        with self.assertRaises(DAGError):
            analyze_dag(tasks)

    def test_cli_json_file(self) -> None:
        sample = [
            {"id": "T1", "duration": 2, "deps": []},
            {"id": "T2", "duration": 3, "deps": ["T1"]},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(sample, tmp)
            path = tmp.name
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["--json", "critical", path])
            self.assertEqual(code, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["makespan"], 5.0)
            self.assertEqual(data["critical_paths"], [["T1", "T2"]])
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
