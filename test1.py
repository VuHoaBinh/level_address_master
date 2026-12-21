import json
import random
import re
import sys
import time
import unicodedata
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from pathlib import Path

EMPTY = ""      # gia tri tra ve khi thieu thanh phan (thay giao noi ""; doi thanh None neu public.json dung null)


# ---------------------------------------------------------------- normalize
@lru_cache(maxsize=None)
def _base(ch):
    if ch in "đĐ":
        return "d"
    d = unicodedata.normalize("NFD", ch)
    return "".join(x for x in d if unicodedata.category(x) != "Mn").lower()


def norm_map(s):
    """Tra ve (s_NFC, chuoi_lien_khong_dau, pos) voi pos[i] = vi tri trong s_NFC cua ky tu i."""
    s = unicodedata.normalize("NFC", s)
    out, pos = [], []
    for i, ch in enumerate(s):
        for b in _base(ch):
            if b.isalnum():
                out.append(b)
                pos.append(i)
    return s, "".join(out), pos


def nk(s):
    return norm_map(s)[1]


# ---------------------------------------------------------------- tien to / alias / viet tat
PROV_NAME_PFX = {"thanhpho", "tp", "tinh", "thudo"}
WARD_NAME_PFX = {"phuong", "xa", "thitran", "dackhu"}
STREET_NAME_PFX = {"duong", "pho"}

PROV_PFX = ("thanhpho", "tinh", "tp", "t")                       # tien to co the dinh truoc ten tinh trong input
WARD_PFX = ("phuong", "dackhu", "thitran", "xa", "p", "x")
WARD_EXPLICIT = ("phuong", "thitran", "dackhu", "xa")
ALIGN_OK = set(WARD_PFX) | set(PROV_PFX)
SUFFIX_JUNK = ("vietnam",)

# Viet tat chu cai dau (hn, dn, hcm, dnai, tpdn...) duoc SINH TU DONG tu ten tinh trong DB (xem gen_abbrevs).
# Day chi la alias KHONG suy ra duoc tu ten (key = ten tinh khong dau, khong tien to). Co the bo trong.
PROV_ALIAS_EXTRA = {
    "hochiminh": ("sg", "saigon", "hcmc"),
    "bariavungtau": ("brvt", "vungtau"),
    "thuathienhue": ("tth",),
}
ABBR_PFX = {"quoclo": "ql", "tinhlo": "tl", "dailo": "dl", "huonglo": "hl"}   # "Quoc lo 4D" -> ql4d


def gen_abbrevs(words):
    """Ten tinh (da bo tien to) -> cac viet tat sinh tu dong. 'Dong Nai' -> {dn, dnai}; 'Ho Chi Minh' -> {hcm, hcminh}."""
    ws = [w for w in (nk(x) for x in words) if w]
    if len(ws) < 2:
        return set()
    ini = "".join(w[0] for w in ws)
    return {ini, ini[:-1] + ws[-1]}                      # chu cai dau; chu cai dau + nguyen tu cuoi (dnai, qninh)


def strip_name_prefix(name, pfxs):
    parts = name.split()
    for n in (2, 1):
        if len(parts) > n and nk("".join(parts[:n])) in pfxs:
            return " ".join(parts[n:])
    return name


def abbr_keys(name):
    """'Quoc lo 4D' -> {'ql4d'}."""
    parts = name.split()
    if len(parts) > 2 and nk("".join(parts[:2])) in ABBR_PFX:
        return {ABBR_PFX[nk("".join(parts[:2]))] + nk("".join(parts[2:]))}
    return set()


def initials(name, min_len=3):
    """'Ly Thuong Kiet' -> 'ltk' (>= 2 tu va >= min_len chu cai)."""
    parts = name.split()
    ini = "".join(nk(p)[:1] for p in parts)
    return ini if len(parts) >= 2 and len(ini) >= min_len else None


def _fz(key, full, stripped):
    """So loi toi da cho khop mo cua 1 key. Key = tien to + ten: ten dai (>=6) -> chi khop chinh xac
    (da co key khong tien to lo viec sua loi); ten ngan -> toi da 1 loi (tranh khop nham qua tien to chung)."""
    if key == full != stripped:
        return 0 if len(stripped) >= 6 else 1
    return 2


# ---------------------------------------------------------------- trie
class RTrie:
    """Trie tren chuoi dao nguoc -> khop hau to cua chuoi nhap."""

    def __init__(self):
        self.root = {}

    def add(self, word, val):
        n = self.root
        for ch in reversed(word):
            n = n.setdefault(ch, {})
        lst = n.setdefault("$", [])
        if val not in lst:
            lst.append(val)

    def suffixes(self, s, end):
        """Moi khop s[i:end] la mot tu trong trie, tu DAI den NGAN: [(do_dai, [val])]."""
        n, out, i = self.root, [], end - 1
        while i >= 0 and s[i] in n:
            n = n[s[i]]
            if "$" in n:
                out.append((end - i, n["$"]))
            i -= 1
        out.reverse()
        return out


# ---------------------------------------------------------------- DP fuzzy
class Fuzzy:
    """Khop mo hau to: edit distance (co hoan vi) <= nguong theo do dai key. Dung som khi vuot nguong."""

    def __init__(self, items, minlen=6):
        self.items = []
        for ck, val, cap in items:
            m = len(ck)
            mx = min(0 if m < minlen else (1 if m <= 9 else 2), cap)   # ten ngan: khong sua (tranh nham Nam/Bac, 1/2)
            if mx:
                rc = ck[::-1]                                   # so sanh chu so tren chuoi dao nguoc
                self.items.append((rc, mx, val, "".join(c for c in rc if c.isdigit())))

    def search(self, k, end, minj=0):
        """Tra ve (val, do_dai_khop_tren_k, so_loi) hoac None. minj: chi xet key dai >= minj."""
        tail = k[max(0, end - 48):end][::-1]
        best = None
        for rc, mx, val, dg in self.items:
            if len(rc) < minj:
                continue
            rs = tail[: len(rc) + mx]
            prev = list(range(len(rs) + 1))
            prev2 = None
            dead = False
            for i, a in enumerate(rc, 1):
                cur = [i]
                lo = i
                for j, b in enumerate(rs, 1):
                    v = prev[j - 1] + (a != b)
                    t = prev[j] + 1
                    if t < v:
                        v = t
                    t = cur[j - 1] + 1
                    if t < v:
                        v = t
                    if prev2 is not None and j > 1 and a == rs[j - 2] and rc[i - 2] == b:   # hoan vi 2 ky tu ke nhau
                        t = prev2[j - 2] + 1
                        if t < v:
                            v = t
                    cur.append(v)
                    if v < lo:
                        lo = v
                if lo > mx:                                   # khong con hy vong
                    dead = True
                    break
                prev2, prev = prev, cur
            if dead:
                continue
            d = min(prev)
            if d > mx:
                continue
            j = prev.index(d)
            if dg != "".join(c for c in rs[:j] if c.isdigit()):   # khong sua chu so
                continue
            if best is None or (-(j - 2 * d), d) < (-(best[2] - 2 * best[0]), best[0]):   # uu tien khop dai, it loi
                best = (d, val, j)
        return (best[1], best[2], best[0]) if best else None


class Index:
    """Mot tap key -> val, co trie (khop chinh xac) va fuzzy (khop gan dung)."""

    def __init__(self, min_fuzzy=6):
        self.trie = RTrie()
        self._items = []
        self.fuzzy = None
        self.min_fuzzy = min_fuzzy                             # key ngan hon: khong sua loi

    def add(self, key, val, fuzzy=2):
        """fuzzy: 0/False = chi khop chinh xac; so nguyen = so loi toi da cho khop mo."""
        if key:
            self.trie.add(key, val)
            if fuzzy:
                self._items.append((key, val, int(fuzzy)))

    def done(self):
        self.fuzzy = Fuzzy(self._items, self.min_fuzzy) if self._items else None
        self._items = []
        return self


def _near_prefix(w):
    """w (khong dau) la tien to ward bi go sai (<=2 loi)? Dung de nhan ra 'phuono', 'pưhờng'..."""
    for p in ("phuong", "thitran", "dackhu"):
        if abs(len(w) - len(p)) > 2:
            continue
        prev = list(range(len(p) + 1))
        for i, a in enumerate(w, 1):
            cur = [i]
            for j, b in enumerate(p, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a != b)))
            prev = cur
        if prev[-1] <= (1 if len(p) <= 6 else 2) + (1 if sorted(w) == sorted(p) else 0):
            return True
    return False


class Restorer:
    """Khoi phuc dau + sua loi 1 ky tu theo TUNG AM TIET, tu vung hoc tu cac ten trong DB (street/ward/tinh).
    Chi dung cho street/ward lay tu chuoi input (chua co trong DB)."""

    def __init__(self, names):
        cnt = {}
        for name in names:
            for tok in name.split():
                f = tok.lower()
                b = nk(f)
                if b and b.isalpha() and tok.isalpha():
                    cnt.setdefault(b, Counter())[f] += 1
        self.best = {b: c.most_common(1)[0][0] for b, c in cnt.items()}
        self.freq = {b: sum(c.values()) for b, c in cnt.items()}
        self.sym = {}
        for b in self.best:
            for v in self._dels(b):
                self.sym.setdefault(v, set()).add(b)

    @staticmethod
    def _dels(w):
        out = {w}
        if len(w) > 3:
            out |= {w[:i] + w[i + 1:] for i in range(len(w))}
        return out

    @staticmethod
    def _ed1(a, b):
        if a == b:
            return True
        if abs(len(a) - len(b)) > 1:
            return False
        if len(a) == len(b):
            d = [i for i in range(len(a)) if a[i] != b[i]]
            return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
        if len(a) > len(b):
            a, b = b, a
        return any(b[:i] + b[i + 1:] == a for i in range(len(b)))

    def fix(self, b):
        if b in self.best:
            return self.best[b]
        if len(b) < 4:
            return None
        cands = set()
        for v in self._dels(b):
            cands |= self.sym.get(v, set())
        good = [c for c in cands if self._ed1(b, c)]
        return self.best[max(good, key=self.freq.get)] if good else None

    def restore(self, text):
        out = []
        for tok in text.split():
            if tok.isalpha() and tok.lower() == nk(tok):          # am tiet khong dau: khoi phuc dau / sua loi
                f = self.fix(nk(tok))
                tok = f.capitalize() if f else tok
            out.append(tok)
        return " ".join(out)


# ---------------------------------------------------------------- street cleaning (du phong khi khong co street DB)
ALLEY = re.compile(r"^(?:hẻm|ngõ|ngách|kiệt|hem|ngo|ngach|kiet)\s+\d[\w/]*\s*", re.I)
HOUSE = re.compile(r"^(?:(?:số|so|sn)\s*\.?\s*)?\d+[A-Za-z]?(?:/\d+[A-Za-z]?)*\s+(?!(?:tháng|thang)\b)", re.I)   # khong cat "3 Thang 2"
ROAD = re.compile(r"^(?:đường|phố|duong|pho)\s+", re.I)


def clean_street(s):
    s = " ".join(s.split()).strip(" ,.-")
    for _ in range(3):
        n = HOUSE.sub("", ALLEY.sub("", s, 1), 1)
        if n == s:
            break
        s = n
    s = ROAD.sub("", s, 1).strip(" ,.-")
    return s[:1].upper() + s[1:]


def pick_street(raw):
    """raw co the chua dau phay (vd 'So 5, Ngo 20, Duong X'): lay doan cuoi co chu."""
    for seg in reversed([x for x in raw.split(",") if x.strip()]):
        c = clean_street(seg)
        if re.search(r"[^\W\d_]|\d", c):
            return c
    return None


JUNK_SEG = re.compile(r"^(?:việt\s*nam|viet\s*nam|quận|quan|huyện|huyen|thị xã|thi xa|tx\b|q\.?\s*\d|khu phố|khu pho|kp\b|tổ|to\s*\d|ấp|thôn|xóm)", re.I)
WARD_PREFIX_RE = re.compile(r"^(?:(phường|xã|thị trấn|đặc khu)\s+|(p|x|tt)\.\s*|(?=[PX][A-ZÀ-Ỹ])([PX]))", re.I)
WARD_CANON = {"p": "Phường", "x": "Xã", "t": "Thị trấn", "đ": "Đặc khu"}


def tidy_case(name):
    """Toan chu thuong / toan chu hoa -> Viet Hoa Moi Tu (dap an la Title Case)."""
    return name.title() if name and (name.islower() or name.isupper()) else name


def clean_ward(seg, restore=None):
    """Doan chu ward (ngoai DB) -> 'Phuong X' / 'Xa X' (mac dinh Phuong neu khong co tien to)."""
    seg = " ".join(seg.split()).strip(" ,.-")
    m = WARD_PREFIX_RE.match(seg)
    pfx, name = None, seg
    if m:
        w = (m.group(1) or m.group(2) or m.group(3)).lower()
        pfx, name = WARD_CANON.get(w[0], "Phường"), seg[m.end():].strip(" .")
    name = tidy_case(name)
    if restore:
        name = restore(name)
    if not name or not re.search(r"\w", name):
        return None
    return f"{pfx or 'Phường'} {name}"


# ---------------------------------------------------------------- database
def normalize_db(obj):
    """-> {province: {ward: [street, ...]}}"""
    db = {}

    def add(p, w=None, st=None):
        ws = db.setdefault(p, {})
        if w or st:
            # street khong co ward (dong public bi mat ward): gom vao ward "" de van khop duoc street
            sl = ws.setdefault(w or "", [])
            if st and st not in sl:
                sl.append(st)

    if isinstance(obj, dict):
        for p, v in obj.items():
            add(p)
            if isinstance(v, dict):
                for w, sts in v.items():
                    add(p, w)
                    for st in sts or []:
                        add(p, w, st)
            else:
                for w in v:
                    add(p, w)
    else:
        for r in obj:
            r = r.get("result", r)
            r = {str(k).lower(): v for k, v in r.items()}
            if r.get("province"):
                add(r["province"], r.get("ward"), r.get("street"))
    return db


def merge_db(a, b):
    for p, ws in b.items():
        da = a.setdefault(p, {})
        for w, sts in ws.items():
            sl = da.setdefault(w, [])
            sl.extend(x for x in sts if x not in sl)
    return a


def names_to_db(lines):
    """Danh sach ten (moi dong 1 ten, khong biet cha) -> tinh / ward / street dua vao tien to."""
    db = {}
    for ln in lines:
        name = ln.strip()
        if not name:
            continue
        head = nk(name.split()[0]) if name.split() else ""
        head2 = nk("".join(name.split()[:2]))
        if head in PROV_NAME_PFX or head2 in PROV_NAME_PFX:
            db.setdefault(name, {})
        elif head in WARD_NAME_PFX or head2 in WARD_NAME_PFX:
            db.setdefault("", {}).setdefault(name, [])          # ward chua biet tinh: tinh ""
        else:
            db.setdefault("", {}).setdefault("", []).append(name)   # street chua biet ward/tinh
    return db


def load_db(*paths):
    """Gop nhieu nguon: .json (xem normalize_db) hoac .txt (moi dong 1 ten tinh/ward/street)."""
    db = {}
    for path in paths:
        path = Path(path)
        if path.suffix.lower() == ".txt":
            part = names_to_db(path.read_text(encoding="utf-8").splitlines())
        else:
            with open(path, encoding="utf-8") as f:
                part = normalize_db(json.load(f))
        merge_db(db, part)
    return db


# ---------------------------------------------------------------- parser
class AddressParser:
    def __init__(self, db, infer_missing=False, street_fallback=True, ward_fallback=True):
        """
        db: xem normalize_db.
        infer_missing: False (mac dinh) -> thanh phan KHONG co trong text thi tra EMPTY.
                       True -> suy ra ward tu street (neu street chi thuoc 1 ward) va province tu ward (neu ward duy nhat).
                       Kiem tra public: neu dia chi thieu ward/province ma dap an van co -> bat.
        """
        db = normalize_db(db)
        self.infer_missing = infer_missing
        self.street_fallback = street_fallback              # street/ward chua co trong DB: lay tu chinh chuoi input
        self.ward_fallback = ward_fallback
        self.has_streets = any(sts for ws in db.values() for sts in ws.values())

        self.prov = Index(min_fuzzy=5)                         # ten tinh ngan (Ha Noi, Ca Mau) van cho sua 1 loi
        self.ward, self.street, self.pstreet = {}, {}, {}
        self.gward = Index()                                   # ward toan quoc (co fuzzy)
        self.gstreet = RTrie()                                 # street toan quoc (chi khop chinh xac)
        self.ptype = {}                                        # loai: "city" (Thanh pho) / "prov" (Tinh) / None
        self.restorer = Restorer(n for p, ws in db.items() for n in
                                 [strip_name_prefix(p, PROV_NAME_PFX)]
                                 + [strip_name_prefix(w, WARD_NAME_PFX) for w in ws]
                                 + [st for sts in ws.values() for st in sts])

        for p, ws in db.items():
            np_ = nk(p)
            self.ptype[p] = "city" if np_.startswith(("thanhpho", "tp")) else "prov" if np_.startswith("tinh") else None
            base = strip_name_prefix(p, PROV_NAME_PFX)
            nb = nk(base)
            for key in {np_, nb}:
                self.prov.add(key, p, _fz(key, np_, nb))       # ten day du: cho phep sua loi
            abbr = gen_abbrevs(base.split()) | set(PROV_ALIAS_EXTRA.get(nb, ()))
            for a_ in abbr:                                    # viet tat: chi khop chinh xac, CHO PHEP trung (dn -> Da Nang/Dong Nai)
                self.prov.add(a_, p, 0)
                self.prov.add("tp" + a_, p, 0)

            widx, psidx = Index(), Index()
            wini = Counter(initials(strip_name_prefix(w, WARD_NAME_PFX)) for w in ws)
            for w, sts in ws.items():
                bw = strip_name_prefix(w, WARD_NAME_PFX)
                bk = nk(bw)
                wk = {nk(w), "p" + bk if bk.isdigit() else bk}     # ward chi la so: "Phuong 1" -> p1, khong dung key "1"
                wi = initials(bw)
                if wi and wini[wi] == 1:
                    wk.add(wi)
                for key in wk:
                    if key:
                        fz = _fz(key, nk(w), bk)
                        widx.add(key, w, fz)
                        self.gward.add(key, (p, w), fz)
                if sts:
                    sidx = Index()
                    sini = Counter(initials(strip_name_prefix(x, STREET_NAME_PFX)) for x in sts)
                    for st in sts:
                        bs = strip_name_prefix(st, STREET_NAME_PFX)
                        sk = {nk(st), nk(bs)} | abbr_keys(bs)
                        si = initials(bs)
                        if si and sini[si] == 1:
                            sk.add(si)
                        for key in sk:
                            fz = _fz(key, nk(st), nk(bs))
                            sidx.add(key, st, fz)
                            psidx.add(key, (w, st), fz)
                            if key:
                                self.gstreet.add(key, st)
                    self.street[(p, w)] = sidx.done()
            self.ward[p] = widx.done()
            if psidx._items:
                self.pstreet[p] = psidx.done()
        self.prov.done()
        self.gward.done()

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _boundary(s, pos, st):
        """Key bat dau o dau tu (ky tu lien truoc khong phai chu/so)."""
        if st <= 0:
            return True
        p = pos[st]
        return p == 0 or not s[p - 1].isalnum()

    @staticmethod
    def _end_ok(s, pos, e):
        p = pos[e - 1] + 1
        return p >= len(s) or not s[p].isalnum()

    @staticmethod
    def _aligned(s, pos, st, e):
        """Khop chiem tron mot doan giua 2 dau phay (cho phep tien to o ben trai)."""
        a, b = pos[st], pos[e - 1] + 1
        lc = s.rfind(",", 0, a)
        rc = s.find(",", b)
        rc = len(s) if rc == -1 else rc
        left, right = nk(s[lc + 1: a]), nk(s[b:rc])
        return not right and (not left or left in ALIGN_OK)

    def _match(self, idx, k, s, pos, end, minj=0):
        """Tim khop hau to cua k[:end] trong idx. Tra ve ([val], vi_tri_bat_dau) hoac None.
        Khop mo DAI HON (nhieu ky tu khop hon, tru 2 diem moi loi) thang khop chinh xac ngan:
        'Linh Nguyne Dang Hung' phai ra street dai, khong phai duoi 'Dang Hung'."""
        if end <= 0:
            return None
        ex = None
        for L, vals in idx.trie.suffixes(k, end):
            if L > 4 or self._boundary(s, pos, end - L):      # key ngan phai bat dau o ranh gioi tu
                ex = (vals, end - L, L)
                break
        if idx.fuzzy:
            f = idx.fuzzy.search(k, end, minj)
            if f and (ex is None or f[1] - 2 * f[2] > ex[2]):
                return [f[0]], end - f[1]
        return (ex[0], ex[1]) if ex else None

    def _scan(self, trie, k, s, pos, used, strict):
        """Khop CHINH XAC dai nhat o bat ky dau trong k, khong chong len cac doan da dung.
        strict: khop ngan (<7 ky tu) phai chiem tron mot doan phay. Tra ve ([val], st, en) hoac None."""
        best = None
        for e in range(len(k), 0, -1):
            for L, vals in trie.suffixes(k, e):
                st = e - L
                if any(st < b and a < e for a, b in used):
                    continue
                if L <= 4 and not (self._boundary(s, pos, st) and self._end_ok(s, pos, e)):
                    continue
                if strict and L < 7 and not self._aligned(s, pos, st, e):
                    continue
                if best is None or L > best[0]:
                    best = (L, vals, st, e)
                break
        return (best[1], best[2], best[3]) if best else None

    # cat tien to ngay truoc ten; tra ve vi tri bat dau tien to hoac name_start
    @staticmethod
    def _strip_prefix(s, k, pos, name_start, pfxs):
        if name_start <= 0 or name_start >= len(pos):
            return name_start
        for p in pfxs:
            st = name_start - len(p)
            if st < 0 or k[st:name_start] != p:
                continue
            o0 = pos[st]
            if o0 > 0 and s[o0 - 1].isalpha():                   # tien to phai bat dau o ranh gioi tu
                continue
            if "," in s[pos[name_start - 1] + 1: pos[name_start]]:   # khong vuot qua dau phay
                continue
            if len(p) == 1 and not (s[o0].isupper() or (o0 + 1 < len(s) and s[o0 + 1] in ". ")):
                continue                                         # tien to 1 chu cai: viet hoa, hoac la tu roi ("p. x")
            return st
        return name_start

    @staticmethod
    def _prev_token(s, pos, name_start):
        """Vi tri k cua tu ngay truoc name_start (cung doan, khong qua dau phay); khong co -> name_start."""
        if name_start <= 0 or name_start >= len(pos):
            return name_start
        i = pos[name_start] - 1
        while i >= 0 and s[i] in " .":
            i -= 1
        if i < 0 or not s[i].isalnum():
            return name_start
        j = i
        while j >= 0 and s[j].isalnum():
            j -= 1
        return bisect_left(pos, j + 1)

    def _street(self, province, ward, k, s, pos, end, pairs=None):
        """Khop street theo DB. Tra ve (street_chuan | None, ward_suy_ra | None, vi_tri_bat_dau | None).
        pairs: cac cap (province, ward) co ten ward da tim (khi chua biet province)."""
        if not self.has_streets or end <= 0:
            return None, None, None
        if not province:
            best = None
            for pw in pairs or ():                               # thu street cua cac ward trung ten
                idx = self.street.get(pw)
                m = self._match(idx, k, s, pos, end) if idx else None
                if m and (best is None or m[1] < best[1]):
                    best = (m[0][0], m[1])
            if best:
                return best[0], None, best[1]
            for L, vals in self.gstreet.suffixes(k, end):        # cuoi cung: khop chinh xac toan quoc
                if L > 4 or self._boundary(s, pos, end - L):
                    return vals[0], None, end - L
            return None, None, None
        if ward:
            idx = self.street.get((province, ward))
            if idx:
                m = self._match(idx, k, s, pos, end)
                if m:
                    return m[0][0], None, m[1]
        idx = self.pstreet.get(province)                         # khong thay trong ward -> thu ca province
        if idx:
            m = self._match(idx, k, s, pos, end, minj=8)          # fuzzy tren ca province: chi key dai (tranh nham)
            if m:
                vals, st = m
                if ward:
                    for w, name in vals:
                        if w == ward:
                            return name, None, st
                    return vals[0][1], None, st
                inferred = vals[0][0] if len({w for w, _ in vals}) == 1 else None
                return vals[0][1], inferred, st
        return None, None, None

    def _fill(self, s, k, pos, used, province, ward, street, pairs=None, sspan=None):
        """Duong QUET: dien cac thanh phan con thieu, khong phu thuoc thu tu. Tra ve them doan cua street."""
        if not province:
            m = self._scan(self.prov.trie, k, s, pos, used, True)
            if m:
                province = m[0][0]
                used.append((m[1], m[2]))
        if not ward:
            m = self._scan(self.ward[province].trie if province else self.gward.trie, k, s, pos, used, True)
            if m:
                v = m[0][0]
                if province:
                    ward = v
                else:
                    ward, pairs = v[1], m[0]
                    if self.infer_missing and len({p for p, _ in m[0]}) == 1:
                        province = v[0]
                used.append((m[1], m[2]))
        if not street and self.has_streets:
            tries = []
            if province and ward and (province, ward) in self.street:
                tries.append(self.street[(province, ward)].trie)
            if province and province in self.pstreet:
                tries.append(self.pstreet[province].trie)
            if not province:
                tries.extend(self.street[pw].trie for pw in pairs or () if pw in self.street)
                tries.append(self.gstreet)
            for t in tries:
                m = self._scan(t, k, s, pos, used, False)
                if m:
                    v = m[0][0]
                    street = v[1] if isinstance(v, tuple) else v
                    sspan = (m[1], m[2])
                    break
        return province, ward, street, sspan

    def _leftover(self, s, pos, used, street_span):
        """Phan chu CON LAI sau khi bo cac doan da khop (province/ward), tach theo dau phay.
        Doan chua street da khop duoc danh dau va loai ra (so nha khong phai la ward).
        Tra ve (street, ward) suy tu cau truc: duong, phuong, tinh."""
        street_found = street_span is not None
        chars = list(s)
        for a, b in used:
            if 0 <= a < b <= len(pos):
                for i in range(pos[a], pos[b - 1] + 1):
                    chars[i] = ","
        if street_found:
            a, b = street_span
            if 0 <= a < b <= len(pos):
                for i in range(pos[a], pos[b - 1] + 1):
                    chars[i] = "§"
        segs = [x.strip(" .-") for x in "".join(chars).split(",")]
        segs = [x for x in segs if re.search(r"\w", x) and not JUNK_SEG.match(x) and "§" not in x]
        if not segs:
            return None, None
        rs = self.restorer.restore
        if street_found:                                         # street da khop: doan cuoi con lai co the la ward la
            return None, clean_ward(segs[-1], rs)
        if len(segs) >= 2:                                       # doan cuoi la ward (ngoai DB), cac doan truoc la street
            street = pick_street(",".join(segs[:-1]))
            return (rs(tidy_case(street)) if street else None), clean_ward(segs[-1], rs)
        street = pick_street(segs[0])
        return (rs(tidy_case(street)) if street else None), None

    # ------------------------------------------------------------ parse
    def parse(self, addr):
        if addr is None:
            addr = ""
        out, cands, hint = self._parse(addr)
        if len(cands) > 1:                                       # viet tat nhap nhang (TPDN, QN, LC...): chon theo ward/street/loai
            def score(ic):
                i, c = ic
                o = self._parse(addr, force=c)[0]
                sc = 2 * (o["ward"] is not None)
                if self.has_streets:
                    sc += o["street"] is not None
                if hint and self.ptype.get(c) == hint:
                    sc += 0.5
                return (sc, -i)
            _, c = max(enumerate(cands), key=score)
            out = self._parse(addr, force=c)[0]
        return {f: (EMPTY if v is None else v) for f, v in out.items()}

    def _parse(self, addr, force=None):
        s, k, pos = norm_map(addr)
        end = len(k)
        for j in SUFFIX_JUNK:
            if k.endswith(j):
                end -= len(j)
        out = {"street": None, "ward": None, "province": None}
        if end <= 0:
            return out, [], None
        used = []                                                # cac doan k da gan cho province/ward/street

        # ---- province (duong nhanh: o cuoi chuoi)
        province, cands, hint, pstart = None, [], None, None
        m = self._match(self.prov, k, s, pos, end)
        if m:
            cands = list(m[0])
            province = force if force in cands else cands[0]
            pstart, raw_end = m[1], end
            end = self._strip_prefix(s, k, pos, pstart, PROV_PFX)
            used.append((end, raw_end))
            pre = k[end:pstart]
            if pre in ("tp", "thanhpho", "thudo") or k[pstart:raw_end].startswith(("tp", "thanhpho")):
                hint = "city"
            elif pre in ("tinh", "t"):
                hint = "prov"

        # ---- ward
        ward, wstart, wend, pairs = None, end, end, None
        if province:
            # thu lan luot: sat province, roi bo qua toi da 2 tu (tien to tinh/TP bi go sai: "Thanh thuo", "Tin")
            e = end
            for i in range(3):
                m = self._match(self.ward[province], k, s, pos, e)
                if m and "," not in s[pos[m[1]]: pos[e - 1]]:
                    ward, wstart, wend, end = m[0][0], m[1], e, e
                    break
                if i == 0 and end != pstart:                     # da cat duoc tien to dung -> khong bo qua them
                    break
                e2 = self._prev_token(s, pos, e)
                if e2 == e:
                    break
                e = e2
        else:                                                    # khong thay province: khop ward toan quoc
            m = self._match(self.gward, k, s, pos, end)
            if m:
                ward, wstart, wend, pairs = m[0][0][1], m[1], end, m[0]
                if self.infer_missing and len({p for p, _ in m[0]}) == 1:
                    province = m[0][0][0]

        cut_k = end
        if ward:
            cut_k = self._strip_prefix(s, k, pos, wstart, WARD_PFX)
            explicit = (cut_k < wstart or k.startswith(WARD_EXPLICIT, wstart)
                        or (k[wstart] == "p" and k[wstart + 1: wend].isdigit()))
            if not explicit:
                a = pos[cut_k] if cut_k < len(pos) else len(s)
                lc = s.rfind(",", 0, a)
                left = s[lc + 1: a].strip(" .")
                if left:
                    e2 = self._prev_token(s, pos, cut_k)
                    if _near_prefix(nk(left)):                   # chi con moi tien to ward go sai ("phuono") -> bo luon
                        cut_k = bisect_left(pos, lc + 1)
                    elif e2 != cut_k and _near_prefix(k[e2:cut_k]):
                        cut_k = e2                               # tien to go sai dinh sau ten duong, khong co dau phay
                    elif lc != -1 or wend - wstart < 7:          # khop "nuot" duoi ten duong -> khong tin
                        ward, cut_k = None, end
            if ward:
                used.append((cut_k, wend))

        # ---- street
        street, sst, send = None, None, end
        if ward:
            street, _, sst = self._street(province, ward, k, s, pos, cut_k, pairs)
            send = cut_k
        else:
            ends = [end]
            if province and end == pstart:                       # tien to tinh khong cat duoc (go sai: "Tini") -> bo qua toi da 2 tu
                for _ in range(2):
                    e2 = self._prev_token(s, pos, ends[-1])
                    if e2 == ends[-1]:
                        break
                    ends.append(e2)
            for e in ends:
                street, inferred, sst = self._street(province, None, k, s, pos, e)   # ward bi thieu hoan toan
                if street:
                    send = e
                    if self.infer_missing:
                        ward = inferred
                    break
            if not street:                                       # co the con mot doan la (ngoai DB) truoc province
                cut = pos[end] if end < len(pos) else len(s)
                lastc = s.rfind(",", 0, cut)
                if lastc != -1:
                    send = bisect_left(pos, lastc)
                    street, _, sst = self._street(province, None, k, s, pos, send)
        sspan = (sst, send) if street else None

        # ---- duong QUET cho thanh phan con thieu (thu tu dao, them quan/huyen, khu pho...)
        if not (province and ward and street):
            province, ward, street, sspan = self._fill(s, k, pos, used + ([sspan] if sspan else []), province, ward,
                                                       street, pairs, sspan)

        # ---- du phong: street/ward CHUA CO trong DB -> lay tu chinh chuoi input
        if (street is None and self.street_fallback) or (ward is None and self.ward_fallback):
            f_street, f_ward = self._leftover(s, pos, used, sspan if street is not None else None)
            if street is None and self.street_fallback:
                street = f_street
            if ward is None and self.ward_fallback:
                ward = f_ward

        out.update(street=street, ward=ward, province=province)
        return out, cands, hint


# ---------------------------------------------------------------- du lieu nhieu tu db (de tu kiem tra)
def synth_tests(db, n=2000, seed=0):
    db = normalize_db(db)
    rnd = random.Random(seed)
    triples = [(p, w, st) for p, ws in db.items() for w, sts in ws.items() for st in sts]
    if not triples:
        return []

    def typo(x):
        if len(x) < 8:
            return x
        i = rnd.randrange(1, len(x) - 1)
        op = rnd.random()
        if op < 0.33:
            return x[:i] + x[i + 1:]
        if op < 0.66:
            return x[:i] + x[i + 1] + x[i] + x[i + 2:]
        return x[:i] + rnd.choice("abcdeghilmnoprstu") + x[i + 1:]

    out = []
    for _ in range(n):
        p, w, st = rnd.choice(triples)
        st_t, w_t, p_t = st, w, p
        if rnd.random() < 0.25:
            st_t = typo(st_t)
        if rnd.random() < 0.20:
            w_t = typo(w_t)
        if rnd.random() < 0.20:
            p_t = typo(p_t)
        if rnd.random() < 0.25:
            p_t = re.sub(r"^Thành phố ", "TP. ", p_t)
        if rnd.random() < 0.25:
            p_t = re.sub(r"^(?:Thành phố|Tỉnh) ", "", p_t)
        if rnd.random() < 0.25:
            w_t = re.sub(r"^Phường ", "P. ", w_t)
        house = rnd.choice(["", str(rnd.randint(1, 300)), f"{rnd.randint(1, 300)}/{rnd.randint(1, 50)}",
                            f"Hẻm {rnd.randint(1, 30)}/{rnd.randint(1, 20)} {rnd.randint(1, 99)}"])
        parts = {"street": (house + " " + st_t).strip(), "ward": w_t, "province": p_t}
        exp = {"street": st, "ward": w, "province": p}
        if rnd.random() < 0.25:                                   # mat mot thanh phan -> dap an rong
            d = rnd.choice(["street", "ward", "ward", "province", "province"])
            parts.pop(d)
            exp[d] = EMPTY
        seq = list(parts.values())
        if rnd.random() < 0.12:                                   # thu tu ngau nhien
            rnd.shuffle(seq)
        if rnd.random() < 0.08:                                   # them quan/huyen cu, khu pho
            seq.insert(max(len(seq) - 1, 0), rnd.choice(["Quận 1", "Khu phố 3"]))
        if rnd.random() < 0.10:
            seq.append("Việt Nam")
        addr = (" " if rnd.random() < 0.15 else ", ").join(seq)
        if rnd.random() < 0.3:
            addr = "".join(_base(c) for c in addr)                # bo dau + viet thuong
        out.append({"address": addr, "result": exp})
    return out


# ---------------------------------------------------------------- CLI / eval
def evaluate(parser, data, show=15):
    ok = {"street": 0, "ward": 0, "province": 0}
    full = tmax = tsum = 0
    bad = []
    kinds = Counter()
    for d in data:
        t = time.perf_counter()
        out = parser.parse(d["address"])
        dt = time.perf_counter() - t
        tmax, tsum = max(tmax, dt), tsum + dt
        good = True
        for f in ok:
            exp = d["result"][f]
            exp = EMPTY if exp in (None, "") else exp          # public co the dung null hoac ""
            if out[f] == exp:
                ok[f] += 1
            else:
                good = False
                kinds[(f, "thua" if exp == EMPTY else "thieu" if out[f] == EMPTY else "sai")] += 1
        full += good
        if not good:
            bad.append((d["address"], out, d["result"]))
    n = len(data)
    print({f: round(v / n, 4) for f, v in ok.items()}, "exact:", round(full / n, 4))
    print(f"max={tmax * 1000:.3f} ms  avg={tsum / n * 1000:.3f} ms  (n={n})")
    print("loi (truong, loai): thua = dap an rong nhung code dien; thieu = code bo trong; sai = khop nham")
    print(" ", dict(kinds.most_common()))
    for b in bad[:show]:
        print("X", b[0], "\n   got:", b[1], "\n   exp:", b[2])


def holdout(rows, ratio=0.5, seed=0):
    """Chia public: DB hoc tu phan train (chi dung dap an), cham tren phan test -> uoc luong sat private."""
    rows = list(rows)
    random.Random(seed).shuffle(rows)
    cut = int(len(rows) * ratio)
    return rows[:cut], rows[cut:]


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def interactive(parser):
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    while True:
        try:
            address = input("Nhập địa chỉ (Enter để thoát): ").strip()
        except EOFError:
            break
        if not address:
            break
        print(json.dumps(parser.parse(address), ensure_ascii=False))


def _opts(argv):
    """Tach co: --infer, --no-fallback, --holdout R, --seed N, --extra f1 f2 ..., --no-extra, --synth N."""
    o = {"infer": False, "fallback": True, "holdout": None, "seed": 0, "extra": [], "auto_extra": True, "synth": None}
    pos, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--infer":
            o["infer"] = True
        elif a == "--no-fallback":
            o["fallback"] = False
        elif a == "--no-extra":
            o["auto_extra"] = False
        elif a == "--holdout":
            i += 1
            o["holdout"] = float(argv[i])
        elif a == "--seed":
            i += 1
            o["seed"] = int(argv[i])
        elif a == "--synth":
            i += 1
            o["synth"] = int(argv[i]) if i < len(argv) and argv[i].isdigit() else 2000
        elif a == "--extra":
            while i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                i += 1
                o["extra"].append(argv[i])
        else:
            pos.append(a)
        i += 1
    return o, pos


def _extras(o):
    """File bo sung: --extra ... va moi file .json/.txt trong thu muc data/ canh script."""
    files = list(o["extra"])
    d = Path(__file__).resolve().with_name("data")
    if o["auto_extra"] and d.is_dir():
        files += [str(f) for f in sorted(d.iterdir()) if f.suffix.lower() in (".json", ".txt")]
    return files


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    o, a = _opts(sys.argv[1:])
    mk = lambda db: AddressParser(db, infer_missing=o["infer"], street_fallback=o["fallback"], ward_fallback=o["fallback"])
    extra = _extras(o)
    if a and a[0] == "--interactive" or "--interactive" in sys.argv:
        a = [x for x in a if x != "--interactive"]
        interactive(mk(load_db(*(a[:1] + extra))))
    else:
        if not a:
            a = [str(Path(__file__).resolve().with_name("test_cases.json"))]
        if len(a) == 1 and not o["synth"]:                        # chi co public (khong co DB chinh thuc)
            data = _read(a[0])
            if o["holdout"]:                                      # DB hoc tu phan train, cham phan test -> sat private
                train, test = holdout(data, o["holdout"], o["seed"])
                db = merge_db(normalize_db(train), load_db(*extra) if extra else {})
                print(f"HOLDOUT: hoc DB tu {len(train)} dong, cham tren {len(test)} dong chua thay.")
                evaluate(mk(db), test)
            else:
                print("CANH BAO: db dung tu dap an cua public -> diem khong phan anh private. Dung --holdout 0.5.")
                db = merge_db(normalize_db(data), load_db(*extra) if extra else {})
                evaluate(mk(db), data)
        elif o["synth"]:
            db = load_db(*(a[:1] + extra))
            evaluate(mk(db), synth_tests(db, o["synth"]))
        elif a[1].lower().endswith(".json"):
            evaluate(mk(load_db(*([a[0]] + extra))), _read(a[1]))
        else:
            print(json.dumps(mk(load_db(*([a[0]] + extra))).parse(a[1]), ensure_ascii=False))