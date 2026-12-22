"""Generate adversarial address test cases (Vietnam, 2026 administrative map).

Usage: python tools/gen_hard_tests.py pairs.json list_street.txt out.json [n] [seed] [streets_out] [extra_streets]

pairs.json: list of [ward, province, division_type] for every 2026 ward unit.
Each output case: {"address", "result": {street, ward, province}, "category"}.
Category "impossible/*" marks cases no algorithm can fully solve.
"""
import json
import random
import sys
import unicodedata

EXTRA_STREETS = """Nguyễn Huệ|Lê Lợi|Đồng Khởi|Hàm Nghi|Pasteur|Nam Kỳ Khởi Nghĩa|Nguyễn Văn Trỗi|Cộng Hòa|Hoàng Văn Thụ|
Phan Đình Phùng|Phan Chu Trinh|Phan Xích Long|Nguyễn Đình Chiểu|Võ Thị Sáu|Nguyễn Thị Thập|Huỳnh Tấn Phát|
Nguyễn Hữu Thọ|Lê Văn Việt|Xa Lộ Hà Nội|Phạm Văn Chiêu|Quang Trung|Lê Đức Thọ|Nguyễn Oanh|Kha Vạn Cân|
Tô Ngọc Vân|Nguyễn Xiển|Đỗ Xuân Hợp|Lã Xuân Oai|Man Thiện|Nguyễn Duy Trinh|Trường Chinh|Âu Cơ|Lũy Bán Bích|
Tân Kỳ Tân Quý|Bình Long|Lê Trọng Tấn|Tỉnh Lộ 10|Kinh Dương Vương|An Dương Vương|Hồng Bàng|Hậu Giang|Minh Phụng|
Lạc Long Quân|Ba Tháng Hai|Lý Thái Tổ|Sư Vạn Hạnh|Thành Thái|Tô Hiến Thành|Bà Hạt|Ngô Gia Tự|Hùng Vương|
Trần Phú|Nguyễn Trãi|Kim Mã|Giảng Võ|Láng Hạ|Thái Hà|Tây Sơn|Xã Đàn|Giải Phóng|Minh Khai|Bạch Mai|
Đại Cồ Việt|Lò Đúc|Hàng Bài|Hàng Bông|Hàng Gai|Hàng Ngang|Hàng Đào|Cầu Giấy|Xuân Thủy|Hồ Tùng Mậu|Phạm Văn Đồng|
Hoàng Quốc Việt|Nguyễn Văn Huyên|Trần Duy Hưng|Lê Văn Lương|Tố Hữu|Nguyễn Trãi|Khuất Duy Tiến|Nguyễn Tuân|
Bạch Đằng|Nguyễn Văn Linh|Điện Biên Phủ|Lê Duẩn|Hoàng Diệu|Ông Ích Đường|Núi Thành|Ngũ Hành Sơn|Võ Nguyên Giáp|
Trần Hưng Đạo|Hai Bà Trưng|Lý Thường Kiệt|Lê Thánh Tông|Nguyễn Công Trứ|Mạc Đĩnh Chi|Yersin|Alexandre de Rhodes|
Ba Mươi Tháng Tư|Mười Chín Tháng Năm|Hai Tháng Chín|Ba Tháng Hai|Cách Mạng Tháng Tám|Quốc Lộ 1A|Quốc Lộ 13|
Quốc Lộ 51|Đường Tỉnh 743|Xa Lộ Hà Nội|Đại lộ Thăng Long|Vành Đai 3|Số 7|Số 12|Số 45|D1|D2|N1|N7|
Hà Nội|Huế|Lạng Sơn|Cao Bằng|Hải Phòng|Nghệ An|Lào Cai|Phú Thọ|Cần Thơ|Tây Ninh|
Bến Nghé|Tân Định|Bình Thạnh|Phú Nhuận|Gò Vấp|Thủ Đức|Thanh Xuân|Hoàn Kiếm|Ba Đình|Đống Đa|Long Biên|
Ngô Quyền|Lê Hồng Phong|Nguyễn Thái Học|Trần Quang Khải|Trần Nhật Duật|Phan Bội Châu|Phan Văn Trị|
Huỳnh Thúc Kháng|Nguyễn Thị Minh Khai|Nguyễn Đình Chính|Hoàng Hoa Thám|Đinh Tiên Hoàng|Lê Đại Hành|
Mai Hắc Đế|Bà Triệu|Triệu Việt Vương|Trần Khát Chân|Nguyễn Khoái|Nguyễn Văn Cừ|Ngọc Lâm|Ngọc Thụy|
Ea Sup|Y Jút|Y Wang|Phan Huy Ích|Mai Xuân Thưởng|Tôn Thất Thuyết|Hoàng Sa|Trường Sa|Mê Linh|Thủy Lợi|
Hòa Bình|Độc Lập|Tự Do|Thống Nhất|Hữu Nghị|Hòa Hảo|Thuận Kiều|Khánh Hội|Tân Hòa Đông|Tân Thới Hiệp"""

CONSONANT_NEIGHBORS = dict(zip("qwertyuiopasdfghjklzxcvbnm", "wqrtyuiopoasdfghjklkzxcvbnm"))

TONE_MARKS = {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def strip_all(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    return nfc("".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)))


def strip_tones(s):
    return nfc("".join(c for c in unicodedata.normalize("NFD", s) if c not in TONE_MARKS))


def swap_tone_style(s):
    """Hòa <-> Hoà, Thủy <-> Thuỷ (old vs new tone placement)."""
    out = []
    for w in s.split(" "):
        clusters = []  # [base_char, other_marks, tone]
        for c in unicodedata.normalize("NFD", w):
            if unicodedata.combining(c) and clusters:
                if c in TONE_MARKS:
                    clusters[-1][2] = c
                else:
                    clusters[-1][1] += c
            else:
                clusters.append([c, "", ""])
        bases = "".join(b for b, _, _ in clusters).lower()
        tone_at = [i for i, cl in enumerate(clusters) if cl[2]]
        n = len(clusters)
        if len(tone_at) == 1 and n >= 2 and bases.endswith(("oa", "oe", "uy")) and tone_at[0] >= n - 2:
            i = tone_at[0]
            j = n - 1 if i == n - 2 else n - 2
            clusters[j][2], clusters[i][2] = clusters[i][2], ""
            w = nfc("".join(b + m + t for b, m, t in clusters))
        out.append(w)
    return " ".join(out)


def typo(rng, s):
    letters = [i for i, c in enumerate(s) if c.isalpha()]
    if len(letters) < 5:
        return s
    i = rng.choice(letters[1:])
    op = rng.random()
    if op < 0.3:
        return s[:i] + s[i + 1:]
    if op < 0.5 and i + 1 < len(s) and s[i + 1].isalpha():
        return s[:i] + s[i + 1] + s[i] + s[i + 2:]
    if op < 0.7:
        return s[:i] + s[i] + s[i:]
    if op < 0.85:
        c = strip_all(s[i]).lower()
        return s[:i] + CONSONANT_NEIGHBORS.get(c, c) + s[i + 1:]
    return s[:i] + strip_all(s[i]) + s[i + 1:]


def initials(name, dots=True):
    parts = [w for w in name.replace("-", " ").split() if w]
    if dots:
        return ".".join(w[0].upper() if w[0].isalpha() else w for w in parts) + "."
    return "".join(w[0].upper() if w[0].isalpha() else w for w in parts)


PROVINCE_ALIASES = {
    "Hồ Chí Minh": ["HCM", "TP.HCM", "TPHCM", "TP HCM", "Sài Gòn", "SG", "Tp Hồ Chí Minh", "HoChiMinh", "Ho Chi Minh City"],
    "Hà Nội": ["HN", "Hà Nội", "TP.HN", "Ha Noi", "Thủ đô Hà Nội"],
    "Đà Nẵng": ["ĐN", "Đà Nẵng", "TP.ĐN", "Da Nang"],
    "Huế": ["Thừa Thiên Huế", "TP Huế"],
    "Hải Phòng": ["HP", "TP.HP"],
    "Cần Thơ": ["CT", "TP.Cần Thơ"],
}

OLD_LEVELS = ["Quận 1", "Quận 3", "Quận Ba Đình", "Quận Hoàn Kiếm", "Huyện Củ Chi", "Huyện Đông Anh",
              "Thị xã Sơn Tây", "Huyện Triệu Sơn", "Quận Ninh Kiều", "Huyện Châu Thành", "Thị xã Kỳ Anh",
              "Quận Hải Châu", "Huyện Lâm Hà", "Q.1", "Q. Bình Thạnh", "H. Bình Chánh", "TX. Phú Mỹ",
              "Khu phố 3", "KP 5", "Tổ 12", "Tổ dân phố 4", "Ấp Tân Hòa", "Thôn 2", "Thôn Đông", "Bản Mường",
              "Khu 4", "Xóm Chùa", "Cụm 3"]
COUNTRY = ["Việt Nam", "Vietnam", "VN", "Viet Nam", "VIỆT NAM"]
POSTAL = ["700000", "100000", "550000", "Mã bưu chính 650000"]


class Gen:
    def __init__(self, pairs, streets, seed):
        self.rng = random.Random(seed)
        self.pairs = [tuple(p) for p in pairs]
        self.provinces = sorted({p for _, p, _ in self.pairs})
        self.ward_type = {}
        for w, p, t in self.pairs:
            self.ward_type.setdefault(w, t)
        self.wards = sorted(self.ward_type)
        self.streets = sorted(set(streets))
        self.prov_names = set(self.provinces)
        ward_set = set(self.wards)
        self.ward_prov_overlap = [w for w in self.wards if w in self.prov_names or any(
            w == p for p in self.provinces)]
        self.ward_street_overlap = [s for s in self.streets if s in ward_set]
        self.special_wards = [w for w in self.wards if any(not c.isalpha() and c != " " for c in w)]
        folded = {}
        for w in self.wards:
            folded.setdefault(strip_all(w).lower(), set()).add(w)
        self.accent_ambiguous = sorted(w for ws in folded.values() if len(ws) > 1 for w in ws)

    # ---------- renderers ----------
    def house(self):
        r = self.rng
        n = str(r.randint(1, 999))
        roll = r.random()
        if roll < 0.25:
            return n
        if roll < 0.4:
            return f"{n}/{r.randint(1, 200)}"
        if roll < 0.5:
            return f"{n}/{r.randint(1, 99)}/{r.randint(1, 50)}"
        if roll < 0.6:
            return f"{n}{r.choice('ABCD')}"
        if roll < 0.68:
            return f"Số {n}"
        if roll < 0.74:
            return f"Số nhà {n}/{r.randint(1, 20)},"
        if roll < 0.8:
            return f"Hẻm {n}/{r.randint(1, 30)}"
        if roll < 0.85:
            return f"Ngõ {n}"
        if roll < 0.89:
            return f"Kiệt {n}"
        if roll < 0.93:
            return f"Ngách {r.randint(1, 30)} Ngõ {n}"
        if roll < 0.96:
            return f"Lô {r.choice('ABCDE')}{r.randint(1, 30)}"
        return f"Căn hộ {r.randint(100, 2500)}, Tòa {r.choice('ABC')}{r.randint(1, 3)},"

    def street_text(self, s):
        r = self.rng
        roll = r.random()
        if s.startswith("Số "):
            return r.choice([f"Đường số {s[3:]}", f"Đường {s[3:]}", f"Đ. số {s[3:]}", s, f"đường số {s[3:]}"])
        if s.startswith("Quốc Lộ "):
            code = s[8:]
            return r.choice([s, f"QL{code}", f"QL.{code}", f"QL {code}", f"Quốc lộ {code}", f"quoc lo {code}"])
        if roll < 0.35:
            return s
        if roll < 0.6:
            return "Đường " + s
        if roll < 0.7:
            return "Phố " + s
        if roll < 0.78:
            return "Đ. " + s
        if roll < 0.82:
            return "Đ." + s
        if roll < 0.86:
            return "đg " + s
        if roll < 0.9:
            return "Đường" + s
        if roll < 0.94:
            return "Duong " + s
        return "đường " + s

    def ward_text(self, w, marker_style=None):
        r = self.rng
        t = self.ward_type[w]
        full = {"phường": "Phường", "xã": "Xã", "đặc khu": "Đặc khu"}[t]
        short = {"phường": "P.", "xã": "X.", "đặc khu": "ĐK"}[t]
        style = marker_style if marker_style is not None else r.random()
        if style < 0.3:
            return f"{full} {w}"
        if style < 0.42:
            return f"{short} {w}"
        if style < 0.5:
            return f"{short}{w}"
        if style < 0.56:
            return f"{full}{w}"
        if style < 0.62:
            return f"{short[0]} {w}"
        if style < 0.66:
            return f"{full.lower()} {w}"
        if style < 0.7:
            return f"{r.choice(['Phường', 'Xã'])} {w}"  # possibly wrong type
        return w

    def province_text(self, p, marker_style=None):
        r = self.rng
        style = marker_style if marker_style is not None else r.random()
        if p in PROVINCE_ALIASES and style < 0.15:
            return r.choice(PROVINCE_ALIASES[p])
        if style < 0.35:
            return f"{r.choice(['Tỉnh', 'Thành phố'])} {p}"
        if style < 0.45:
            return f"TP {p}"
        if style < 0.52:
            return f"TP.{p}"
        if style < 0.57:
            return f"Tp. {p}"
        if style < 0.62:
            return f"T. {p}"
        if style < 0.65:
            return f"Tỉnh{p}"
        if style < 0.68:
            return f"Thành phố{p}"
        if style < 0.7:
            return f"tp {p}"
        return p

    # ---------- whole-string transforms ----------
    def transform(self, text):
        r = self.rng
        roll = r.random()
        if roll < 0.12:
            return strip_all(text), "noaccent"
        if roll < 0.17:
            return strip_all(text).lower(), "noaccent_lower"
        if roll < 0.22:
            return text.upper(), "upper"
        if roll < 0.27:
            return text.lower(), "lower"
        if roll < 0.31:
            return strip_tones(text), "notones"
        if roll < 0.35:
            return swap_tone_style(text), "tonestyle"
        if roll < 0.38:
            return unicodedata.normalize("NFD", text), "nfd"
        return text, "plain"

    def join(self, parts):
        r = self.rng
        roll = r.random()
        if roll < 0.55:
            sep = ", "
        elif roll < 0.62:
            sep = ","
        elif roll < 0.7:
            sep = " "
        elif roll < 0.75:
            sep = " - "
        elif roll < 0.8:
            sep = "; "
        elif roll < 0.84:
            sep = "\n"
        elif roll < 0.87:
            sep = " / "
        elif roll < 0.9:
            sep = " | "
        elif roll < 0.93:
            sep = ".  "
        elif roll < 0.96:
            sep = " ,, "
        else:
            sep = "  "
        return sep.join(parts)

    # ---------- case builders ----------
    def pick(self, mismatch_rate=0.25):
        r = self.rng
        w, p, _ = r.choice(self.pairs)
        if r.random() < mismatch_rate:
            p = r.choice(self.provinces)
        s = r.choice(self.streets)
        return s, w, p

    def basic(self, category="basic", mismatch_rate=0.25, typo_rate=0.0, order=None, drop=None,
              noise=True, transform=True):
        r = self.rng
        s, w, p = self.pick(mismatch_rate)
        res = {"street": s, "ward": w, "province": p}
        street = self.street_text(s)
        if r.random() < 0.55:
            street = f"{self.house()} {street}"
        ward = self.ward_text(w)
        prov = self.province_text(p)
        if typo_rate and r.random() < typo_rate:
            which = r.choice(["w", "p", "s", "ws", "wp"])
            if "w" in which:
                ward = ward.replace(w, typo(r, w)) if w in ward else ward
            if "p" in which and p in prov:
                prov = prov.replace(p, typo(r, p))
            if "s" in which and s in street:
                street = street.replace(s, typo(r, s))
        comps = {"s": street, "w": ward, "p": prov}
        if drop is None and r.random() < 0.15:
            drop = r.choice(["s", "w", "p", "sw", "sp", "wp"])
        for k in drop or "":
            comps.pop(k, None)
            res[{"s": "street", "w": "ward", "p": "province"}[k]] = ""
        keys = list(order or "swp")
        if order is None and r.random() < 0.25:
            r.shuffle(keys)
        parts = [comps[k] for k in keys if k in comps]
        if noise:
            roll = r.random()
            if roll < 0.12 and "p" in comps:
                old = r.choice(OLD_LEVELS)
                idx = parts.index(comps["p"])
                parts.insert(idx, old)
                category += "+oldlevel"
            elif roll < 0.18:
                parts.append(r.choice(COUNTRY))
                category += "+country"
            elif roll < 0.21:
                parts.append(r.choice(POSTAL))
                category += "+postal"
        text = self.join(parts)
        if transform:
            text, t = self.transform(text)
            category += "/" + t
        return {"address": text, "result": res, "category": category}

    def special_ward(self):
        r = self.rng
        pool = r.choice([self.special_wards, self.ward_prov_overlap or self.special_wards, self.accent_ambiguous])
        w = r.choice(pool)
        p = r.choice([pp for ww, pp, _ in self.pairs if ww == w] + [r.choice(self.provinces)])
        s = r.choice(self.streets)
        street = self.street_text(s)
        if r.random() < 0.5:
            street = f"{self.house()} {street}"
        parts = [street, self.ward_text(w, r.random() * 0.7), self.province_text(p, r.random() * 0.7)]
        text = self.join(parts)
        cat = "special_ward"
        if pool is self.accent_ambiguous and r.random() < 0.5:
            text = strip_all(text)
            cat = "special_ward/noaccent"
        return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": cat}

    def overlap(self):
        """Street / ward / province share names."""
        r = self.rng
        roll = r.random()
        if roll < 0.4 and self.ward_street_overlap:
            name = r.choice(self.ward_street_overlap)
            w, p, _ = r.choice([x for x in self.pairs if x[0] == name] or self.pairs)
            s = name
        elif roll < 0.7:
            p = r.choice(self.provinces)
            s = p if p in self.streets else r.choice(self.streets)
            w = r.choice(self.wards)
        else:
            w = r.choice(self.ward_prov_overlap or self.wards)
            p = w if w in self.prov_names else r.choice(self.provinces)
            s = r.choice(self.streets)
        street = f"{self.house()} {self.street_text(s)}" if r.random() < 0.6 else self.street_text(s)
        text = self.join([street, self.ward_text(w), self.province_text(p)])
        text, t = self.transform(text) if r.random() < 0.3 else (text, "plain")
        return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": "overlap/" + t}

    def nocomma(self):
        r = self.rng
        s, w, p = self.pick(0.2)
        parts = [self.street_text(s), self.ward_text(w, r.random() * 0.7), self.province_text(p, r.random() * 0.7)]
        if r.random() < 0.6:
            parts[0] = f"{self.house()} {parts[0]}"
        text = " ".join(parts)
        if r.random() < 0.3:
            text = strip_all(text)
        return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": "nocomma"}

    def bare(self):
        """No markers at all, comma separated."""
        r = self.rng
        s, w, p = self.pick(0.2)
        parts = [s, w, p]
        if r.random() < 0.5:
            parts[0] = f"{self.house()} {s}"
        text = ", ".join(parts)
        text, t = self.transform(text) if r.random() < 0.4 else (text, "plain")
        return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": "bare/" + t}

    def abbreviated(self):
        r = self.rng
        s, w, p = self.pick(0.1)
        roll = r.random()
        street = self.street_text(s)
        if roll < 0.35:
            ward = f"P. {initials(w)}"
            cat = "impossible/ward_initials"
        elif roll < 0.6:
            ward = self.ward_text(w)
            street = f"Đ. {initials(s, dots=r.random() < 0.5)}"
            cat = "impossible/street_initials"
        else:
            ward = self.ward_text(w)
            p_alias = PROVINCE_ALIASES.get(p)
            prov = r.choice(p_alias) if p_alias else f"T. {initials(p)}"
            text = self.join([street, ward, prov])
            return {"address": text, "result": {"street": s, "ward": w, "province": p},
                    "category": "province_alias" if p_alias else "impossible/province_initials"}
        text = self.join([street, ward, self.province_text(p)])
        return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": cat}

    def impossible(self):
        r = self.rng
        roll = r.random()
        if roll < 0.25:
            junk = "".join(r.choice("bcdfghklmnpqrstvxz") for _ in range(r.randint(5, 12)))
            return {"address": f"{r.randint(1, 99)} {junk.title()}, {junk[::-1]}",
                    "result": {"street": junk.title(), "ward": "", "province": ""}, "category": "impossible/junk"}
        if roll < 0.45:
            s, w, p = self.pick(0)
            def telex(t):
                t = strip_all(t) if r.random() < 0.0 else t
                rep = {"ư": "uw", "ơ": "ow", "ô": "oo", "â": "aa", "ê": "ee", "ă": "aw", "đ": "dd",
                       "Đ": "DD"}
                return "".join(rep.get(c, c) for c in strip_tones(t))
            text = ", ".join([telex(s), "Phuong " + telex(w), telex(p)])
            return {"address": text, "result": {"street": s, "ward": w, "province": p},
                    "category": "impossible/telex"}
        if roll < 0.7:
            s, w, p = self.pick(0)
            ww = typo(r, typo(r, typo(r, w)))
            pp = typo(r, typo(r, p))
            text = ", ".join([s, ww, pp])
            return {"address": text, "result": {"street": s, "ward": w, "province": p},
                    "category": "impossible/heavy_typo"}
        if roll < 0.85:
            w = r.choice(self.accent_ambiguous)
            return {"address": strip_all(w), "result": {"street": "", "ward": w, "province": ""},
                    "category": "impossible/ambiguous_bare"}
        s, w, p = self.pick(0)
        # vowels dropped
        def devowel(t):
            return "".join(c for c in t if strip_all(c).lower() not in "aeiouy")
        text = f"{devowel(s)}, P. {devowel(w)}, {self.province_text(p)}"
        return {"address": text, "result": {"street": s, "ward": w, "province": p},
                "category": "impossible/devowel"}

    def edge(self):
        r = self.rng
        roll = r.random()
        p = r.choice(self.provinces)
        w = r.choice(self.wards)
        s = r.choice(self.streets)
        if roll < 0.15:
            return {"address": self.province_text(p), "result": {"street": "", "ward": "", "province": p},
                    "category": "edge/province_only"}
        if roll < 0.3:
            return {"address": self.ward_text(w, r.random() * 0.62), "result": {"street": "", "ward": w, "province": ""},
                    "category": "edge/ward_only"}
        if roll < 0.4:
            return {"address": f"{self.house()} {self.street_text(s)}", "result": {"street": s, "ward": "", "province": ""},
                    "category": "edge/street_only"}
        if roll < 0.5:
            return {"address": r.choice(["", " ", ",", " , , ", "N/A", "-"]),
                    "result": {"street": "", "ward": "", "province": ""}, "category": "edge/empty"}
        if roll < 0.65:
            # punctuation noise
            text = f" ,, {self.street_text(s)} ,, ({self.ward_text(w, 0.1)}) .. [{self.province_text(p, 0.2)}]  "
            return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": "edge/punct"}
        if roll < 0.8:
            text = f"{self.ward_text(w, 0.1)} {self.province_text(p, 0.2)}"
            return {"address": text, "result": {"street": "", "ward": w, "province": p}, "category": "edge/ward_prov_nocomma"}
        # repeated province / ward words
        text = f"{self.house()} {self.street_text(s)}, {self.ward_text(w, 0.1)}, {self.province_text(p, 0.1)}, {p}"
        return {"address": text, "result": {"street": s, "ward": w, "province": p}, "category": "edge/repeat"}

    def build(self, n):
        r = self.rng
        makers = [
            (0.26, lambda: self.basic()),
            (0.12, lambda: self.basic("typo", typo_rate=1.0)),
            (0.06, lambda: self.basic("mismatch", mismatch_rate=1.0)),
            (0.08, self.special_ward),
            (0.08, self.overlap),
            (0.1, self.nocomma),
            (0.08, self.bare),
            (0.07, self.abbreviated),
            (0.07, self.impossible),
            (0.08, self.edge),
        ]
        total = sum(w for w, _ in makers)
        out = []
        while len(out) < n:
            x = r.random() * total
            for w, f in makers:
                x -= w
                if x <= 0:
                    out.append(f())
                    break
        return out


def main():
    pairs = json.load(open(sys.argv[1], encoding="utf-8"))
    streets = [s for s in open(sys.argv[2], encoding="utf-8").read().splitlines() if s.strip()]
    if len(sys.argv) > 7:
        streets += [s for s in open(sys.argv[7], encoding="utf-8").read().splitlines() if s.strip()]
    else:
        streets += [s.strip() for s in EXTRA_STREETS.replace("\n", "").split("|") if s.strip()]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 6000
    seed = int(sys.argv[5]) if len(sys.argv) > 5 else 2026
    cases = Gen(pairs, streets, seed).build(n)
    json.dump(cases, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    if len(sys.argv) > 6:
        open(sys.argv[6], "w", encoding="utf-8").write("\n".join(sorted(set(streets))))
    print(len(cases))


if __name__ == "__main__":
    main()
