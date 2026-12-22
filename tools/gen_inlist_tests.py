"""Generate hard address tests where every name comes from the three G_01 lists.

Usage: python tools/gen_inlist_tests.py [out.json] [n] [seed]

Only list_province / list_ward / list_street are used: labels, and also place
names inside the noise ("Quận Hải Châu"). The lists do not say which ward is in
which province, so pairs are random. Each case has exactly one right answer in
the lists: a broken name that fits two list names equally well is drawn again.
Most cases are "broken/*": one to three names are damaged (letters lost, wrong
spaces, look-alike characters, several typos). No solver is used to pick cases.
"""
import collections
import json
import random
import sys

from solution_core import Solution
from gen_hard_tests import COUNTRY, POSTAL, Gen, initials, strip_all, strip_tones, typo

FIELDS = {"s": "street", "w": "ward", "p": "province"}
SAFE_NOISE = ["Quận 1", "Quận 3", "Q.1", "Khu phố 3", "KP 5", "Tổ 12", "Tổ dân phố 4",
              "Thôn 2", "Khu 4", "Cụm 3"]
OLD_DISTRICTS = ["Ba Đình", "Hoàn Kiếm", "Tây Hồ", "Ninh Kiều", "Bình Thủy", "Hải Châu", "Thanh Khê",
                 "Liên Chiểu", "Cẩm Lệ", "Sơn Trà", "Ngũ Hành Sơn"]


def read(name):
    with open(f"G_01/list_{name}.txt", encoding="utf-8") as f:
        return [x.strip() for x in f if x.strip()]


def key(s):
    return "".join(c for c in strip_all(s).lower() if c.isalnum())


def telex(s):
    rep = {"ư": "uw", "ơ": "ow", "ô": "oo", "â": "aa", "ê": "ee", "ă": "aw", "đ": "dd", "Đ": "DD"}
    return "".join(rep.get(c, c) for c in strip_tones(s))


LOOK_ALIKE = {"o": "0", "i": "1", "l": "1", "e": "3", "a": "@", "s": "5", "g": "9", "b": "6", "t": "7"}
REVERSE_LOOK = {"0": "o", "1": "i", "3": "e", "@": "a", "5": "s", "9": "g", "6": "b", "7": "t"}


def is_subsequence(a, b):
    it = iter(b)
    return all(c in it for c in a)


def devowel(s):
    return "".join(c for c in s if strip_all(c).lower() not in "aeiouy")


# lost letters, moved spaces, look-alikes, several typos, no vowels, telex
DAMAGE_WEIGHTS = [40, 14, 16, 14, 10, 6]
BROKEN_FIELDS = [10, 30, 60]  # how many of the three names are damaged
BROKEN_SHARE = 0.9


class InListGen(Gen):
    def __init__(self, seed):
        self.lists = {"s": read("street"), "w": read("ward"), "p": read("province")}
        # "1" and "Số 1" are both streets: "Đường 1" would have two answers
        streets = [s for s in self.lists["s"] if s != "1"]
        rng = random.Random(seed)
        pairs = [(w, rng.choice(self.lists["p"]), "xã" if rng.random() < 0.15 else "phường")
                 for w in self.lists["w"]]
        super().__init__(pairs, streets, seed)
        self.provinces = sorted(self.lists["p"])
        self.names = {"s": self.streets, "w": self.wards, "p": self.provinces}
        self.key_count = {f: collections.Counter(map(key, v)) for f, v in self.lists.items()}
        self.fields_of = collections.defaultdict(set)
        for f, v in self.lists.items():
            for x in v:
                self.fields_of[key(x)].add(f)
        self.initial_count = {f: collections.Counter(strip_all(initials(x)) for x in v)
                              for f, v in self.lists.items()}
        self.noise = SAFE_NOISE + [f"Quận {w}" for w in OLD_DISTRICTS if w in self.lists["w"]]

    # ---------- pieces ----------
    def draw(self):
        r = self.rng
        roll = r.random()
        shared = [k for k, f in self.fields_of.items() if len(f) > 1]
        res = {f: r.choice(v) for f, v in self.names.items()}
        if roll < 0.2:  # same name used at two levels
            k = r.choice(shared)
            for f in self.fields_of[k]:
                res[f] = next(x for x in self.lists[f] if key(x) == k)
        return res

    def text_of(self, f, name, marked=None):
        """Written form; marked=True forces a level word in front."""
        r = self.rng
        if f == "s":
            for _ in range(50):
                t = self.street_text(name)
                if name.startswith("Số ") and "ố " not in t:
                    continue  # "Đường 1" is not clearly "Số 1"
                if name.isdigit() and not t.lower().startswith(("đường ", "phố ")):
                    continue
                if marked is None or (t != name) == marked or name.startswith(("Quốc Lộ ", "Số ")):
                    return t
            return "Đường " + name
        style = None if marked is None else (r.uniform(0, 0.66) if marked else 0.99)
        if f == "w":
            return self.ward_text(name, style)
        if style is not None and marked:
            style = r.uniform(0.16, 0.7)
        return self.province_text(name, style)

    def typo_name(self, f, name, times=1):
        """Typo that is not itself a better fit for some other list name."""
        for _ in range(30):
            t = name
            for _ in range(times):
                t = typo(self.rng, t)
            if t == name or any(c.isdigit() for c in name) and \
                    [c for c in t if c.isdigit()] != [c for c in name if c.isdigit()]:
                continue
            if self.key_count[f][key(t)] and key(t) != key(name):
                continue
            return t
        return name

    # ---------- heavy damage ----------
    def fits_only(self, f, name, text, lost):
        """True when `name` is the only list name that explains `text`."""
        plain, target = key(text), key(name)
        if self.key_count[f][target] > 1 or len(plain) < 3:
            return False
        digits = [c for c in target if c.isdigit()]
        if [c for c in plain if c.isdigit()] != digits:
            return False
        others = [k for k in self.key_count[f] if k != target]
        if lost:  # letters only went missing
            return not any(is_subsequence(plain, k) for k in others)
        limit = Solution._edit_distance(plain, target, 9)
        if limit > max(1, 0.4 * len(target)):
            return False
        letters = set(plain)
        return not any(abs(len(k) - len(plain)) <= limit and len(letters ^ set(k)) <= 2 * limit
                       and Solution._edit_distance(plain, k, limit) <= limit for k in others)

    def drop_letters(self, name, rate):
        r = self.rng
        words = []
        for w in name.split():
            if any(c.isdigit() for c in w):
                words.append(w)
                continue
            words.append("".join(c for c in w if r.random() >= rate))
        return " ".join(w for w in words if w)

    def shift_spaces(self, text):
        r = self.rng
        if " " in text and r.random() < 0.5:
            i = r.choice([i for i, c in enumerate(text) if c == " "])
            text = text[:i] + text[i + 1:]
        spots = [i for i in range(1, len(text)) if text[i - 1].isalpha() and text[i].isalpha()]
        if spots:
            i = r.choice(spots)
            text = text[:i] + " " + text[i:]
        return text

    def damage(self, f, name):
        """(broken text, kind) or None when no fair damage was found."""
        r = self.rng
        for _ in range(12):
            kind = r.choices(["lost", "spaces", "look", "typos", "devowel", "telex"],
                             DAMAGE_WEIGHTS)[0]
            check = None
            if kind == "lost":
                t = self.drop_letters(name, r.uniform(0.25, 0.55))
                if r.random() < 0.4:
                    t = self.shift_spaces(t)
            elif kind == "spaces":
                t = self.shift_spaces(self.shift_spaces(name))
            elif kind == "look":
                if any(c.isdigit() for c in name):
                    continue
                t = "".join(LOOK_ALIKE[strip_all(c).lower()] if strip_all(c).lower() in LOOK_ALIKE
                            and r.random() < 0.4 else c for c in name)
                check = "".join(REVERSE_LOOK.get(c, c) for c in t)
            elif kind == "typos":
                t = name
                for _ in range(r.randint(2, 4)):
                    t = typo(r, t)
            elif kind == "devowel":
                t = devowel(name)
            else:
                t = telex(name)
                check = name
            t = " ".join(t.split())
            if t == name or not t:
                continue
            if self.fits_only(f, name, check or t, kind in ("lost", "devowel")):
                return t, kind
        return None

    def broken(self):
        r = self.rng
        res = self.draw()
        count = r.choices([1, 2, 3], BROKEN_FIELDS)[0]
        hit = set(r.sample("swp", count))
        parts, kinds = {}, []
        for f in "swp":
            bad = self.damage(f, res[f]) if f in hit else None
            if bad is None:
                parts[f] = self.text_of(f, res[f], True if r.random() < 0.7 else None)
                continue
            text, kind = bad
            kinds.append(kind)
            # a broken name keeps a clear level word in front
            mark = {"s": ["Đường ", "Đ. ", "Phố ", "đường "], "w": ["Phường ", "P. ", "phường ", "P."],
                    "p": ["Tỉnh ", "Thành phố ", "TP. ", "T. "]}[f]
            parts[f] = r.choice(mark) + text
        parts["s"] = self.with_house(parts["s"], 0.5)
        keys = list("swp")
        if r.random() < 0.3:
            r.shuffle(keys)
        sep = r.choices([", ", ",", "; ", " | ", "\n", " - "], [60, 10, 8, 8, 6, 8])[0]
        name = f"broken/{len(kinds)}"
        case = self.case(res, [parts[f] for f in keys], name, sep)
        if r.random() < 0.15 and not any(self.key_count[f][key(x)] > 1 for f, x in res.items()):
            case["address"] = r.choice([strip_all, str.lower, str.upper])(case["address"])
        return case

    def case(self, res, parts, category, sep=None):
        result = {FIELDS[f]: res.get(f, "") for f in "swp"}
        text = self.join(parts) if sep is None else sep.join(parts)
        return {"address": text, "result": result, "category": category}

    def with_house(self, street, rate=0.55):
        return f"{self.house()} {street}" if self.rng.random() < rate else street

    def lossy(self, case, res):
        """Case / accent changes; keep accents when the plain form is ambiguous."""
        text, kind = self.transform(case["address"])
        if kind in ("noaccent", "noaccent_lower", "notones") and any(
                self.key_count[f][key(x)] > 1 for f, x in res.items()):
            kind = "plain"
        if kind != "plain":
            case["address"] = text
        case["category"] += "/" + kind
        return case

    # ---------- builders ----------
    def standard(self, category="basic", typos=0, extra_noise=0.35):
        r = self.rng
        res = self.draw()
        if r.random() < 0.18:
            for f in r.choice(["s", "w", "p", "sw", "sp", "wp"]):
                del res[f]
        keys = [f for f in "swp" if f in res]
        if r.random() < 0.3:
            r.shuffle(keys)
        in_order = keys == ["s", "w", "p"]
        hit = r.sample(keys, min(typos, len(keys)))
        parts = {}
        for f in keys:
            # a name of two levels needs its level word unless order tells
            need = len(self.fields_of[key(res[f])]) > 1 and not in_order
            name = res[f]
            t = self.text_of(f, name, True if need else None)
            if f in hit and name in t:
                t = t.replace(name, self.typo_name(f, name))
            parts[f] = self.with_house(t) if f == "s" else t
        out = [parts[f] for f in keys]
        if r.random() < extra_noise:
            roll = r.random()
            if roll < 0.55 and "p" in parts:
                out.insert(keys.index("p"), r.choice(self.noise))
                category += "+oldlevel"
            elif roll < 0.8:
                out.append(r.choice(COUNTRY))
                category += "+country"
            else:
                out.append(r.choice(POSTAL))
                category += "+postal"
        return self.lossy(self.case(res, out, category), res)

    def shared_name(self):
        r = self.rng
        k = r.choice([k for k, f in self.fields_of.items() if len(f) > 1])
        res = {f: r.choice(v) for f, v in self.names.items()}
        for f in self.fields_of[k]:
            res[f] = next(x for x in self.lists[f] if key(x) == k)
        parts = [self.with_house(self.text_of("s", res["s"])), self.text_of("w", res["w"]),
                 self.text_of("p", res["p"])]
        return self.lossy(self.case(res, parts, "overlap"), res)

    def no_comma(self):
        res = self.draw()
        parts = [self.with_house(self.text_of("s", res["s"]), 0.6),
                 self.text_of("w", res["w"], True), self.text_of("p", res["p"], True)]
        return self.lossy(self.case(res, parts, "nocomma", " "), res)

    def bare_names(self):
        res = self.draw()
        street = "Đường " + res["s"] if res["s"].isdigit() else res["s"]
        return self.lossy(self.case(res, [self.with_house(street, 0.5), res["w"], res["p"]],
                                    "bare", ", "), res)

    def short_form(self):
        """One name cut to initials that fit a single list entry."""
        r = self.rng
        f = r.choice("sswwp")
        pool = [x for x in self.names[f] if self.initial_count[f][strip_all(initials(x))] == 1
                and len(x.split()) >= 2 and not any(c.isdigit() for c in x)
                and all(c.isalpha() or c == " " for c in x)]
        res = self.draw()
        res[f] = r.choice(pool)
        parts = {g: self.text_of(g, res[g]) for g in "swp"}
        mark = {"s": "Đ. ", "w": "P. ", "p": "T. "}[f]
        parts[f] = mark + initials(res[f], dots=r.random() < 0.6)
        return self.case(res, [parts[g] for g in "swp"], "initials/" + FIELDS[f], ", ")

    def extreme(self):
        r = self.rng
        res = self.draw()
        kind = r.choice(["telex", "heavy_typo", "devowel"])
        fn = {"telex": lambda f, x: telex(x), "heavy_typo": lambda f, x: self.typo_name(f, x, 2),
              "devowel": lambda f, x: devowel(x)}[kind]
        if kind == "devowel":
            for f in "sw":
                shape = collections.Counter(key(devowel(x)) for x in self.lists[f])
                res[f] = r.choice([x for x in self.names[f] if shape[key(devowel(x))] == 1
                                   and len(key(devowel(x))) >= 4])
        mark = {"s": "Đường ", "w": "Phường ", "p": ""}
        parts = [mark[f] + (res[f] if f == "p" and kind == "devowel" else fn(f, res[f])) for f in "swp"]
        return self.case(res, parts, "extreme/" + kind, ", ")

    def edge_case(self):
        r = self.rng
        res = self.draw()
        roll = r.random()
        if roll < 0.02:
            return self.case({}, [r.choice(["", " ", ",", " , , ", "N/A", "-"])], "edge/empty", "")
        if roll < 0.2:
            f = r.choice("wp")
            return self.lossy(self.case({f: res[f]}, [self.text_of(f, res[f], True)], "edge/one_field", ""),
                              {f: res[f]})
        if roll < 0.35:
            return self.case({"s": res["s"]}, [f"{r.randint(1, 999)} {self.text_of('s', res['s'], True)}"],
                             "edge/street_only", "")
        if roll < 0.6:
            text = (f" ,, {self.text_of('s', res['s'])} ,, ({self.ward_text(res['w'], 0.1)}) .. "
                    f"[{self.province_text(res['p'], 0.2)}]  ")
            return self.case(res, [text], "edge/punct", "")
        if roll < 0.8:
            del res["s"]
            text = f"{self.ward_text(res['w'], 0.1)} {self.province_text(res['p'], 0.2)}"
            return self.case(res, [text], "edge/ward_province", "")
        parts = [self.with_house(self.text_of("s", res["s"])), self.ward_text(res["w"], 0.1),
                 self.province_text(res["p"], 0.2), res["p"]]
        return self.case(res, parts, "edge/repeat", ", ")

    def build(self, n):
        makers = [(0.22, self.standard), (0.18, lambda: self.standard("typo", 1)),
                  (0.08, lambda: self.standard("typo2", 2)), (0.12, self.shared_name),
                  (0.12, self.no_comma), (0.08, self.bare_names), (0.07, self.short_form),
                  (0.06, self.extreme), (0.07, self.edge_case)]
        weights = [w for w, _ in makers]
        out, seen = [], set()
        while len(out) < n:
            maker = self.broken if self.rng.random() < BROKEN_SHARE \
                else self.rng.choices(makers, weights)[0][1]
            c = maker()
            if c["address"] not in seen:
                seen.add(c["address"])
                out.append(c)
        return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "test_cases_viet_inlist.json"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 2026
    gen = InListGen(seed)
    cases = gen.build(n)
    for c in cases:
        for f, name in FIELDS.items():
            assert c["result"][name] in gen.lists[f] or c["result"][name] == "", c
    for c in cases:
        del c["category"]  # only used while building
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cases, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{out}: {len(cases)} cases, all labels in lists")


if __name__ == "__main__":
    main()
