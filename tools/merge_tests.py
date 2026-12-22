"""Merge test files into one. Usage: python tools/merge_tests.py out.json in1.json [in2.json ...]"""
import json
import sys


def main():
    out, files = sys.argv[1], sys.argv[2:]
    merged, seen, conflicts = [], {}, 0
    for path in files:
        added = 0
        for case in json.load(open(path, encoding="utf-8")):
            key = case["address"]
            res = case["result"]
            if key in seen:
                if seen[key] != res:
                    conflicts += 1
                continue
            seen[key] = res
            item = {"address": key, "result": res, "source": path.replace("\\", "/").split("/")[-1]}
            if "category" in case:
                item["category"] = case["category"]
            merged.append(item)
            added += 1
        print(f"{path}: +{added}")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"total {len(merged)}, same address w/ other label skipped: {conflicts}")


if __name__ == "__main__":
    main()
