TEAM_NAME = 'G_01'

import gc
import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from heapq import nlargest
from math import comb, log, sqrt
from pathlib import Path

class Solution:
    BEAM_WIDTH = 8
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
        r"\d+[a-zđ]?(?:/\d+[a-zđ]?)*\s+)+(?:[a-z]\s+(?=đường\b))?", re.I)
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
        self.street_pairs = Counter()
        self.syllables = set()
        self.street_mentions = Counter()
        self.links = defaultdict(set)
        if isinstance(address_links, (str, Path)):
            address_links = json.loads(Path(address_links).read_text(encoding="utf8"))
        for link in address_links:
            self.links[link["street"]].add((link["ward"], link["province"]))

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
                self.syllables.update(words)
                if field == self.STREET:
                    if len(words) >= 2 and all(w.isalpha() for w in words):
                        self.street_pairs[tuple(words[:2])] += 1
                    parent = re.match(r"^(?:hẻm|ngõ|ngách|kiệt) +\d[\w/.-]* +(?:đường +|phố +)?(.+)$", name, re.I)
                    if parent:
                        self.street_mentions[parent[1]] += 1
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
    def _ways(fragment, word, weighted=False):
        counts = [1] + [0] * len(fragment)
        for ch in word:
            for j in range(len(fragment) - 1, -1, -1):
                if fragment[j] == ch:
                    counts[j+1] += counts[j] * (1.1 if weighted and ch.isupper() else 1)
        return counts[-1]

    @classmethod
    def _matches_fragments(cls, fragments, words, weighted=False):
        counts = [1] + [0] * len(fragments)
        for word in words:
            for i in range(len(fragments) - 1, -1, -1):
                if counts[i]:
                    counts[i+1] += counts[i] * cls._ways(fragments[i], word, weighted)
        return counts[-1]

    def _alignments(self, field, fragments, fold, weighted=False):
        observed = "".join(fragments)
        digits = "".join(c for c in observed if c.isdigit())
        k = sum(c.isalpha() for c in observed)
        minimum = 1 if digits else 2
        if not minimum <= k <= 35 or len(fragments) > self.width[field]:
            return ()
        masks = [-1] + [0] * len(fragments)
        for pos in range(self.width[field]):
            for i in range(min(pos + 1, len(fragments)) - 1, -1, -1):
                masks[i+1] |= masks[i] & self.postings.get((field, pos, fragments[i][:4]), 0)
        sparse = sum(len(f) == 1 for f in fragments) > len(fragments) / 2
        upper = 0.60 if sparse else 0.75
        floor = 0.005 if weighted else 0.01
        for n in range(k + 1, 5*k//2 + 1):
            possible = masks[-1] & self.lengths.get((field, digits, n), 0)
            if not possible:
                continue
            overlap = max(0, min(upper, k/n) - max(0.40, (k-1)/n))
            prior = floor + overlap / (upper - 0.40) + 2 * (k == n - 3*n//5)
            weight = prior / comb(n, k)
            while possible:
                bit = possible & -possible
                possible ^= bit
                name = self.names[field][bit.bit_length()-1]
                value = self._fold(name) if fold else name
                words = value.split() if weighted else self.TOKEN.findall(value)
                ways = self._matches_fragments(fragments, words, weighted)
                if not ways:
                    continue
                score = ways * weight
                if k > 2 * len(fragments):
                    score *= 0.60 ** (len(words) - len(fragments))
                yield name, log(score) if weighted else score

    def _recover(self, field, fragments, fold):
        best = 0
        winners = []
        for name, score in self._alignments(field, fragments, fold):
            if score > best:
                winners = []
                best = score
            if score == best:
                winners.append(name)
        return winners

    class _Initials(tuple):
        pass

    def _short_forms(self, field, text, words):
        code = "".join(words).casefold()
        if (len(words) == 1 and not words[0].istitle()) or all(len(w) == 1 for w in words):
            names = self.codes.get((field, code)) or self.codes.get((field, self._fold(code)), ())
            if names:
                exact = [n for n in names if "".join(w[0] for w in n.split()).casefold() == code]
                return self._Initials(exact or names)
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

    def _looks_complete(self, field, words):
        if len(words) < 2 or not all(w.isalpha() and w.istitle() and len(w) > 1 for w in words):
            return False
        name = " ".join(words)
        if field == self.STREET and name in self.street_mentions:
            return True
        return all(w in self.syllables for w in words)

    def _match(self, field, text, marked, fuzzy=True, fold=False):
        score, names = self._lookup(field, text, marked, fuzzy, fold)
        if field != self.STREET or not marked or not fuzzy or score >= 95:
            return score, names
        parts = text.split()
        if not parts or sum(map(len, parts)) > 32 or not all(w.isalpha() for w in parts):
            return score, names
        if len(parts) == 1 and text.isupper():
            return score, names
        if any(ch.isupper() for w in parts for ch in w[1:]):
            return score, names
        if score == 85 and len(parts[-1]) > 1:
            return score, names
        if (score == 74 and not fold and all(w.istitle() and len(w) >= 2 for w in parts)
                and any(len(n) == len(text.strip()) for n in names)):
            return score, names

        matches = self._alignments(field, parts, fold, weighted=True)
        candidates = nlargest(self.BEAM_WIDTH, matches, key=lambda pair: pair[1])
        if not candidates:
            return score, names
        peak = candidates[0][1]
        ranked = {name: value - peak for name, value in candidates}
        for name in sorted(names):
            ranked.setdefault(name, -1.0)
        return max(score, 65), ranked

    def _lookup(self, field, text, marked, fuzzy, fold):
        words = self.TOKEN.findall(text)
        if not words:
            return 0, ()
        key = "".join(words).casefold()
        folded = self._fold(key)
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
            literal = [n for n in exact if n.casefold() == text.strip().casefold()]
            if literal:
                return 100, literal
            original = [n for n in exact if "".join(self.TOKEN.findall(n.casefold())) == key]
            return 100, original or exact
        if field == self.PROVINCE and folded in self.ALIASES:
            return 95, self.exact.get((field, self.ALIASES[folded]), ())
        if len(key) < 2 and not (marked and field == self.PROVINCE):
            return 0, ()
        if marked and field != self.STREET and self._looks_complete(field, words):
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

    def _street_part(self, text):
        house = self.HOUSE.match(text)
        if not house and not self.PREFIX[self.STREET].match(text):
            return text, ()

        prefix = house[0] if house else ""
        cuts = [0] + [m.end() for m in re.finditer(r"\s+", prefix)]
        matches = []
        for start in cuts:
            candidate = text[start:]
            literal = " ".join(candidate.casefold().split())
            folded = self._fold(literal)
            key = "".join(self.TOKEN.findall(folded))
            for name in self.exact.get((self.STREET, key), ()):
                original = " ".join(name.casefold().split())
                if self._fold(original) == folded:
                    score = (len(literal), original == literal)
                    matches.append((score, candidate, name))

        if not matches:
            return text[len(prefix):], ()
        best, street, _ = max(matches)
        return street, [name for score, _, name in matches if score == best]

    def _options(self, raw, fuzzy=True):
        text = raw.strip()
        options = {}
        if not text:
            return options
        if self.OTHER.match(text):
            key = "".join(self.TOKEN.findall(text.casefold()))
            if (self.STREET, key) not in self.exact:
                return options
        street, exact_streets = self._street_part(text)
        complete_street = street != text and self._looks_complete(self.STREET, street.split())
        for field in range(3):
            if field == self.STREET and exact_streets:
                options[field] = (100, exact_streets)
                continue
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
            if field == self.STREET and complete_street and score < 100:
                continue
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
            if field == self.STREET and complete_street:
                continue
            score, names = self._match(field, street if field == self.STREET else text, False)
            if names:
                options[field] = (score, names)
        return options

    def _rank(self, field, choices, labels):
        initials = isinstance(choices, self._Initials)
        if field == self.STREET and self.links:
            supported = [s for s in choices if any(
                (not labels[1] or labels[1] == ward) and (not labels[2] or labels[2] == province)
                for ward, province in self.links.get(s, ()))]
            if supported:
                choices = supported
        if field != self.STREET:
            return sorted(choices)
        if len(choices) == 1:
            return list(choices)
        same_code = len({tuple(w[0] for w in n.split()) for n in choices}) == 1

        locality = set(" ".join(labels[1:]).split())

        def priority(name):
            words = name.split()
            if not initials:
                mentions = self.street_mentions[name] if same_code else 0
                return -mentions, -self.frequency[field, words[0]], name
            return (
                name not in labels[1:],
                -len(locality.intersection(words)),
                -self.street_pairs[tuple(words[:2])],
                -self.frequency[field, words[0]],
                -self.street_mentions[name],
                name,
            )

        order = sorted(choices, key=priority)
        if initials:
            def evidence(name):
                common = locality.intersection(name.split())
                weight = sum(1 / sqrt(1 + self.frequency[field, w]) for w in sorted(common))
                return name == labels[1], name == labels[2], weight

            order.sort(key=evidence, reverse=True)
        return order

    def _segments(self, text):
        parts = []
        for chunk in self.SEPARATOR.split(text):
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
        return self._parse(s)[1][:max(0, limit)]

    def _parse(self, s):
        if not isinstance(s, str) or not s.strip():
            return dict.fromkeys(self.FIELDS, ""), []
        text = unicodedata.normalize("NFKC", s)
        text = re.sub(r"\bq\.?\s*l\.?\s*(\d+\w*)", r"Quốc Lộ \1", text, flags=re.I)
        parts = list(self._segments(text))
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
        options = [[("", 0)] for _ in self.FIELDS]
        streets = []
        for field in (self.PROVINCE, self.WARD, self.STREET):
            candidates = choices[field]
            if not candidates:
                continue
            ranked = self._rank(field, candidates, labels)
            if isinstance(candidates, dict):
                ranked.sort(key=candidates.get, reverse=True)
                options[field] = [(n, candidates[n]) for n in ranked[:self.BEAM_WIDTH]]
            else:
                options[field] = [(n, -log(i)) for i, n in enumerate(ranked[:self.BEAM_WIDTH], 1)]
            labels[field] = ranked[0]
            if field == self.STREET:
                streets = ranked
        if sum(len(group) > 1 for group in options) >= 2:
            labels = self._decode(options)
            if labels[0] in streets:
                streets.remove(labels[0])
                streets.insert(0, labels[0])
        return dict(zip(self.FIELDS, labels)), streets

    @staticmethod
    def _affinity(a, b):
        if not a or not b:
            return 0
        common = set(a.split()).intersection(b.split())
        return (a == b) + sum(1 / sqrt(1 + len(w)) for w in sorted(common))

    def _decode(self, options):
        beam = [(0, ())]
        for group in reversed(options):
            expanded = []
            for score, path in beam:
                for name, weight in group:
                    support = sum(self._affinity(name, prior) for prior in path)
                    expanded.append((score + weight + support, path + (name,)))
            beam = nlargest(self.BEAM_WIDTH, expanded, key=lambda item: item[0])
        return beam[0][1][::-1]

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
        pass
    correct += ok

    if not summary_only:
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
