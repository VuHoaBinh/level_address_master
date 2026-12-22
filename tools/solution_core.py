import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache


class Solution:
    """Vietnamese address segmentation (street / ward / province).

    The only database is the three lists given to __init__: every answer is a
    name from those lists, or "" when nothing fits.

    Pipeline: normalise text -> tokens with break strength -> markers and
    house-number context -> dictionary candidates (accent-aware, typo-tolerant
    trie walk, joined words, initials, aliases) and unknown street spans ->
    dynamic programming that assigns at most one span per field.
    """

    FIELDS = ("street", "ward", "province")
    STREET, WARD, PROVINCE = 0, 1, 2

    # --- scoring constants --------------------------------------------------
    Q_EXACT = 1.0
    Q_NO_MARKS = 0.85
    Q_CONFLICT = 0.35
    Q_TYPO = 0.45
    Q_TYPO_SHORT = 0.3
    MARK_BONUS = 2.0
    MARK_MISMATCH = -3.0
    SEG_BONUS = 1.0
    HOUSE_BONUS = 1.0
    EDIT_PENALTY = 0.25
    ORDER_BONUS = 0.6
    Q_INITIALS = 0.55
    NEAR_MIN = 0.6       # least likeness for the nearest-name fallback
    NEAR_REAL_WORDS = 1.9
    SKIP_WORD = -0.35
    SKIP_NUMBER = -0.1
    FREE_WORD = 0.3
    STREET_EDIT_PENALTY = 0.5
    PROVINCE_PRIOR = 0.15
    INSIDE_PENALTY = -0.5
    MAX_TOKENS = 80

    TONES = {"\u0300": 1, "\u0301": 2, "\u0303": 3, "\u0309": 4, "\u0323": 5}

    # (phrase, kind, ascii_ok) ; kind: 0/1/2 field marker, "noise", "house",
    # "country"; ascii_ok: also accept the unaccented spelling
    MARKERS = (
        ("đường", 0, True), ("phố", 0, True), ("đ", 0, True), ("d", 0, True),
        ("ph", "sw", True),
        ("đg", 0, True), ("dg", 0, True), ("đường phố", 0, True),
        ("phường", 1, True), ("xã", 1, True), ("đặc khu", 1, True),
        ("thị trấn", 1, True), ("p", 1, True), ("x", 1, True), ("tt", 1, True),
        ("đk", 1, True), ("dk", 1, True), ("f", 1, False),
        ("tỉnh", 2, True), ("thành phố", 2, True), ("tp", 2, True),
        ("t", 2, True), ("t p", 2, True), ("thủ đô", 2, True), ("tx", "noise", True),
        ("quận", "noise", True), ("huyện", "noise", True), ("q", "noise", True),
        ("h", "noise", True), ("thị xã", "noise", True), ("khu phố", "noise", True),
        ("kp", "noise", True), ("tổ", "noise", False), ("tổ dân phố", "noise", True),
        ("tdp", "noise", True), ("ấp", "noise", False), ("thôn", "noise", False),
        ("bản", "noise", False), ("xóm", "noise", False), ("khu", "noise", False),
        ("cụm", "noise", False), ("đội", "noise", False), ("khóm", "noise", False),
        ("buôn", "noise", False), ("làng", "noise", False), ("khu vực", "noise", True),
        ("kv", "noise", True), ("tiểu khu", "noise", True), ("khu dân cư", "noise", False),
        ("số nhà", "house", True), ("sn", "house", True), ("hẻm", "house", True),
        ("ngõ", "house", True), ("ngách", "house", True), ("kiệt", "house", True),
        ("k", "house", True), ("lô", "house", True), ("căn hộ", "house", True),
        ("căn", "house", False), ("tòa", "house", True), ("tầng", "house", True),
        ("phòng", "house", False), ("block", "house", True), ("số", "house", True),
        ("nhà", "house", False), ("hxh", "house", True),
        ("việt nam", "country", True), ("vietnam", "country", True),
        ("vn", "country", True), ("mã bưu chính", "country", True),
        ("bưu chính", "country", True), ("zip", "country", True),
    )
    # noise markers that need a number after them when typed without accents
    NUMBER_ONLY_ASCII = {"to", "ap", "thon", "ban", "xom", "khu", "cum", "doi",
                         "khom", "buon", "lang", "can", "phong", "nha"}
    PROVINCE_ALIASES = {
        "hcm": "Hồ Chí Minh", "tphcm": "Hồ Chí Minh", "hcmc": "Hồ Chí Minh",
        "tp hcm": "Hồ Chí Minh", "sg": "Hồ Chí Minh", "sai gon": "Hồ Chí Minh",
        "saigon": "Hồ Chí Minh", "ho chi minh city": "Hồ Chí Minh",
        "thanh pho ho chi minh": "Hồ Chí Minh",
        "ct": "Cần Thơ", "hp": "Hải Phòng", "dn": "Đà Nẵng",
        "hn": "Hà Nội", "hanoi": "Hà Nội", "tphn": "Hà Nội",
        "thua thien hue": "Huế", "tt hue": "Huế", "tthue": "Huế",
        "danang": "Đà Nẵng", "haiphong": "Hải Phòng", "cantho": "Cần Thơ",
        "dak lak": "Đắk Lắk", "daklak": "Đắk Lắk", "dac lac": "Đắk Lắk",
    }
    ROUTE = re.compile(
        r"(?<![^\W\d_])(?:qu[ốôo]c\s*l[ộôo]|ql)\s*[.\-]?\s*(\d+[a-z]?)(?![^\W_])",
        re.IGNORECASE,
    )
    TOKEN = re.compile(
        r"\d+(?:[/\-.]\d+)*[^\W\d_]{0,2}(?![^\W_])"
        r"|[^\W\d_]{1,2}\d+(?:[/\-.]\d+)+[^\W\d_]?(?![^\W_])"
        r"|[^\W_]+(?:['’`][^\W_]+)*"
    )
    HARD_GAP = re.compile(r"[,;|\n\r\t()\[\]{}<>]")
    NOISE_GAP = re.compile(r"[+=!?/\\#*~^&@$%]|\.\.")
    HOUSE_TOKEN = re.compile(r"\d+(?:[/\-.]\d+)*[a-zđ]{0,2}|[a-z]{1,2}\d+(?:[/\-.]\d+)*[a-z]?")

    def __init__(self, list_province, list_ward, list_street, **_):
        self.list_province = list_province
        self.list_ward = list_ward
        self.list_street = list_street
        self._trie = {}
        self._joined = defaultdict(set)
        self._initials = defaultdict(set)
        self._vocab = set()
        self._entry_words = {}
        self._entry_lower = {}
        self._hyphen = {}
        self._abbrev = defaultdict(set)
        self._name_lookup = {}
        self._max_words = 1

        given = (
            [(self.STREET, n) for n in list_street]
            + [(self.WARD, n) for n in list_ward]
            + [(self.PROVINCE, n) for n in list_province]
        )
        for field, name in given:
            name = self._clean_name(name)
            if name:
                self._add(field, name)

        self._aliases = {}
        for alias, province in self.PROVINCE_ALIASES.items():
            label = self._canonical(self.PROVINCE, province)
            if label:
                self._aliases[tuple(alias.split())] = label
        # one-edit (deletion) index over vocabulary syllables
        self._deletes = defaultdict(set)
        for word in self._vocab:
            if len(word) >= 2 and not word.isdigit():
                for key in self._deletion_keys(word):
                    self._deletes[key].add(word)

        self._markers = {}
        self._syllables = set()
        for words in self._entry_words.values():
            self._syllables.update(words)
        self._marker_long = set()
        for phrase, kind, ascii_ok in self.MARKERS:
            words = tuple(phrase.split())
            folded = tuple(self._fold(w) for w in words)
            self._markers.setdefault(folded, []).append((words, kind, ascii_ok))
            self._syllables.update(self._parts(w) for w in words)
            if len(folded[0]) >= 5 and kind in (0, 1, 2):
                self._marker_long.add(folded[0])
        self._marker_max = max(len(k) for k in self._markers)

        # per-field lists for the letter-deletion fallback
        self._by_field = [[], [], []]
        for entry, words in self._entry_words.items():
            folds = tuple(self._fold(w[0]) for w in words)
            compact = "".join(folds)
            self._by_field[entry[0]].append(
                (entry, compact, folds, tuple(re.findall(r"\d+", compact)),
                 entry[1].casefold())
            )

    # ------------------------------------------------------------------ data
    def _clean_name(self, name):
        return re.sub(r"\s+", " ", unicodedata.normalize("NFC", name)).strip()

    def _name_key(self, name):
        return tuple(self._words(name))

    def _canonical(self, field, name):
        return self._name_lookup.get((field, self._name_key(name)), "")

    def _words(self, text):
        return [w for w in self.TOKEN.findall(text.casefold())]

    def _add(self, field, name):
        words = self._words(name)
        if not words:
            return
        folds = tuple(self._fold(w) for w in words)
        self._name_lookup.setdefault((field, self._name_key(name)), name)
        entry = (field, name)
        self._entry_words[entry] = tuple(self._parts(w) for w in words)
        self._entry_lower[entry] = tuple(words)
        # hyphen positions (word index after which a '-' occurs)
        hy = set()
        pos = 0
        for i, m in enumerate(self.TOKEN.finditer(name.casefold())):
            if i and "-" in name.casefold()[pos:m.start()]:
                hy.add(i)
            pos = m.end()
        self._hyphen[entry] = hy
        node = self._trie
        for f in folds:
            node = node.setdefault(f, {})
        node.setdefault("", set()).add(entry)
        self._vocab.update(folds)
        self._max_words = max(self._max_words, len(folds))
        compact = "".join(folds)
        if len(folds) > 1 and len(compact) >= 5:
            self._joined[compact].add(entry)
        if len(folds) >= 2:
            initials = "".join(f if f.isdigit() else f[0] for f in folds)
            self._initials[initials].add(entry)
            if len(folds) <= 4:
                alpha = [k for k, f in enumerate(folds) if f.isalpha() and len(f) > 1]
                for mask in range(1, 1 << len(alpha)):
                    if mask == (1 << len(alpha)) - 1 and len(alpha) == len(folds):
                        continue
                    key = list(folds)
                    for b, k in enumerate(alpha):
                        if mask >> b & 1:
                            key[k] = folds[k][0]
                    self._abbrev[tuple(key)].add(entry)

    # ------------------------------------------------------------ text utils
    @staticmethod
    @lru_cache(maxsize=65536)
    def _fold(word):
        word = word.casefold().replace("đ", "d")
        word = "".join(
            c for c in unicodedata.normalize("NFD", word)
            if not unicodedata.combining(c)
        )
        return word.replace("'", "").replace("’", "").replace("`", "")

    @classmethod
    @lru_cache(maxsize=65536)
    def _parts(cls, word):
        """(base letters with hats, tone id) - tone position independent."""
        tone = 0
        base = []
        for c in unicodedata.normalize("NFD", word.casefold()):
            if c in cls.TONES:
                tone = cls.TONES[c]
            else:
                base.append(c)
        return unicodedata.normalize("NFC", "".join(base)), tone

    @staticmethod
    def _deletion_keys(word):
        return {word} | {word[:i] + word[i + 1:] for i in range(len(word))}

    @staticmethod
    def _damerau1(a, b):
        if a == b:
            return 0
        la, lb = len(a), len(b)
        if abs(la - lb) > 1:
            return 2
        if la == lb:
            diff = [i for i in range(la) if a[i] != b[i]]
            if len(diff) == 1:
                return 1
            if (len(diff) == 2 and diff[1] == diff[0] + 1
                    and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]):
                return 1
            return 2
        if la > lb:
            a, b = b, a
        for i in range(len(b)):
            if b[:i] + b[i + 1:] == a:
                return 1
        return 2

    def _word_quality(self, raw, name_parts, edited, name_lower=None):
        if raw == name_lower:
            return self.Q_EXACT + 0.02
        if edited:
            return self.Q_TYPO if len(name_parts[0]) >= 4 else self.Q_TYPO_SHORT
        base, tone = self._parts(raw)
        nbase, ntone = name_parts
        if base == nbase and tone == ntone:
            return self.Q_EXACT
        if name_lower is not None and self._marks_subset(raw, name_lower):
            return self.Q_NO_MARKS
        if base == nbase:
            return self.Q_NO_MARKS if tone == 0 else self.Q_CONFLICT
        if base.replace("đ", "d").isascii() and (tone == 0 or tone == ntone):
            return self.Q_NO_MARKS
        return self.Q_CONFLICT

    @staticmethod
    @lru_cache(maxsize=65536)
    def _marks_subset(raw, name):
        """True when every diacritic typed in raw is also on name's letter."""
        if len(raw) != len(name):
            return False
        for a, b in zip(raw, name):
            if a == b:
                continue
            if a == "đ" or (a == "d" and b != "đ"):
                return False
            da = unicodedata.normalize("NFD", a)
            db = unicodedata.normalize("NFD", b)
            if da[0] != db[0].replace("đ", "d") and not (da[0] == "d" and b == "đ"):
                return False
            if not set(da[1:]) <= set(db[1:]):
                return False
        return True

    CAMEL_MARKERS = {"p", "x", "t", "q", "h", "d", "k", "f"}
    CAMEL_WORDS = {"phuong", "xa", "tinh", "pho", "duong", "thanhpho", "tp", "dk",
                   "dg", "huyen", "quan", "thixa", "khu", "ap", "thon", "so"}

    def _split_camel(self, text):
        out = []
        n = len(text)
        run_start = 0
        for i, c in enumerate(text):
            if not c.isalpha():
                run_start = i + 1
                out.append(c)
                continue
            if i > run_start and c.isupper():
                left = text[run_start:i]
                p = text[i - 1]
                split = False
                k = i
                while k < n and text[k].isalpha():
                    k += 1
                right = self._fold(text[i:k])
                lf = self._fold(left)
                if p.islower() and len(left) >= 2:
                    split = (lf in self.CAMEL_WORDS or right in self._vocab
                             and lf in self._vocab)
                elif (p.isupper() and i + 1 < n and text[i + 1].islower()
                      and (len(left) >= 2 or (lf in self.CAMEL_MARKERS
                                               and lf != right[:1]))):
                    split = True
                if split:
                    out.append(" ")
                    run_start = i
            out.append(c)
        return "".join(out)

    SYLLABLE = re.compile(
        r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?"
        r"[aeiouy]{1,3}(?:ng|nh|ch|[cmnpt])?"
    )

    @classmethod
    def _is_junk(cls, fold):
        if len(fold) < 3 or not fold.isalpha() or cls.SYLLABLE.fullmatch(fold):
            return False
        vowels = sum(c in "aeiouy" for c in fold)
        if vowels / len(fold) < 0.2:
            return True
        return len(fold) >= 5 and sum(c in "zjfw" for c in fold) >= 1 and vowels / len(fold) < 0.3

    LOOK_ALIKE = {"0": "o", "1": "il", "3": "e", "5": "s", "6": "b", "7": "t", "9": "g",
                  "@": "a"}
    MIXED_WORD = re.compile(r"[^\W_@]*(?:[^\W\d_]@?[0-9@]|[0-9@]@?[^\W\d_]|@\d|\d@)[\w@]*")
    CODE_WORDS = {"lo", "toa", "can", "ho", "block", "tang", "so", "nha", "hem", "ngo",
                  "ngach", "kiet", "ql", "lk", "k", "sn"}

    def _fix_look_alikes(self, text):
        """"Quan9 7rung" -> "Quang trung"; codes such as "B5" or "12A" stay."""
        def fix(m):
            word = m.group()
            if m.start() and text[m.start() - 1] in "/-" or text[m.end():m.end() + 1] in ("/", "-") \
                    and text[m.end():m.end() + 1]:
                return word
            fold = self._fold(word)
            if fold in self._vocab:
                return word
            before = re.search(r"([^\W_]+)([\s.]*)$", text[:m.start()])
            prev = self._fold(before.group(1)) if before else ""
            if prev in self.CODE_WORDS and "@" not in word:
                return word
            if "@" not in word and self.HOUSE_TOKEN.fullmatch(word.casefold()) and fold.isascii():
                street_or_start = not prev or prev in ("duong", "d", "pho", "dg", "dai")
                if street_or_start or prev.isdigit():
                    return word
            options = [""]
            for c in word:
                subs = self.LOOK_ALIKE.get(c, c)
                options = [o + x for o in options for x in subs][:16]
            for o in options:
                if self._fold(o) in self._vocab:
                    return o
            letters = sum(c.isalpha() for c in word)
            if "@" in word or not word.isascii() or letters >= 3:
                return options[0]
            return word
        return self.MIXED_WORD.sub(fix, text)

    # ------------------------------------------------------------- tokenize
    def _tokenize(self, address):
        text = unicodedata.normalize("NFKC", address)
        text = self.ROUTE.sub(lambda m: f" Quốc Lộ {m.group(1).upper()} ", text)
        text = self._fix_look_alikes(text)
        text = self._split_camel(text)
        tokens = []
        prev_end = 0
        prev_low = None
        for m in self.TOKEN.finditer(text):
            gap = text[prev_end:m.start()]
            raw = m.group()
            low = raw.casefold()
            if prev_low is None:
                brk = 2
            elif self.HARD_GAP.search(gap):
                brk = 2
            elif self.NOISE_GAP.search(gap):
                brk = 2 if gap[:1].isspace() else 0
            elif "-" in gap or "–" in gap or "—" in gap:
                brk = 1
            elif "." in gap:
                pf = self._fold(prev_low)
                if len(pf) <= 2 or pf in ("tp", "tx", "dg", "kp", "ql", "tdp", "sn"):
                    brk = 0
                else:
                    brk = 2
            else:
                brk = 0
            fold = self._fold(low)
            split = self._glued_marker(fold) if not raw[:1].isdigit() else None
            if split:
                cut = len(split)
                tokens.append({
                    "raw": raw[:cut], "low": low[:cut], "fold": fold[:cut],
                    "brk": brk, "start": m.start(), "end": m.start() + cut,
                    "dot": False, "num": False,
                })
                raw, low, brk = raw[cut:], low[cut:], 0
                start = m.start() + cut
            else:
                start = m.start()
            tokens.append({
                "raw": raw, "low": low, "fold": self._fold(low),
                "brk": brk, "start": start, "end": m.end(),
                "dot": text[m.end():m.end() + 1] == ".",
                "num": any(ch.isdigit() for ch in raw),
            })
            prev_end = m.end()
            prev_low = low
        if len(tokens) > self.MAX_TOKENS:  # keep the tail: ward/province live there
            tokens = tokens[-self.MAX_TOKENS:]
            tokens[0]["brk"] = 2
        return text, tokens

    GLUE = ("thanhpho", "phuong", "duong", "tinh", "pho", "xa", "dg", "tp")

    def _glued_marker(self, fold):
        if fold in self._vocab or len(fold) < 4 or len(fold) != len(fold.encode("ascii", "ignore")):
            return None
        for prefix in self.GLUE:
            if fold.startswith(prefix):
                rest = fold[len(prefix):]
                if rest.isdigit() and prefix in ("duong", "pho", "dg"):
                    return prefix
                if rest in self._vocab and (len(rest) >= 3 or len(prefix) >= 2 and len(rest) >= 2):
                    return prefix
        return None

    # --------------------------------------------------------------- markers
    def _marker_at(self, tokens, i, seg_end, after_marker=False):
        """Longest marker starting at token i: (length, kind) or None."""
        first = tokens[i]
        f0 = first["fold"]
        firsts = [(f0, False)]
        if (len(f0) >= 4 and not first["num"] and f0 not in self._vocab
                and (f0,) not in self._markers and not after_marker):
            firsts += [(w, True) for w in sorted(self._marker_long)
                       if self._damerau1(w, f0) == 1]
        for length in range(min(self._marker_max, seg_end - i), 0, -1):
            span = tokens[i:i + length]
            if any(t["brk"] for t in span[1:]):
                continue
            for head, fuzzy in firsts:
                key = (head,) + tuple(t["fold"] for t in span[1:])
                found = self._marker_match(tokens, i, seg_end, span, key, fuzzy)
                if found is not None:
                    return length, found
        return None

    def _marker_match(self, tokens, i, seg_end, span, key, fuzzy):
        length = len(span)
        for words, kind, ascii_ok in self._markers.get(key, ()):
                accented = True
                garbled = False
                for k, (t, w) in enumerate(zip(span, words)):
                    if k == 0 and fuzzy:
                        garbled = True
                        continue
                    p = self._parts(t["low"])
                    pw = self._parts(w)
                    if p == pw:
                        continue
                    accented = False
                    if not t["low"].isascii() and (
                        (p[0] == pw[0] and p[1] == 0)
                        or (p not in self._syllables and len(t["fold"]) >= 3)
                    ):
                        garbled = True
                plain = all(t["low"].isascii() for t in span)
                if not accented and not garbled and not (plain and ascii_ok) and not (
                    plain and key[0] in self.NUMBER_ONLY_ASCII
                ):
                    continue
                nxt = tokens[i + length] if i + length < seg_end else None
                if (not accented and key[0] in self.NUMBER_ONLY_ASCII
                        and not (nxt and nxt["num"])):
                    continue
                if kind == "house" and not (nxt and (nxt["num"] or self.HOUSE_TOKEN.fullmatch(nxt["low"]))):
                    if key not in (("so", "nha"), ("sn",)):
                        continue
                if len(key) == 1 and len(key[0]) == 1 and nxt is None:
                    continue
                if kind in (0, 1, 2, "sw", "noise") and nxt is None:
                    continue
                if kind == 2 and key[0] == "tinh" and nxt is not None and (
                        nxt["num"] or nxt["fold"] == "lo"):
                    continue
                return kind
        return None

    # ------------------------------------------------------------ main entry
    def process(self, s):
        try:
            return self._process(s)
        except Exception:
            return {"street": "", "ward": "", "province": ""}

    def _process(self, address):
        text, tokens = self._tokenize(address)
        n = len(tokens)
        if not n:
            return {"street": "", "ward": "", "province": ""}

        seg_id = []
        seg_ends = []
        sid = -1
        for i, t in enumerate(tokens):
            if t["brk"] == 2:
                sid += 1
                seg_ends.append(i)
            seg_id.append(sid)
        seg_ends = seg_ends[1:] + [n]
        seg_start = []
        cur = 0
        for i, t in enumerate(tokens):
            if t["brk"] == 2:
                cur = i
            seg_start.append(cur)
        seg_end_of = [seg_ends[seg_id[i]] for i in range(n)]

        # markers & roles
        role = [None] * n          # "marker", "house", "noise", "country"
        marker_field = [None] * n  # field of marker ending right before i
        marker_strength = [0] * n
        house_before = [False] * n
        noise_start = [False] * n  # first token after a noise marker
        stops = set()              # free street may not cross these
        in_run = [False] * n  # single letters that form initials ("V.H.")
        i = 0
        while i < n:
            j = i
            while (j < n and len(tokens[j]["fold"]) == 1 and tokens[j]["fold"].isalpha()
                   and (j == i or (tokens[j]["brk"] == 0 and tokens[j - 1]["dot"]))):
                j += 1
            size = j - i
            if (size == 2 and j < n and tokens[j]["brk"] == 0 and not tokens[j - 1]["dot"]
                    and not tokens[j]["num"]):
                size = 1
            if size >= 2 and not (size == 2 and tokens[i]["fold"] + tokens[i + 1]["fold"] == "tp"):
                first = i + 1 if size >= 3 else i
                for k in range(first, j):
                    in_run[k] = True
            i = max(j, i + 1)
        i = 0
        while i < n:
            if in_run[i]:
                i += 1
                continue
            m = self._marker_at(tokens, i, seg_end_of[i],
                                i > 0 and role[i - 1] == "marker" and tokens[i]["brk"] == 0)
            if m is None:
                i += 1
                continue
            length, kind = m
            j = i + length
            if kind == "house" and tokens[i]["fold"] == "so" and length == 1:
                after = j + 1
                if (marker_field[i] == self.STREET or after >= seg_end_of[i]
                        or tokens[after]["low"][:1].isdigit() or tokens[after]["brk"]
                        or (self._marker_at(tokens, after, seg_end_of[i]) or (0, None))[1]
                        in (1, 2, "country")):
                    i += 1
                    continue
            for k in range(i, j):
                role[k] = "marker" if kind in (0, 1, 2, "sw") else kind
            if kind in (0, 1, 2, "sw"):
                if j < n and tokens[j]["brk"] == 0:
                    marker_field[j] = kind
                    marker_strength[j] = 1 if len(tokens[i]["fold"]) == 1 else 2
                if kind in (1, 2):
                    stops.add(i)
                i = j
            elif kind == "house":
                k = j
                while k < seg_end_of[i] and (tokens[k]["num"] or self.HOUSE_TOKEN.fullmatch(tokens[k]["low"])):
                    if k > j and not tokens[k]["low"][:1].isdigit():
                        break
                    role[k] = "house"
                    k += 1
                    if k < seg_end_of[i] and tokens[k]["brk"]:
                        break
                if k < n and tokens[k]["brk"] == 0:
                    house_before[k] = True
                i = k
            elif kind == "noise":
                stops.add(i)
                if j < seg_end_of[i]:
                    noise_start[j] = True
                k = j
                while k < seg_end_of[i] and role[k] is None:
                    if self._marker_at(tokens, k, seg_end_of[i]):
                        break
                    role[k] = "noise"
                    k += 1
                i = max(k, j)
            else:  # country
                stops.add(i)
                i = j
        # plain house numbers at the start of a segment
        for i, t in enumerate(tokens):
            if role[i] is None and t["low"][:1].isdigit() and self.HOUSE_TOKEN.fullmatch(t["low"]):
                prev_ok = i == seg_start[i] or role[i - 1] == "house" or "/" in t["low"]
                nxt = i + 1 < n and tokens[i + 1]["brk"] == 0
                if prev_ok and nxt:
                    role[i] = "house"
                    house_before[i + 1] = True
            if role[i] is None and t["fold"].isdigit() and len(t["fold"]) in (5, 6):
                role[i] = "country"
            if (role[i] is None and t["low"][:1].isdigit() and i + 1 < n
                    and tokens[i + 1]["brk"] == 0 and not tokens[i + 1]["num"]):
                house_before[i + 1] = True

        # ---------------------------------------------- dictionary candidates
        alts = [self._alternatives(t) for t in tokens]
        cands = defaultdict(list)  # start -> [(end, field, label, score, quality)]

        cut_inside = set()  # positions strictly inside a multi-token marker
        k = 0
        while k < n:
            if role[k] == "marker":
                e = k
                while e + 1 < n and role[e + 1] == "marker" and tokens[e + 1]["brk"] == 0 \
                        and marker_field[e + 1] is None:
                    e += 1
                for x in range(k + 1, e + 1):
                    cut_inside.add(x)
                k = e + 1
            else:
                k += 1

        def content_start(i):
            k = seg_start[i]
            while k < i and role[k] in ("house", "marker"):
                k += 1
            return k

        def right_edge(j):
            if j >= n or tokens[j]["brk"] == 2:
                return True
            return role[j] in ("marker", "noise", "country") or j in stops

        def bonus(i, j, field):
            b = 0.0
            mf = marker_field[i]
            if mf == "sw":
                b += 1.2 if field != self.PROVINCE else self.MARK_MISMATCH
            elif mf is not None:
                b += self.MARK_BONUS if mf == field else self.MARK_MISMATCH
            if right_edge(j) and content_start(i) == i:
                b += self.SEG_BONUS
            elif mf is None and not right_edge(j):
                b += self.INSIDE_PENALTY
            if field == self.STREET and house_before[i]:
                b += self.HOUSE_BONUS
            if noise_start[i]:
                b -= 6.0
            return b

        for i in range(n):
            if role[i] == "country":
                continue
            for j, entries, edits in self._walk(tokens, alts, i):
                if j in cut_inside or i in cut_inside:
                    continue
                span_has_soft = [k - i for k in range(i + 1, j) if tokens[k]["brk"] == 1]
                for entry in sorted(entries):
                    field, label = entry
                    if span_has_soft and not set(span_has_soft) <= self._hyphen[entry]:
                        continue
                    if field == self.STREET and label.isdigit() and marker_field[i] != self.STREET \
                            and not (house_before[i] and right_edge(j)) \
                            and not (seg_start[i] == i and marker_field[i] is None
                                     and right_edge(j) and n > 1):
                        continue
                    if role[i] is not None and any(edits):
                        continue
                    words = self._entry_words[entry]
                    lows = self._entry_lower[entry]
                    q = sum(
                        self._word_quality(tokens[i + k]["low"], words[k], e, lows[k])
                        for k, e in enumerate(edits)
                    )
                    nedit = sum(edits)
                    if field == self.STREET:
                        q -= self.STREET_EDIT_PENALTY * nedit
                        if label.isdigit():
                            label = self._canonical(self.STREET, "Số " + label) or label
                    elif nedit and len(words) == 1 and len(words[0][0]) < 5:
                        continue
                    else:
                        q -= self.EDIT_PENALTY * nedit
                    if field == self.PROVINCE:
                        q += self.PROVINCE_PRIOR
                    score = q + bonus(i, j, field)
                    cands[i].append((j, field, label, score, q / len(words)))
            # joined words ("hanoi", "thanhpho")
            compact = ""
            for j in range(i, min(n, i + 4)):
                if j > i and tokens[j]["brk"] == 2:
                    break
                compact += tokens[j]["fold"]
                if j == i and len(compact) < 5:
                    continue
                for entry in sorted(self._joined.get(compact, ())):
                    if j - i + 1 == len(self._entry_words[entry]):
                        continue
                    field, label = entry
                    q = 0.8 * len(self._entry_words[entry])
                    cands[i].append((j + 1, field, label, q + bonus(i, j + 1, field), 0.8))
            # aliases
            for length in (1, 2, 3, 4):
                if i + length > n or any(t["brk"] for t in tokens[i + 1:i + length]):
                    break
                key = tuple(t["fold"] for t in tokens[i:i + length])
                label = self._aliases.get(key)
                if label:
                    cands[i].append((i + length, self.PROVINCE, label,
                                     2.0 + bonus(i, i + length, self.PROVINCE), 0.9))
            # initials
            self._initial_candidates(tokens, i, n, role, marker_field, cands, bonus, right_edge)
            # partly abbreviated names ("K. Hòa", "Đ. Nai", "Da N")
            for j in range(i + 2, min(n, i + 4) + 1):
                span = tokens[i:j]
                if any(t["brk"] == 2 for t in span[1:]):
                    break
                key = tuple(t["fold"] for t in span)
                if not any(len(f) == 1 and f.isalpha() for f in key):
                    continue
                if any(role[k] == "marker" for k in range(i + 1, j)):
                    continue
                entries = self._abbrev.get(key)
                if not entries or not (marker_field[i] is not None
                                       or (content_start(i) == i and right_edge(j))):
                    continue
                for entry in sorted(entries):
                    field, label = entry
                    if role[i] is not None and not (field == self.PROVINCE and len(key[0]) == 1):
                        continue
                    mf = marker_field[i]
                    if mf is not None and mf != field and not (mf == "sw" and field != self.PROVINCE):
                        continue
                    same = sum(1 for e in entries if e[0] == field)
                    words = self._entry_words[entry]
                    q = sum(0.4 if len(t["fold"]) == 1 and len(w[0]) > 1
                            else self._word_quality(t["low"], w, False)
                            for t, w in zip(span, words))
                    q -= 0.15 * min(same - 1, 6)
                    cands[i].append((j, field, label, q + bonus(i, j, field), 0.6))

        # -------------------------------------- letter-deletion fallback
        comps = []
        for i in range(n):
            if role[i] is not None:
                continue
            if marker_field[i] is not None or (content_start(i) == i and
                                               (i == 0 or tokens[i]["brk"] == 2 or role[i - 1] is not None)):
                j = i + 1
                while j < n and not right_edge(j):
                    j += 1
                comps.append((i, j))
        # after a level word, stray letters ("T. C T hơ") can look like markers:
        # also try everything up to the end of the segment
        for i in range(n):
            if marker_field[i] is None or marker_field[i] == "sw":
                continue
            j = seg_end_of[i]
            inner = [k for k in range(i, j) if role[k] is not None]
            if (i, j) not in comps and inner and all(
                    len(tokens[k]["fold"]) <= 2 and not tokens[k]["num"]
                    or role[k] == "house" and tokens[k]["num"] and k > i for k in inner):
                comps.append((i, j))
        for i, j in comps:
            span = tokens[i:j]
            if j - i > 10:
                continue
            frags = [t["fold"] for t in span]
            odd = [f for t, f in zip(span, frags)
                   if not t["num"] and (len(f) == 1 or f not in self._vocab or (
                       not t["low"].isascii()
                       and self._parts(t["low"]) not in self._syllables))]
            mf = marker_field[i]
            if not odd and mf not in (self.WARD, self.PROVINCE):
                continue
            fields = ([self.STREET, self.WARD] if mf == "sw" else [mf]) if mf is not None \
                else [self.STREET, self.WARD, self.PROVINCE]
            for field in fields:
                good = any(c[0] == j and c[1] == field and c[4] >= 0.75
                           for c in cands.get(i, ()))
                if good:
                    continue
                if all(len(f) == 1 for f in frags) and any(
                        c[0] == j and c[1] == field and c[4] == self.Q_INITIALS
                        for c in cands.get(i, ())):
                    continue  # plain initials, already handled
                if mf is not None or right_edge(j):
                    for q, label in self._nearest_names(field, span):
                        if not odd and q < self.NEAR_REAL_WORDS:
                            continue  # real words: likely a place not in the lists
                        if mf is None:
                            q -= 0.3
                        cands[i].append((j, field, label, q + bonus(i, j, field), 0.5))
                if not odd or mf is None and field == self.STREET:
                    continue
                for q, label in self._deletion_search(field, span, frags):
                    if mf is None and q < 1.5:
                        continue
                    cands[i].append((j, field, label, q + bonus(i, j, field), 0.5))

        # ------------------------------------------------- free street spans
        for i in range(n):
            at_marker = (role[i] == "marker" and (house_before[i] or marker_field[i] == self.STREET)
                         and len(tokens[i]["fold"]) >= 2
                         and marker_field[i] in (None, self.STREET))
            if role[i] is not None and not at_marker:
                continue
            starts_ok = (
                content_start(i) == i
                or (tokens[i]["brk"] == 1 and role[i - 1] is None)
                or marker_field[i] in (self.STREET, "sw")
                or house_before[i]
            )
            if not starts_ok or marker_field[i] in (self.WARD, self.PROVINCE):
                continue
            if noise_start[i]:
                continue
            j = i
            while j < n and (j == i or tokens[j]["brk"] == 0) and (role[j] is None or j == i) \
                    and (j not in stops or j == i):
                j += 1
                label = self._free_label(text, tokens, i, j, marker_field[i] in (self.STREET, "sw"))
                if not label:
                    continue
                # an unknown street still uses up its words, but answers ""
                label = self._canonical(self.STREET, label)
                words = j - i
                odd = sum(1 for t in tokens[i:j] if not t["num"] and t["fold"] not in self._vocab
                          and not self.SYLLABLE.fullmatch(t["fold"]))
                score = self.FREE_WORD * words - 0.25 * odd + bonus(i, j, self.STREET)
                if at_marker:
                    score -= 0.5
                if not right_edge(j):
                    score -= 0.2
                cands[i].append((j, self.STREET, label, score, 0.3))

        for i in cands:
            cands[i].sort(key=lambda c: (-c[3], c[1], c[2], c[0]))
        # --------------------------------------------------------------- DP
        NEG = float("-inf")
        skip = []
        for i, t in enumerate(tokens):
            if role[i] is not None:
                skip.append(0.0)
            elif t["num"]:
                skip.append(self.SKIP_NUMBER)
            else:
                skip.append(self.SKIP_WORD)
        best = [[NEG] * 8 for _ in range(n + 1)]
        back = [[None] * 8 for _ in range(n + 1)]
        best[n][0] = 0.0
        for i in range(n - 1, -1, -1):
            row = best[i]
            brow = back[i]
            for mask in range(8):
                v = best[i + 1][mask]
                if v > NEG:
                    v += skip[i]
                    if v > row[mask]:
                        row[mask] = v
                        brow[mask] = None
            for (j, field, label, score, _) in cands.get(i, ()):
                bit = 1 << field
                for mask in range(8):
                    if not mask & bit:
                        continue
                    rest = mask ^ bit
                    v = best[j][rest]
                    if v == NEG:
                        continue
                    order = sum(1 for f in range(3) if rest >> f & 1 and f > field)
                    v += score + self.ORDER_BONUS * order
                    if v > row[mask] + 1e-9:
                        row[mask] = v
                        brow[mask] = (j, field, label)
        mask = max(range(8), key=lambda m: (best[0][m], -m))
        result = ["", "", ""]
        i = 0
        while i < n:
            step = back[i][mask]
            if step is None:
                i += 1
                continue
            j, field, label = step
            result[field] = label
            mask ^= 1 << field
            i = j
        return dict(zip(self.FIELDS, result))

    # ---------------------------------------------------------- helpers
    def _deletion_search(self, field, span, frags):
        retained = "".join(frags)
        letters = sum(c.isalpha() for c in retained)
        if letters < 2:
            return []
        digits = tuple(re.findall(r"\d+", retained))
        size = len(retained)
        raws = [t["low"] for t in span]
        found = []
        for entry, compact, folds, ndigits, lower in self._by_field[field]:
            total = len(compact)
            if total <= size or total * 0.35 > size or ndigits != digits:
                continue
            it = iter(compact)
            if not all(c in it for c in retained):
                continue
            # each fragment must be a subsequence of its own name word, in order
            w = 0
            ok = True
            for frag in frags:
                while w < len(folds):
                    it = iter(folds[w])
                    w += 1
                    if all(c in it for c in frag):
                        break
                else:
                    ok = False
                    break
            evidence = 0
            for raw, frag in zip(raws, frags):
                for ch in raw:
                    if not ch.isascii():
                        evidence += 1 if ch in lower else -1
            q = 0.5 + 2.0 * size / total + 0.15 * evidence
            if not ok:  # spaces are in the wrong place
                q -= 0.2
            found.append((q, entry[1]))
        found.sort(key=lambda x: (-x[0], x[1]))
        return found[:4]

    TELEX = (("dd", "d"), ("aa", "a"), ("ee", "e"), ("oo", "o"), ("aw", "a"), ("ow", "o"), ("uw", "u"))

    @classmethod
    def _untelex(cls, fold):
        for a, b in cls.TELEX:
            fold = fold.replace(a, b)
        return fold

    @staticmethod
    @lru_cache(maxsize=65536)
    def _edit_distance(a, b, limit):
        """Damerau-Levenshtein distance, or limit + 1 when it is larger."""
        far = limit + 1
        size = len(b)
        before, prev = None, [min(j, far) for j in range(size + 1)]
        low_prev = 0
        for i, ca in enumerate(a, 1):
            cur = [far] * (size + 1)
            if i <= limit:
                cur[0] = i
            for j in range(max(1, i - limit), min(size, i + limit) + 1):
                cb = b[j - 1]
                v = prev[j - 1] if ca == cb else 1 + min(prev[j], cur[j - 1], prev[j - 1])
                if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                    v = min(v, before[j - 2] + 1)
                cur[j] = min(v, far)
            low = min(cur)
            if low > limit and low_prev > limit:
                return far
            before, prev, low_prev = prev, cur, low
        return prev[size]

    def _nearest_names(self, field, span):
        """Closest list names for a badly typed span: [(quality, name)]."""
        typed = "".join(t["fold"] for t in span)
        if len(typed) < 3:
            return []
        digits = tuple(re.findall(r"\d+", typed))
        marks = [ch for t in span for ch in t["low"] if not ch.isascii()]
        plain = self._untelex(typed)
        texts = [(text, Counter(text)) for text in sorted({typed, plain})]
        found = []
        for entry, compact, folds, ndigits, lower in self._by_field[field]:
            if ndigits != digits:
                continue
            best = 0.0
            for text, letters in texts:
                size = max(len(text), len(compact))
                limit = int((1 - self.NEAR_MIN) * size)
                if abs(len(text) - len(compact)) > limit \
                        or len(set(text) ^ set(compact)) > 2 * limit:
                    continue
                shared = sum(min(k, compact.count(c)) for c, k in letters.items())
                if size - shared > limit:
                    continue  # too many different letters
                dist = self._edit_distance(text, compact, limit)
                if dist <= limit:
                    best = max(best, 1 - dist / size)
            if best:
                agree = sum(1 if ch in lower else -1 for ch in marks) / max(len(marks), 1)
                same_words = 0.1 * (len(span) == len(folds))
                found.append((0.2 + 2.0 * best + 0.2 * agree + same_words, entry[1]))
        found.sort(key=lambda x: (-x[0], x[1]))
        return found[:4]

    def _alternatives(self, token):
        f = token["fold"]
        if token["num"] or len(f) < 2:
            return ()
        found = set()
        for key in self._deletion_keys(f):
            for w in self._deletes.get(key, ()):
                if w != f and self._damerau1(w, f) == 1:
                    found.add(w)
        return tuple(sorted(found))

    def _walk(self, tokens, alts, i):
        """Trie walk from token i; yields (end, entries, edits-per-word)."""
        n = len(tokens)
        out = []
        stack = [(self._trie, i, ())]
        while stack:
            node, j, edits = stack.pop()
            if j > i and "" in node:
                out.append((j, node[""], edits))
            if j >= n or (j > i and tokens[j]["brk"] == 2):
                continue
            if j - i >= self._max_words:
                continue
            f = tokens[j]["fold"]
            child = node.get(f)
            if child is not None:
                stack.append((child, j + 1, edits + (0,)))
            total = sum(edits)
            if alts[j] and total < 2:
                for a in alts[j]:
                    child = node.get(a)
                    if child is not None:
                        stack.append((child, j + 1, edits + (1,)))
        # filter edits budget relative to name length
        res = []
        for j, entries, edits in out:
            total = sum(edits)
            if total:
                letters = sum(len(tokens[k]["fold"]) for k in range(i, j))
                if total > (2 if letters >= 8 else 1):
                    continue
                if total == j - i and j - i == 1 and letters < 4:
                    continue
            res.append((j, entries, edits))
        return res

    def _initial_candidates(self, tokens, i, n, role, marker_field, cands, bonus, right_edge):
        t = tokens[i]
        if role[i] is not None:
            return
        keys = []
        if len(t["fold"]) == 1 and t["fold"].isalpha():
            j = i
            key = ""
            while j < n and len(tokens[j]["fold"]) == 1 and tokens[j]["fold"].isalpha() \
                    and (j == i or (tokens[j]["brk"] == 0 and tokens[j - 1]["dot"])):
                key += tokens[j]["fold"]
                j += 1
                if len(key) >= 2:
                    keys.append((j, key))
        elif (2 <= len(t["fold"]) <= 5 and t["fold"].isalpha()
              and (t["raw"].isupper() or (i + 1 >= n or tokens[i + 1]["brk"] == 2))
              and (t["fold"] not in self._vocab
                   or marker_field[i] is not None and t["raw"].isupper() and len(t["fold"]) <= 3)):
            keys.append((i + 1, t["fold"]))
        for j, key in keys:
            if marker_field[i] is None and not right_edge(j):
                continue
            entries = self._initials.get(key, ())
            if not entries:
                continue
            for entry in sorted(entries):
                field, label = entry
                mf = marker_field[i]
                if mf is not None and mf != field and not (mf == "sw" and field != self.PROVINCE):
                    continue
                same = sum(1 for e in entries if e[0] == field)
                q = 0.5 * len(key) - 0.15 * min(same - 1, 6)
                typed = "".join(x["low"] for x in tokens[i:j])
                names = "".join(w if w.isdigit() else w[0] for w in self._entry_lower[entry])
                if len(typed) == len(names):  # "Đ.T." is not "Dầu Tiếng"
                    for a, b in zip(typed, names):
                        if a != b:
                            q -= 0.05 if self._marks_subset(a, b) else 0.4
                cands[i].append((j, field, label, q + bonus(i, j, field), self.Q_INITIALS))

    def _free_label(self, text, tokens, i, j, after_marker):
        words = tokens[i:j]
        if not any(t["fold"].isalpha() and len(t["fold"]) > 1 for t in words):
            if len(words) == 1 and re.fullmatch(r"[a-zđ]{1,3}\d+[a-z]?", words[0]["low"]):
                return words[0]["raw"].upper()
            if after_marker and len(words) == 1 and words[0]["num"]:
                return "Số " + words[0]["raw"].upper()
            if len(words) == 2 and words[0]["fold"] == "so" and words[1]["num"]:
                return "Số " + words[1]["raw"].upper()
            return ""
        if words[0]["fold"] == "so" and len(words) == 2 and words[1]["num"]:
            return "Số " + words[1]["raw"].upper()
        if words[0]["fold"] in ("vo", "khong") and len(words) > 1 and words[1]["fold"] in ("danh", "ten"):
            return ""
        alpha = [t["fold"] for t in words if t["fold"].isalpha() and len(t["fold"]) >= 3]
        if alpha and 2 * sum(map(self._is_junk, alpha)) >= len(alpha):
            return ""
        folds = tuple(t["fold"] for t in words)
        if len(words) == 2 and folds[0] == "tinh" and words[1]["num"]:
            return "Đường Tỉnh " + words[1]["raw"].upper()
        raw = text[words[0]["start"]:words[-1]["end"]]
        raw = re.sub(r"[~*_#\"]+", " ", raw)
        raw = re.sub(r"\s+", " ", raw).strip(" .-")
        letters = [c for c in raw if c.isalpha()]
        if letters and (all(c.islower() for c in letters) or all(c.isupper() for c in letters)):
            out = []
            for w in raw.split(" "):
                f = self._fold(w.strip(".,"))
                if any(ch.isdigit() for ch in w) or (f.isalpha() and len(f) <= 3
                                                      and not any(c in "aeiouy" for c in f)):
                    out.append(w.upper())
                else:
                    out.append(w[:1].upper() + w[1:].lower())
            raw = " ".join(out)
        return raw[:1].upper() + raw[1:]
