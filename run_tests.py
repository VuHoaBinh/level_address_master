import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from zipfile import BadZipFile, ZipFile

from run_address import load_solution


ROOT = Path(__file__).resolve().parent
FIELDS = ("street", "ward", "province")
FILES = tuple(f"list_{field}.txt" for field in FIELDS)


def read_cases(path):
    cases = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("JSON phải là một danh sách test case không rỗng.")
    for index, case in enumerate(cases, 1):
        if not isinstance(case, dict) or not isinstance(case.get("address"), str):
            raise ValueError(f"Ca {index} cần có address dạng chuỗi.")
        result = case.get("result")
        if not isinstance(result, dict) or not all(isinstance(result.get(f), str) for f in FIELDS):
            raise ValueError(f"Ca {index} cần có street, ward, province dạng chuỗi trong result.")
    return cases


def load_model(source):
    if source.is_dir():
        contents = [(source / name).read_bytes() for name in FILES]
    else:
        with ZipFile(source) as archive:
            contents = [archive.read(name) for name in FILES]

    lists = {}
    for field, content in zip(FIELDS, contents):
        names = content.decode("utf-8-sig").splitlines()
        lists[f"list_{field}"] = [name.strip() for name in names if name.strip()]
    return load_solution()(**lists)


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

    count = len(cases)
    print(f"Test case đúng: {correct}/{count} ({correct / count:.2%})")
    print(f"Trường đúng: {fields}/{count * len(FIELDS)}")
    print(f"Thời gian trung bình: {total_ns / count / 1e6:.3f} ms")
    print(f"Thời gian tối đa: {max_ns / 1e6:.3f} ms")


def main():
    parser = argparse.ArgumentParser(description="Chấm bộ test JSON bằng thuật toán G_01.")
    parser.add_argument("json_file", nargs="?", type=Path, default=ROOT / "test_cases_5000.json")
    parser.add_argument("--data", type=Path, help="Thư mục hoặc ZIP chứa ba file list_*.txt")
    args = parser.parse_args()
    source = args.data
    if source is None:
        folder = args.json_file.parent
        source = folder if all((folder / f).is_file() for f in FILES) else ROOT / "G_01_test_5000.zip"
    try:
        cases = read_cases(args.json_file)
        model = load_model(source)
    except (OSError, ValueError, BadZipFile, KeyError) as error:
        parser.error(str(error))

    print(f"Bộ test: {args.json_file}")
    print(f"Từ điển: {source}")
    evaluate(model, cases)


if __name__ == "__main__":
    main()
