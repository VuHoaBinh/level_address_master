import json

from pathlib import Path


ROOT = Path(__file__).resolve().parent / "G_01"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def load_solution():
    cells = json.loads(read("G_01.ipynb"))["cells"]
    source = "".join(cells[4]["source"])
    source = source[source.index("class Solution:"):]
    if source not in read("G_01.py"):
        raise ValueError("Notebook and Python class differ")
    scope = {}
    exec("".join(cells[3]["source"]) + "\n" + source, scope)
    return scope["Solution"]


def main():
    Solution = load_solution()
    model = Solution(
        list_province=read("list_province.txt").strip().splitlines(),
        list_ward=read("list_ward.txt").strip().splitlines(),
        list_street=read("list_street.txt").strip().splitlines(),
    )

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
        print(json.dumps(model.process(address), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
