from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class Stage59BookingFinanceUITests(unittest.TestCase):
    def test_booking_list_exposes_discount_and_deposit_actions(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('"اعتماد الخصم"',app)
        self.assertIn('"تحصيل عربون"',app)
        self.assertIn('def approve_selected_reservation_discount',app)
        self.assertIn('def receive_selected_reservation_deposit',app)
    def test_reception_offers_optional_existing_booking_link(self):
        app=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('ربط بحجز مسبق (اختياري)',app)
        self.assertIn('"reservation_id":reservation_map.get(reservation_var.get())',app)
if __name__=='__main__': unittest.main()
