"""Score a Solution on test files, with the three G_01 lists as input.

Usage: python tools/eval_cases.py solution.py cases.json [more.json ...] [--show N] [--inlist]
--inlist keeps only cases whose labels are all in the lists.
"""
import collections
import importlib.util
import json
import sys
import time

FIELDS = ("street", "ward", "province")


def load_list(name):
    return open(f"G_01/list_{name}.txt", encoding="utf-8").read().strip().splitlines()


def main():
    args = sys.argv[1:]
    show = 0
    if "--show" in args:
        k = args.index("--show")
        show = int(args[k + 1])
        del args[k:k + 2]
    inlist = "--inlist" in args
    args = [a for a in args if a != "--inlist"]
    spec = importlib.util.spec_from_file_location("sol", args[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    lists = {f: load_list(f) for f in FIELDS}
    sets = {f: set(v) | {""} for f, v in lists.items()}
    t = time.perf_counter()
    sol = mod.Solution(lists["province"], lists["ward"], lists["street"])
    print(f"init {time.perf_counter() - t:.2f}s")
    for path in args[1:]:
        cases = json.load(open(path, encoding="utf-8"))
        if inlist:
            cases = [c for c in cases if all(c["result"][f] in sets[f] for f in FIELDS)]
        good, times, wrong, outside = collections.Counter(), [], [], 0
        cats = collections.defaultdict(lambda: [0, 0])
        for c in cases:
            t = time.perf_counter()
            got = sol.process(c["address"])
            times.append(time.perf_counter() - t)
            hit = [got[f] == c["result"][f] for f in FIELDS]
            for f, h in zip(FIELDS, hit):
                good[f] += h
            outside += any(got[f] not in sets[f] for f in FIELDS)
            cat = cats[c.get("category", "-").split("/")[0]]
            cat[0] += sum(hit)
            cat[1] += 3
            if not all(hit):
                wrong.append((c, got))
        n = max(len(cases), 1)
        print(f"{path}: n={len(cases)} score={sum(good.values()) / 3 / n:.2%} all3={1 - len(wrong) / n:.2%} "
              + " ".join(f"{f}={good[f] / n:.2%}" for f in FIELDS)
              + f" outside_list={outside} avg={sum(times) / n * 1000:.2f}ms max={max(times, default=0) * 1000:.1f}ms")
        if len(cats) > 1:
            print("   " + "  ".join(f"{k}={a / b:.1%}({b // 3})" for k, (a, b) in sorted(cats.items())))
        for c, got in wrong[:show]:
            print("  ", repr(c["address"]), c.get("category", ""))
            print("      want", [c["result"][f] for f in FIELDS], "got", [got[f] for f in FIELDS])


if __name__ == "__main__":
    main()
