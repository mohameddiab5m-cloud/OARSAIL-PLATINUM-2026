"""WhatsApp message preparation and optional Cloud API transport for AcademyOSL.
Cloud credentials are read only from environment variables; never persisted in SQLite.
"""
import json, os, re, urllib.request, urllib.error
from urllib.parse import quote

TEMPLATES = {
    "تأكيد الحجز": "مرحبًا {name}، نؤكد تسجيل حجزكم بتاريخ {date}. يسعدنا استقبالكم في أكاديمية OAR N SAIL.",
    "تذكير بالسيشن": "مرحبًا {name}، نذكركم بموعد السيشن بتاريخ {date}. نرجو الحضور في الموعد المحدد.",
    "الاشتراك": "مرحبًا {name}، نود تذكيركم بمتابعة الاشتراك والجلسات المتبقية. للاستفسار تواصلوا مع الأكاديمية.",
    "تكليف تشغيل": "كابتن {name}، نحيطكم علمًا بتكليف تشغيل بتاريخ {date}. يرجى مراجعة الإدارة لتأكيد التفاصيل.",
    "كشف الأجر": "كابتن {name}، كشف مستحقاتكم للفترة {period} جاهز لدى الإدارة.",
    "رسالة عامة": "مرحبًا {name}، {body}",
}

def normalize_phone(phone):
    digits=re.sub(r"[^0-9]", "", str(phone or ""))
    if digits.startswith("00"): digits=digits[2:]
    if digits.startswith("0") and len(digits) in (10,11): digits="20"+digits[1:]
    if not (8 <= len(digits) <= 15): raise ValueError("رقم الهاتف غير صالح. استخدم كود الدولة، مثل 2010xxxxxxx.")
    return digits

def manual_url(phone, message):
    return "https://wa.me/"+normalize_phone(phone)+"?text="+quote(message)

def cloud_configured():
    return bool(os.getenv("WHATSAPP_ACCESS_TOKEN") and os.getenv("WHATSAPP_PHONE_NUMBER_ID"))

def send_cloud_template(phone, template_name, language="ar", components=None):
    """Send an approved WhatsApp template. Requires explicit environment configuration."""
    token=os.getenv("WHATSAPP_ACCESS_TOKEN"); phone_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    version=os.getenv("WHATSAPP_API_VERSION", "v22.0")
    if not token or not phone_id: raise RuntimeError("لم يتم إعداد WhatsApp Cloud API. يلزم رمز وصول ومعرّف رقم الأعمال.")
    payload={"messaging_product":"whatsapp","to":normalize_phone(phone),"type":"template",
             "template":{"name":template_name,"language":{"code":language}}}
    if components: payload["template"]["components"]=components
    req=urllib.request.Request(f"https://graph.facebook.com/{version}/{phone_id}/messages",
        data=json.dumps(payload).encode("utf-8"),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=20) as response: return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode("utf-8",errors="replace")
        raise RuntimeError("رفض واتساب الإرسال: "+detail[:600]) from exc
