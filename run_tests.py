import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from zipfile import BadZipFile

from run_address import FILES, FIELDS, PUBLIC, ROOT, load_model


def read_cases(path):
    cases = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("JSON phải là một danh sách test case không rỗng.")
    for index, case in enumerate(cases, 1):
        if not isinstance(case, dict) or not isinstance(case.get("address"), str):
            raise ValueError(f"Ca {index} cần có address dạng chuỗi.")
        result = case.get("result")
        if not isinstance(result, dict) or not all(
            isinstance(result.get(f), str) for f in FIELDS
        ):
            raise ValueError(
                f"Ca {index} cần có street, ward, province dạng chuỗi trong result."
            )
    return cases


def evaluate(model, cases):
    correct = fields = total_ns = max_ns = 0
    for case in cases:
        address = case["address"]
        start = perf_counter_ns()
        prediction = model.process(address)
        elapsed = perf_counter_ns() - start
        total_ns += elapsed
        max_ns = max(max_ns, elapsed)
        matches = sum(prediction[f] == case["result"][f] for f in FIELDS)
        correct += matches == len(FIELDS)
        fields += matches

    return len(cases), correct, fields, total_ns, max_ns


def report(label, count, correct, fields, total_ns, max_ns):
    print(f"\n{label}")
    print(f"Test case đúng: {correct}/{count} ({correct / count:.2%})")
    total = count * len(FIELDS)
    print(f"Trường đúng: {fields}/{total} ({fields / total:.2%})")
    print(f"Điểm: {10 * fields / total:.1f}/10")
    print(f"Thời gian trung bình: {total_ns / count / 1e6:.3f} ms")
    print(f"Thời gian tối đa: {max_ns / 1e6:.3f} ms")


def main():
    default_file = PUBLIC / "test_cases_full.json"
    parser = argparse.ArgumentParser(
        description="Chấm bộ test JSON bằng thuật toán G_01."
    )
    parser.add_argument(
        "json_file",
        nargs="?",
        type=Path,
        default=default_file if default_file.exists() else ROOT / default_file.name,
        help="File JSON chứa danh sách test case",
    )
    parser.add_argument(
        "--data", type=Path, help="Thư mục hoặc ZIP chứa ba file list_*.txt"
    )
    args = parser.parse_args()
    try:
        cases = read_cases(args.json_file)
        folder = args.json_file.parent
        source = args.data or (folder if all((folder / f).is_file() for f in FILES) else PUBLIC)
        model = load_model(source)
    except (OSError, ValueError, BadZipFile, KeyError) as error:
        parser.error(str(error))

    print(f"Bộ test: {args.json_file}")
    print(f"Từ điển: {source}")
    report("Tổng cộng", *evaluate(model, cases))


if __name__ == "__main__":
    main()
