import sys, tempfile, unittest, sqlite3
from contextlib import closing
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import database as db
from openpyxl import Workbook

class ExcelImportCenterTests(unittest.TestCase):
    def test_access_driver_selection_supports_accdb_and_mdb(self):
        drivers = ["SQL Server", "Microsoft Access Driver (*.mdb, *.accdb)"]
        self.assertEqual(db._access_odbc_driver(drivers), drivers[1])

    def test_access_driver_selection_returns_none_when_missing(self):
        self.assertIsNone(db._access_odbc_driver(["SQL Server", "Excel Driver"]))

    def test_excel_is_previewed_and_copied_to_separate_raw_database(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/'source.xlsx'; target=Path(td)/'review.sqlite'
            wb=Workbook(); ws=wb.active; ws.title='الأعضاء'
            ws.append(['MemberID','الاسم','الهاتف']); ws.append([1,'أحمد','0100']); ws.append([2,'منى','0101'])
            ws2=wb.create_sheet('إيرادات'); ws2.append(['ID','Amount']); ws2.append([1,250])
            wb.save(source)
            summary=db.inspect_excel_workbook(source)
            self.assertEqual(summary['sheet_count'],2)
            self.assertEqual(summary['sheets'][0]['rows'],2)
            report=db.import_excel_raw(source,target)
            self.assertEqual(report['row_count'],3)
            self.assertEqual(report['status'],'COPIED_RAW_NOT_YET_MAPPED')
            self.assertTrue(target.exists())
            self.assertTrue(target.with_name('review_import_report.json').exists())
            with closing(sqlite3.connect(target)) as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM legacy_الأعضاء').fetchone()[0],2)
                self.assertEqual(c.execute('SELECT COUNT(*) FROM legacy_إيرادات').fetchone()[0],1)


    def test_excel_can_import_only_selected_sheets(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/'source.xlsx'; target=Path(td)/'selected.sqlite'
            wb=Workbook(); a=wb.active; a.title='الأعضاء'; a.append(['ID']); a.append([1])
            b=wb.create_sheet('الإيرادات'); b.append(['ID']); b.append([2]); wb.save(source)
            report=db.import_excel_raw(source,target,sheet_names=['الأعضاء'])
            self.assertEqual(report['sheet_count'],1)
            with closing(sqlite3.connect(target)) as c:
                self.assertIsNotNone(c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='legacy_الأعضاء'").fetchone())
                self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='legacy_الإيرادات'").fetchone())

    def test_existing_destination_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/'source.xlsx'; target=Path(td)/'review.sqlite'
            wb=Workbook(); wb.active.append(['A']); wb.save(source)
            target.write_bytes(b'keep')
            with self.assertRaises(FileExistsError): db.import_excel_raw(source,target)
            self.assertEqual(target.read_bytes(),b'keep')

if __name__=='__main__': unittest.main()
