import unittest
from core.validation import ScriptValidationError, validate_script


class ValidationTests(unittest.TestCase):
    def valid(self):
        return {"title": "حلقة", "summary": "ملخص", "characters": [{"name": "Sami", "look": "red scarf"}],
                "shots": [{"seconds": 3, "visual": "wide shot", "characters": ["Sami"], "dialogue": "مرحبا"}]}

    def test_valid_script(self):
        self.assertEqual(validate_script(self.valid())["title"], "حلقة")

    def test_unknown_character_rejected(self):
        data = self.valid()
        data["shots"][0]["characters"] = ["Unknown"]
        with self.assertRaises(ScriptValidationError):
            validate_script(data)

    def test_invalid_duration_rejected(self):
        data = self.valid()
        data["shots"][0]["seconds"] = 0
        with self.assertRaises(ScriptValidationError):
            validate_script(data)

    def test_duplicate_character_rejected(self):
        data = self.valid()
        data["characters"].append({"name": "Sami", "look": "blue coat"})
        with self.assertRaises(ScriptValidationError):
            validate_script(data)


if __name__ == "__main__":
    unittest.main()
