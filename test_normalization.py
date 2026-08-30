import unittest
import datetime
import booking_normalization

class TestBookingNormalization(unittest.TestCase):
    def test_normalize_service_valid(self):
        # Direct matches
        self.assertEqual(booking_normalization.normalize_service("Basic Haircut"), "Basic Haircut")
        self.assertEqual(booking_normalization.normalize_service("Premium Gold Facial"), "Premium Gold Facial")
        
        # Keyword / Substring matches
        self.assertEqual(booking_normalization.normalize_service("hair cut please"), "Basic Haircut")
        self.assertEqual(booking_normalization.normalize_service("haircut"), "Basic Haircut")
        self.assertEqual(booking_normalization.normalize_service("facial"), "Premium Gold Facial")
        self.assertEqual(booking_normalization.normalize_service("eyebrow"), "Eyebrow Threading")
        self.assertEqual(booking_normalization.normalize_service("mani-pedi"), "Mani-Pedi combo")
        self.assertEqual(booking_normalization.normalize_service("gel polish"), "Gel Nail Polish")

    def test_normalize_service_invalid(self):
        # Unmatched services
        self.assertIsNone(booking_normalization.normalize_service("car wash"))
        self.assertIsNone(booking_normalization.normalize_service("massage"))
        self.assertIsNone(booking_normalization.normalize_service(""))

    def test_parse_and_validate_datetime_valid(self):
        # Tomorrow at 15:30 (should be valid and in the future)
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d")
        
        # Explicit time
        res = booking_normalization.parse_and_validate_datetime(f"{tomorrow_str} 15:30")
        self.assertIsNotNone(res)
        self.assertEqual(res.hour, 15)
        self.assertEqual(res.minute, 30)
        
        # Morning slot (defaults to 10:00)
        res_morn = booking_normalization.parse_and_validate_datetime(f"{tomorrow_str} morning")
        self.assertIsNotNone(res_morn)
        self.assertEqual(res_morn.hour, 10)
        self.assertEqual(res_morn.minute, 0)
        
        # Evening slot (defaults to 18:00)
        res_eve = booking_normalization.parse_and_validate_datetime(f"{tomorrow_str} evening")
        self.assertIsNotNone(res_eve)
        self.assertEqual(res_eve.hour, 18)
        
        # Date only (defaults to 10:00)
        res_date = booking_normalization.parse_and_validate_datetime(tomorrow_str)
        self.assertIsNotNone(res_date)
        self.assertEqual(res_date.hour, 10)

    def test_parse_and_validate_datetime_past_rejected(self):
        # Yesterday at 15:30 (should be rejected since it's in the past)
        yesterday = datetime.datetime.now() - datetime.timedelta(days=1)
        yesterday_str = yesterday.strftime("%Y-%m-%d")
        
        res = booking_normalization.parse_and_validate_datetime(f"{yesterday_str} 15:30")
        self.assertIsNone(res)

    def test_parse_and_validate_datetime_business_hours_rejected(self):
        tomorrow = datetime.datetime.now() + datetime.timedelta(days=1)
        tomorrow_str = tomorrow.strftime("%Y-%m-%d")
        
        # 3:00 AM (Outside business hours 10:00 - 20:00)
        res_early = booking_normalization.parse_and_validate_datetime(f"{tomorrow_str} 03:00")
        self.assertIsNone(res_early)
        
        # 9:00 PM (Outside business hours)
        res_late = booking_normalization.parse_and_validate_datetime(f"{tomorrow_str} 21:00")
        self.assertIsNone(res_late)

if __name__ == "__main__":
    unittest.main()
