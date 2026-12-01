import itertools
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from Group_01.Group_01 import Solution


DATA_DIR = Path(__file__).resolve().parents[1] / "Group_01"
FIELDS = ("street", "ward", "province")


def address_result(street="", ward="", province=""):
    return {"street": street, "ward": ward, "province": province}


class GraderConfigurationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vocabularies = {
            f"list_{field}": (DATA_DIR / f"public_list_{field}.txt")
            .read_text(encoding="utf-8")
            .strip()
            .splitlines()
            for field in FIELDS
        }

    def setUp(self):
        # Same three inputs as the grader, with a seed for reproducibility.
        self.solution = Solution(**self.vocabularies, random_seed=2026)

    def test_components_can_appear_in_any_order(self):
        parts = ("Phố Yên Phụ", "Phường Tây Hồ", "TP Hà Nội")
        expected = address_result("Yên Phụ", "Tây Hồ", "Hà Nội")
        for order in itertools.permutations(parts):
            address = ", ".join(order)
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_any_component_can_be_missing(self):
        cases = (
            ("Phố Yên Phụ, Phường Tây Hồ", address_result("Yên Phụ", "Tây Hồ")),
            ("Phố Yên Phụ, TP Hà Nội", address_result("Yên Phụ", province="Hà Nội")),
            ("Phường Tây Hồ, TP Hà Nội", address_result(ward="Tây Hồ", province="Hà Nội")),
            ("Phố Yên Phụ", address_result("Yên Phụ")),
            ("Phường Tây Hồ", address_result(ward="Tây Hồ")),
            ("TP Hà Nội", address_result(province="Hà Nội")),
            ("", address_result()),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_recognizes_abbreviated_names_and_route_codes(self):
        cases = (
            ("HCM", address_result(province="Hồ Chí Minh")),
            ("SG", address_result(province="Hồ Chí Minh")),
            ("HN", address_result(province="Hà Nội")),
            ("QL4D", address_result("Quốc Lộ 4D")),
            ("QL.4D", address_result("Quốc Lộ 4D")),
            (
                "Đ. PVC, P. CL, TP. DaN",
                address_result("Phạm Viết Chánh", "Cẩm Lệ", "Đà Nẵng"),
            ),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_recognizes_street_initials_with_numbers(self):
        cases = (
            ("Đ. HA4", "Hải Âu 4"),
            ("Đ. H.A. 4", "Hải Âu 4"),
            ("Đ. TD8", "Thời Đại 8"),
            ("Đ. SD3SV", "Sư Đoàn 3 Sao Vàng"),
            ("Đ. S.D. 3 S.V.", "Sư Đoàn 3 Sao Vàng"),
            ("Đ. SD4SV", ""),
        )
        for address, street in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), address_result(street))

    def test_recovers_an_omitted_number_only_for_a_unique_street_initialism(self):
        cases = (
            (
                "Đ. H.A., P. Nghĩa Trụ, T. Hưng Yên",
                address_result("Hải Âu 4", "Nghĩa Trụ", "Hưng Yên"),
            ),
            (
                "Đ. S.D.S.V., P. Quy Nhơn Đông, T. Gia Lai",
                address_result("Sư Đoàn 3 Sao Vàng", "Quy Nhơn Đông", "Gia Lai"),
            ),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_street_initials_do_not_invent_a_missing_or_incorrect_number(self):
        model = Solution(
            list_street=["Hải Âu 4", "Hải Âu 12", "Tân Lập 15B", "Quốc Lộ 18"],
            list_ward=[],
            list_province=[],
            random_seed=2026,
        )
        cases = (
            ("Đ. H.A.", ""),
            ("Đ. HA12", "Hải Âu 12"),
            ("Đ. HA5", ""),
            ("Đ. TL15B", "Tân Lập 15B"),
            ("Đ. TL15C", ""),
            ("Đ. QL", ""),
        )
        for address, street in cases:
            with self.subTest(address=address):
                self.assertEqual(model.process(address), address_result(street))

    def test_unambiguous_numberless_alias_yields_to_a_regular_street_alias(self):
        model = Solution(
            list_street=["Hải Âu 4", "Hòa An"],
            list_ward=[],
            list_province=[],
            random_seed=2026,
        )
        self.assertEqual(model.process("Đ. H.A."), address_result("Hòa An"))

    def test_ambiguous_abbreviation_returns_a_candidate_from_the_vocabularies(self):
        address = "Ngách 34/9 phốNKV, Phường Việt Hưng, Thành phố Hà Nội"
        allowed = (
            address_result("Nguyễn Khắc Viện", "Việt Hưng", "Hà Nội"),
            address_result("Nguyễn Khoa Vy", "Việt Hưng", "Hà Nội"),
        )
        for seed in (0, 1, 42, 2026):
            with self.subTest(seed=seed):
                solution = Solution(**self.vocabularies, random_seed=seed)
                self.assertIn(solution.process(address), allowed)

    def test_missing_commas_and_special_separators(self):
        expected = address_result("Yên Phụ", "Tây Hồ", "Hà Nội")
        for address in (
            "Phố Yên Phụ Phường Tây Hồ TP Hà Nội",
            "Phố Yên Phụ — Phường Tây Hồ / TP Hà Nội",
        ):
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_recovers_typo_and_missing_initial(self):
        cases = (
            (
                "Đường Lý Sơm, Phường Bồ Đề, TP Hà Nội",
                address_result("Lý Sơn", "Bồ Đề", "Hà Nội"),
            ),
            (
                "355 ặng Xuân Phong, PQuy Nhơn, T Gia Lai",
                address_result("Đặng Xuân Phong", "Quy Nhơn", "Gia Lai"),
            ),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_unknown_component_returns_empty_string(self):
        cases = (
            ("Đường Vô Danh XYZ, TP Đà Nẵng", address_result(province="Đà Nẵng")),
            ("Phường ZZZZZZZZZZ, TP Hà Nội", address_result(province="Hà Nội")),
            ("Tỉnh Đắk Lắk", address_result()),
            ("QL4Z", address_result()),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_accepts_the_example_combination_from_the_screenshot(self):
        address = "Võ Văn Tần, Bãi Cháy, tỉnh Cần Thơ"
        self.assertEqual(
            self.solution.process(address),
            address_result("Võ Văn Tần", "Bãi Cháy", "Cần Thơ"),
        )

    def test_new_format_keeps_numeric_street_name_but_drops_house_number(self):
        self.assertEqual(
            self.solution.process("107 Đường 3 Tháng 2, Hải Châu, Thành phố Đà Nẵng"),
            address_result("3 Tháng 2", "Hải Châu", "Đà Nẵng"),
        )

    def test_current_public_dataset(self):
        dataset = json.loads((DATA_DIR / "public.json").read_text(encoding="utf-8"))
        self.assertTrue(dataset)
        for row in dataset:
            with self.subTest(address=row["address"]):
                self.assertEqual(self.solution.process(row["address"]), row["result"])

    def test_recovers_deleted_letters_in_explicit_components(self):
        cases = (
            (
                "Đường Trần Huy Liệu, Phường Cẩm Lệ, Tỉnh Đ ẵg",
                address_result("Trần Huy Liệu", "Cẩm Lệ", "Đà Nẵng"),
            ),
            (
                "Đường Nguyễn Bỉnh Khiêm, Phường Đ Hi, Tỉnh Quảng Trị",
                address_result("Nguyễn Bỉnh Khiêm", "Đồng Hới", "Quảng Trị"),
            ),
            (
                "Đường T Đạ 8, Phường Nghĩa Trụ, Tỉnh Hưng Yên",
                address_result("Thời Đại 8", "Nghĩa Trụ", "Hưng Yên"),
            ),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_compares_deletion_with_accentless_initials_before_selecting(self):
        self.assertEqual(
            self.solution.process("Đường Đồng Bài 3, Phường Hòa Khánh, Tỉnh ẵng"),
            address_result("Đồng Bài 3", "Hòa Khánh", "Đà Nẵng"),
        )

    def test_prefers_the_original_vietnamese_letters_in_a_deletion_match(self):
        cases = (
            (
                "Đường Trần Hưng Đạo, Phường a Tiế, Tỉnh Lâm Đồng",
                address_result("Trần Hưng Đạo", "Phan Thiết", "Lâm Đồng"),
            ),
            (
                "Đường Đạ lộ Dn Phường P n Tỉnh Chí i",
                address_result("Đại lộ Bình Dương", "Phú An", "Hồ Chí Minh"),
            ),
        )
        for address, expected in cases:
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_distinguishes_remaining_letters_from_explicit_abbreviations(self):
        for ward_text, expected in (
            ("Tn", "Tân An"),
            ("TN", "Tân Ninh"),
            ("t.n.", "Tân Ninh"),
        ):
            with self.subTest(ward=ward_text):
                self.assertEqual(
                    self.solution.process(f"Đường S 2, Phường {ward_text}, Tỉnh n hơ"),
                    address_result("Số 2", expected, "Cần Thơ"),
                )

    def test_scores_marked_components_without_commas(self):
        self.assertEqual(
            self.solution.process("Đường Trần Huy Liệu Phường Cẩm Lệ Tỉnh Đ ẵg"),
            address_result("Trần Huy Liệu", "Cẩm Lệ", "Đà Nẵng"),
        )

    def test_uses_vocabularies_to_split_unmarked_ward_and_province(self):
        expected = address_result("3 Tháng 2", "Hải Châu", "Đà Nẵng")
        for address in (
            "107 Đường 3 Tháng 2, Hải Châu Đà Nẵng",
            "107 Đường 3 Tháng 2 Hải Châu Đà Nẵng",
            "107 Đường 3 Tháng 2 Đà Nẵng Hải Châu",
        ):
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_recovers_marked_name_next_to_known_name_without_comma(self):
        expected = address_result("3 Tháng 2", "Hải Châu", "Đà Nẵng")
        for address in (
            "107 Đường 3 Tháng 2, Hải Châu Tỉnh Đ ẵg",
            "107 Đường 3 Tháng 2, Phường Hải Châu Tỉnh Đ ẵg",
            "107 Đường 3 Tháng 2, Hải Châu TP Đ ẵg",
            "107 Đường 3 Tháng 2, Phường Hả Ch Đà Nẵng",
        ):
            with self.subTest(address=address):
                self.assertEqual(self.solution.process(address), expected)

    def test_does_not_split_ward_name_containing_a_street_marker(self):
        self.assertEqual(
            self.solution.process("Đường Võ Văn Tần Phường Cam Đường Tỉnh Lào Cai"),
            address_result("Võ Văn Tần", "Cam Đường", "Lào Cai"),
        )


class DatabaseContextTests(unittest.TestCase):
    def test_uses_partial_link_from_json_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "address_links.json"
            path.write_text(
                json.dumps([address_result("Nguyễn Dụng", "Đồng Thuận")]),
                encoding="utf-8",
            )
            model = Solution(
                list_street=["Nguyễn Du", "Nguyễn Dụng"],
                list_ward=["Đồng Thuận"],
                list_province=["Quảng Trị"],
                address_links=path,
                random_seed=2026,
            )
        self.assertEqual(
            model.process("Đường guy D Đồng Thuận Quảng Trị"),
            address_result("Nguyễn Dụng", "Đồng Thuận", "Quảng Trị"),
        )

    def test_uses_exact_neighbors_for_ambiguous_deletion_without_commas(self):
        model = Solution(
            list_street=["Nguyễn Du", "Nguyễn Dụng"],
            list_ward=["Đồng Thuận", "Hải Châu"],
            list_province=["Quảng Trị", "Đà Nẵng"],
            address_links=[
                address_result("Nguyễn Dụng", "Đồng Thuận", "Quảng Trị"),
                address_result("Nguyễn Du", "Hải Châu", "Đà Nẵng"),
            ],
            random_seed=2026,
        )
        for address, expected in (
            ("Đường guy D Đồng Thuận Quảng Trị",
             address_result("Nguyễn Dụng", "Đồng Thuận", "Quảng Trị")),
            ("Đường guy D Hải Châu Đà Nẵng",
             address_result("Nguyễn Du", "Hải Châu", "Đà Nẵng")),
            ("Đường Nguyễn Du Đồng Thuận Quảng Trị",
             address_result("Nguyễn Du", "Đồng Thuận", "Quảng Trị")),
            ("Đường guy D Phường Đồng Thuận",
             address_result("Nguyễn Dụng", "Đồng Thuận")),
        ):
            with self.subTest(address=address):
                self.assertEqual(model.process(address), expected)

    def test_explicit_ward_and_city_are_kept_when_database_has_another_city(self):
        solution = Solution(
            list_street=["Võ Văn Tần"],
            list_ward=["Bãi Cháy"],
            list_province=["Cần Thơ", "Quảng Ninh"],
            address_links=[address_result("Võ Văn Tần", "Bãi Cháy", "Quảng Ninh")],
        )
        self.assertEqual(
            solution.process("Đường Võ Văn Tần, Phường Bãi Cháy, TP Cần Thơ"),
            address_result("Võ Văn Tần", "Bãi Cháy", "Cần Thơ"),
        )

    def test_database_link_resolves_ambiguous_street_for_the_given_ward_and_city(self):
        can_tho = address_result("Võ Văn Tần", "Bãi Cháy", "Cần Thơ")
        quang_ninh = address_result("Vũ Văn Toản", "Bãi Cháy", "Quảng Ninh")
        solution = Solution(
            list_street=["Võ Văn Tần", "Vũ Văn Toản"],
            list_ward=["Bãi Cháy"],
            list_province=["Cần Thơ", "Quảng Ninh"],
            address_links=[can_tho, quang_ninh],
            random_seed=2026,
        )
        for address, expected in (
            ("Đ. V.V.T., P. Bãi Cháy, TP Cần Thơ", can_tho),
            ("Đ. V.V.T., P. Bãi Cháy, Tỉnh Quảng Ninh", quang_ninh),
        ):
            with self.subTest(address=address):
                self.assertEqual(solution.process(address), expected)


class NoiseToleranceTests(unittest.TestCase):
    def setUp(self):
        self.solution = Solution(
            list_street=["Hoàng Trung"],
            list_ward=["Bãi Cháy"],
            list_province=["Cần Thơ"],
            random_seed=2026,
        )
        self.expected = address_result("Hoàng Trung", "Bãi Cháy", "Cần Thơ")

    def test_street_with_six_of_ten_letters_deleted(self):
        self.assertEqual(
            self.solution.process("Đường Hog T, Phường Bãi Cháy, TP Cần Thơ"),
            self.expected,
        )

    def test_street_with_six_of_ten_letters_substituted(self):
        # Stress probe for the reported 60% tolerance. Count on the
        # unaccented street only: "Hoang Trung" -> "Zoaxx Xruxx".
        self.assertEqual(
            self.solution.process("Đường Zoaxx Xruxx, Phường Bãi Cháy, TP Cần Thơ"),
            self.expected,
        )
