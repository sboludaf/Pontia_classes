import unittest
from unittest.mock import patch

from main import calculate_prize, generate_draw


DRAW = {
    "gordo": ["00000"],
    "segundo": ["12345"],
    "tercero": ["22222"],
    "cuarto": ["33333", "44444"],
    "quinto": [f"5000{n}" for n in range(1, 9)],
}


class PrizeTests(unittest.TestCase):
    def test_exact_prizes_and_participation(self):
        self.assertEqual(calculate_prize("00000", 2000, DRAW), (40_000_000, "El Gordo"))
        self.assertEqual(calculate_prize("12345", 500, DRAW), (3_125_000, "Segundo premio"))
        self.assertEqual(calculate_prize("22222", 1, DRAW), (2500, "Tercer premio"))
        self.assertEqual(calculate_prize("33333", 2000, DRAW), (2_000_000, "Cuarto premio"))
        self.assertEqual(calculate_prize("50008", 2000, DRAW), (600_000, "Quinto premio"))

    def test_reintegro_and_no_draw(self):
        self.assertEqual(calculate_prize("78910", 700, DRAW), (700, "Reintegro"))
        self.assertEqual(calculate_prize("78911", 700, DRAW), (0, None))
        self.assertEqual(calculate_prize("00000", 2000, None), (0, None))

    def test_draw_has_distinct_padded_numbers(self):
        with patch("main.secrets.SystemRandom") as rng:
            rng.return_value.sample.return_value = list(range(13))
            draw = generate_draw()
        numbers = [number for group in draw.values() for number in group]
        self.assertEqual(len(numbers), 13)
        self.assertEqual(len(set(numbers)), 13)
        self.assertEqual(numbers[0], "00000")


if __name__ == "__main__":
    unittest.main()
