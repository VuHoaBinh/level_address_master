import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "G_01"
EXTENDED = ROOT / "G_01_test_5000.zip"
FIELDS = ("street", "ward", "province")
FILES = tuple(f"list_{field}.txt" for field in FIELDS)


def read(name):
    return (PUBLIC / name).read_text(encoding="utf-8")


def load_solution():
    cells = json.loads(read("G_01.ipynb"))["cells"]
    source = "".join(cells[4]["source"])
    source = source[source.index("class Solution:"):]
    if source not in read("G_01.py"):
        raise ValueError("Notebook and Python class differ")
    scope = {}
    exec("".join(cells[3]["source"]) + "\n" + source, scope)
    return scope["Solution"]


def load_model(source):
    if source.is_dir():
        contents = [(source / name).read_bytes() for name in FILES]
    else:
        with ZipFile(source) as archive:
            prefix = "" if FILES[0] in archive.namelist() else "G_01/"
            contents = [archive.read(prefix + name) for name in FILES]

    lists = {}
    for field, content in zip(FIELDS, contents):
        names = content.decode("utf-8-sig").splitlines()
        lists[f"list_{field}"] = [name.strip() for name in names if name.strip()]
    return load_solution()(**lists)


def main():
    parser = argparse.ArgumentParser(description="Phân tích địa chỉ bằng G_01.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--data", type=Path, help="Thư mục hoặc ZIP chứa từ điển")
    group.add_argument("--both", action="store_true", help="So sánh public và mở rộng")
    args = parser.parse_args()
    sources = [PUBLIC, EXTENDED] if args.both else [args.data or PUBLIC]
    try:
        models = [(source, load_model(source)) for source in sources]
    except (OSError, ValueError, BadZipFile, KeyError) as error:
        parser.error(str(error))

    print('Nhập địa chỉ để phân tích. Gõ "Exit" để thoát.')
    while True:
        try:
            address = input("\nĐịa chỉ: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if address.casefold() == "exit":
            break
        if not address:
            continue
        for source, model in models:
            start = perf_counter_ns()
            result = model.process(address)
            elapsed = (perf_counter_ns() - start) / 1e6
            print(f"{source.name} ({elapsed:.3f} ms)")
            print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
