"""The words a person types, not the words the records use."""
import unittest

from playbook import search


class Words(unittest.TestCase):
    def ids(self, q, **k):
        return [r["id"] for r in search.find(q, **k)]

    def test_same_things_by_other_names(self):
        self.assertIn("customers.refund_wave", self.ids("money back"))
        self.assertIn("payments.hold", self.ids("فلوس محجوزة"))
        self.assertIn("logistics.duty_step", self.ids("الجمارك"))
        self.assertTrue(self.ids("wholesaler DE", kind="supplier"))

    def test_country_code(self):
        self.assertEqual(self.ids("DE")[0], "DE")
        self.assertEqual(search.get("eg")["id"], "EG")
        for r in search.find("wholesaler DE"):
            m = r.get("market") or r.get("markets") or []
            self.assertTrue(not m or {"DE", "GLOBAL"} & {x.upper() for x in ([m] if isinstance(m, str) else m)}, r["id"])

    def test_events_of_one_country(self):
        """HU is a country here, not two letters inside another word."""
        for c in ("HU", "BD"):
            got = search.find(c, kind="event")
            self.assertTrue(got, c)
            self.assertTrue(all(c in r["markets"] for r in got), c)
            days = [str(r.get("date") or r["start"]) for r in got]
            self.assertEqual(days, sorted(days))
        self.assertIn("bd.eid-fitr-2027", [r["id"] for r in search.find("BD", kind="event")])

    def test_one_unknown_word_still_answers(self):
        self.assertTrue(self.ids("refund qqqq"))
        self.assertEqual(self.ids("zzzz qqqq"), [])


if __name__ == "__main__":
    unittest.main()
