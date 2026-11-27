# dagplan

Critical Path Method (CPM) analyzer for directed acyclic task graphs (DAGs) from JSON or CSV files. Computes topological order, earliest/latest start & finish (`ES`, `EF`, `LS`, `LF`), total & free float (slack), critical paths, cycle diagnostics and Mermaid flowchart output. Zero dependencies.

## Install

```bash
pip install .
```

Or run without installing:

```bash
python3 -m dagplan --help
```

## Input Format

JSON array:

```json
[
  {"id": "A", "duration": 3, "deps": []},
  {"id": "B", "duration": 4, "deps": ["A"]},
  {"id": "C", "duration": 2, "deps": ["A"]},
  {"id": "D", "duration": 5, "deps": ["B", "C"]}
]
```

Or CSV (`deps` separated by `;` or space):

```csv
id,name,duration,deps
A,Spec,3,
B,Backend,4,A
C,Docs,2,A
D,Integration,5,B;C
```

## Usage

```bash
dagplan analyze tasks.json
dagplan critical tasks.json
dagplan mermaid tasks.json
dagplan validate tasks.csv
dagplan analyze tasks.json --json
```

## Run tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT
