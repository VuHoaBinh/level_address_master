"""Put tools/solution_core.py into G_01/G_01.ipynb and G_01/G_01.py.

Usage: python tools/build_notebook.py
The class holds no place data: it only knows the three lists passed to it.
"""
import json

NB = "G_01/G_01.ipynb"
PY = "G_01/G_01.py"

IMPORTS = """# NOTE: you CAN change this cell
# import your library here
import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
"""

HEADER = """# NOTE: you MUST change this cell
# New methods / functions must be written under class Solution.
"""


def build_class():
    core = open("tools/solution_core.py", encoding="utf-8").read()
    return HEADER + core[core.index("class Solution:"):].rstrip() + "\n"


def to_source(text):
    lines = text.splitlines(keepends=True)
    if lines and lines[-1].endswith("\n"):
        lines[-1] = lines[-1][:-1]
    return lines


def main():
    cls = build_class()
    nb = json.load(open(NB, encoding="utf-8"))
    cells = nb["cells"]
    imp = next(i for i, c in enumerate(cells) if "import your library here" in "".join(c["source"]))
    sol = next(i for i, c in enumerate(cells) if "class Solution" in "".join(c["source"]))
    cells[imp]["source"] = to_source(IMPORTS)
    cells[sol]["source"] = to_source(cls)
    for c in cells:
        if c["cell_type"] == "code":
            c["outputs"] = []
            c["execution_count"] = None
    with open(NB, "w", encoding="utf-8", newline="\n") as f:
        json.dump(nb, f, ensure_ascii=False, indent=2)
        f.write("\n")

    py = open(PY, encoding="utf-8").read()
    start = py.index("# NOTE: you CAN change this cell\n# import your library here")
    end = py.index("# Download public test")
    py = py[:start] + IMPORTS + "\n" + cls + "\n" + py[end:]
    with open(PY, "w", encoding="utf-8", newline="\n") as f:
        f.write(py)
    print("notebook cells:", imp, sol, "class chars:", len(cls))


if __name__ == "__main__":
    main()
