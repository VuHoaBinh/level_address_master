# -*- coding: utf-8 -*-
TEAM_NAME = 'G_01'

import gc
import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from math import comb
from pathlib import Path

# NOTE: you MUST change this cell
# New methods / functions must be written under class Solution.
class Solution:
    FIELDS = ("street", "ward", "province")
    STREET, WARD, PROVINCE = range(3)
    MARKERS = (
        r"đường|duong|phố|pho|đg|dg|đ|d",
        r"phường|phuong|xã|xa|đặc khu|dac khu|thị trấn|thi tran|tt|p|x",
        r"thành phố|thanh pho|tỉnh|tinh|t\.?p|t",
    )
    PREFIX = tuple(re.compile(r"^(?:" + m + r")(?:\. ?| |(?=[^\W\d_]))(.+)$",
                              re.IGNORECASE) for m in MARKERS)
    HOUSE = re.compile(
        r"^(?:(?:(?:số|so|ngõ|ngo|ngách|ngach|hẻm|hem|kiệt|kiet)\s+)?"
        r"\d+(?:/\d+)*[a-zđ]?\s+)+(?:[a-z]\s+(?=đường\b))?", re.I)
    SEPARATOR = re.compile(r"[,;|\n]+")
    DASH = re.compile(r"\s+[–-]\s+")
    OTHER = re.compile(r"^(?:quận|huyện|quan|huyen|khu phố|thôn|ấp|việt nam)\b", re.I)
    TOKEN = re.compile(r"[^\W_]+")
    ALIASES = {"tphcm": "hochiminh", "hcmc": "hochiminh", "sg": "hochiminh", "saigon": "hochiminh"}

    def __init__(self, list_province, list_ward, list_street, *, address_links=(), random_seed=None):
        self.names = tuple([n.strip() for n in names if n.strip()]
                           for names in (list_street, list_ward, list_province))
        self.exact = defaultdict(set)
        self.codes = defaultdict(set)
        self.edges = defaultdict(set)
        self.edits = defaultdict(set)
        self.frequency = Counter()
        self.links = defaultdict(set)
        if isinstance(address_links, (str, Path)):
            address_links = json.loads(Path(address_links).read_text(encoding="utf8"))
        for link in address_links:
            self.links[link["street"]].add((link["ward"], link["province"]))

        # A bit represents a name. First build postings for distinct words,
        # then share each word's subsequences among all its occurrences.
        self.postings = defaultdict(int)
        self.lengths = defaultdict(int)
        self.width = [0] * 3
        slots = defaultdict(int)
        for field, names in enumerate(self.names):
            for index, name in enumerate(names):
                words = self.TOKEN.findall(name)
                if not words:
                    continue
                self.frequency[field, words[0]] += 1
                self._index(field, name, words)
                if field != self.STREET:
                    hint, tail = self._component_words(name)
                    if hint == field:
                        self._index(field, name, tail)
                bit = 1 << index
                self.width[field] = max(self.width[field], len(words))
                digits = "".join(c for c in name if c.isdigit())
                letters = sum(c.isalpha() for c in name)
                self.lengths[field, digits, letters] |= bit
                for pos, word in enumerate(words):
                    slots[field, pos, word] |= bit
        for (field, pos, word), mask in slots.items():
            # Index short fragments only. Verify the full sequence during scoring.
            for spelling in {word, self._fold(word)}:
                fragments = {""}
                for ch in spelling:
                    fragments |= {s + ch for s in fragments if len(s) < 4}
                for fragment in fragments:
                    self.postings[field, pos, fragment] |= mask

        del slots
        if len(list_street) >= 10000:
            gc.collect()

    @staticmethod
    @lru_cache(maxsize=32768)
    def _fold(text):
        text = text.replace("đ", "d").replace("Đ", "D")
        return "".join(c for c in unicodedata.normalize("NFD", text)
                       if not unicodedata.combining(c))

    @classmethod
    def _marker(cls, field, text):
        match = cls.PREFIX[field].match(text)
        if match and (text[match.start(1)-1] in ". " or
                      (match[1][0].isupper() and not text.isupper())):
            return match

    @classmethod
    def _component_words(cls, text):
        text = cls.HOUSE.sub("", text.strip())
        for field in range(3):
            match = cls._marker(field, text)
            if match:
                return field, cls.TOKEN.findall(match[1].casefold())
        return None, cls.TOKEN.findall(text.casefold())

    def _index(self, field, name, words):
        key = "".join(words).casefold()
        folded = self._fold(key)
        code = "".join(w[0] if w.isalpha() else w for w in words).casefold()
        for k in {key, folded}:
            self.exact[field, k].add(name)
        if len(words) > 1 or field == self.PROVINCE:
            for k in {code, self._fold(code)}:
                self.codes[field, k].add(name)
            for edge in (words[1:], words[:-1]):
                self.edges[field, "".join(edge).casefold()].add(name)
        if 3 <= len(folded) <= 40:
            for i in range(len(folded)):
                self.edits[field, folded[:i] + folded[i+1:]].add(name)

    @staticmethod
    @lru_cache(maxsize=32768)
    def _ways(fragment, word):
        """Count ordered embeddings of a fragment in a word."""
        counts = [1] + [0] * len(fragment)
        for ch in word:
            for j in range(len(fragment) - 1, -1, -1):
                if fragment[j] == ch:
                    counts[j+1] += counts[j]
        return counts[-1]

    @classmethod
    def _matches_fragments(cls, fragments, words):
        """Count alignments, allowing whole words to disappear."""
        counts = [1] + [0] * len(fragments)
        for word in words:
            for i in range(len(fragments) - 1, -1, -1):
                if counts[i]:
                    counts[i+1] += counts[i] * cls._ways(fragments[i], word)
        return counts[-1]

    def _recover(self, field, fragments, fold):
        observed = "".join(fragments)
        digits = "".join(c for c in observed if c.isdigit())
        k = sum(c.isalpha() for c in observed)
        minimum = 1 if digits else 2
        if not minimum <= k <= 35 or len(fragments) > self.width[field]:
            return ()
        # Bit-parallel subsequence search across word positions.
        masks = [-1] + [0] * len(fragments)
        for pos in range(self.width[field]):
            for i in range(min(pos + 1, len(fragments)) - 1, -1, -1):
                masks[i+1] |= masks[i] & self.postings.get((field, pos, fragments[i][:4]), 0)
        best = 0
        winners = []
        sparse = sum(len(f) == 1 for f in fragments) > len(fragments) / 2
        upper = 0.60 if sparse else 0.75
        for n in range(k + 1, 5*k//2 + 1):
            possible = masks[-1] & self.lengths.get((field, digits, n), 0)
            if not possible:
                continue
            # Conditional on the number deleted, every subset is equally
            # likely. Mix ordinary drops with severe damage near 60% loss.
            # Retained fraction for 25–60% loss, allowing for rounding.
            overlap = max(0, min(upper, k/n) - max(0.40, (k-1)/n))
            prior = 0.01 + overlap / (upper - 0.40) + 2 * (k == n - 3*n//5)
            weight = prior / comb(n, k)
            while possible:
                bit = possible & -possible
                possible ^= bit
                name = self.names[field][bit.bit_length()-1]
                words = self.TOKEN.findall(self._fold(name) if fold else name)
                ways = self._matches_fragments(fragments, words)
                if not ways:
                    continue
                score = ways * weight
                # Long surviving fragments make a whole missing word less likely.
                if k > 2 * len(fragments):
                    score *= 0.60 ** (len(words) - len(fragments))
                if score > best:
                    winners = []
                    best = score
                if score == best:
                    winners.append(name)
        return winners

    def _short_forms(self, field, text, words):
        code = "".join(words).casefold()
        if (len(words) == 1 and not words[0].istitle()) or all(len(w) == 1 for w in words):
            names = self.codes.get((field, code)) or self.codes.get((field, self._fold(code)), ())
            if names:
                exact = [n for n in names if "".join(w[0] for w in n.split()).casefold() == code]
                return exact or names
        # Preserve title-case boundaries, including NgVnLinh and NCTru.
        pieces = []
        for word in words:
            start = 0
            for i in range(1, len(word)):
                if word[i].isupper():
                    pieces.append(word[start:i])
                    start = i
            pieces.append(word[start:])
        words = pieces
        if len(words) < 2 or not all(w[0].isupper() for w in words):
            return ()
        initials = "".join(w[0] for w in words).casefold()
        candidates = self.codes.get((field, self._fold(initials)), ())
        scores = defaultdict(list)
        for name in candidates:
            full = (self._fold(name) if text.isascii() else name).split()
            if len(full) != len(words):
                continue
            if "." not in text and words[-1] != full[-1] and len(words[-1]) > 1:
                continue
            score = 0
            for short, word in zip(words, full):
                if short.casefold() == word.casefold():
                    score += 3
                elif word.casefold().startswith(short.casefold()):
                    score += 2
                elif words[-1] == full[-1] and short[0] == word[0] and self._ways(short, word):
                    score += 1.5 if short[-1] == word[-1] else 1
                else:
                    break
            else:
                scores[score].append(name)
        return scores[max(scores)] if scores else ()

    def _typos(self, field, key):
        if not 3 <= len(key) <= 40:
            return ()
        found = set(self.edits.get((field, key), ()))
        for i in range(len(key)):
            shorter = key[:i] + key[i+1:]
            found.update(self.exact.get((field, shorter), ()))
            for name in self.edits.get((field, shorter), ()):
                candidate = self._fold("".join(self.TOKEN.findall(name)).casefold())
                if sum(a != b for a, b in zip(candidate, key)) == 1:
                    found.add(name)
        return found

    def _match(self, field, text, marked, fuzzy=True, fold=False):
        words = self.TOKEN.findall(text)
        if not words:
            return 0, ()
        key = "".join(words).casefold()
        folded = self._fold(key)
        # Capitals inside a joined abbreviation carry word boundaries.
        if re.fullmatch(r"[A-Z]+[A-Z][a-z]+", text):
            short = self._short_forms(field, text, words)
            if short:
                return 85, short
        if fuzzy and marked and field == self.STREET and key.isalpha() and any(
            w[0].islower() for w in words
        ) and any(w[0].isupper() for w in words):
            recovered = self._recover(field, words, fold)
            if recovered:
                return 65, recovered
        exact = self.exact.get((field, key)) or self.exact.get((field, folded))
        if exact:
            # Prefer the literal word boundaries before trying a joined name.
            literal = [n for n in exact if n.casefold() == text.strip().casefold()]
            if literal:
                return 100, literal
            original = [n for n in exact if "".join(self.TOKEN.findall(n.casefold())) == key]
            return 100, original or exact
        if field == self.PROVINCE and folded in self.ALIASES:
            return 95, self.exact.get((field, self.ALIASES[folded]), ())
        if len(key) < 2 and not (marked and field == self.PROVINCE):
            return 0, ()
        short = self._short_forms(field, text, words)
        if short:
            return 85, short
        if not fuzzy:
            return 0, ()
        if len(words) >= 2 and len(words) <= 6:
            reverse = "".join(w[0] for w in words).casefold()
            aliases = self.exact.get((field, reverse), ())
            if aliases and all(n.isupper() for n in aliases):
                return 77, aliases
        edits = self._typos(field, folded) if len(key) >= 4 or marked else ()
        if not key.isalpha():
            numbers = re.findall(r"\d+", key)
            edits = [name for name in edits if re.findall(r"\d+", name) == numbers]
        if edits:
            precise = [n for n in edits if abs(len(n.replace(" ", "")) - len(key)) <= 1
                       and sum(a != b for a, b in zip(n.replace(" ", "").casefold(), key)) <= 1]
            # Prefer a literal one-character omission with intact word boundaries.
            omissions = [n for n in edits if len(n) == len(text) + 1
                         and len(n.split()) == len(words)
                         and self._ways(text.casefold(), n.casefold())]
            if omissions:
                return 74, omissions
            if precise and all(w[0].isupper() for w in words):
                return 74, precise
        if (len(words) > 1 or marked) and (not text.isupper() or not key.isalpha()):
            fragments = text.split(" ") if "  " in text or text != text.strip() else words
            recovered = self._recover(field, fragments, fold)
            if recovered:
                return 65, recovered
        if edits:
            return 60, precise or edits
        return 45, self.edges.get((field, key), ())

    def _options(self, raw, fuzzy=True):
        text = raw.strip()
        options = {}
        if not text:
            return options
        literal = self.exact.get((self.STREET, "".join(self.TOKEN.findall(text.casefold()))))
        if self.OTHER.match(text) and not literal:
            return options
        street = text if literal else self.HOUSE.sub("", text)
        if street != text and not self.PREFIX[0].match(street):
            # A date-like street can itself begin with a number.
            for match in re.finditer(r"\s+", text):
                suffix = text[match.end():]
                if (0, "".join(self.TOKEN.findall(suffix.casefold()))) in self.exact:
                    street = suffix
                    break
        for field in range(3):
            value = street if field == self.STREET else text
            prefix = self._marker(field, value)
            if prefix:
                tail = prefix[1]
                if field == self.STREET and not value.isascii() and raw.endswith(" "):
                    tail += " "
                score, names = self._match(field, tail, True, fuzzy, value.isascii())
                if names:
                    options[field] = (score + 25, names)
            score, names = self._match(field, value, False, False)
            if not names and value.isalpha() and value.isupper():
                glued = self.PREFIX[field].match(value)
                if glued and len(glued[1]) >= 2:
                    score, names = self._match(field, glued[1], True, False)
                    score -= 10
            if names and score > options.get(field, (0,))[0]:
                options[field] = (score, names)
        if options or not fuzzy:
            return options
        for field in range(3):
            score, names = self._match(field, street if field == self.STREET else text, False)
            if names:
                options[field] = (score, names)
        return options

    def _rank(self, field, choices, labels):
        if field == self.STREET and self.links:
            supported = [s for s in choices if any(
                (not labels[1] or labels[1] == ward) and (not labels[2] or labels[2] == province)
                for ward, province in self.links.get(s, ()))]
            if supported:
                choices = supported
        if field != self.STREET:
            return sorted(choices)
        return sorted(choices, key=lambda n: (-self.frequency[field, n.split()[0]], n))

    def _segments(self, text):
        """Build a lattice of complete fields when a separator is missing."""
        parts = []
        for chunk in self.SEPARATOR.split(text):
            # A dash can belong to an administrative name.
            if self.DASH.search(chunk) and not any(
                score >= 100 for score, _ in self._options(chunk, fuzzy=False).values()
            ):
                parts.extend(self.DASH.split(chunk))
            else:
                parts.append(chunk)
        for part in parts:
            options = self._options(part)
            words = part.split()
            if len(parts) >= 3 or not 2 <= len(words) <= 25 or any(
                score >= 100 for score, _ in options.values()
            ):
                yield options
                continue
            # A split must explain the whole component, with no repeated field.
            paths = {(0, 0): (0, [])}
            for start in range(len(words)):
                active = [(mask, result) for (end, mask), result in paths.items()
                          if end == start]
                if not active:
                    continue
                for end in range(start+1, min(start+10, len(words))+1):
                    span = " ".join(words[start:end])
                    for field, candidate in self._options(span, fuzzy=False).items():
                        score, _ = candidate
                        if score < 95 and not span.isupper():
                            continue
                        for mask, (total, path) in active:
                            if mask & (1 << field):
                                continue
                            state = end, mask | (1 << field)
                            value = total + score - 80
                            if value > paths.get(state, (-1,))[0]:
                                paths[state] = value, path + [{field: candidate}]
            complete = (v for (end, _), v in paths.items() if end == len(words))
            _, best = max(complete, key=lambda v: v[0], default=(0, []))
            yield from best if len(best) > 1 else [options]

    def process(self, s):
        return self._parse(s)[0]

    def street_candidates(self, s, limit=3):
        """Expose tied street choices for review without changing process()."""
        return self._parse(s)[1][:max(0, limit)]

    def _parse(self, s):
        if not isinstance(s, str) or not s.strip():
            return dict.fromkeys(self.FIELDS, ""), []
        text = unicodedata.normalize("NFKC", s)
        text = re.sub(r"\bq\.?\s*l\.?\s*(\d+\w*)", r"Quốc Lộ \1", text, flags=re.I)
        parts = list(self._segments(text))
        # Maximum-weight assignment with one slot per field. Keep all
        # tied names until ward and province evidence is available.
        states = {0: (0, ((), (), ()))}
        for index, options in enumerate(parts):
            for mask, (total, names) in list(states.items()):
                for field, (score, candidates) in options.items():
                    bit = 1 << field
                    if mask & bit:
                        continue
                    value = total + score + (index == field) + 2 * (field == self.PROVINCE and index == len(parts)-1 and index > 0)
                    if value > states.get(mask | bit, (0,))[0]:
                        updated = names[:field] + (candidates,) + names[field+1:]
                        states[mask | bit] = (value, updated)
        _, choices = max(states.values(), key=lambda item: item[0])
        labels = ["", "", ""]
        streets = []
        for field in (self.PROVINCE, self.WARD, self.STREET):
            if choices[field]:
                ranked = self._rank(field, choices[field], labels)
                labels[field] = ranked[0]
                if field == self.STREET:
                    streets = ranked
        return dict(zip(self.FIELDS, labels)), streets

# Local input files are supplied alongside the notebook.

def _judge_normalize(s: str, context=None):
    return s

EXCEL_FILE = f'{TEAM_NAME}.xlsx'

import json
import time
with open('test.json', encoding='utf-8') as f:
    data = json.load(f)

with open("list_province.txt", encoding='utf-8') as f:
    list_province = f.read().strip().splitlines()

with open("list_ward.txt", encoding='utf-8') as f:
    list_ward = f.read().strip().splitlines()

with open("list_street.txt", encoding='utf-8') as f:
    list_street = f.read().strip().splitlines()

summary_only = True
df = []
solution = Solution(
    list_province=list_province,
    list_ward=list_ward,
    list_street=list_street,
)
timer = []
correct = 0
for test_idx, data_point in enumerate(data):
    address = data_point["address"]

    ok = 0
    try:
        answer = data_point["result"]
        answer["province_normalized"] = _judge_normalize(answer["province"])
        answer["ward_normalized"] = _judge_normalize(answer["ward"])
        answer["street_normalized"] = _judge_normalize(answer["street"])

        start = time.perf_counter_ns()
        result = solution.process(address)
        finish = time.perf_counter_ns()
        timer.append(finish - start)
        result["province_normalized"] = _judge_normalize(result["province"])
        result["ward_normalized"] = _judge_normalize(result["ward"])
        result["street_normalized"] = _judge_normalize(result["street"])

        province_correct = int(answer["province_normalized"] == result["province_normalized"])
        ward_correct = int(answer["ward_normalized"] == result["ward_normalized"])
        street_correct = int(answer["street_normalized"] == result["street_normalized"])
        ok = province_correct + street_correct + ward_correct

        df.append([
            test_idx,
            address,

            answer["province"],
            result["province"],
            answer["province_normalized"],
            result["province_normalized"],
            province_correct,

            answer["ward"],
            result["ward"],
            answer["ward_normalized"],
            result["ward_normalized"],
            ward_correct,

            answer["street"],
            result["street"],
            answer["street_normalized"],
            result["street_normalized"],
            street_correct,

            ok,
            timer[-1] / 1_000_000_000,
        ])
    except Exception as e:
        print(f"{answer = }")
        print(f"{result = }")
        df.append([
            test_idx,
            address,

            answer["province"],
            "EXCEPTION",
            answer["province_normalized"],
            "EXCEPTION",
            0,

            answer["ward"],
            "EXCEPTION",
            answer["ward_normalized"],
            "EXCEPTION",
            0,

            answer["street"],
            "EXCEPTION",
            answer["street_normalized"],
            "EXCEPTION",
            0,

            0,
            0,
        ])
        # any failure count as a zero correct
        pass
    correct += ok


    if not summary_only:
        # responsive stuff
        print(f"Test {test_idx:5d}/{len(data):5d}")
        print(f"Correct: {ok}/3")
        print(f"Time Executed: {timer[-1] / 1_000_000_000:.4f}")


print(f"-"*30)
total = len(data) * 3
score_scale_10 = round(correct / total * 10, 2)
if len(timer) == 0:
    timer = [0]
max_time_sec = round(max(timer) / 1_000_000_000, 4)
avg_time_sec = round((sum(timer) / len(timer)) / 1_000_000_000, 4)

import pandas as pd

df2 = pd.DataFrame(
    [[correct, total, score_scale_10, max_time_sec, avg_time_sec]],
    columns=['correct', 'total', 'score / 10', 'max_time_sec', 'avg_time_sec',],
)

columns = [
    'ID',
    'text',

    'province',
    'province_student',
    'province_normalized',
    'province_student_normalized',
    'province_correct',

    'ward',
    'ward_student',
    'ward_normalized',
    'ward_student_normalized',
    'ward_correct',

    'street',
    'street_student',
    'street_normalized',
    'street_student_normalized',
    'street_correct',

    'total_correct',
    'time_sec',
]

df = pd.DataFrame(df)
df.columns = columns

print(f'{TEAM_NAME = }')
print(f'{EXCEL_FILE = }')
print(df2)

writer = pd.ExcelWriter(EXCEL_FILE, engine='xlsxwriter')
df2.to_excel(writer, index=False, sheet_name='summary')
df.to_excel(writer, index=False, sheet_name='details')
writer.close()
