import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class ImportCenterUITests(unittest.TestCase):
    def test_settings_exposes_import_center(self):
        source=(ROOT/'src'/'app.py').read_text(encoding='utf-8')
        self.assertIn('مركز استيراد Access وExcel',source)
        self.assertIn('def import_center(self):',source)
        self.assertIn('import_excel_raw',source)
        self.assertIn('import_access_raw',source)
        self.assertIn('inspect_access_tables',source)
        self.assertIn('حدد الجداول أو الأوراق المطلوب استيرادها',source)
        self.assertIn('import_excel_raw(source,target,sheet_names=names)',source)
        self.assertIn('oar_n_sail_logo.jpg',source)
        self.assertNotIn('Rowing\\nKayaking',source)

    def test_user_guide_documents_safe_import(self):
        guide=(ROOT/'docs'/'USER_GUIDE_AR.md').read_text(encoding='utf-8')
        self.assertIn('ملف مراجعة منفصل',guide)
        self.assertIn('لا تنشئ قيودًا',guide)
        self.assertIn('XLSX',guide)

if __name__=='__main__': unittest.main()
