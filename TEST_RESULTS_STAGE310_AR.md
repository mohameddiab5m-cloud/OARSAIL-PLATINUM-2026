# نتائج اختبارات Stage310

الأمر:
`PYTHONPATH=src pytest -q tests/test_stage308_staff_final_settlement.py tests/test_stage309_staff_settlement_ui.py tests/test_stage310_staff_settlement_accounting.py`

النتيجة: **7 passed**.

شملت الاختبارات: إنشاء المخالصة، تسوية السلف، الصرف الجزئي/الكلي، توازن القيود، تخفيض مصروف الأجور والالتزام عند تسجيل الخصومات، وظهور اختيار حساب الصرف في الواجهة.
