"""Electronic document capture and image preparation for OARSAIL.

Scanner access uses Windows Image Acquisition (WIA) through the installed device
 driver. Any WIA-compatible USB/network scanner is discoverable; TWAIN-only
 devices can be used through their vendor's WIA bridge or by importing scans.
"""
from __future__ import annotations

from pathlib import Path
from datetime import datetime
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
import os


def list_wia_scanners():
    """Return installed WIA scanner names. Requires pywin32 on Windows."""
    if os.name != "nt":
        raise RuntimeError("المسح المباشر متاح على Windows من خلال تعريف WIA الخاص بالماسح.")
    try:
        import win32com.client
    except Exception as exc:
        raise RuntimeError("مكوّن الاتصال بالماسح غير مثبت. ثبّت متطلبات Windows ثم أعد المحاولة.") from exc
    manager = win32com.client.Dispatch("WIA.DeviceManager")
    found = []
    for info in manager.DeviceInfos:
        try:
            # WIA device type 1 = scanner
            if int(info.Type) == 1:
                found.append({"id": str(info.DeviceID), "name": str(info.Properties("Name").Value)})
        except Exception:
            continue
    return found


def scan_wia(output_dir, device_id=None, dpi=300, color_mode="color"):
    """Acquire one page using the selected installed WIA scanner."""
    if os.name != "nt":
        raise RuntimeError("المسح المباشر يتطلب Windows.")
    try:
        import win32com.client
    except Exception as exc:
        raise RuntimeError("تعذر تحميل مكوّن WIA. راجع تثبيت متطلبات البرنامج.") from exc
    manager = win32com.client.Dispatch("WIA.DeviceManager")
    infos = [i for i in manager.DeviceInfos if int(i.Type) == 1]
    if not infos:
        raise RuntimeError("لم يتم العثور على ماسح ضوئي معرف في Windows.")
    info = next((i for i in infos if device_id and str(i.DeviceID) == str(device_id)), infos[0])
    device = info.Connect()
    item = device.Items(1)
    # WIA properties: horizontal/vertical resolution, color intent.
    for prop_id, value in ((6147, int(dpi)), (6148, int(dpi)), (6146, 1 if color_mode == "color" else 2)):
        try:
            item.Properties(str(prop_id)).Value = value
        except Exception:
            pass
    image_file = item.Transfer()
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    stamp=f"scan_{datetime.now():%Y%m%d_%H%M%S_%f}"
    raw_path = target / f"{stamp}.bmp"
    path = target / f"{stamp}.jpg"
    image_file.SaveFile(str(raw_path))
    # Normalize the driver's native transfer format to a predictable JPEG.
    with Image.open(raw_path) as scanned:
        scanned.convert("RGB").save(path, "JPEG", quality=95, optimize=True)
    raw_path.unlink(missing_ok=True)
    return path


def process_image(source, destination, *, rotate=0, crop=None, brightness=1.0,
                  contrast=1.0, sharpness=1.0, grayscale=False, black_white=False,
                  dpi=300, quality=92, auto_contrast=False, denoise=False):
    """Non-destructive image processing. crop=(left, top, right, bottom) pixels."""
    with Image.open(source) as original:
        im = ImageOps.exif_transpose(original).copy()
    if crop:
        left, top, right, bottom = map(int, crop)
        w, h = im.size
        left, right = max(0, left), min(w, right)
        top, bottom = max(0, top), min(h, bottom)
        if right <= left or bottom <= top:
            raise ValueError("حدود القص غير صحيحة.")
        im = im.crop((left, top, right, bottom))
    if rotate:
        im = im.rotate(-float(rotate), expand=True, resample=Image.Resampling.BICUBIC, fillcolor="white")
    if auto_contrast:
        im = ImageOps.autocontrast(im)
    if denoise:
        im = im.filter(ImageFilter.MedianFilter(size=3))
    if grayscale or black_white:
        im = ImageOps.grayscale(im)
    if brightness != 1.0:
        im = ImageEnhance.Brightness(im).enhance(float(brightness))
    if contrast != 1.0:
        im = ImageEnhance.Contrast(im).enhance(float(contrast))
    if sharpness != 1.0:
        im = ImageEnhance.Sharpness(im).enhance(float(sharpness))
    if black_white:
        im = im.point(lambda p: 255 if p >= 170 else 0, mode="1")
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ext = dest.suffix.lower()
    if ext == ".pdf":
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.save(dest, "PDF", resolution=int(dpi))
    else:
        if ext in (".jpg", ".jpeg") and im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.save(dest, dpi=(int(dpi), int(dpi)), quality=int(quality), optimize=True)
    return {"path": str(dest), "width": im.width, "height": im.height, "dpi": int(dpi)}


def images_to_pdf(image_paths, destination, dpi=300):
    """Combine scanned image pages into a single multi-page PDF."""
    pages = []
    try:
        for path in image_paths:
            with Image.open(path) as im:
                page = ImageOps.exif_transpose(im).convert("RGB")
                pages.append(page.copy())
        if not pages:
            raise ValueError("أضف صفحة واحدة على الأقل قبل إنشاء PDF.")
        Path(destination).parent.mkdir(parents=True, exist_ok=True)
        pages[0].save(destination, "PDF", resolution=int(dpi), save_all=True, append_images=pages[1:])
        return str(destination)
    finally:
        for page in pages:
            page.close()
