import unittest
from personal_task_dialog import month_days

class CalendarTests(unittest.TestCase):
    def test_leap_year_and_week_shape(self):
        w=month_days(2028,2)
        self.assertEqual(sorted(d for week in w for d in week if d),list(range(1,30)))
        self.assertTrue(all(len(week)==7 for week in w))
        with self.assertRaises(ValueError): month_days(2026,13)
