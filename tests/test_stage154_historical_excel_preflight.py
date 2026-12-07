import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from openpyxl import Workbook

class HistoricalExcelPreflightTests(unittest.TestCase):
    def test_classifies_and_validates_historical_revenue_sheet(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'history.xlsx'
            wb=Workbook(); ws=wb.active; ws.title='إيرادات'
            ws.append(['تاريخ الإيراد','قيمة الإيراد','اسم العميل','البيان'])
            ws.append(['15/03/2024',250,'أحمد','كاياك'])
            ws.append(['15/03/2024',250,'أحمد','كاياك'])
            wb.save(path)
            report=db.analyze_historical_excel(path)
            sheet=report['sheets'][0]
            self.assertEqual(sheet['suggested_type'],'REVENUE')
            self.assertEqual(sheet['valid_rows'],2)
            self.assertEqual(sheet['possible_duplicates'],1)
            self.assertEqual(sheet['valid_amount_total'],500)
            self.assertEqual(sheet['status'],'REVIEW_REQUIRED')
            self.assertFalse(report['safe_to_post'])

    def test_invalid_dates_and_amounts_are_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'history.xlsx'
            wb=Workbook(); ws=wb.active; ws.title='مصروفات'
            ws.append(['التاريخ','المبلغ'])
            ws.append(['not-a-date',-20])
            ws.append(['2024-02-01','bad'])
            wb.save(path)
            sheet=db.analyze_historical_excel(path)['sheets'][0]
            self.assertEqual(sheet['suggested_type'],'EXPENSE')
            self.assertEqual(sheet['invalid_dates'],1)
            self.assertEqual(sheet['invalid_amounts'],2)
            self.assertEqual(sheet['status'],'REVIEW_REQUIRED')

    def test_unknown_sheet_requires_manual_type_mapping(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'history.xlsx'
            wb=Workbook(); ws=wb.active; ws.title='بيانات قديمة'
            ws.append(['التاريخ','المبلغ']); ws.append(['2023-01-01',100]); wb.save(path)
            sheet=db.analyze_historical_excel(path)['sheets'][0]
            self.assertEqual(sheet['suggested_type'],'UNKNOWN')
            self.assertIn('نوع الحركة غير محدد؛ يلزم اختيار نوع الجدول يدويًا',sheet['issues'])

if __name__=='__main__': unittest.main()
