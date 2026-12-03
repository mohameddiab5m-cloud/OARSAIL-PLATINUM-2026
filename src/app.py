
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, colorchooser
from datetime import date, datetime, timedelta
from pathlib import Path
import sqlite3, json, inspect, shutil, ast, calendar
import os, sys, webbrowser
import database as db
import whatsapp_center as wa
import security_adapter as security

COLORS={"navy":"#123047","blue":"#1f5878","bg":"#edf2f6","white":"#ffffff","muted":"#617585","line":"#d5dfe6"}

def account_display_label(account_code, account_name):
    """Consistent bank/account label across every form and selector."""
    code = str(account_code or "").strip()
    name = str(account_name or "").strip()
    if code == "102":
        return "102 - بنك كريدي أجريكول مصر | حساب الأكاديمية: 11018180253912"
    return f"{code} - {name}"

def rtl_text(value):
    """Shape Arabic text for correct connected glyphs and right-to-left display."""
    text=str(value or "")
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text

def apply_rtl_widget_tree(root):
    """Shape Arabic captions and table text for Tk's non-shaping renderer."""
    try:
        value = root.cget("text")
        if value and any("\u0600" <= ch <= "\u06ff" for ch in str(value)):
            root.configure(text=rtl_text(value))
    except Exception:
        pass
    try:
        if isinstance(root, ttk.Treeview):
            for column in root["columns"]:
                value = root.heading(column, "text")
                if value and any("\u0600" <= ch <= "\u06ff" for ch in str(value)):
                    root.heading(column, text=rtl_text(value))
            for item in root.get_children(""):
                values = list(root.item(item, "values"))
                values = [rtl_text(v) if isinstance(v, str) and any("\u0600" <= ch <= "\u06ff" for ch in v) else v for v in values]
                root.item(item, values=values)
    except Exception:
        pass
    try:
        for child in root.winfo_children():
            apply_rtl_widget_tree(child)
    except Exception:
        pass


def resource_path(*parts):
    """Resolve bundled resources in source and PyInstaller onedir builds."""
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return root.joinpath(*parts)


def current_app_version():
    """Read the exact release version bundled into this running application."""
    try:
        value = resource_path("VERSION.txt").read_text(encoding="utf-8").strip()
        if value:
            return value
    except OSError:
        pass
    return "71.9.151"


APP_VERSION = current_app_version()
APP_STAGE = 369  # Consolidated approved forms and regression guard alignment.


def parse_user_date(value, field_label="التاريخ"):
    """Parse every user-facing date format and return a date object.

    Accepted formats: DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD.
    Storage and database comparisons always use ISO YYYY-MM-DD.
    """
    raw = str(value or "").strip()
    if not raw:
        raise ValueError(f"يرجى إدخال {field_label}.")
    # Parse numeric parts ourselves: Windows strptime/strftime historically
    # differ for years before 1900 and may not zero-pad years below 1000.
    try:
        if "/" in raw:
            parts = raw.split("/")
            if len(parts) != 3 or len(parts[2]) != 4 or not all(p.isdigit() for p in parts):
                raise ValueError
            day, month, year = (int(part) for part in parts)
        elif raw.count("-") == 2:
            parts = raw.split("-")
            if not all(part.isdigit() for part in parts):
                raise ValueError
            if len(parts[0]) == 4:
                year, month, day = (int(part) for part in parts)
            elif len(parts[2]) == 4:
                day, month, year = (int(part) for part in parts)
            else:
                raise ValueError
        else:
            raise ValueError
        return datetime(year, month, day).date()
    except (TypeError, ValueError):
        raise ValueError(f"صيغة {field_label} غير صحيحة. أدخل التاريخ مثل 13-06-2026 أو 31-12-1899.")


def month_period_bounds(year, month):
    """Return inclusive month bounds for any Python-supported calendar year."""
    year, month = int(year), int(month)
    if not 1 <= year <= 9999 or not 1 <= month <= 12:
        raise ValueError("السنة يجب أن تكون من 1 إلى 9999 والشهر من 1 إلى 12.")
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def format_date_dmy(value):
    """Format date parts manually; safe on Windows for years 0001..9999."""
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        value = parse_user_date(value)
    return f"{value.day:02d}-{value.month:02d}-{value.year:04d}"


def format_datetime_display(value):
    """Format ISO date/datetime text without platform-dependent strftime years."""
    raw = str(value or "").strip()
    parsed = datetime.fromisoformat(raw)
    result = format_date_dmy(parsed.date())
    if " " in raw or "T" in raw:
        return f"{result} {parsed.hour:02d}:{parsed.minute:02d}"
    return result


def display_user_date(value):
    """Format stored ISO dates for all Arabic-facing screens."""
    if value in (None, ""):
        return value or ""
    try:
        parsed = parse_user_date(value)
        return format_date_dmy(parsed)
    except (TypeError, ValueError):
        return value


def validate_form_dates(values, fields):
    """Normalize all date-like form fields to ISO before any database write."""
    for field in fields:
        key, label = field[0], field[1]
        if key == "date" or key.endswith("_date") or key in ("date_from", "date_to"):
            raw = str(values.get(key, "") or "").strip()
            if not raw:
                continue
            values[key] = parse_user_date(raw, label).isoformat()
    if values.get("date_from") and values.get("date_to"):
        if parse_user_date(values["date_from"], "تاريخ البداية") > parse_user_date(values["date_to"], "تاريخ النهاية"):
            raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")

class OarActionButton(tk.Button):
    """Consistent high-contrast, bold action button used across all screens."""
    BASE = "#075985"       # deep blue, clearly distinct from cyan form panels
    HOVER = "#087EAD"
    PRESSED = "#064766"
    DISABLED = "#D8DEE3"

    def __init__(self, master=None, **kwargs):
        # All command labels are bold. Keep supplied font size/family where possible.
        supplied_font = kwargs.get("font", ("Segoe UI", 10, "bold"))
        if isinstance(supplied_font, (tuple, list)):
            supplied_font = list(supplied_font)
            # Reduce oversized command labels by one point, preserving a readable 9 pt floor.
            if len(supplied_font) >= 2 and isinstance(supplied_font[1], (int, float)):
                supplied_font[1] = max(9, int(supplied_font[1]) - 1)
            if len(supplied_font) >= 3:
                supplied_font[2] = "bold"
            else:
                supplied_font.append("bold")
            supplied_font = tuple(supplied_font)
        else:
            supplied_font = ("Segoe UI", 9, "bold")
        kwargs["font"] = supplied_font
        # Compact defaults create more room for the actual data on every screen.
        kwargs.setdefault("padx", 7)
        kwargs.setdefault("pady", 4)

        # Normalize light button fills to the common high-contrast action palette.
        # Preserve semantic alert colors (for example the red Exit button).
        light_fills = {"#EAF4F8", "#D5EAF3", "#BFDCE9", "#D8F0FC", "#E8F4FC",
                       "#B9E3F2", "#FFFFFF", "#B9E3F2", "#DDF3FA", "#F2F3F4"}
        requested_bg = str(kwargs.get("bg", self.BASE)).upper()
        if requested_bg in light_fills:
            kwargs["bg"] = self.BASE
            kwargs["fg"] = "#FFFFFF"
            kwargs["activebackground"] = self.HOVER
            kwargs["activeforeground"] = "#FFFFFF"
        else:
            kwargs.setdefault("bg", self.BASE)
            kwargs.setdefault("fg", "#FFFFFF")
            kwargs.setdefault("activebackground", self.PRESSED)
            kwargs.setdefault("activeforeground", "#FFFFFF")
        kwargs.setdefault("relief", "flat")
        kwargs.setdefault("bd", 0)
        kwargs.setdefault("highlightthickness", 1)
        kwargs.setdefault("highlightbackground", "#6CB7D7")
        kwargs.setdefault("highlightcolor", "#B9E9FA")
        kwargs.setdefault("padx", 10)
        kwargs.setdefault("pady", 5)
        super().__init__(master, **kwargs)
        self._normal_bg = self.cget("bg")
        self._normal_fg = self.cget("fg")
        self._normal_relief = self.cget("relief")
        self.bind("<Enter>", self._hover, add="+")
        self.bind("<Leave>", self._leave, add="+")
        self.bind("<ButtonPress-1>", self._press, add="+")
        self.bind("<ButtonRelease-1>", self._release, add="+")
        self.bind("<FocusIn>", self._focus_in, add="+")
        self.bind("<FocusOut>", self._focus_out, add="+")
        self.bind("<Configure>", self._sync_state, add="+")

    def _is_enabled(self):
        return str(self.cget("state")) != "disabled"

    def _hover(self, _event=None):
        if self._is_enabled():
            self.configure(bg=self.HOVER, highlightbackground="#78AFC9")

    def _leave(self, _event=None):
        if self._is_enabled():
            self.configure(bg=self._normal_bg, highlightbackground="#287AA5" if self.focus_get() == self else "#C5D5DE")

    def _press(self, _event=None):
        if self._is_enabled():
            self.configure(bg=self.PRESSED, relief="sunken", pady=4)

    def _release(self, _event=None):
        if self._is_enabled():
            self.configure(relief=self._normal_relief, pady=5)
            if self.winfo_containing(self.winfo_pointerx(), self.winfo_pointery()) == self:
                self.configure(bg=self.HOVER)
            else:
                self.configure(bg=self._normal_bg)

    def _focus_in(self, _event=None):
        self.configure(highlightthickness=2, highlightbackground="#287AA5")

    def _focus_out(self, _event=None):
        self.configure(highlightthickness=1, highlightbackground="#C5D5DE")

    def _sync_state(self, _event=None):
        if not self._is_enabled():
            self.configure(bg=self.DISABLED, fg="#7A858D", cursor="arrow")
        else:
            self.configure(fg=self._normal_fg, cursor="hand2")


class OarStandardToplevel(tk.Toplevel):
    """Shared Windows-friendly shell contract for every application subwindow."""
    def __init__(self, parent=None, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self._oar_restore_geometry = None
        self._oar_was_grabbed = False
        self.resizable(True, True)
        try:
            self.overrideredirect(False)
            self.wm_attributes("-toolwindow", False)
        except tk.TclError:
            pass
        self.bind("<F11>", self._oar_toggle_maximize, add="+")
        self.bind("<Escape>", lambda _e: (self.destroy(), "break")[1], add="+")
        self.bind("<Control-w>", lambda _e: (self.destroy(), "break")[1], add="+")
        self.bind("<Control-W>", lambda _e: (self.destroy(), "break")[1], add="+")
        self.bind("<Unmap>", self._oar_on_unmap, add="+")
        self.bind("<Map>", self._oar_on_map, add="+")
        self.after_idle(self._oar_apply_window_contract)

    def _oar_apply_window_contract(self):
        try:
            if not self.winfo_exists():
                return
            # Windows transient/tool windows hide native minimize/maximize controls.
            try:
                # Tkinter's transient(None) is a getter, not a reset. Clear the
                # WM transient parent explicitly so Windows shows native
                # minimize/maximize/restore caption controls on child forms.
                self.tk.call("wm", "transient", self._w, "")
            except tk.TclError:
                pass
            self.overrideredirect(False)
            self.wm_attributes("-toolwindow", False)
            self.resizable(True, True)
            self.update_idletasks()
            geometry = self.geometry()
            match = re.match(r"(\d+)x(\d+)(?:[+-]\d+[+-]\d+)?", geometry)
            if match:
                width, height = int(match.group(1)), int(match.group(2))
                self.minsize(max(520, min(width, 760)), max(380, min(height, 520)))
            if self._oar_restore_geometry is None and self.state() not in ("zoomed", "iconic"):
                self._oar_restore_geometry = geometry
        except (tk.TclError, AttributeError):
            pass

    def _oar_toggle_maximize(self, _event=None):
        try:
            if self.state() == "zoomed":
                self.state("normal")
                if self._oar_restore_geometry:
                    self.geometry(self._oar_restore_geometry)
            else:
                self._oar_restore_geometry = self.geometry()
                self.state("zoomed")
        except tk.TclError:
            pass
        return "break"

    def _oar_on_unmap(self, _event=None):
        try:
            if self.state() == "iconic" and self.grab_current() == self:
                self.grab_release()
                self._oar_was_grabbed = True
        except tk.TclError:
            pass

    def _oar_on_map(self, event=None):
        if event is not None and event.widget is not self:
            return
        if self._oar_was_grabbed:
            self._oar_was_grabbed = False
            self.after(120, self._oar_restore_grab)

    def _oar_restore_grab(self):
        try:
            if self.winfo_exists() and self.state() != "iconic":
                self.grab_set()
        except tk.TclError:
            pass


class FormDialog(OarStandardToplevel):
    """Unified, responsive RTL data-entry dialog used by all standard forms.

    The action bar remains visible, fields are sized by type, and the window
    keeps normal Windows caption controls plus explicit minimize/maximize/
    restore commands.  The vertical canvas scrolls only when the form is too
    long for the available desktop work area.
    """
    def __init__(self,parent,title,fields,on_save,width=900):
        super().__init__(parent)
        self.title(title)
        screen_w,screen_h=self.winfo_screenwidth(),self.winfo_screenheight()
        work_h=max(500,screen_h-120)  # reserve the Windows taskbar and caption area
        form_w=min(max(820,int(width)),max(760,screen_w-70))
        row_height=sum(86 if f[2]=="memo" else 48 for f in fields)
        desired_h=112+row_height+66
        form_h=min(max(500,desired_h),work_h)
        x=max(0,(screen_w-form_w)//2)
        y=max(0,(work_h-form_h)//2)
        self._restore_geometry=f"{form_w}x{form_h}+{x}+{y}"
        self.geometry(self._restore_geometry)
        self.minsize(min(760,form_w),min(480,form_h))
        self.resizable(True,True)
        try:
            self.overrideredirect(False)
            self.wm_attributes("-toolwindow",False)
        except tk.TclError:
            pass
        self.result=None
        self._modal_grab_active=False
        self.configure(bg="#EAF5FC")
        self.protocol("WM_DELETE_WINDOW",self.destroy)

        shell=tk.Frame(self,bg="#EAF5FC")
        shell.pack(fill="both",expand=True)

        header=tk.Frame(shell,bg="#073B70",height=48)
        header.pack(side="top",fill="x")
        header.pack_propagate(False)
        tk.Label(header,text=title,bg="#073B70",fg="#FFFFFF",
                 font=("Segoe UI",13,"bold"),anchor="e").pack(side="right",fill="y",padx=14)
        controls=tk.Frame(header,bg="#073B70")
        controls.pack(side="left",fill="y",padx=7,pady=5)

        def minimize_window():
            try:
                if self._modal_grab_active:
                    self.grab_release(); self._modal_grab_active=False
                self.iconify()
            except tk.TclError:
                pass
        def maximize_window():
            try:
                self.state("zoomed")
            except tk.TclError:
                sw,sh=self.winfo_screenwidth(),self.winfo_screenheight()
                self.geometry(f"{sw}x{sh-48}+0+0")
        def restore_window():
            try:
                self.deiconify(); self.state("normal")
                self.geometry(self._restore_geometry); self.lift()
                self.after(80,self._activate_modal_grab)
            except tk.TclError:
                pass
        for label,callback in (("تصغير",minimize_window),("تكبير",maximize_window),("استعادة",restore_window)):
            OarActionButton(controls,text=label,command=callback,bg="#D7EAF7",fg="#073B70",
                activebackground="#B9D9EC",activeforeground="#073B70",
                font=("Segoe UI",8,"bold"),padx=7,pady=3).pack(side="left",padx=2)

        hint=tk.Frame(shell,bg="#D9EFF9")
        hint.pack(side="top",fill="x")
        tk.Label(hint,text="أدخل البيانات في الحقول المقابلة للعناوين، ثم اختر حفظ. الحقول الطويلة يمكن تمريرها رأسياً.",
                 bg="#D9EFF9",fg="#31566E",font=("Segoe UI",9),anchor="e").pack(fill="x",padx=16,pady=5)

        content_shell=tk.Frame(shell,bg="#EAF5FC")
        content_shell.pack(side="top",fill="both",expand=True)
        canvas=tk.Canvas(content_shell,highlightthickness=0,background="#EAF5FC",borderwidth=0)
        scrollbar=ttk.Scrollbar(content_shell,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right",fill="y")
        canvas.pack(side="left",fill="both",expand=True)
        body=tk.Frame(canvas,bg="#EAF5FC",padx=16,pady=10)
        window_id=canvas.create_window((0,0),window=body,anchor="nw")
        body.bind("<Configure>",lambda _e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window_id,width=e.width))
        def scroll_form(event):
            try:
                delta=getattr(event,"delta",0)
                if delta: canvas.yview_scroll(int(-delta/120),"units")
                elif getattr(event,"num",None)==4: canvas.yview_scroll(-3,"units")
                elif getattr(event,"num",None)==5: canvas.yview_scroll(3,"units")
            except tk.TclError:
                pass
            return "break"
        for widget in (canvas,body):
            widget.bind("<MouseWheel>",scroll_form,add="+")
            widget.bind("<Button-4>",scroll_form,add="+")
            widget.bind("<Button-5>",scroll_form,add="+")
        body.grid_columnconfigure(0,weight=1)
        self.widgets={}
        # Keep every label beside its own field in a centered RTL row.  Rows
        # use natural geometry (not a guessed fixed height), so long Arabic
        # labels, validation hints and multiline notes cannot be clipped.
        row_width=min(720,max(620,form_w-120))
        label_column= row_width-390
        for i,f in enumerate(fields):
            key,label,kind,opts,default=f
            row_bg="#F4FAFE" if i%2==0 else "#EAF5FC"
            row=tk.Frame(body,bg=row_bg,width=row_width,relief="flat",bd=0)
            row.grid(row=i,column=0,sticky="",pady=4)
            row.grid_columnconfigure(0,minsize=390,weight=0)
            row.grid_columnconfigure(1,minsize=label_column,weight=0)
            label_widget=tk.Label(row,text=str(label),bg=row_bg,fg="#102F46",
                font=("Segoe UI",10,"bold"),anchor="e",justify="right",
                wraplength=max(210,label_column-22))
            label_widget.grid(row=0,column=1,sticky="ew",padx=(10,12),pady=8)
            is_date=(key=="date" or key.endswith("_date") or key in ("date_from","date_to"))
            is_numeric=any(x in key.lower() for x in ("amount","cost","balance","quantity","life","percent","rate","code","phone","tax"))
            if kind=="combo":
                w=ttk.Combobox(row,values=opts,state="readonly",width=38,justify="right",takefocus=True)
                if default is not None and default in opts: w.set(default)
                elif opts: w.current(0)
            elif kind=="combo_editable":
                w=ttk.Combobox(row,values=opts,state="normal",width=38,justify="right",takefocus=True)
                if default is not None: w.set(default)
                elif opts: w.current(0)
            elif kind=="text" and "اسم الكابتن" in str(label):
                # Captain create/edit forms remain free-typing, but also show canonical suggestions.
                w=ttk.Combobox(row,values=[],state="normal",width=34,justify="right",takefocus=True)
                if default is not None: w.set(str(default))
            elif kind=="memo":
                w=tk.Text(row,width=34,height=3,wrap="word",state="normal",takefocus=True,font=("Segoe UI",10),
                          relief="solid",bd=1,highlightthickness=1,highlightbackground="#B7CCD9")
                if default: w.insert("1.0",default)
            elif kind=="readonly":
                w=ttk.Entry(row,width=32,justify="right",state="normal",takefocus=False,font=("Segoe UI",10))
                if default is not None: w.insert(0,str(default))
                w.configure(state="readonly")
            else:
                field_width=18 if is_date else (22 if is_numeric else 34)
                w=ttk.Entry(row,width=field_width,justify="right",state="normal",takefocus=True,font=("Segoe UI",10))
                if default is not None:
                    w.insert(0,display_user_date(default) if is_date else str(default))
            # The label remains immediately to the right of its input.  The
            # row and body calculate height from the actual widgets, avoiding
            # overlap when Arabic labels wrap to two or three lines.
            w.grid(row=0,column=0,sticky="e",padx=(8,6),pady=7,ipady=4)
            for target in (row,label_widget,w):
                target.bind("<MouseWheel>",scroll_form,add="+")
                target.bind("<Button-4>",scroll_form,add="+")
                target.bind("<Button-5>",scroll_form,add="+")
            self.widgets[key]=(w,kind)
            if (kind in ("combo", "combo_editable") or (kind=="text" and "اسم الكابتن" in str(label))) and ("captain" in str(key).lower() or "كابتن" in str(label)):
                binder=getattr(parent,"attach_captain_name_picker",None)
                if callable(binder):
                    binder(w, opts or [])

        # Fixed footer: Save / Cancel are never pushed below the screen.
        footer=tk.Frame(shell,bg="#D5EAF5",padx=12,pady=8)
        footer.pack(side="bottom",fill="x")
        ttk.Separator(footer,orient="horizontal").pack(fill="x",pady=(0,7))
        buttons=tk.Frame(footer,bg="#D5EAF5")
        buttons.pack(fill="x")
        OarActionButton(buttons,text="حفظ",command=lambda:on_save(self.values(),self),
            bg="#075985",fg="#FFFFFF",font=("Segoe UI",10,"bold"),padx=18,pady=6).pack(side="right",padx=4)
        OarActionButton(buttons,text="إلغاء",command=self.destroy,bg="#647887",fg="#FFFFFF",
            font=("Segoe UI",10,"bold"),padx=16,pady=6).pack(side="right",padx=4)
        if hasattr(parent,"open_workspace_page"):
            def return_to_home():
                if messagebox.askyesno("العودة للقائمة الرئيسية",
                    "سيتم إغلاق نموذج الإدخال دون حفظ البيانات غير المحفوظة. هل تريد المتابعة؟",parent=self):
                    self.destroy(); parent.open_workspace_page("الرئيسية","home")
            OarActionButton(buttons,text="العودة للقائمة الرئيسية",command=return_to_home,
                bg="#DDEAF2",fg="#073B70",font=("Segoe UI",9,"bold"),padx=12,pady=6).pack(side="left",padx=4)
        self.bind("<Escape>",lambda _e:self.destroy())
        self.bind("<F11>",lambda _e:maximize_window())
        self.bind("<Control-s>",lambda _e:(on_save(self.values(),self),"break")[1])
        self.bind("<Control-S>",lambda _e:(on_save(self.values(),self),"break")[1])
        self.bind("<Map>",self._on_form_map,add="+")
        self.after(120,self._activate_modal_grab)
        self.after(160,lambda: apply_rtl_widget_tree(self))

    def _activate_modal_grab(self):
        try:
            if self.winfo_exists() and self.state()!="iconic":
                self.grab_set(); self._modal_grab_active=True
        except tk.TclError:
            pass

    def _on_form_map(self,event=None):
        if event is not None and event.widget is not self:
            return
        self.after(80,self._activate_modal_grab)

    def values(self):
        out={}
        for key,(w,kind) in self.widgets.items():
            out[key]=w.get("1.0","end").strip() if kind=="memo" else w.get().strip()
        return out

class AcademyWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        db.initialize()
        self.last_operation_date = self._load_last_operation_date()
        brand = self.load_branding()
        self.title(f"{brand['program_name']} | {brand['academy_en']}")
        # Start at the largest practical size for the current display without
        # forcing a window larger than the usable desktop area.
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        start_w, start_h = min(1380, max(980, screen_w - 60)), min(850, max(650, screen_h - 100))
        self.geometry(f"{start_w}x{start_h}")
        self.minsize(min(980, screen_w), min(650, screen_h))
        # Match the approved full-desktop revenue workspace and prevent the
        # entry/payment area from being clipped on ordinary Windows displays.
        try:
            self.state("zoomed")
        except Exception:
            pass
        self.configure(bg=COLORS["bg"])
        self.style=ttk.Style(self)
        try:self.style.theme_use("clam")
        except:pass
        self.style.configure("Treeview",rowheight=26,font=("Segoe UI",11),background="#F2F3F4",fieldbackground="#F2F3F4",foreground="#000000")
        self.style.configure("Treeview.Heading",font=("Segoe UI",11,"bold"),foreground="#000000")
        self.style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(7, 4),
                             background="#075985", foreground="#FFFFFF",
                             bordercolor="#064766", focusthickness=2, focuscolor="#39A9D6",
                             relief="flat")
        self.style.configure("ReportAction.TButton",font=("Segoe UI",9),padding=(4,2))
        self.style.map("TButton",
                       background=[("disabled", "#D8DEE3"), ("pressed", "#064766"),
                                   ("active", "#087EAD"), ("focus", "#075985")],
                       foreground=[("disabled", "#7A858D"), ("pressed", "#FFFFFF"),
                                   ("active", "#FFFFFF")],
                       relief=[("pressed", "sunken"), ("!pressed", "flat")],
                       bordercolor=[("focus", "#39A9D6"), ("!focus", "#064766")])
        self.style.configure("TLabel",font=("Segoe UI",12,"bold"),background="#DDF3FA",foreground="#000000")
        self.style.configure("TEntry",font=("Segoe UI",12),foreground="#000000")
        self.style.configure("TCombobox",font=("Segoe UI",12),foreground="#000000")
        self.style.configure("TFrame",background="#DDF3FA")
        self._init_editing_shortcuts()
        self._designer_active = False
        self._designer_selected = None
        self._designer_styles = self._load_designer_styles()
        self.bind_all("<Map>", self._designer_on_widget_map, add="+")
        self.bind_all("<Control-Shift-d>", lambda e: self.start_visual_designer(), add="+")
        self.protocol("WM_DELETE_WINDOW",self.on_close)
        self.user=None
        self.session_id=None
        self.login()

    def _init_editing_shortcuts(self):
        """Enable standard clipboard shortcuts and a right-click edit menu app-wide."""
        self._edit_menu = tk.Menu(self, tearoff=0)
        self._edit_menu.add_command(label="قص", command=lambda: self._edit_action("Cut"))
        self._edit_menu.add_command(label="نسخ", command=lambda: self._edit_action("Copy"))
        self._edit_menu.add_command(label="لصق", command=lambda: self._edit_action("Paste"))
        self._edit_menu.add_separator()
        self._edit_menu.add_command(label="تحديد الكل", command=self._select_all_focused)
        # Let Tk's native Entry/Text/Combobox class bindings handle Ctrl+C/X/V.
        # A bind_all handler runs after the widget-class binding; generating the
        # virtual event again here caused the same clipboard action to execute twice.
        self._tree_copy_menu = tk.Menu(self, tearoff=0)
        self._tree_copy_menu.add_command(label="نسخ الصفوف المحددة", command=self._copy_selected_tree_row)
        self.bind_all("<Control-a>", lambda e: self._shortcut_select_all(), add="+")
        self.bind_all("<Control-A>", lambda e: self._shortcut_select_all(), add="+")
        # Explicitly route Cut/Paste through Tk virtual events. This makes the
        # shortcuts reliable in captain/customer FormDialog entries as well as
        # ordinary workspaces, without relying on keyboard-layout class maps.
        self.bind_all("<Control-x>", lambda e: self._shortcut_action("Cut"), add="+")
        self.bind_all("<Control-X>", lambda e: self._shortcut_action("Cut"), add="+")
        self.bind_all("<Control-v>", lambda e: self._shortcut_action("Paste"), add="+")
        self.bind_all("<Control-V>", lambda e: self._shortcut_action("Paste"), add="+")
        # Ctrl+C remains native for text controls; for data grids it copies the selected row as TSV.
        self.bind_all("<Control-c>", self._shortcut_copy_tree_row, add="+")
        self.bind_all("<Control-C>", self._shortcut_copy_tree_row, add="+")
        self.bind_all("<Button-3>", self._show_edit_menu, add="+")

    def _edit_action(self, action):
        widget = self.focus_get()
        if widget is None:
            return
        try:
            widget.event_generate(f"<<{action}>>")
        except tk.TclError:
            pass

    def _shortcut_action(self, action):
        widget = self.focus_get()
        if widget is None:
            return "break"
        if widget.winfo_class() not in ("Entry", "TEntry", "TCombobox", "Combobox", "Text"):
            return "break"
        self._edit_action(action)
        return "break"

    def _select_all_focused(self):
        widget = self.focus_get()
        if widget is None:
            return
        try:
            if isinstance(widget, tk.Text):
                widget.tag_add("sel", "1.0", "end-1c")
            elif widget.winfo_class() in ("Entry", "TEntry", "TCombobox", "Combobox"):
                widget.selection_range(0, "end")
                widget.icursor("end")
            else:
                widget.event_generate("<<SelectAll>>")
        except (tk.TclError, AttributeError):
            pass

    def _shortcut_select_all(self):
        self._select_all_focused()
        return "break"

    def _copy_selected_tree_row(self):
        """Copy the selected data-grid row as tab-separated text for Excel or another form."""
        widget = self.focus_get()
        if widget is None or widget.winfo_class() != "Treeview":
            return
        try:
            selected = widget.selection()
            if not selected:
                return
            # Copy every selected row in display order as TSV for Excel.
            display_order = [item for item in widget.get_children("") if item in selected]
            ordered = display_order or list(selected)
            rows = []
            for item in ordered:
                values = widget.item(item, "values")
                rows.append("\t".join(str(value) for value in values))
            self.clipboard_clear()
            self.clipboard_append("\n".join(rows))
        except (tk.TclError, AttributeError):
            return

    def _shortcut_copy_tree_row(self, event=None):
        widget = self.focus_get()
        if widget is not None and widget.winfo_class() == "Treeview":
            self._copy_selected_tree_row()
            return "break"
        # Text Entry/Text/Combobox controls retain Tk's native Ctrl+C behavior.
        return None

    def _show_edit_menu(self, event):
        widget = event.widget
        if widget.winfo_class() == "Treeview":
            widget.focus_set()
            row = widget.identify_row(event.y)
            if row:
                widget.selection_set(row)
                widget.focus(row)
            try:
                self._tree_copy_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self._tree_copy_menu.grab_release()
            return "break"
        if widget.winfo_class() in ("Entry", "TEntry", "TCombobox", "Combobox", "Text"):
            widget.focus_set()
            try:
                self._edit_menu.tk_popup(event.x_root, event.y_root)
            finally:
                self._edit_menu.grab_release()
            return "break"

    def conn(self): return db.get_connection()

    def _load_last_operation_date(self):
        """Restore the most recently saved operational date, falling back to today."""
        try:
            with db.get_connection() as c:
                row=c.execute("SELECT setting_value FROM app_settings WHERE setting_key='last_operation_date'").fetchone()
            if row and row["setting_value"]:
                return parse_user_date(row["setting_value"], "تاريخ العملية").isoformat()
        except Exception:
            pass
        return date.today().isoformat()

    def _remember_operation_date(self, values, fields):
        """Persist the date of the latest successfully saved operational form."""
        preferred=("date","revenue_date","expense_date","payment_date","sale_date","session_date")
        allowed={field[0] for field in fields if field[0] in preferred or field[0].endswith("_date")}
        key=next((k for k in preferred if k in allowed and values.get(k)),None)
        if key is None:
            key=next((k for k in allowed if values.get(k)),None)
        if key is None:
            return
        value=parse_user_date(values[key], "تاريخ العملية").isoformat()
        self.last_operation_date=value
        try:
            with self.conn() as c:
                c.execute("INSERT INTO app_settings(setting_key,setting_value) VALUES('last_operation_date',?) "
                          "ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value",(value,))
        except Exception:
            # A preference write must never roll back a successfully committed business transaction.
            pass

    def branding_file(self):
        root = Path.home() / "AppData" / "Roaming" / "OarSailPro"
        root.mkdir(parents=True, exist_ok=True)
        return root / "branding.json"

    def load_branding(self):
        defaults = {"academy_ar": "أكاديمية الرياضات المائية", "academy_en": "OAR N SAIL",
                    "program_name": "OARSAIL PLATINUM 2026 – المتكاملة", "address": "", "phone": "", "email": "", "logo_path": ""}
        try:
            data = json.loads(self.branding_file().read_text(encoding="utf-8"))
            if isinstance(data, dict):
                defaults.update({k: str(v) for k, v in data.items() if k in defaults})
        except (OSError, ValueError, TypeError):
            pass
        return defaults

    def save_branding(self, values):
        # Keep a managed copy of the selected logo so the application does not
        # depend on a temporary Downloads/Desktop path.
        logo_path = (values.get("logo_path") or "").strip()
        if logo_path and Path(logo_path).is_file():
            asset_dir = self.branding_file().parent / "assets"
            asset_dir.mkdir(parents=True, exist_ok=True)
            suffix = Path(logo_path).suffix.lower()
            if suffix not in (".png", ".gif", ".jpg", ".jpeg", ".bmp"):
                raise ValueError("صيغة ملف الشعار غير مدعومة.")
            managed_logo = asset_dir / ("academy_logo" + suffix)
            if Path(logo_path).resolve() != managed_logo.resolve():
                shutil.copy2(logo_path, managed_logo)
            values["logo_path"] = str(managed_logo)
        self.branding_file().write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
        self.title(f"{values['program_name']} | {values['academy_en']}")
        messagebox.showinfo("تم الحفظ", "تم حفظ هوية الأكاديمية ونسخة مستقلة من الشعار. سيتم تحديث الشاشة الرئيسية الآن.")

    def _brand_photo(self, max_size=(150, 90)):
        path = self.load_branding().get("logo_path", "")
        if not path or not Path(path).is_file():
            return None
        try:
            from PIL import Image, ImageTk
            image = Image.open(path).convert("RGBA")
            image.thumbnail(max_size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(image)
        except Exception:
            try:
                # Tk supports GIF and PNG directly on standard Windows builds.
                return tk.PhotoImage(file=path)
            except Exception:
                return None

    def _designer_file(self):
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / "OarSailPro"
        base.mkdir(parents=True, exist_ok=True)
        return base / "form_designer.json"

    def _load_designer_styles(self):
        try:
            return json.loads(self._designer_file().read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _designer_scope_root(self, widget):
        """Return the stable design scope: main window or the popup containing widget."""
        try:
            top = widget.winfo_toplevel()
            return top
        except Exception:
            return self

    def _designer_widget_key(self, widget):
        # Use structural child indexes, not Tk's generated widget path names.
        # Tk path names change whenever a New/Entry dialog is recreated.
        try:
            scope = self._designer_scope_root(widget)
            chain = []
            node = widget
            while node is not scope and node is not None:
                parent = node.master
                if parent is None:
                    break
                try:
                    index = list(parent.winfo_children()).index(node)
                except Exception:
                    index = 0
                chain.append(f"{index}:{node.winfo_class()}")
                node = parent
            chain.reverse()
            caption = ""
            for option in ("text", "label"):
                try:
                    value = widget.cget(option)
                    if value:
                        caption = str(value)[:80]
                        break
                except Exception:
                    pass
            if scope is self:
                scope_name = str(getattr(self, "current_workspace_kind", "app"))
            else:
                try:
                    scope_name = str(scope.title() or scope.winfo_class())
                except Exception:
                    scope_name = scope.winfo_class()
            return f"v2|{scope_name}|{'/'.join(chain)}|{widget.winfo_class()}|{caption}"
        except Exception:
            return f"v2|app|{widget.winfo_class()}"

    def _designer_widget_hidden_alias(self, widget):
        """Stable fallback key for hidden controls recreated in New/Edit dialogs."""
        try:
            scope = self._designer_scope_root(widget)
            chain = []
            node = widget
            while node is not scope and node is not None:
                parent = node.master
                if parent is None:
                    break
                # Keep the parent structure, but omit this widget's volatile sibling index.
                if parent is not scope:
                    try:
                        index = list(parent.master.winfo_children()).index(parent)
                    except Exception:
                        index = 0
                    chain.append(f"{index}:{parent.winfo_class()}")
                node = parent
            chain.reverse()
            caption = ""
            for option in ("text", "label"):
                try:
                    value = widget.cget(option)
                    if value:
                        caption = str(value)[:80]
                        break
                except Exception:
                    pass
            if scope is self:
                scope_name = str(getattr(self, "current_workspace_kind", "app"))
            else:
                try:
                    scope_name = str(scope.title() or scope.winfo_class())
                except Exception:
                    scope_name = scope.winfo_class()
            return f"hidden-v1|{scope_name}|{'/'.join(chain)}|{widget.winfo_class()}|{caption}"
        except Exception:
            return None

    def _apply_saved_designer_styles(self, root=None):
        root = root or self.workspace
        # Revenue entry is a critical operational screen. A stale designer
        # hide/geometry rule can make its fields and Save action flash briefly
        # and then disappear after the delayed workspace style pass. Protect
        # every revenue source (Kayak, Rowing, Ergometer, SUP, etc.), not only
        # Kayak. Saved colors/fonts/sizes remain applicable; saved visibility
        # and geometry rules must never hide or relocate revenue controls.
        protect_revenue_layout = (getattr(self, "current_workspace_kind", None) == "revenues")
        def walk(parent):
            for child in parent.winfo_children():
                key = self._designer_widget_key(child)
                cfg = self._designer_styles.get(key)
                if not cfg:
                    alias = self._designer_widget_hidden_alias(child)
                    alias_cfg = self._designer_styles.get(alias, {}) if alias else {}
                    if alias_cfg.get("hidden"):
                        cfg = alias_cfg
                if cfg:
                    try:
                        if cfg.get("hidden") and not protect_revenue_layout:
                            manager = child.winfo_manager()
                            if manager == "place": child.place_forget()
                            elif manager == "grid": child.grid_remove()
                            elif manager == "pack": child.pack_forget()
                        if "font" in cfg: child.configure(font=tuple(cfg["font"]))
                        for prop in ("bg", "fg", "width", "height"):
                            if prop in cfg: child.configure(**{prop: cfg[prop]})
                        if cfg.get("geometry") and not cfg.get("hidden"):
                            if protect_revenue_layout:
                                pass
                            else:
                                gm, opts = cfg["geometry"][0], cfg["geometry"][1]
                                current = child.winfo_manager()
                                if gm == "place":
                                    if current == "grid": child.grid_forget()
                                    elif current == "pack": child.pack_forget()
                                    child.place_configure(**opts)
                                elif gm == "grid":
                                    if current == "place": child.place_forget()
                                    elif current == "pack": child.pack_forget()
                                    child.grid_configure(**opts)
                                elif gm == "pack":
                                    if current == "place": child.place_forget()
                                    elif current == "grid": child.grid_forget()
                                    child.pack_configure(**opts)
                    except Exception:
                        pass
                walk(child)
        try: walk(root)
        except Exception: pass

    def _designer_is_admin(self):
        """Only the authenticated system administrator may change form layouts."""
        return bool(self.user and self.user.get("role_code") == "ADMIN")

    def start_visual_designer(self):
        """Full-form design mode restricted to the authenticated administrator."""
        if not self._designer_is_admin():
            messagebox.showwarning("صلاحية غير متاحة", "وضع تصميم النماذج متاح لمدير النظام فقط.", parent=self)
            return
        if self._designer_active:
            self._stop_visual_designer()
            return
        self._designer_active = True
        self._designer_selected = None
        self._designer_bar = OarStandardToplevel(self)
        self._designer_bar.title("مصمم النماذج العام")
        self._designer_bar.configure(bg="#EAF5FC")
        self._designer_bar.attributes("-topmost", True)
        self._designer_bar.geometry("920x145+60+50")
        self._designer_original_snapshot = self._designer_capture_form_snapshot()
        self._designer_undo_snapshot = None
        tk.Label(self._designer_bar, text="وضع تصميم النموذج بالكامل — اسحب العنصر لتحريكه، واسحب مع Ctrl لتغيير حجمه، ثم احفظ", bg="#EAF5FC", fg="#123047", font=("Segoe UI", 11, "bold")).pack(pady=5)
        row=tk.Frame(self._designer_bar,bg="#EAF5FC"); row.pack(fill="x",padx=8)
        OarActionButton(row,text="حفظ التعديلات",command=self._designer_save_all,bg="#087A36",fg="white").pack(side="right",padx=3)
        OarActionButton(row,text="معاينة / وضع التشغيل",command=self._designer_stop_preview,bg="#175A85",fg="white").pack(side="right",padx=3)
        OarActionButton(row,text="تراجع",command=self._designer_undo,bg="#64748B",fg="white").pack(side="right",padx=3)
        OarActionButton(row,text="استعادة التصميم الأصلي",command=self._designer_restore_original,bg="#9B2C2C",fg="white").pack(side="right",padx=3)
        OarActionButton(row,text="خصائص العنصر المحدد",command=self._edit_designer_selection,bg="#075985",fg="white").pack(side="right",padx=3)
        OarActionButton(row,text="حذف/إخفاء العنصر المحدد",command=self._designer_delete_selected,bg="#B42318",fg="white").pack(side="right",padx=3)
        OarActionButton(row,text="إنهاء وضع التصميم",command=self._stop_visual_designer,bg="#334155",fg="white").pack(side="left",padx=3)
        self._designer_status=tk.StringVar(value="النموذج بالكامل في وضع التصميم: اسحب أي عنصر بالماوس لتغيير مكانه")
        tk.Label(self._designer_bar,textvariable=self._designer_status,bg="#EAF5FC",fg="#123047").pack(pady=4)
        self._designer_drag_origin = None
        self.bind_all("<Button-1>", self._designer_capture_click, add="+")
        self.bind_all("<B1-Motion>", self._designer_drag_motion, add="+")
        self.bind_all("<Control-B1-Motion>", self._designer_resize_motion, add="+")
        self.bind_all("<ButtonRelease-1>", self._designer_drag_release, add="+")
        self._designer_bar.protocol("WM_DELETE_WINDOW",self._stop_visual_designer)

    def _designer_walk_widgets(self, root=None):
        root = root or self.workspace
        for child in root.winfo_children():
            yield child
            yield from self._designer_walk_widgets(child)

    def _designer_capture_form_snapshot(self):
        snapshot = {}
        try:
            for widget in self._designer_walk_widgets(self.workspace):
                key = self._designer_widget_key(widget)
                item = {"manager": widget.winfo_manager()}
                try:
                    if item["manager"] == "place": item["geometry"] = widget.place_info()
                    elif item["manager"] == "grid": item["geometry"] = widget.grid_info()
                    elif item["manager"] == "pack": item["geometry"] = widget.pack_info()
                except Exception: pass
                try: item["font"] = widget.cget("font")
                except Exception: pass
                for prop in ("bg", "fg", "width", "height"):
                    try: item[prop] = widget.cget(prop)
                    except Exception: pass
                snapshot[key] = item
        except Exception: pass
        return snapshot

    def _designer_save_all(self):
        """Persist the complete current form layout and style outside the finance DB."""
        if not self._designer_is_admin():
            messagebox.showwarning("صلاحية غير متاحة", "حفظ التصميم متاح لمدير النظام فقط.", parent=self)
            return
        try:
            self._designer_file().write_text(
                json.dumps(self._designer_styles, ensure_ascii=False, indent=2),
                encoding="utf-8")
            self._designer_status.set("تم حفظ تعديلات تصميم النموذج بنجاح")
            messagebox.showinfo("حفظ التصميم", "تم حفظ تصميم هذا النموذج. سيظل محفوظًا بعد إغلاق البرنامج.", parent=self._designer_bar)
        except Exception as exc:
            messagebox.showerror("حفظ التصميم", str(exc), parent=self._designer_bar)

    def _designer_stop_preview(self):
        self._designer_save_all()
        self._stop_visual_designer()

    def _designer_undo(self):
        if not self._designer_undo_snapshot:
            self._designer_status.set("لا توجد خطوة سابقة للتراجع عنها")
            return
        self._designer_styles = json.loads(json.dumps(self._designer_undo_snapshot))
        self._apply_saved_designer_styles(self.workspace)
        self._designer_status.set("تم التراجع عن آخر مجموعة تعديلات")

    def _designer_restore_original(self):
        if not self._designer_is_admin():
            messagebox.showwarning("صلاحية غير متاحة", "استعادة التصميم متاحة لمدير النظام فقط.", parent=self)
            return
        if not messagebox.askyesno("استعادة التصميم", "هل تريد استعادة شكل النموذج كما كان عند فتح وضع التصميم؟", parent=self._designer_bar):
            return
        try:
            for widget in self._designer_walk_widgets(self.workspace):
                key = self._designer_widget_key(widget)
                original = self._designer_original_snapshot.get(key, {})
                manager = original.get("manager")
                geometry = original.get("geometry", {})
                current_manager = widget.winfo_manager()
                if current_manager == "place": widget.place_forget()
                elif current_manager == "grid": widget.grid_forget()
                elif current_manager == "pack": widget.pack_forget()
                if manager == "place": widget.place_configure(**geometry)
                elif manager == "grid": widget.grid_configure(**geometry)
                elif manager == "pack": widget.pack_configure(**geometry)
                for prop in ("font", "bg", "fg", "width", "height"):
                    if prop in original:
                        value = original[prop]
                        if prop == "font" and isinstance(value, str): value = value
                        try: widget.configure(**{prop: value})
                        except Exception: pass
            self._designer_styles = {k:v for k,v in self._designer_styles.items()
                                     if not k.startswith(str(self.current_workspace_kind) + "|")}
            self._designer_file().write_text(json.dumps(self._designer_styles, ensure_ascii=False, indent=2), encoding="utf-8")
            self._designer_status.set("تمت استعادة التصميم الأصلي لهذا النموذج")
        except Exception as exc:
            messagebox.showerror("استعادة التصميم", str(exc), parent=self._designer_bar)

    def _designer_capture_click(self,event):
        if not self._designer_active: return
        w=event.widget
        if str(w).startswith(str(self._designer_bar)): return
        if w in (self, getattr(self,"workspace",None)): return
        self._designer_selected=w
        try:
            gm = w.winfo_manager()
            self._designer_drag_origin = (
                event.x_root, event.y_root, w.winfo_x(), w.winfo_y(),
                max(1, w.winfo_width()), max(1, w.winfo_height()))
            self._designer_status.set(
                f"تم تحديد: {w.winfo_class()} — اسحب للتحريك، أو اضغط Ctrl واسحب لتغيير الحجم")
        except Exception:
            self._designer_drag_origin = None
            self._designer_status.set(f"تم تحديد العنصر: {w.winfo_class()}")
        return "break"

    def _designer_prepare_free_position(self, widget):
        """Convert a grid/pack managed widget to pixel placement within its current parent."""
        manager = widget.winfo_manager()
        if manager == "place":
            return
        x, y = widget.winfo_x(), widget.winfo_y()
        width, height = max(1, widget.winfo_width()), max(1, widget.winfo_height())
        if manager == "grid":
            widget.grid_forget()
        elif manager == "pack":
            widget.pack_forget()
        widget.place(x=x, y=y, width=width, height=height)

    def _designer_drag_motion(self, event):
        """Drag any selected form control freely in its own parent."""
        if not self._designer_active or self._designer_selected is None or not self._designer_drag_origin:
            return
        # Ctrl+drag is reserved for resizing; do not let the move handler compete.
        if (getattr(event, "state", 0) & 0x0004):
            return
        w = self._designer_selected
        try:
            if not w.winfo_exists():
                return
            if self._designer_undo_snapshot is None:
                self._designer_undo_snapshot = json.loads(json.dumps(self._designer_styles))
            self._designer_prepare_free_position(w)
            dx = event.x_root - self._designer_drag_origin[0]
            dy = event.y_root - self._designer_drag_origin[1]
            ox, oy = self._designer_drag_origin[2], self._designer_drag_origin[3]
            nx, ny = max(0, ox + dx), max(0, oy + dy)
            w.place_configure(x=nx, y=ny)
            self._designer_status.set("تحريك العنصر — اترك زر الماوس لتثبيت المكان")
        except Exception:
            self._designer_status.set("تعذر تحريك هذا العنصر")

    def _designer_resize_motion(self, event):
        """Hold Ctrl while dragging to resize the selected widget in pixels."""
        if not self._designer_active or self._designer_selected is None or not self._designer_drag_origin:
            return
        w = self._designer_selected
        try:
            if not w.winfo_exists():
                return
            if self._designer_undo_snapshot is None:
                self._designer_undo_snapshot = json.loads(json.dumps(self._designer_styles))
            self._designer_prepare_free_position(w)
            dx = event.x_root - self._designer_drag_origin[0]
            dy = event.y_root - self._designer_drag_origin[1]
            ow, oh = self._designer_drag_origin[4], self._designer_drag_origin[5]
            nw, nh = max(24, ow + dx), max(18, oh + dy)
            w.place_configure(width=nw, height=nh)
            self._designer_status.set("تغيير حجم العنصر — اترك Ctrl والماوس لتثبيت الحجم")
        except Exception:
            self._designer_status.set("تعذر تغيير حجم هذا العنصر")

    def _designer_drag_release(self, event):
        if not self._designer_active or self._designer_selected is None or not self._designer_drag_origin:
            return
        w = self._designer_selected
        try:
            key = self._designer_widget_key(w)
            cfg = self._designer_styles.setdefault(key, {})
            if w.winfo_manager() == "place":
                info = w.place_info()
                cfg["geometry"] = ["place", {
                    "x": int(float(info.get("x", 0))),
                    "y": int(float(info.get("y", 0))),
                    "width": max(1, w.winfo_width()),
                    "height": max(1, w.winfo_height())
                }]
            self._designer_status.set("تم تعديل مكان/حجم العنصر — اضغط «حفظ التعديلات» لحفظه")
        except Exception as exc:
            self._designer_status.set(f"تعذر تثبيت التعديل: {exc}")
        self._designer_drag_origin = None

    def _designer_delete_selected(self):
        """Hide a selected widget persistently; original layout can be restored by admin."""
        if not self._designer_is_admin():
            messagebox.showwarning("صلاحية غير متاحة", "حذف عناصر التصميم متاح لمدير النظام فقط.", parent=self)
            return
        w = self._designer_selected
        if w is None or not w.winfo_exists():
            messagebox.showinfo("مصمم النماذج", "حدد العنصر الذي تريد حذفه أولاً.", parent=self._designer_bar)
            return
        if w in (self, getattr(self, "workspace", None)):
            return
        if not messagebox.askyesno("تأكيد حذف العنصر",
                "سيتم إخفاء العنصر من النموذج وحفظ ذلك في التصميم. يمكنك استعادة التصميم الأصلي لإظهاره مجددًا.\n\nهل تريد المتابعة؟",
                parent=self._designer_bar):
            return
        try:
            self._designer_undo_snapshot = json.loads(json.dumps(self._designer_styles))
            key = self._designer_widget_key(w)
            cfg = self._designer_styles.setdefault(key, {})
            cfg["hidden"] = True
            # Also persist a recreation-stable hidden marker so the control stays
            # hidden when the user opens a fresh revenue-entry window.
            alias = self._designer_widget_hidden_alias(w)
            if alias:
                self._designer_styles.setdefault(alias, {})["hidden"] = True
            manager = w.winfo_manager()
            if manager == "place": w.place_forget()
            elif manager == "grid": w.grid_remove()
            elif manager == "pack": w.pack_forget()
            self._designer_status.set("تم إخفاء العنصر. اضغط حفظ التعديلات لتثبيت الحذف.")
        except Exception as exc:
            messagebox.showerror("حذف العنصر", str(exc), parent=self._designer_bar)

    def _edit_designer_selection(self):
        if not self._designer_is_admin():
            messagebox.showwarning("صلاحية غير متاحة", "تعديل خصائص التصميم متاح لمدير النظام فقط.", parent=self)
            return
        if self._designer_undo_snapshot is None:
            self._designer_undo_snapshot = json.loads(json.dumps(self._designer_styles))
        w=self._designer_selected
        if w is None or not w.winfo_exists():
            messagebox.showinfo("مصمم النماذج","انقر أولاً على الحقل أو الزر الذي تريد تعديله.",parent=self._designer_bar); return
        dlg=OarStandardToplevel(self._designer_bar); dlg.title("خصائص العنصر المحدد"); dlg.grab_set(); dlg.configure(bg="#EAF5FC")
        try: dlg.geometry("500x620")
        except Exception: pass
        try: oldfont=list(w.cget("font"))
        except Exception: oldfont=["Segoe UI",10]
        if len(oldfont)<2: oldfont=["Segoe UI",10]
        # Use real rendered pixel dimensions, not Tk text-character width/height options.
        vars={"width":tk.StringVar(value=str(max(24,w.winfo_width()))),"height":tk.StringVar(value=str(max(18,w.winfo_height()))),"font":tk.StringVar(value=str(oldfont[0])),"size":tk.StringVar(value=str(oldfont[1]))}
        for i,(label,key) in enumerate((("العرض بالبكسل","width"),("الارتفاع بالبكسل","height"),("نوع الخط","font"),("حجم الخط","size"))):
            tk.Label(dlg,text=label,bg="#EAF5FC",anchor="e").pack(fill="x",padx=15,pady=(8,0)); tk.Entry(dlg,textvariable=vars[key],justify="right").pack(fill="x",padx=15)
        colors={"bg":None,"fg":None}
        def choose(which):
            color=colorchooser.askcolor(parent=dlg,title="اختر اللون")[1]
            if color: colors[which]=color
        buttons=tk.Frame(dlg,bg="#EAF5FC"); buttons.pack(pady=12)
        OarActionButton(buttons,text="لون الخلفية",command=lambda:choose("bg")).pack(side="right",padx=5)
        OarActionButton(buttons,text="لون الخط",command=lambda:choose("fg")).pack(side="right",padx=5)
        tk.Label(dlg,text="الموضع: تحريك العنصر بإحداثياته داخل الحاوية",bg="#EAF5FC").pack(pady=5)
        pos=tk.Frame(dlg,bg="#EAF5FC"); pos.pack()
        try:
            gm=w.winfo_manager()
            if gm=="place": x0,y0=w.winfo_x(),w.winfo_y()
            else: x0,y0=0,0
            gridinfo=w.grid_info() if gm=="grid" else {}
            packinfo=w.pack_info() if gm=="pack" else {}
        except Exception: gm=""; gridinfo={}; packinfo={}
        xvar=tk.StringVar(value=str(x0)); yvar=tk.StringVar(value=str(y0))
        rowvar=tk.StringVar(value=str(gridinfo.get("row",0))); colvar=tk.StringVar(value=str(gridinfo.get("column",0)))
        sidevar=tk.StringVar(value=str(packinfo.get("side","top")))
        tk.Label(pos,text="X / العمود",bg="#EAF5FC").pack(side="right"); tk.Entry(pos,textvariable=xvar,width=7).pack(side="right")
        tk.Label(pos,text="Y / الصف",bg="#EAF5FC").pack(side="right"); tk.Entry(pos,textvariable=yvar,width=7).pack(side="right")
        tk.Label(dlg,text="للتحريك: place بالإحداثيات، grid بالصف والعمود، pack بالجانب",bg="#EAF5FC").pack(pady=3)
        tk.Label(dlg,text="صف Grid",bg="#EAF5FC").pack(); tk.Entry(dlg,textvariable=rowvar,width=10).pack()
        tk.Label(dlg,text="عمود Grid",bg="#EAF5FC").pack(); tk.Entry(dlg,textvariable=colvar,width=10).pack()
        tk.Label(dlg,text="جانب Pack (top / bottom / left / right)",bg="#EAF5FC").pack(); tk.Entry(dlg,textvariable=sidevar,width=14).pack()
        def apply():
            cfg={}
            try:
                font=(vars["font"].get().strip() or "Segoe UI",int(vars["size"].get()))
                w.configure(font=font); cfg["font"]=list(font)
            except Exception: pass
            # Convert any geometry manager to free pixel placement before resizing.
            try:
                pixel_width=max(24,int(vars["width"].get()))
                pixel_height=max(18,int(vars["height"].get()))
                self._designer_prepare_free_position(w)
                w.place_configure(width=pixel_width,height=pixel_height)
                current=w.place_info()
                cfg["geometry"]=["place",{
                    "x":int(float(current.get("x",w.winfo_x()))),
                    "y":int(float(current.get("y",w.winfo_y()))),
                    "width":pixel_width,"height":pixel_height
                }]
            except Exception as exc:
                messagebox.showerror("حجم العنصر",f"تعذر تطبيق العرض والارتفاع: {exc}",parent=dlg)
                return
            for prop in ("bg","fg"):
                if colors[prop]:
                    try: w.configure(**{prop:colors[prop]}); cfg[prop]=colors[prop]
                    except Exception: pass
            try:
                x,y=int(xvar.get()),int(yvar.get())
                if gm=="place":
                    w.place_configure(x=x,y=y); cfg["geometry"]=["place",{"x":x,"y":y}]
                elif gm=="grid":
                    row,col=int(rowvar.get()),int(colvar.get())
                    w.grid_configure(row=row,column=col)
                    cfg["geometry"]=["grid",{"row":row,"column":col}]
                elif gm=="pack":
                    side=sidevar.get().strip().lower()
                    if side not in ("top","bottom","left","right"): raise ValueError("جانب Pack يجب أن يكون top أو bottom أو left أو right")
                    w.pack_configure(side=side)
                    cfg["geometry"]=["pack",{"side":side}]
            except Exception: pass
            self._designer_styles[self._designer_widget_key(w)]=cfg
            try: self._designer_file().write_text(json.dumps(self._designer_styles,ensure_ascii=False,indent=2),encoding="utf-8")
            except Exception as exc: messagebox.showerror("حفظ التصميم",str(exc),parent=dlg); return
            dlg.destroy(); self._designer_status.set("تم تطبيق التعديلات وحفظها لهذا النموذج")
        design_actions=tk.Frame(dlg,bg="#EAF5FC"); design_actions.pack(fill="x",padx=15,pady=14)
        OarActionButton(design_actions,text="تطبيق وحفظ التصميم",command=apply,bg="#087A36",fg="white",font=("Segoe UI",10,"bold")).pack(side="right",padx=5)
        OarActionButton(design_actions,text="إلغاء",command=dlg.destroy,bg="#647887",fg="white",font=("Segoe UI",9,"bold")).pack(side="left",padx=5)

    def _stop_visual_designer(self):
        self._designer_active=False
        for sequence in ("<Button-1>", "<B1-Motion>", "<Control-B1-Motion>", "<ButtonRelease-1>"):
            try: self.unbind_all(sequence)
            except Exception: pass
        try: self._designer_bar.destroy()
        except Exception: pass
        self._designer_selected=None

    def clear(self):
        for w in self.winfo_children(): w.destroy()

    def login(self):
        self.clear()
        with self.conn() as c:
            security.initialize(c)
            user_count=c.execute("SELECT COUNT(*) FROM users WHERE is_active=1").fetchone()[0]
        outer=tk.Frame(self,bg="#102F46"); outer.place(relx=0,rely=0,relwidth=1,relheight=1)
        card=tk.Frame(outer,bg="white",padx=58,pady=38,highlightbackground="#D8B45A",highlightthickness=2)
        card.place(relx=.5,rely=.5,anchor="center")
        identity=self.load_branding()
        self._login_logo=self._brand_photo((170,105))
        if self._login_logo:
            tk.Label(card,image=self._login_logo,bg="white").pack(pady=(0,8))
        tk.Label(card,text=identity["academy_en"],font=("Segoe UI",25,"bold"),fg="#102F46",bg="white").pack()
        tk.Label(card,text=identity["academy_ar"],font=("Segoe UI",15,"bold"),fg="#1F5878",bg="white").pack(pady=(4,3))
        tk.Label(card,text=f'{identity["program_name"]}  |  نظام إدارة الأكاديمية',font=("Segoe UI",10),fg=COLORS["muted"],bg="white").pack(pady=(0,22))
        if user_count == 0:
            tk.Label(card,text="إعداد مدير النظام لأول مرة",font=("Segoe UI",13,"bold"),bg="white",fg=COLORS["navy"]).pack(pady=(0,12))
            tk.Label(card,text="اسم المستخدم",bg="white",anchor="e").pack(fill="x")
            self.first_u=ttk.Entry(card,width=34,justify="right"); self.first_u.pack(pady=(3,10))
            tk.Label(card,text="الاسم الكامل",bg="white",anchor="e").pack(fill="x")
            self.first_name=ttk.Entry(card,width=34,justify="right"); self.first_name.pack(pady=(3,10))
            tk.Label(card,text="كلمة المرور (12 حرفًا على الأقل)",bg="white",anchor="e").pack(fill="x")
            self.first_p=ttk.Entry(card,width=34,justify="right",show="*"); self.first_p.pack(pady=(3,10))
            tk.Label(card,text="تأكيد كلمة المرور",bg="white",anchor="e").pack(fill="x")
            self.first_p2=ttk.Entry(card,width=34,justify="right",show="*"); self.first_p2.pack(pady=(3,16))
            ttk.Button(card,text="إنشاء المدير الأول",command=self.create_first_admin).pack(fill="x")
            self.first_p2.bind("<Return>",lambda e:self.create_first_admin()); self.first_u.focus_set()
        else:
            tk.Label(card,text="اسم المستخدم",bg="white",anchor="e").pack(fill="x")
            self.u=ttk.Entry(card,width=34,justify="right"); self.u.pack(pady=(3,12))
            tk.Label(card,text="كلمة المرور",bg="white",anchor="e").pack(fill="x")
            self.p=ttk.Entry(card,width=34,justify="right",show="*"); self.p.pack(pady=(3,18))
            ttk.Button(card,text="تسجيل الدخول",command=self.do_login).pack(fill="x")
            self.p.bind("<Return>",lambda e:self.do_login()); self.u.focus_set()
        tk.Label(card,text=rtl_text("إعداد وتصميم البرنامج: محمد دياب"),
                 font=("Segoe UI",10,"bold"),fg="#1F5878",bg="white").pack(pady=(18,2))
        tk.Label(card,text=rtl_text("موبايل: 01002306665  -  01108018138"),
                 font=("Segoe UI",9),fg=COLORS["muted"],bg="white").pack(pady=(0,2))

    def create_first_admin(self):
        try:
            if self.first_p.get()!=self.first_p2.get(): raise ValueError("كلمتا المرور غير متطابقتين.")
            with self.conn() as c:
                security.create_first_admin(c,self.first_u.get(),self.first_name.get(),self.first_p.get())
            messagebox.showinfo("تم الإعداد","تم إنشاء مدير النظام. سجل الدخول الآن.")
            self.login()
        except Exception as e: messagebox.showerror("تعذر الإعداد",str(e))

    def do_login(self):
        with self.conn() as c: session=security.login(c,self.u.get(),self.p.get())
        if not session:
            messagebox.showerror("تعذر الدخول","اسم المستخدم أو كلمة المرور غير صحيحة أو الحساب موقوف."); return
        self.session_id=session["session_id"]
        with self.conn() as c:
            row=c.execute("SELECT * FROM users WHERE user_id=?",(session["user_id"],)).fetchone()
        self.user=dict(row); self.user["role_code"]=session["role_code"]
        self.dashboard()

    def open_calculator(self):
        """Open a lightweight calculator from the main dashboard without touching accounting data."""
        win=OarStandardToplevel(self)
        win.title("الآلة الحاسبة")
        win.geometry("340x455")
        win.minsize(320,410)
        win.resizable(True,True)
        win.configure(bg="#DDF3FA")
        expression=tk.StringVar(value="0")
        tk.Entry(win,textvariable=expression,justify="right",font=("Segoe UI",20),
                 bg="#FFFFFF",fg="#000000",bd=1,relief="solid",
                 state="readonly",readonlybackground="#FFFFFF").pack(
                     fill="x",padx=14,pady=(16,10),ipady=12)

        def append_value(value):
            current=expression.get()
            if current=="خطأ": current="0"
            if current=="0" and value not in (".","+","-"): current=""
            if value==".":
                tail=current.replace("+"," ").replace("-"," ").replace("*"," ").replace("/"," ").replace("%"," ").split()[-1] if current else ""
                if "." in tail: return
            expression.set(current+value)

        def clear(): expression.set("0")
        def backspace():
            current=expression.get()
            expression.set(current[:-1] if len(current)>1 else "0")

        def calculate():
            try:
                tree=ast.parse(expression.get().strip(),mode="eval")
                def ev(node):
                    if isinstance(node,ast.Expression): return ev(node.body)
                    if isinstance(node,ast.Constant) and type(node.value) in (int,float): return node.value
                    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
                        v=ev(node.operand)
                        return v if isinstance(node.op,ast.UAdd) else -v
                    if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Mod)):
                        a,b=ev(node.left),ev(node.right)
                        if isinstance(node.op,ast.Add): return a+b
                        if isinstance(node.op,ast.Sub): return a-b
                        if isinstance(node.op,ast.Mult): return a*b
                        if isinstance(node.op,ast.Div): return a/b
                        return a%b
                    raise ValueError("عملية غير مدعومة")
                result=ev(tree)
                if isinstance(result,float) and not result.is_integer():
                    expression.set(f"{result:.10f}".rstrip("0").rstrip("."))
                else:
                    expression.set(str(int(result)))
            except Exception:
                expression.set("خطأ")

        keys=[
            [("C",clear),("⌫",backspace),("%",lambda:append_value("%")),("÷",lambda:append_value("/"))],
            [("7",lambda:append_value("7")),("8",lambda:append_value("8")),("9",lambda:append_value("9")),("×",lambda:append_value("*"))],
            [("4",lambda:append_value("4")),("5",lambda:append_value("5")),("6",lambda:append_value("6")),("-",lambda:append_value("-"))],
            [("1",lambda:append_value("1")),("2",lambda:append_value("2")),("3",lambda:append_value("3")),("+",lambda:append_value("+"))],
            [("±",lambda:append_value("-")),("0",lambda:append_value("0")),(".",lambda:append_value(".")),("=",calculate)]
        ]
        pad=tk.Frame(win,bg="#DDF3FA")
        pad.pack(fill="both",expand=True,padx=12,pady=(0,12))
        for r,row in enumerate(keys):
            pad.grid_rowconfigure(r,weight=1)
            for c,(label,command) in enumerate(row):
                pad.grid_columnconfigure(c,weight=1)
                special=label in ("C","⌫","%","÷","×","-","+","=")
                OarActionButton(pad,text=label,command=command,bg="#B9E3F2" if special else "#FFFFFF",
                          fg="#000000",activebackground="#A6D8EB",activeforeground="#000000",
                          font=("Segoe UI",14),relief="flat",bd=0).grid(
                              row=r,column=c,sticky="nsew",padx=3,pady=3,ipady=8)
        calculator_footer=tk.Frame(win,bg="#DDF3FA")
        calculator_footer.pack(side="bottom",fill="x",padx=12,pady=(0,10))
        OarActionButton(calculator_footer,text="إغلاق الآلة الحاسبة",command=win.destroy,
            bg="#075985",fg="#FFFFFF",font=("Segoe UI",9,"bold"),padx=12,pady=5).pack(side="left")
        win.bind("<Return>",lambda _e:calculate())
        win.bind("<Escape>",lambda _e:clear())
        win.bind("<BackSpace>",lambda _e:backspace())
        return win

    def dashboard(self):
        """Native OARSAIL home screen following the approved Nile design.

        The Nile artwork is a scenic center panel only. All navigation rails,
        menus, status controls and actions are real Tk widgets wired to the
        existing workspace routes.
        """
        self.clear()
        self.configure(bg="#DDEFFA")
        self.style.configure("Treeview", rowheight=26, font=("Segoe UI", 10), background="#FFFFFF", fieldbackground="#FFFFFF")
        self.style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        # Keep the same visible command-button treatment on the dashboard and every form.
        self.style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(7, 4),
                             background="#075985", foreground="#FFFFFF",
                             bordercolor="#064766", focusthickness=2, focuscolor="#39A9D6",
                             relief="flat")
        self.style.map("TButton",
                       background=[("disabled", "#D8DEE3"), ("pressed", "#064766"),
                                   ("active", "#087EAD"), ("focus", "#075985")],
                       foreground=[("disabled", "#7A858D"), ("pressed", "#FFFFFF"),
                                   ("active", "#FFFFFF")],
                       relief=[("pressed", "sunken"), ("!pressed", "flat")],
                       bordercolor=[("focus", "#39A9D6"), ("!focus", "#064766")])
        self.style.configure("TLabel", font=("Segoe UI", 10, "bold"))

        shell=tk.Frame(self,bg="#DDEFFA")
        shell.pack(fill="both",expand=True)

        # Top application title bar
        header=tk.Frame(shell,bg="#073B70",height=50,highlightbackground="#2C8BC2",highlightthickness=1)
        header.pack(side="top",fill="x"); header.pack_propagate(False)
        identity=self.load_branding()
        self._header_logo=self._brand_photo((42,42))
        if self._header_logo is None:
            default_logo=resource_path("assets", "oar_n_sail_logo.jpg")
            if default_logo.is_file():
                try:
                    from PIL import Image,ImageTk
                    im=Image.open(default_logo).convert("RGB"); im.thumbnail((42,42),Image.Resampling.LANCZOS)
                    self._header_logo=ImageTk.PhotoImage(im)
                except Exception:
                    self._header_logo=None
        if self._header_logo:
            tk.Label(header,image=self._header_logo,bg="#073B70",bd=0).pack(side="left",padx=(10,7),pady=4)
        tk.Label(header,text="OARSAIL PLATINUM 2026 – المتكاملة",bg="#073B70",fg="white",
                 font=("Segoe UI",16,"bold")).pack(side="left",padx=5)
        tk.Label(header,text=rtl_text(f"الإصدار {APP_VERSION} – المتكاملة"),bg="#073B70",fg="#D6EAF8",
                 font=("Segoe UI",9,"bold")).pack(side="left",padx=10)
        tk.Label(header,text=rtl_text(identity.get("academy_ar","أكاديمية أورسيل للكاياك")),bg="#073B70",fg="white",
                 font=("Segoe UI",11,"bold")).pack(side="right",padx=14)

        # Functional top menu, with each item routed to an existing page/action.
        nav=tk.Frame(shell,bg="#E8F4FC",height=40,highlightbackground="#91C7E8",highlightthickness=1)
        nav.pack(fill="x"); nav.pack_propagate(False)
        nav_items=[
            ("القائمة الرئيسية",lambda:self.open_workspace_page("الرئيسية","home")),
            ("الملف",lambda:self.open_workspace_page("البيانات الأساسية","customers")),
            ("الحجوزات",lambda:self.open_workspace_page("الحجوزات والجدول","reservations")),
            ("الإيرادات",lambda:self.open_workspace_page("سجل الإيرادات","revenues")),
            ("المصروفات",lambda:self.open_workspace_page("سجل المصروفات","expenses")),
            ("الأدوات",self.open_calculator),
            ("الآلة الحاسبة",self.open_calculator),
            ("الإعدادات",lambda:self.open_workspace_page("الإعدادات","settings")),
            ("مساعدة",self.show_user_guide),
        ]
        for label,command in nav_items:
            OarActionButton(nav,text=rtl_text(label),command=command,bg="#E8F4FC",fg="#073B70",
                activebackground="#C7E7F7",activeforeground="#073B70",font=("Segoe UI",9,"bold"),
                padx=6,pady=3,highlightbackground="#C0D9E8").pack(side="right",fill="both",expand=True,padx=2,pady=3)

        body=tk.Frame(shell,bg="#B9E4F7")
        body.pack(fill="both",expand=True)
        body.grid_rowconfigure(0,weight=1)
        body.grid_columnconfigure(0,weight=0,minsize=198)
        body.grid_columnconfigure(1,weight=1,minsize=360)
        body.grid_columnconfigure(2,weight=0,minsize=198)

        left=tk.Frame(body,bg="#0786C2",highlightbackground="#5CC8F1",highlightthickness=2,width=198)
        left.grid(row=0,column=0,sticky="nsew",padx=(3,2),pady=3); left.grid_propagate(False)
        right=tk.Frame(body,bg="#0786C2",highlightbackground="#5CC8F1",highlightthickness=2,width=198)
        right.grid(row=0,column=2,sticky="nsew",padx=(2,3),pady=3); right.grid_propagate(False)

        def side_panel(parent,title,items):
            cap=tk.Frame(parent,bg="#073B70",height=68,highlightbackground="#64C9F4",highlightthickness=1)
            cap.pack(fill="x",padx=5,pady=(5,10)); cap.pack_propagate(False)
            tk.Label(cap,text=rtl_text(title),bg="#073B70",fg="white",font=("Segoe UI",12,"bold"),
                     anchor="center",justify="center",wraplength=178).pack(fill="both",expand=True,padx=7)
            for label,icon,command in items:
                btn=tk.Frame(parent,bg="#D8F0FC",highlightbackground="#A6D7EE",highlightthickness=1)
                btn.pack(fill="x",padx=7,pady=4,ipady=1)
                # Render Arabic menu labels independently from icons.
                # Combining Arabic with emoji in one Tk text string can reverse
                # glyph order on some Windows/Tk builds.
                button_text = rtl_text(label)
                b=OarActionButton(btn,text=button_text,command=command,
                    bg="#D8F0FC",fg="#082D56",activebackground="#B9E5F8",activeforeground="#06294D",
                    font=("Segoe UI",10,"bold"),relief="flat",bd=0,anchor="center",
                    justify="center",wraplength=176,padx=5,pady=6,highlightbackground="#D8F0FC")
                b.pack(fill="both",expand=True,padx=2,pady=1)

        left_items=[
            ("استقبال العملاء","➕",lambda:self.open_workspace_page("استقبال العملاء","reception")),
            ("الحجوزات","▦",lambda:self.open_workspace_page("الحجوزات والجدول","reservations")),
            ("العملاء والأعضاء","♟",lambda:self.open_workspace_page("كل ملفات العملاء","customers")),
            ("إدارة الرحلات","🚣",lambda:self.open_workspace_page("الأنشطة والبرامج","activities")),
            ("الأنشطة والبرامج","◇",lambda:self.open_workspace_page("الأنشطة والبرامج","activities")),
            ("المدربون والمشرفون","♙",lambda:self.open_workspace_page("سجل الكباتن","captains")),
            ("المعدات والقوارب","⛵",lambda:self.open_workspace_page("سجل المراكب","boats")),
            ("العاملون والعمالة","♙",self.show_staff_center),
            ("مركز الاستمارات والطباعة","▤",self.show_forms_print_center),
            ("طلب صيانة جديد","⚙",self.show_maintenance_request_form),
            ("سجل الصيانة والمتابعة","🛠",lambda:self.open_workspace_page("الإعدادات والصيانة","settings")),
        ]
        right_items=[
            ("الإيرادات","▤",lambda:self.open_workspace_page("سجل الإيرادات","revenues")),
            ("المصروفات","♧",lambda:self.open_workspace_page("سجل المصروفات","expenses")),
            ("الانتقالات وبدلات المواصلات","↔",self.show_transport_allowance_form),
            ("السلف","💰",self.add_staff_advance),
            ("استرداد سلفة","↩",self.repay_staff_advance),
            ("الإكراميات","🎁",self.add_gratuity),
            ("عمولات العملاء","٪",self.add_customer_commission),
            ("الحسابات والسندات","▣",lambda:self.open_workspace_page("دفتر اليومية","journal")),
            ("التقارير المالية","▥",lambda:self.open_workspace_page("التقارير المالية","reports")),
            ("إدارة المخزون","▧",lambda:self.open_workspace_page("المخزون والمعدات","equipment")),
            ("إعدادات البرنامج","⚙",lambda:self.open_workspace_page("إعدادات البرنامج","settings")),
            ("نسخ احتياطي","▤",self.backup_manager),
        ]
        side_panel(left,"العمليات والتشغيل",left_items)
        side_panel(right,"الإدارة المالية والإدارية",right_items)

        # Center artwork: actual Nile photo with kayaks and rowing crew.
        center=tk.Frame(body,bg="#0A6CA4",highlightbackground="#73CFF3",highlightthickness=2)
        center.grid(row=0,column=1,sticky="nsew",padx=2,pady=3)
        self.workspace=center
        # Retain shell widgets so the approved revenue screen can switch to its
        # dedicated vertical navigation layout and restore the standard shell.
        self._app_nav=nav
        self._app_body=body
        self._app_left_sidebar=left
        self._app_right_sidebar=right
        self._app_center=center
        self._revenue_sidebar=None
        self._revenue_shell_active=False
        self._nile_original=None
        self._nile_photo=None
        self._nile_resize_job=None
        scenic_path=resource_path("assets","academy_scenic_panel.png")
        try:
            from PIL import Image,ImageTk
            self._nile_original=Image.open(scenic_path).convert("RGB")
            self._nile_label=tk.Label(center,bg="#0B4777",bd=0)
            self._nile_label.pack(fill="both",expand=True)
            center.bind("<Configure>",self._queue_nile_resize,add="+")
            self.after(80,self._render_nile_home_image)
        except Exception:
            self._nile_label=tk.Label(center,text=rtl_text("OARSAIL PLATINUM 2026 – المتكاملة\nمشهد النيل ومراكب الكاياك والتجديف"),
                bg="#0B4777",fg="white",font=("Segoe UI",22,"bold"),justify="center")
            self._nile_label.pack(fill="both",expand=True)

        # Footer status strip
        footer=tk.Frame(shell,bg="#073B70",height=46,highlightbackground="#2B83B7",highlightthickness=1)
        footer.pack(side="bottom",fill="x"); footer.pack_propagate(False)
        role_labels={"ADMIN":"مدير النظام","FINANCE":"مدير مالي","REVENUE":"مسؤول الإيرادات",
                     "EXPENSES":"مسؤول المصروفات","CUSTOMERS":"مسؤول العملاء والاشتراكات"}
        role=role_labels.get(self.user.get("role_code"),self.user.get("role",""))
        username=self.user.get("username") or self.user.get("full_name","")
        tk.Label(footer,text=rtl_text(f"المستخدم: {username}  |  {role}"),bg="#073B70",fg="white",
                 font=("Segoe UI",9,"bold")).pack(side="right",padx=12)
        tk.Label(footer,text=datetime.now().strftime("%d-%m-%Y   %I:%M %p"),bg="#073B70",fg="#D6EAF8",
                 font=("Segoe UI",9,"bold")).pack(side="left",padx=12)
        OarActionButton(footer,text=rtl_text("خروج"),command=self.logout,bg="#B92D35",fg="white",
                 activebackground="#D84B53",font=("Segoe UI",9,"bold"),padx=10,pady=3).pack(side="left",padx=5,pady=5)

    def _queue_nile_resize(self,event=None):
        """Coalesce resize events so the scenic image scales smoothly."""
        if self._nile_resize_job:
            try: self.after_cancel(self._nile_resize_job)
            except Exception: pass
        self._nile_resize_job=self.after(90,self._render_nile_home_image)

    def _render_nile_home_image(self):
        """Fit the approved Nile scene into the center panel without cropping."""
        self._nile_resize_job=None
        if self._nile_original is None or not self._nile_label.winfo_exists():
            return
        width=max(320,self._nile_label.winfo_width())
        height=max(300,self._nile_label.winfo_height())
        try:
            from PIL import Image,ImageTk
            im=self._nile_original.copy()
            im.thumbnail((width,height),Image.Resampling.LANCZOS)
            canvas=Image.new("RGB",(width,height),"#0B4777")
            x=(width-im.width)//2; y=(height-im.height)//2
            canvas.paste(im,(x,y))
            self._nile_photo=ImageTk.PhotoImage(canvas)
            self._nile_label.configure(image=self._nile_photo,text="")
        except Exception:
            pass

    def _build_summary_panel(self,parent):
        today=date.today()
        tk.Label(parent,text="لوحة الملخص المالي",bg="#073B70",fg="white",
                 font=("Segoe UI",13,"bold"),pady=10).pack(fill="x",padx=6,pady=(6,4))
        tk.Label(parent,text=today.strftime("%A  %d-%m-%Y"),bg="#EAF5FC",fg="#073B70",
                 font=("Segoe UI",10,"bold")).pack(fill="x",pady=4)

        selector=tk.Frame(parent,bg="#EAF5FC")
        selector.pack(fill="x",padx=7,pady=(6,2))
        tk.Label(selector,text="الشهر",bg="#EAF5FC",fg="#073B70",
                 font=("Segoe UI",9,"bold")).grid(row=0,column=1,padx=3,sticky="e")
        tk.Label(selector,text="السنة",bg="#EAF5FC",fg="#073B70",
                 font=("Segoe UI",9,"bold")).grid(row=0,column=0,padx=3,sticky="e")
        month_names=["يناير","فبراير","مارس","أبريل","مايو","يونيو",
                     "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        month_var=tk.StringVar(value=month_names[today.month-1])
        year_var=tk.StringVar(value=str(today.year))
        month_box=ttk.Combobox(selector,textvariable=month_var,values=month_names,
                               state="readonly",width=8,justify="center")
        # Keep recent years as suggestions, but allow typing any supported
        # historical/future year (1..9999) instead of imposing a 2020 floor.
        year_values=[str(y) for y in range(max(1,today.year-10),min(9999,today.year+1)+1)]
        year_box=ttk.Combobox(selector,textvariable=year_var,values=year_values,
                              state="normal",width=8,justify="center")
        month_box.grid(row=1,column=1,padx=3,pady=3,sticky="ew")
        year_box.grid(row=1,column=0,padx=3,pady=3,sticky="ew")
        selector.columnconfigure(0,weight=1); selector.columnconfigure(1,weight=1)

        title_var=tk.StringVar()
        tk.Label(parent,textvariable=title_var,bg="#064477",fg="white",
                 font=("Segoe UI",10,"bold"),pady=7).pack(fill="x",padx=6,pady=(5,4))
        metrics=[
            ("إجمالي الإيرادات","#C8F3E5","#08764D"),
            ("إجمالي المصروفات","#FCE0E2","#A32632"),
            ("صافي الفترة","#D8EAFE","#064477"),
            ("مستحقات وافرها","#FFF0C2","#815600")
        ]
        value_labels={}
        for label,bg,fg in metrics:
            card=tk.Frame(parent,bg=bg,highlightbackground="#9EC7E2",highlightthickness=1)
            card.pack(fill="x",padx=8,pady=3)
            tk.Label(card,text=label,bg=bg,fg=fg,font=("Segoe UI",9,"bold")).pack(anchor="e",padx=8,pady=(4,0))
            value=tk.Label(card,text="—",bg=bg,fg="#102F46",font=("Segoe UI",12,"bold"))
            value.pack(anchor="e",padx=8,pady=(1,5))
            value_labels[label]=value

        status_var=tk.StringVar(value="")
        tk.Label(parent,textvariable=status_var,bg="#EAF5FC",fg="#526B7D",
                 font=("Segoe UI",8),wraplength=225,justify="right").pack(fill="x",padx=10,pady=4)
        def refresh_summary(*_):
            try:
                month=month_names.index(month_var.get())+1
                year=int(year_var.get())
                start,end=month_period_bounds(year,month)
                s=db.report_summary(start.isoformat(),end.isoformat())
                waffarha=db.waffarha_outstanding_for_period(start.isoformat(),end.isoformat())
                revenue=float(s.get("activity_collections",0) or 0)+float(s.get("subscriptions",0) or 0)+float(s.get("waffarha_collections",0) or 0)-float(s.get("refunds",0) or 0)
                values={
                    "إجمالي الإيرادات":revenue,
                    "إجمالي المصروفات":float(s.get("expenses",0) or 0),
                    "صافي الفترة":float(s.get("net",0) or 0),
                    "مستحقات وافرها":waffarha
                }
                for label,value in values.items():
                    value_labels[label].configure(text=f"{value:,.2f} ج.م")
                title_var.set(f"الملخص المالي – {month_names[month-1]} {year}")
                status_var.set(f"الفترة من {format_date_dmy(start)} إلى {format_date_dmy(end)}")
            except Exception as exc:
                status_var.set("تعذر تحميل ملخص الشهر المحدد")
                for label,_,_ in metrics:value_labels[label].configure(text="—")
                messagebox.showerror("الملخص المالي",str(exc),parent=self)
        ttk.Button(selector,text="عرض",command=refresh_summary).grid(row=2,column=0,columnspan=2,sticky="ew",padx=3,pady=4)
        month_box.bind("<<ComboboxSelected>>",refresh_summary)
        year_box.bind("<<ComboboxSelected>>",refresh_summary)
        refresh_summary()

        tk.Label(parent,text="تنبيهات ومهام",bg="#064477",fg="white",
                 font=("Segoe UI",10,"bold"),pady=7).pack(fill="x",padx=6,pady=(8,4))
        tk.Label(parent,text="اختر الشهر والسنة لعرض ملخصهما المالي ومتابعة المستحقات.",
                 bg="#EAF5FC",fg="#4A6478",wraplength=225,justify="right",
                 font=("Segoe UI",8)).pack(fill="x",padx=10,pady=5)


    def add_revenue(self):
        """Open the approved visual revenue-entry workspace."""
        if not self.authorize("kayak_revenue", "view"):
            return
        self.open_workspace_page("تسجيل الإيرادات", "revenues")

    def revenue_entry_page(self, parent):
        """Arabic RTL revenue workspace matching the user-approved OARSAIL design."""
        parent.configure(bg="#DDF0FB")
        navy, blue, pale, line = "#073B70", "#075B98", "#E7F4FC", "#A9CDE4"

        # Load live catalog data from the existing database.
        with self.conn() as con:
            activity_rows = con.execute(
                "SELECT activity_id, activity_name, revenue_account_code FROM activities "
                "WHERE is_active=1 AND revenue_account_code IS NOT NULL ORDER BY activity_id"
            ).fetchall()
            # Revenue source selector is activity-aware: do not restrict every
            # activity to Kayak customers. The operator may select any active
            # customer or type a new institutional/group name.
            # Keep these queries aligned with the canonical Stage365 schema:
            # customers has no is_active column, and reservations stores group_name
            # (not entity_name). A schema mismatch here previously aborted page
            # construction before any revenue form widgets were created.
            customers = con.execute(
                "SELECT customer_id, customer_name, phone FROM customers "
                "ORDER BY customer_name"
            ).fetchall()
            reservations = con.execute(
                """SELECT r.reservation_id, r.booking_type, r.group_name,
                          r.participants,
                          COALESCE(c.customer_name,r.group_name,'') AS customer_name
                   FROM reservations r LEFT JOIN customers c USING(customer_id)
                   WHERE r.status IN ('CONFIRMED','OPERATING')
                   ORDER BY r.reservation_id DESC LIMIT 500"""
            ).fetchall()

        activity_by_code = {}
        for row in activity_rows:
            raw = str(row["activity_name"] or "").strip()
            key = raw.upper()
            normalized = raw.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").strip()
            if key in ("KAYAKING", "ROWING", "ERGOMETER", "SUP", "LANCH"):
                activity_by_code[key] = dict(row)
            elif key == "YOGA" or "يوجا" in normalized:
                activity_by_code["YOGA"] = dict(row)
            elif "ايجار مراكب" in normalized or "تاجير المراكب" in normalized:
                activity_by_code["BOAT_RENTAL"] = dict(row)
            elif "ايجار الجيم" in normalized or "تاجير الجيم" in normalized:
                activity_by_code["GYM_RENT"] = dict(row)
            elif "ايرادات اخرى" in normalized:
                activity_by_code["OTHER"] = dict(row)

        shell = tk.Frame(parent, bg="#DDF0FB")
        shell.pack(fill="both", expand=True, padx=8, pady=8)
        top = tk.Frame(shell, bg=navy, height=48)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(top, text="OARSAIL PLATINUM 2026", bg=navy, fg="white",
                 font=("Segoe UI", 13, "bold")).pack(side="left", padx=16)
        tk.Label(top, text="تسجيل الإيرادات", bg=navy, fg="white",
                 font=("Segoe UI", 19, "bold")).pack(side="right", padx=18)

        # Keep the recent-revenue list above the expandable entry workspace.
        # Packing it after an expanding frame pushed it below the visible window
        # on common desktop sizes, making saved rows appear missing.
        recent_box=tk.Frame(shell,bg="#D7EBF8",highlightbackground=line,highlightthickness=1)
        # The recent-operations panel is packed AFTER the entry workspace so it
        # remains at the bottom and receives a generous, visible area.
        recent_title = tk.StringVar(value=rtl_text("آخر إيرادات الكاياك اليوم"))
        tk.Label(recent_box,textvariable=recent_title,bg="#D7EBF8",fg=navy,
                 font=("Segoe UI",11,"bold"),anchor="e").pack(fill="x",padx=8,pady=(4,0))
        recent=tk.Frame(recent_box,bg="#D7EBF8")
        recent.pack(fill="x")
        recent_actions=tk.Frame(recent,bg="#D7EBF8")
        recent_actions.pack(fill="x",padx=6,pady=4)
        recent_list=tk.Frame(recent,bg="#D7EBF8")
        recent_list.pack(fill="x")
        recent_tree={"widget":None}
        recent_search_var=tk.StringVar(value="")
        recent_all_iids={"items":[]}
        # Keep a reference to the active form's save action so the green save
        # button beside "فتح ريت الكباتن" saves the currently selected activity.
        active_revenue_save={"callback":None}
        def save_current_revenue():
            callback=active_revenue_save.get("callback")
            if callable(callback):
                callback()
            else:
                messagebox.showwarning("حفظ الإيراد","افتح نموذج الإيراد أولاً ثم أدخل البيانات.")
        # One authoritative day selector drives the daily dashboard and recent register.
        # Kayak uses the water-entry/operation date; other activities use their form date.
        selected_day={"value":self.last_operation_date or date.today().isoformat()}

        def recent_action_button(label, command, primary=False):
            return OarActionButton(recent_actions,text=label,command=command,
                bg=("#0879B9" if primary else "#EAF5FC"),
                fg=("white" if primary else navy),font=("Segoe UI",9,"bold"),
                padx=9,pady=6).pack(side="right",padx=2)

        # Fast client-side search and record navigation operate on the complete
        # result set currently loaded in the register; they never modify data.
        def filter_recent_rows(*_):
            tree=recent_tree.get("widget")
            if tree is None or not tree.winfo_exists(): return
            needle=recent_search_var.get().strip().casefold()
            for iid in recent_all_iids.get("items",[]):
                if not tree.exists(iid): continue
                values=tree.item(iid,"values")
                haystack=" ".join(str(v) for v in values).casefold()
                if not needle or needle in haystack:
                    tree.reattach(iid,"", "end")
                else:
                    tree.detach(iid)
        def move_recent_selection(where):
            tree=recent_tree.get("widget")
            if tree is None or not tree.winfo_exists(): return
            visible=list(tree.get_children(""))
            if not visible: return
            selected=tree.selection()
            if where=="first": idx=0
            elif where=="last": idx=len(visible)-1
            else:
                try: idx=visible.index(selected[0]) if selected else (0 if where=="next" else len(visible)-1)
                except ValueError: idx=0
                idx=max(0,min(len(visible)-1,idx+(1 if where=="next" else -1)))
            target=visible[idx]
            tree.selection_set(target); tree.focus(target); tree.see(target)
        search_wrap=tk.Frame(recent_actions,bg="#D7EBF8")
        search_wrap.pack(side="right",padx=4)
        tk.Label(search_wrap,text="بحث",bg="#D7EBF8",fg=navy,font=("Segoe UI",9,"bold")).pack(side="right",padx=3)
        search_entry=tk.Entry(search_wrap,textvariable=recent_search_var,width=18,justify="right",font=("Segoe UI",9))
        search_entry.pack(side="right",ipady=4)
        recent_search_var.trace_add("write",filter_recent_rows)
        for label,where in (("الأول","first"),("السابق","prev"),("التالي","next"),("الأخير","last")):
            OarActionButton(recent_actions,text=label,command=lambda w=where:move_recent_selection(w),
                bg="#EAF5FC",fg=navy,font=("Segoe UI",8,"bold"),padx=6,pady=5).pack(side="right",padx=1)

        recent_action_button("جديد",lambda:show_form(current["code"]),True)
        recent_action_button("عرض",lambda:show_recent_revenue_detail())
        recent_action_button("تعديل",lambda:self.edit_selected_record_fields("revenues"))
        recent_action_button("تصحيح التاريخ",lambda:self.correct_selected_record_date("revenues"))
        recent_action_button("حذف",lambda:self.delete_selected_record("REVENUE"))
        recent_action_button("طباعة",lambda:self.print_treeview(recent_tree["widget"],"سجل الإيرادات") if recent_tree["widget"] else None)
        recent_action_button("Excel",lambda:self.export_treeview_xlsx(recent_tree["widget"],"سجل الإيرادات") if recent_tree["widget"] else None)
        recent_action_button("PDF",lambda:self.print_treeview(recent_tree["widget"],"سجل الإيرادات") if recent_tree["widget"] else None)
        recent_action_button("تحديث",lambda:refresh_recent())
        recent_action_button("تسجيل ريت العملية",self.assign_selected_kayak_captain_rates)
        recent_action_button("فتح ريت الكباتن",self.show_kayak_captain_rates,True)
        OarActionButton(recent_actions,text="حفظ الإيراد",command=save_current_revenue,
            bg="#168A45",fg="white",font=("Segoe UI",9,"bold"),
            padx=11,pady=6).pack(side="right",padx=2)

        # Reserve the lower part of the window for the recent-activity register.
        # Pack it before the expanding workspace so it cannot collapse to a thin strip.
        recent_box.pack(side="bottom", fill="x", expand=False, pady=(6,0))
        work = tk.Frame(shell, bg="#DDF0FB")
        work.pack(side="top", fill="both", expand=True, pady=(8, 0))
        work.grid_columnconfigure(0, weight=0, minsize=280)
        work.grid_columnconfigure(1, weight=1)
        work.grid_rowconfigure(0, weight=1)

        source_panel = tk.Frame(work, bg="#E5F2FA", width=280,
                                highlightbackground=line, highlightthickness=1)
        source_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        source_panel.grid_propagate(False)
        tk.Label(source_panel, text="اختر مصدر الإيراد", bg="#D3EAF8", fg=navy,
                 font=("Segoe UI", 15, "bold"), pady=15).pack(fill="x")
        form_panel = tk.Frame(work, bg="#F8FCFF", highlightbackground=line, highlightthickness=1)
        form_panel.grid(row=0, column=1, sticky="nsew")
        form_panel.grid_columnconfigure(0, weight=1)

        # Kayak and Rowing no longer use the legacy generic revenue editor.
        # Their approved dedicated forms are opened below through show_form routing.
        current = {"code": "ERGOMETER"}
        controls = {}

        def field_label(parent_frame, text, row, col):
            tk.Label(parent_frame, text=text, bg="#F8FCFF", fg="#111111",
                     font=("Segoe UI", 9, "bold"), anchor="e").grid(
                         row=row, column=col, sticky="e", padx=3, pady=(2, 0))

        def create_entry(parent_frame, var, row, col, width=18, state="normal"):
            w = tk.Entry(parent_frame, textvariable=var, justify="right", width=width,
                         font=("Segoe UI", 9), relief="solid", bd=1,
                         bg="white", fg="#111111", state=state)
            w.grid(row=row, column=col, sticky="ew", padx=3, pady=(0, 3), ipady=1)
            return w

        def create_combo(parent_frame, var, values, row, col, width=20, state="readonly"):
            w = ttk.Combobox(parent_frame, textvariable=var, values=values,
                             state=state, justify="right", width=width,
                             font=("Segoe UI", 9))
            w.grid(row=row, column=col, sticky="ew", padx=3, pady=(0, 3), ipady=1)
            return w

        def show_recent_revenue_detail():
            tree=recent_tree.get("widget")
            if tree is None or not tree.selection():
                messagebox.showwarning("عرض الإيراد","حدد عملية من سجل الإيرادات أولاً."); return
            vals=tree.item(tree.selection()[0],"values")
            messagebox.showinfo("تفاصيل الإيراد", "\n".join(str(v) for v in vals))

        def refresh_recent():
            for child in recent_list.winfo_children():
                child.destroy()
            selected_code=current.get("code","KAYAKING")
            selected_activity=activity_by_code.get(selected_code)
            try:
                day_iso=parse_user_date(selected_day.get("value"),"تاريخ التشغيل").isoformat()
            except (TypeError, ValueError):
                day_iso=date.today().isoformat()
            activity_titles = {
                "KAYAKING": "الكاياك", "ROWING": "التجديف", "ERGOMETER": "الأرجوميتر",
                "SUP": "SUP", "YOGA": "اليوجا", "LANCH": "اللانش",
                "BOAT_RENTAL": "تأجير المراكب", "GYM_RENT": "إيجار الجيم", "OTHER": "الإيرادات الأخرى"
            }
            activity_title = activity_titles.get(selected_code, "النشاط")
            recent_title.set(rtl_text(f"آخر إيرادات {activity_title} بتاريخ {display_user_date(day_iso)}"))
            with self.conn() as con:
                if selected_code == "ROWING":
                    # Rowing income is primarily recorded through subscription sales;
                    # include any direct ROWING revenue records as well, without
                    # treating attendance/session records as cash revenue.
                    rows = con.execute(
                        """SELECT * FROM (
                             SELECT r.revenue_id AS record_id, r.revenue_date AS record_date,
                                    'إيراد مباشر - التجديف' AS record_type,
                                    r.customer_name AS customer_name, r.total_amount AS total_amount,
                                    r.cash_amount AS cash_amount, r.bank_amount AS bank_amount,
                                    r.vodafone_amount AS vodafone_amount,
                                    r.waffarha_amount AS waffarha_amount,
                                    COALESCE(r.waffarha_commission_amount,0) AS commission_amount,
                                    r.description AS description, r.revenue_id AS sort_id
                               FROM revenues r JOIN activities a USING(activity_id)
                              WHERE r.activity_id=? AND date(COALESCE(r.operation_date,r.revenue_date))=date(?)
                             UNION ALL
                             SELECT -ss.sale_id AS record_id, ss.sale_date AS record_date,
                                    'اشتراك تجديف' AS record_type, ss.customer_name AS customer_name,
                                    ss.amount AS total_amount,
                                    CASE WHEN ss.payment_method='Cash' THEN ss.amount ELSE 0 END AS cash_amount,
                                    CASE WHEN ss.payment_method='Bank' THEN ss.amount ELSE 0 END AS bank_amount,
                                    0 AS vodafone_amount, 0 AS waffarha_amount, 0 AS commission_amount,
                                    COALESCE(sp.plan_name,'اشتراك') AS description,
                                    ss.sale_id AS sort_id
                               FROM subscription_sales ss
                               LEFT JOIN subscription_plans sp USING(plan_id)
                              WHERE date(ss.sale_date)=date(?) AND ss.status<>'CANCELLED'
                           ) ORDER BY record_date DESC, sort_id DESC""",
                        (selected_activity["activity_id"] if selected_activity else -1, day_iso, day_iso)
                    ).fetchall()
                elif selected_activity:
                    rows = con.execute(
                        """SELECT r.revenue_id AS record_id,r.revenue_date AS record_date,
                                  a.activity_name AS record_type,r.customer_name,r.total_amount,
                                  r.cash_amount,r.bank_amount,r.vodafone_amount,r.waffarha_amount,
                                  COALESCE(r.waffarha_commission_amount,0) AS commission_amount,
                                  r.description,r.revenue_id AS sort_id
                           FROM revenues r JOIN activities a USING(activity_id)
                           WHERE r.activity_id=? AND date(COALESCE(r.operation_date,r.revenue_date))=date(?)
                           ORDER BY r.revenue_id DESC""",
                        (selected_activity["activity_id"],day_iso)
                    ).fetchall()
                else:
                    rows=[]
            cols = ("revenue_id", "revenue_date", "activity_name", "customer_name", "total_amount",
                    "cash_amount", "bank_amount", "vodafone_amount", "waffarha_amount",
                    "commission_amount", "net_amount", "description")
            style = ttk.Style()
            style.configure("RevenueRecent.Treeview", rowheight=27, font=("Segoe UI", 9),
                            background="#FFFFFF", fieldbackground="#FFFFFF", foreground="#17364D")
            style.configure("RevenueRecent.Treeview.Heading", font=("Segoe UI", 9, "bold"),
                            background="#D9EAF5", foreground="#123B5A", relief="flat")
            style.map("RevenueRecent.Treeview", background=[("selected", "#8EDCF5")],
                      foreground=[("selected", "#073B70")])
            table_wrap=tk.Frame(recent_list,bg="#D7EBF8")
            table_wrap.pack(fill="both",expand=True,padx=6,pady=(3,0))
            tree = ttk.Treeview(table_wrap, columns=cols, show="headings", height=3,
                                style="RevenueRecent.Treeview")
            tree.tag_configure("row_even", background="#DDF5FC")
            tree.tag_configure("row_odd", background="#FFFFFF")
            labels = {"revenue_id":"م", "revenue_date":"التاريخ", "activity_name":"نوع الحركة", "customer_name":"العميل",
                      "total_amount":"الإجمالي", "cash_amount":"نقدي", "bank_amount":"بنك",
                      "vodafone_amount":"فودافون", "waffarha_amount":"وفرها",
                      "commission_amount":"العمولة", "net_amount":"صافي وفرها", "description":"البيان"}
            widths = {"revenue_id":42,"revenue_date":88,"activity_name":105,"customer_name":150,
                      "total_amount":88,"cash_amount":72,"bank_amount":72,"vodafone_amount":82,
                      "waffarha_amount":78,"commission_amount":78,"net_amount":88,"description":190}
            for c in cols:
                tree.heading(c, text=labels[c])
                tree.column(c, width=widths[c], minwidth=widths[c], anchor="center", stretch=False)
            xbar=ttk.Scrollbar(table_wrap,orient="horizontal",command=tree.xview)
            tree.configure(xscrollcommand=xbar.set)
            tree.pack(fill="both", expand=True, padx=6, pady=4)
            xbar.pack(fill="x")
            totals={key:0.0 for key in ("total_amount","cash_amount","bank_amount","vodafone_amount","waffarha_amount","commission_amount")}
            for index, r in enumerate(rows):
                vals={key:float(r[key] or 0) for key in totals}
                for key,value in vals.items(): totals[key]+=value
                net=vals["waffarha_amount"]-vals["commission_amount"]
                tree.insert("", "end", tags=("row_even" if index % 2 == 0 else "row_odd",),
                    values=(r["record_id"], display_user_date(r["record_date"]),
                    r["record_type"], r["customer_name"] or "", f'{vals["total_amount"]:,.2f}',
                    f'{vals["cash_amount"]:,.2f}', f'{vals["bank_amount"]:,.2f}',
                    f'{vals["vodafone_amount"]:,.2f}', f'{vals["waffarha_amount"]:,.2f}',
                    f'{vals["commission_amount"]:,.2f}', f'{net:,.2f}', r["description"] or ""))
            recent_totals=tk.Frame(recent_list,bg="#EAF5FC",highlightbackground="#A9CDE4",highlightthickness=1)
            recent_totals.pack(fill="x",padx=6,pady=(0,4))
            total_text=(f'إجمالي السجل: {totals["total_amount"]:,.2f} ج.م   |   '
                        f'نقدي: {totals["cash_amount"]:,.2f}   |   بنك: {totals["bank_amount"]:,.2f}   |   '
                        f'فودافون: {totals["vodafone_amount"]:,.2f}   |   وفرها: {totals["waffarha_amount"]:,.2f}   |   '
                        f'عمولة وفرها: {totals["commission_amount"]:,.2f}')
            tk.Label(recent_totals,text=total_text,bg="#EAF5FC",fg=navy,
                     font=("Segoe UI",9,"bold"),anchor="e",padx=8,pady=5).pack(fill="x")
            recent_tree["widget"]=tree
            recent_all_iids["items"]=list(tree.get_children(""))
            self.current_workspace_tree=tree
            self.current_workspace_columns=list(cols)
            apply_rtl_widget_tree(recent_list)
            filter_recent_rows()

        def show_form(code):
            code=str(code).upper()
            current["code"] = code
            if code in ("KAYAKING", "ROWING"):
                # Replace the legacy generic Kayak/Rowing screens with the approved
                # dedicated native forms. Keep one authoritative entry route.
                self.open_direct_activity_registration(code)
                return
            # Stage238: isolate the designer-visibility/geometry safeguard to Kayak only.
            # Other revenue forms retain their existing designer behavior.
            self._active_revenue_code = code
            # Reset the date rail when changing activity; the selected form date
            # is applied again below once that activity's date control exists.
            selected_day["value"] = self.last_operation_date or date.today().isoformat()
            # The recent-activity panel follows the selected source immediately,
            # including the ROWING workflow that intentionally opens its own
            # attendance/subscription actions instead of the generic revenue form.
            refresh_recent()
            for child in form_panel.winfo_children():
                child.destroy()
            controls.clear()
            title_map = {"KAYAKING":"تسجيل إيراد - الكاياك", "ROWING":"تسجيل إيراد - التجديف",
                         "ERGOMETER":"تسجيل إيراد - الأرجوميتر", "SUP":"تسجيل إيراد - SUP",
                         "YOGA":"تسجيل إيراد - اليوجا", "LANCH":"تسجيل إيراد - اللانش",
                         "BOAT_RENTAL":"تسجيل إيراد - تأجير المراكب",
                         "GYM_RENT":"تسجيل إيراد - إيجار الجيم", "OTHER":"تسجيل إيرادات أخرى"}
            cap = tk.Frame(form_panel, bg=blue, height=54)
            cap.pack(fill="x")
            cap.pack_propagate(False)
            try:
                logo_path=resource_path("assets","OARSAIL_PLATINUM_2026_Registration.png")
                self._revenue_header_logo=tk.PhotoImage(file=str(logo_path))
                logo_label=tk.Label(cap,image=self._revenue_header_logo,bg=navy)
                logo_label.pack(side="left",padx=(10,4),pady=3)
            except Exception:
                pass
            tk.Label(cap, text="OARSAIL PLATINUM 2026", bg=navy, fg="white",
                     font=("Segoe UI", 12, "bold")).pack(side="left", padx=8)
            tk.Label(cap, text=title_map.get(code, "تسجيل الإيراد"), bg=blue, fg="white",
                     font=("Segoe UI", 17, "bold")).pack(side="right", fill="both", expand=True, padx=14)

            if code == "ROWING":
                rowing_actions = tk.Frame(form_panel, bg="#E5F2FA")
                rowing_actions.pack(fill="x", padx=8, pady=(4, 0))
                def add_rowing_customer_and_refresh():
                    # Refresh the revenue form only after the modal customer dialog closes.
                    customer_dialog = self.manage_customers_for_segment("ROWING")
                    if customer_dialog is not None:
                        customer_dialog.bind("<Destroy>",
                            lambda event: show_form("ROWING") if event.widget is customer_dialog else None,
                            add="+")
                rowing_action_specs = (
                    ("عميل جديد", add_rowing_customer_and_refresh, "#FFF0C2", 13),
                    ("تسجيل سيشن", self.add_rowing_session, "#D7EAF8", 13),
                    ("تسجيل اشتراك", self.add_subscription, "#D7EAF8", 14),
                )
                for action_text, action, action_bg, action_width in rowing_action_specs:
                    OarActionButton(rowing_actions, text=action_text, command=action,
                        bg=action_bg, fg=navy, font=("Segoe UI", 9, "bold"),
                        width=action_width, padx=4, pady=2, relief="flat").pack(side="right", padx=3, pady=2)

            # Every revenue source opens the unified revenue form; the selected
            # activity row supplies its own revenue account automatically.
            activity = activity_by_code.get(code)
            if not activity:
                tk.Label(form_panel, text="هذا النشاط غير معرف في دليل الأنشطة. "
                         "يرجى تفعيله من الإعدادات أولاً.", bg="#F8FCFF", fg="#9B2C2C",
                         font=("Segoe UI", 12, "bold")).pack(pady=40)
                return

            # Stage 204: stable RTL composition for every revenue activity.
            # Grid is used consistently within this parent: wide entry form right,
            # compact fixed dashboard left, and the action bar below both.
            # Reserve the bottom action strip BEFORE packing the expanding form.
            # Tkinter's packer processes children in packing order; creating this
            # first guarantees that the expanding content cannot consume its space.
            actionbar=tk.Frame(form_panel,bg="#D7EBF8",highlightbackground="#0879B9",
                               highlightthickness=2,height=58)
            actionbar.pack(fill="x",padx=8,pady=(2,6))
            actionbar.pack_configure(side="bottom")
            actionbar.pack_propagate(False)

            # The revenue form contains more fields than fit in a typical laptop
            # viewport. Keep every control reachable instead of clipping lower
            # rows or the wide seven-column collection breakdown.
            content_area = tk.Frame(form_panel, bg="#F8FCFF")
            content_area.pack(fill="both", expand=True, padx=8, pady=(6, 2))
            content_area.grid_rowconfigure(0, weight=1)
            # RTL composition: fixed-width dashboard rail on the left,
            # expandable revenue form in the center, scrollbar at its edge.
            content_area.grid_columnconfigure(0, weight=0, minsize=210)
            content_area.grid_columnconfigure(1, weight=1)
            content_area.grid_columnconfigure(2, weight=0)
            form_canvas = tk.Canvas(content_area, bg="#F8FCFF", highlightthickness=0,
                                    borderwidth=0)
            form_vscroll = ttk.Scrollbar(content_area, orient="vertical",
                                         command=form_canvas.yview)
            form_hscroll = ttk.Scrollbar(content_area, orient="horizontal",
                                         command=form_canvas.xview)
            form_canvas.configure(yscrollcommand=form_vscroll.set,
                                  xscrollcommand=form_hscroll.set)
            form_canvas.grid(row=0, column=1, sticky="nsew")
            form_vscroll.grid(row=0, column=2, sticky="ns")
            form_hscroll.grid(row=1, column=1, sticky="ew")
            form = tk.Frame(form_canvas, bg="#F8FCFF", padx=3, pady=2)
            form_window = form_canvas.create_window((0, 0), window=form, anchor="nw")
            def _refresh_revenue_form_scrollregion(_event=None):
                try:
                    form.update_idletasks()
                    viewport_width = max(1, form_canvas.winfo_width())
                    viewport_height = max(1, form_canvas.winfo_height())
                    requested_width = max(viewport_width, form.winfo_reqwidth(), 640)
                    requested_height = max(viewport_height, form.winfo_reqheight())
                    # Give the embedded form its natural/minimum width so fields
                    # never collapse underneath neighboring controls.
                    form_canvas.itemconfigure(form_window, width=requested_width)
                    form_canvas.configure(scrollregion=(0, 0, requested_width,
                                                        requested_height))
                except Exception:
                    pass
            def _revenue_scroll_vertical(event):
                try:
                    step = int(-1 * (event.delta / 120)) if getattr(event,"delta",0) else (1 if getattr(event,"num",0)==5 else -1)
                    form_canvas.yview_scroll(step, "units")
                except Exception:
                    pass
                return "break"
            def _revenue_scroll_horizontal(event):
                try:
                    step = int(-1 * (event.delta / 120)) if getattr(event,"delta",0) else (1 if getattr(event,"num",0)==5 else -1)
                    form_canvas.xview_scroll(step * 3, "units")
                except Exception:
                    pass
                return "break"
            form.bind("<Configure>", _refresh_revenue_form_scrollregion, add="+")
            form_canvas.bind("<Configure>", _refresh_revenue_form_scrollregion, add="+")
            # Keep the full four-column layout intact even on narrow screens.
            # A minimum width prevents grid from compressing controls into one
            # another; the horizontal scrollbar exposes the remaining area.
            for c in range(4):
                # Compact four-column layout: keep every field inside the visible
                # workspace on ordinary laptop/desktop screens; avoid forced
                # horizontal overflow that made controls appear hidden/overlapped.
                form.grid_columnconfigure(c, weight=1, uniform="revenue_fields",
                                          minsize=145)
            # Scroll from the canvas, the form itself, or any child control.
            # Shift+wheel scrolls horizontally; regular wheel scrolls vertically.
            form_canvas.bind("<MouseWheel>", _revenue_scroll_vertical, add="+")
            form_canvas.bind("<Shift-MouseWheel>", _revenue_scroll_horizontal, add="+")
            form.bind("<MouseWheel>", _revenue_scroll_vertical, add="+")
            form.bind("<Shift-MouseWheel>", _revenue_scroll_horizontal, add="+")
            form_canvas.bind("<Button-4>", _revenue_scroll_vertical, add="+")
            form_canvas.bind("<Button-5>", _revenue_scroll_vertical, add="+")
            form_canvas.bind("<Shift-Button-4>", _revenue_scroll_horizontal, add="+")
            form_canvas.bind("<Shift-Button-5>", _revenue_scroll_horizontal, add="+")

            vars_ = {
                "date": tk.StringVar(value=self.last_operation_date),
                "customer_type": tk.StringVar(value=("شخص" if code == "BOAT_RENTAL" else "نقدي")),
                "customer": tk.StringVar(),
                "phone": tk.StringVar(),
                "reservation": tk.StringVar(value=""),
                "water_date": tk.StringVar(value=self.last_operation_date),
                "qty": tk.StringVar(value="1"),
                "unit": tk.StringVar(value=""),
                "direct": tk.StringVar(value="0"),
                "total": tk.StringVar(value="0.00"),
                "discount_rate": tk.StringVar(value="0"),
                "discount_amount": tk.StringVar(value="0.00"),
                "net_total": tk.StringVar(value="0.00"),
                "description": tk.StringVar(value=""),
                "method": tk.StringVar(value="نقدي"),
                "cash": tk.StringVar(value="0"),
                "bank": tk.StringVar(value="0"),
                "vodafone": tk.StringVar(value="0"),
                "waffarha": tk.StringVar(value="0"),
                "rental_boat_type": tk.StringVar(value="كاياك"),
                "rental_hours": tk.StringVar(value="1"),
                "rental_start": tk.StringVar(value="09:00"),
                "rental_end": tk.StringVar(value="10:00"),
                "lessor_name": tk.StringVar(),
                "lessor_phone": tk.StringVar(),
                "paddles_count": tk.StringVar(value="0"),
                "life_jackets_count": tk.StringVar(value="0"),
                "rental_cost": tk.StringVar(value="0"),
                "rental_notes": tk.StringVar(),
            }
            controls.update(vars_)

            # Build current customer / reservation selectors.
            customer_labels = []
            customer_by_label = {}
            for cst in customers:
                raw_label = f'{cst["customer_name"]} | {cst["phone"] or "بدون موبايل"}'
                label = rtl_text(raw_label)
                customer_labels.append(label)
                customer_by_label[label] = dict(cst)
            raw_reservation_labels = [
                f'#{r["reservation_id"]} | {r["customer_name"] or r["group_name"] or r["entity_name"] or "حجز"} | {r["participants"]} أفراد'
                for r in reservations
            ]
            reservation_labels = [""] + [rtl_text(label) for label in raw_reservation_labels]
            reservation_by_label = {label:int(r["reservation_id"]) for label,r in zip(reservation_labels[1:],reservations)}

            def add_field(label, key, row, col, kind="entry", values=None, width=20):
                field_label(form, label, row, col)
                if kind == "combo":
                    widget = create_combo(form, vars_[key], values or [], row+1, col, width)
                else:
                    widget = create_entry(form, vars_[key], row+1, col, width)
                return widget

            # Show a human-readable movement reference in the same position as
            # the approved registration screen. The database primary key remains
            # authoritative; this is a preview only and is refreshed after save.
            ref_prefix = {"KAYAKING":"KAY", "ROWING":"ROW", "ERGOMETER":"ERG",
                          "SUP":"SUP", "YOGA":"YOG", "LANCH":"LAN",
                          "BOAT_RENTAL":"BRT", "GYM_RENT":"GYM", "OTHER":"OTH"}.get(code,"REV")
            try:
                with self.conn() as ref_con:
                    next_ref = int(ref_con.execute("SELECT COALESCE(MAX(revenue_id),0)+1 FROM revenues").fetchone()[0])
            except Exception:
                next_ref = 1
            movement_ref = tk.StringVar(value=f"{ref_prefix}-{date.today().year}-{next_ref:06d}")
            field_label(form, "رقم الحركة", 0, 3)
            ref_entry = create_entry(form, movement_ref, 1, 3, width=20, state="readonly")
            activity_labels = {
                "KAYAKING": ("تاريخ الإيراد / النزول", "العدد", "سعر الفرد", "تاريخ نزول المياه"),
                "ROWING": ("تاريخ الإيراد / السيشن", "عدد المتدربين", "سعر الفرد", "بيان السيشن"),
                "ERGOMETER": ("تاريخ الإيراد", "عدد مرات الاستخدام", "سعر الاستخدام", "بيان الاستخدام"),
                "SUP": ("تاريخ الإيراد / الاستخدام", "عدد الألواح", "سعر الاستخدام", "بيان الاستخدام"),
                "YOGA": ("تاريخ الإيراد / الحصة", "عدد المشتركين", "سعر الفرد", "بيان الحصة"),
                "LANCH": ("تاريخ الإيراد / الرحلة", "عدد الرحلات", "سعر الرحلة", "بيان الرحلة"),
                "BOAT_RENTAL": ("تاريخ الإيراد / التأجير", "عدد المراكب", "سعر الساعة للمركب", "بيان التأجير"),
                "GYM_RENT": ("تاريخ الإيراد", "عدد مرات الإيجار", "سعر الإيجار", "بيان الإيجار"),
                "OTHER": ("تاريخ الإيراد", "العدد", "سعر الوحدة", "البيان"),
            }
            date_label, qty_label, unit_label, operation_label = activity_labels.get(
                code, ("تاريخ الإيراد", "العدد", "سعر الوحدة", "البيان"))
            add_field(date_label, "date", 0, 2, width=16)
            customer_type_raw_values = (["شخص", "أكاديمية"] if code == "BOAT_RENTAL" else
                ["نقدي", "عميل فردي", "مجموعة", "رحلة", "وفرها",
                 "طلبات", "Tribs", "جهة مؤسسية", "عضو أكاديمية"])
            customer_type_display_to_raw = {rtl_text(value):value for value in customer_type_raw_values}
            customer_type_values = list(customer_type_display_to_raw)
            vars_["customer_type"].set(rtl_text("شخص" if code == "BOAT_RENTAL" else "نقدي"))
            add_field("نوع المستأجر" if code == "BOAT_RENTAL" else "نوع العميل / الجهة",
                      "customer_type", 0, 1, "combo", customer_type_values)
            # Editable selector: known customer or free text, while the activity id
            # remains bound to the selected source and never defaults to Kayak.
            add_field("اسم الشخص / الأكاديمية" if code == "BOAT_RENTAL" else "العميل / الجهة",
                      "customer", 0, 0, "combo", customer_labels, 28)
            customer_input = form.grid_slaves(row=1, column=0)[0]
            manual_customer_var = tk.BooleanVar(value=True)
            if isinstance(customer_input, ttk.Combobox):
                customer_input.configure(state="normal")
            def toggle_manual_customer():
                if isinstance(customer_input, ttk.Combobox):
                    customer_input.configure(state=("normal" if manual_customer_var.get() else "readonly"))
                if manual_customer_var.get():
                    customer_input.focus_set()
            manual_customer_check=tk.Checkbutton(form,text="عميل جديد (إدخال يدوي)",
                variable=manual_customer_var,command=toggle_manual_customer,
                bg="#F8FCFF",fg=navy,activebackground="#F8FCFF",
                font=("Segoe UI",9,"bold"),selectcolor="#D9EFFB",anchor="e")
            manual_customer_check.grid(row=3,column=1,columnspan=3,sticky="e",padx=5,pady=4)
            add_field("رقم الموبايل", "phone", 2, 3, width=18)
            add_field("رقم الحجز", "reservation", 2, 2, "combo", reservation_labels, 24)
            if code == "KAYAKING":
                add_field("تاريخ نزول المياه", "water_date", 2, 1, width=16)
            if code == "KAYAKING":
                OarActionButton(form, text="＋ عميل كاياك", command=lambda:self.manage_customers_for_segment("KAYAK"),
                          bg="#0878B8", fg="white", font=("Segoe UI", 9, "bold"), width=14,
                          padx=4, pady=2, relief="flat").grid(row=3, column=0, sticky="ew", padx=5, pady=4)
            else:
                # ROWING already has a dedicated, compact customer button in its action strip.
                tk.Label(form, text=" ", bg="#F8FCFF").grid(row=3, column=0)

            # Populate phone automatically when an existing customer is selected.
            customer_widget = form.grid_slaves(row=1, column=0)[0]
            def customer_changed(_event=None):
                selected = vars_["customer"].get()
                cst = customer_by_label.get(selected)
                if cst:
                    vars_["phone"].set(cst.get("phone") or "")
            if isinstance(customer_widget, ttk.Combobox):
                customer_widget.bind("<<ComboboxSelected>>", customer_changed)
                def customer_typed(_event=None):
                    typed = vars_["customer"].get().strip()
                    match = next((item for item in customers
                                  if str(item["customer_name"] or "").strip() == typed), None)
                    if match and not vars_["phone"].get().strip():
                        vars_["phone"].set(match["phone"] or "")
                customer_widget.bind("<FocusOut>", customer_typed, add="+")

            add_field(qty_label, "qty", 4, 3, width=10)
            unit_label = "رسوم الخدمة للساعة / المركب" if code == "BOAT_RENTAL" else unit_label
            add_field(unit_label, "unit", 4, 2, width=12)
            add_field("مبلغ مباشر (ديكرت)", "direct", 4, 1, width=14)
            add_field(("إجمالي رسوم الخدمة" if code == "BOAT_RENTAL" else "إجمالي القيمة"),
                      "total", 4, 0, width=14)
            total_widget = form.grid_slaves(row=5, column=0)[0]
            total_widget.configure(state="readonly")

            def calc_total(*_):
                try:
                    multiplier = float(vars_["rental_hours"].get() or 0) if code == "BOAT_RENTAL" else 1.0
                    total = float(vars_["qty"].get() or 0) * float(vars_["unit"].get() or 0) * multiplier + float(vars_["direct"].get() or 0)
                except ValueError:
                    total = 0.0
                vars_["total"].set(f"{max(0,total):.2f}")
            for key in ("qty","unit","direct","rental_hours"):
                vars_[key].trace_add("write", calc_total)

            add_field(operation_label, "description", 6, 3, width=24)
            method_box = tk.LabelFrame(form, text="توزيع التحصيل (يمكن اختيار أكثر من وسيلة)",
                                       bg="#F8FCFF", fg="#111111", font=("Segoe UI",10,"bold"))
            method_box.grid(row=6,column=0,columnspan=4,sticky="ew",padx=5,pady=4)
            for col in range(4): method_box.grid_columnconfigure(col,weight=1)
            payment_labels = [("نقدي","cash","101 - الصندوق"),
                              ("وفرها","waffarha","203 - مستحقات وفرها"),
                              ("بنك","bank","102 - بنك كريدي أجريكول مصر | حساب الأكاديمية: 11018180253912"),
                              ("فودافون كاش","vodafone","104 - فودافون كاش")]
            # Discount is applied to every revenue source before payment allocation.
            discount_box=tk.Frame(method_box,bg="#EAF5FC",highlightbackground=line,highlightthickness=1)
            discount_box.grid(row=5,column=0,columnspan=7,sticky="ew",padx=2,pady=4)
            for dc in range(6): discount_box.grid_columnconfigure(dc,weight=1)
            tk.Label(discount_box,text="نسبة الخصم %",bg="#EAF5FC",fg=navy,font=("Segoe UI",9,"bold")).grid(row=0,column=5,padx=4,pady=3,sticky="e")
            discount_rate_entry=tk.Entry(discount_box,textvariable=vars_["discount_rate"],justify="right",width=9,font=("Segoe UI",10),bg="white")
            discount_rate_entry.grid(row=1,column=5,padx=4,pady=3,sticky="ew")
            tk.Label(discount_box,text="قيمة الخصم",bg="#EAF5FC",fg=navy,font=("Segoe UI",9,"bold")).grid(row=0,column=4,padx=4,pady=3,sticky="e")
            discount_amount_entry=tk.Entry(discount_box,textvariable=vars_["discount_amount"],justify="right",width=12,font=("Segoe UI",10),bg="white")
            discount_amount_entry.grid(row=1,column=4,padx=4,pady=3,sticky="ew")
            tk.Label(discount_box,text="الصافي بعد الخصم",bg="#EAF5FC",fg=navy,font=("Segoe UI",9,"bold")).grid(row=0,column=3,padx=4,pady=3,sticky="e")
            tk.Label(discount_box,textvariable=vars_["net_total"],bg="#FFF2BF",fg="#111111",font=("Segoe UI",10,"bold")).grid(row=1,column=3,padx=4,pady=3,sticky="ew")
            tk.Label(discount_box,text="أدخل النسبة أو قيمة الخصم؛ يتم تحديث الأخرى تلقائياً",bg="#EAF5FC",fg="#526B7D",font=("Segoe UI",8)).grid(row=1,column=0,columnspan=3,padx=4,pady=3,sticky="w")
            payment_entries={}
            payment_calculated={}
            payment_headers=["م","طريقة التحصيل","الحساب المحاسبي","المبلغ",
                             "نسبة العمولة","قيمة العمولة","الصافي بعد الخصم"]
            for col,title in enumerate(payment_headers):
                method_box.grid_columnconfigure(col,weight=1 if col not in (0,4,5) else 0)
                tk.Label(method_box,text=title,bg="#D8EAF7",fg=navy,
                         font=("Segoe UI",9,"bold"),relief="solid",bd=1,padx=3,pady=5).grid(
                             row=0,column=col,sticky="nsew",padx=0,pady=0)
            for ridx,(label,key,account) in enumerate(payment_labels, start=1):
                values=[str(ridx),label,account]
                for col,value in enumerate(values):
                    tk.Label(method_box,text=value,bg="#F8FCFF",fg="#17364D",
                             font=("Segoe UI",9,"bold"),relief="solid",bd=1,padx=3,pady=5).grid(
                                 row=ridx,column=col,sticky="nsew",padx=0,pady=0)
                ent=tk.Entry(method_box,textvariable=vars_[key],justify="right",width=10,
                             font=("Segoe UI",10),bg="white",fg="#111111",relief="solid",bd=1)
                ent.grid(row=ridx,column=3,sticky="nsew",padx=0,pady=0)
                payment_entries[key]=ent
                rate=tk.StringVar(value="10%" if key=="waffarha" else "—")
                commission_value=tk.StringVar(value="0.00")
                net_value=tk.StringVar(value="0.00")
                payment_calculated[key]=(rate,commission_value,net_value)
                for col,var in ((4,rate),(5,commission_value),(6,net_value)):
                    tk.Label(method_box,textvariable=var,bg="#F8FCFF",fg="#17364D",
                             font=("Segoe UI",9),relief="solid",bd=1,padx=3,pady=5).grid(
                                 row=ridx,column=col,sticky="nsew",padx=0,pady=0)
            # Keep platform controls OUTSIDE the payment grid. The previous
            # row=2/row=3 placement overlapped the Bank and Vodafone rows.
            platform_var=tk.StringVar(value="")
            platform_box=tk.LabelFrame(form,text="جهة التحصيل / المنصة (عند انطباقها)",
                                      bg="#F8FCFF",fg="#111111",font=("Segoe UI",9,"bold"))
            platform_box.grid(row=8,column=0,columnspan=4,sticky="ew",padx=5,pady=(2,5))
            for pc in range(3): platform_box.grid_columnconfigure(pc,weight=1)
            platform_row=tk.Frame(platform_box,bg="#F8FCFF")
            platform_row.pack(fill="x",padx=4,pady=3)
            for pc in range(3): platform_row.grid_columnconfigure(pc,weight=1)
            platform_specs=[("وفرها","#6A1B9A","W"),("طلبات","#F07822","talabat"),("Tribs","#0877B9","T")]
            platform_widgets=[]
            def choose_platform(value):
                platform_var.set(value)
                for value_name, frame, button in platform_widgets:
                    selected=(value_name==value)
                    frame.configure(bg=("#DDF5FC" if selected else "#F8FCFF"),
                                    highlightbackground=("#0879B9" if selected else "#B8CFDE"),
                                    highlightthickness=(2 if selected else 1))
                    button.configure(relief=("sunken" if selected else "raised"))
            for pc,(brand,color,mark) in enumerate(platform_specs):
                card=tk.Frame(platform_row,bg="#F8FCFF",highlightbackground="#B8CFDE",highlightthickness=1)
                card.grid(row=0,column=pc,sticky="ew",padx=3,pady=2)
                mark_label=tk.Label(card,text=mark,bg=color,fg="white",font=("Segoe UI",8,"bold"),
                                    padx=7,pady=2)
                mark_label.pack(side="right",padx=4,pady=3)
                btn=OarActionButton(card,text=brand,command=lambda v=brand:choose_platform(v),
                    bg="#F8FCFF",fg="#173B56",font=("Segoe UI",9,"bold"),padx=5,pady=2,
                    relief="flat",highlightbackground=color,highlightthickness=1)
                btn.pack(side="right",fill="x",expand=True,padx=2,pady=2)
                platform_widgets.append((brand,card,btn))
            choose_platform("")
            discount_editing={"busy":False}
            def refresh_discount(*_, source="rate"):
                if discount_editing["busy"]: return
                discount_editing["busy"]=True
                try:
                    gross=float(vars_["total"].get() or 0)
                    if source=="rate":
                        rate=float(vars_["discount_rate"].get() or 0)
                        if rate<0 or rate>100: raise ValueError("نسبة الخصم يجب أن تكون بين 0 و100%.")
                        discount=round(gross*rate/100,2)
                    else:
                        discount=round(float(vars_["discount_amount"].get() or 0),2)
                        if discount<0 or discount>=gross and discount!=0: raise ValueError("قيمة الخصم يجب أن تكون أقل من إجمالي الإيراد.")
                        rate=round(discount/gross*100,4) if gross else 0
                    if discount<0 or discount>=gross and gross>0: raise ValueError("الخصم يجب أن يكون أقل من إجمالي الإيراد.")
                    vars_["discount_rate"].set(f"{rate:g}")
                    vars_["discount_amount"].set(f"{discount:.2f}")
                    vars_["net_total"].set(f"{gross-discount:.2f}")
                except ValueError:
                    if source=="rate": vars_["discount_amount"].set("0.00")
                    else: vars_["discount_rate"].set("0")
                    vars_["net_total"].set(vars_["total"].get() or "0.00")
                finally: discount_editing["busy"]=False
                payment_selected()
            def payment_selected(*_):
                try:
                    amount=float(vars_["total"].get() or 0)
                    discount=float(vars_["discount_amount"].get() or 0)
                    net_amount=max(0,amount-discount)
                    paid=sum(float(vars_[key].get() or 0) for key in ("cash","bank","vodafone","waffarha"))
                    waffarha=float(vars_["waffarha"].get() or 0)
                except ValueError:
                    amount=discount=net_amount=paid=waffarha=0.0
                commission=round(waffarha*.10,2)
                for key in ("cash","bank","vodafone","waffarha"):
                    amount_value=float(vars_[key].get() or 0)
                    fee=round(amount_value*.10,2) if key=="waffarha" else 0.0
                    rate_var,fee_var,net_var=payment_calculated[key]
                    fee_var.set(f"{fee:,.2f}")
                    net_var.set(f"{amount_value-fee:,.2f}")
                summary_var.set(rtl_text(f"الإجمالي: {amount:,.2f} | الخصم: {discount:,.2f} | الصافي: {net_amount:,.2f} | المحصل: {paid:,.2f} | المتبقي: {net_amount-paid:,.2f} | عمولة وفرها: {commission:,.2f}"))
            summary = tk.Frame(form, bg="#FFF2BF", highlightbackground="#E6CD78", highlightthickness=1)
            summary.grid(row=9,column=0,columnspan=4,sticky="ew",padx=5,pady=6)
            summary_var = tk.StringVar(value="الإجمالي: 0.00 | المحصل: 0.00 | عمولة وفرها: 0.00 | المتبقي: 0.00")
            tk.Label(summary,textvariable=summary_var,bg="#FFF2BF",fg="#111111",
                     font=("Segoe UI",10,"bold"),pady=8).pack(fill="x")
            vars_["total"].trace_add("write",lambda *_:refresh_discount(source="rate"))
            vars_["discount_rate"].trace_add("write",lambda *_:refresh_discount(source="rate"))
            vars_["discount_amount"].trace_add("write",lambda *_:refresh_discount(source="amount"))
            for key in ("cash","bank","vodafone","waffarha"):
                vars_[key].trace_add("write",payment_selected)
            payment_selected()

            # Dedicated third-party boat-rental particulars; these fields are
            # shown only for this activity and stored in their own linked table.
            if code == "BOAT_RENTAL":
                rental_box=tk.LabelFrame(form,text="بيانات مركب الأكاديمية المؤجر للعميل",bg="#F8FCFF",fg=navy,
                    font=("Segoe UI",10,"bold"),relief="solid",bd=1,labelanchor="ne")
                rental_box.grid(row=10,column=0,columnspan=4,sticky="ew",padx=5,pady=5)
                for col in range(4): rental_box.grid_columnconfigure(col,weight=1)
                rental_fields=[
                    ("نوع المركب","rental_boat_type",["كاياك","سكيف","يوليت","دبل","باير","كتر","لانش","أخرى"]),
                    ("عدد ساعات التأجير","rental_hours",None),
                    ("وقت البداية","rental_start",None),
                    ("وقت النهاية","rental_end",None),
                    ("عدد المجاديف","paddles_count",None),
                    ("عدد اللايف جاكيت","life_jackets_count",None),
                    ("ملاحظات المركب والملحقات","rental_notes",None),
                ]
                for idx,(label,key,options) in enumerate(rental_fields):
                    rr=idx//4; cc=3-(idx%4)
                    tk.Label(rental_box,text=label,bg="#F8FCFF",fg="#111111",
                        font=("Segoe UI",9,"bold"),anchor="e").grid(row=rr*2,column=cc,sticky="e",padx=4,pady=(3,0))
                    if options:
                        widget=ttk.Combobox(rental_box,textvariable=vars_[key],values=options,state="readonly",
                            justify="right",font=("Segoe UI",9))
                    else:
                        widget=tk.Entry(rental_box,textvariable=vars_[key],justify="right",font=("Segoe UI",9),
                            relief="solid",bd=1,bg="white",fg="#111111")
                    widget.grid(row=rr*2+1,column=cc,sticky="ew",padx=4,pady=(0,3))
                def sync_rental_hours(*_):
                    try:
                        start_time=datetime.strptime(vars_["rental_start"].get().strip(), "%H:%M")
                        end_time=datetime.strptime(vars_["rental_end"].get().strip(), "%H:%M")
                        minutes=int((end_time-start_time).total_seconds()//60)
                        if minutes>0:
                            vars_["rental_hours"].set(f"{minutes/60:g}")
                    except (ValueError, TypeError):
                        pass
                vars_["rental_start"].trace_add("write", sync_rental_hours)
                vars_["rental_end"].trace_add("write", sync_rental_hours)
                sync_rental_hours()

            def save_revenue():
                try:
                    if not vars_["customer"].get().strip():
                        raise ValueError("يرجى كتابة اسم العميل.")
                    # Historical entry is allowed: the entered operation/water-entry
                    # date is the canonical revenue date used by reports and posting.
                    revenue_date = parse_user_date(vars_["date"].get(), "تاريخ الإيراد").isoformat()
                    operation_date = (parse_user_date(vars_["water_date"].get(), "تاريخ نزول المياه").isoformat()
                                      if code == "KAYAKING" else revenue_date)
                    qty=float(vars_["qty"].get() or 0); unit=float(vars_["unit"].get() or 0)
                    direct=float(vars_["direct"].get() or 0)
                    rental_hours=float(vars_["rental_hours"].get() or 0) if code == "BOAT_RENTAL" else 1.0
                    gross=round(qty*unit*rental_hours+direct,2)
                    discount=round(float(vars_["discount_amount"].get() or 0),2)
                    net_amount=round(gross-discount,2)
                    if gross<=0: raise ValueError("إجمالي الإيراد يجب أن يكون أكبر من صفر.")
                    if discount<0 or discount>=gross: raise ValueError("الخصم يجب أن يكون صفراً أو أقل من إجمالي الإيراد.")
                    if code == "BOAT_RENTAL":
                        if rental_hours<=0 or qty<=0:
                            raise ValueError("عدد المراكب وساعات التأجير يجب أن يكونا أكبر من صفر.")
                        if not vars_["rental_start"].get().strip() or not vars_["rental_end"].get().strip():
                            raise ValueError("وقت بداية ونهاية التأجير مطلوبان.")
                        if int(vars_["paddles_count"].get() or 0)<0 or int(vars_["life_jackets_count"].get() or 0)<0:
                            raise ValueError("أعداد المجاديف واللايف جاكيت لا تقبل قيماً سالبة.")
                    parts={"cash_amount":float(vars_["cash"].get() or 0),
                           "bank_amount":float(vars_["bank"].get() or 0),
                           "vodafone_amount":float(vars_["vodafone"].get() or 0),
                           "waffarha_amount":float(vars_["waffarha"].get() or 0)}
                    if any(value < 0 for value in parts.values()):
                        raise ValueError("لا يجوز إدخال مبلغ تحصيل سالب.")
                    if platform_var.get():
                        if any(parts.values()):
                            raise ValueError("اختر تحصيل المنصة وحده لهذه الحركة، أو اترك المنصة فارغة ووزع التحصيل على النقدي والبنك وفودافون ووفرها.")
                        platform_code={"وفرها":"WAFFARHA", "طلبات":"TALABAT", "Tribs":"TRIBS"}[platform_var.get()]
                        saved_revenue_id=db.add_institutional_service({"platform_code":platform_code,
                            "service_date":revenue_date,"external_reference":vars_["reservation"].get(),
                            "description":vars_["description"].get().strip() or f"إيراد {platform_var.get()} - {vars_['customer'].get()}",
                            "gross_amount":gross,"discount_amount":discount,"commission_amount":0},self.user["user_id"])
                    else:
                        if abs(sum(parts.values())-net_amount)>0.009:
                            raise ValueError("يجب أن يساوي مجموع وسائل التحصيل صافي الإيراد بعد الخصم.")
                        reservation_id=reservation_by_label.get(vars_["reservation"].get())
                        description=vars_["description"].get().strip()
                        customer_type=customer_type_display_to_raw.get(vars_["customer_type"].get(), vars_["customer_type"].get())
                        description=(description+" | " if description else "")+f"نوع العميل: {customer_type}"
                        if direct:
                            description=(description+" | " if description else "")+f"مبلغ مباشر: {direct:.2f}"
                        description=(description+" | " if description else "")+f"{operation_label}: {operation_date}"
                        cst=customer_by_label.get(vars_["customer"].get())
                        saved_revenue_id=db.add_revenue({"revenue_date":revenue_date,"activity_id":activity["activity_id"],
                            "description":description or f"إيراد {code}","customer_name":(customer_by_label.get(vars_["customer"].get(), {}).get("customer_name")
                                or vars_["customer"].get().strip()),
                            "total_amount":gross,"discount_amount":discount,"cash_amount":parts["cash_amount"],
                            "bank_amount":parts["bank_amount"],"vodafone_amount":parts["vodafone_amount"],
                            "waffarha_amount":parts["waffarha_amount"],"revenue_account_code":activity["revenue_account_code"],
                            "reservation_id":reservation_id,"quantity":qty,"unit_price":unit,
                            "operation_date":operation_date,
                            "calculation_type":"QUANTITY_PLUS_DIRECT"},self.user["user_id"])
                        if code == "BOAT_RENTAL":
                            db.add_boat_rental_revenue_details(saved_revenue_id,{
                                "boat_type":vars_["rental_boat_type"].get(),"boat_count":qty,
                                "hourly_rate":unit,"rental_hours":rental_hours,
                                "rental_start":vars_["rental_start"].get(),"rental_end":vars_["rental_end"].get(),
                                "lessor_name":"","lessor_phone":"",
                                "paddles_count":vars_["paddles_count"].get(),
                                "life_jackets_count":vars_["life_jackets_count"].get(),
                                "rental_cost":0,"notes":vars_["rental_notes"].get()
                            },self.user["user_id"])
                    self._remember_operation_date({"date":operation_date},[("date","التاريخ")])
                    messagebox.showinfo("تسجيل الإيراد","تم حفظ العملية بنجاح. يمكنك تسجيل عملية أخرى من الشاشة نفسها.",parent=parent)
                    # Keep the revenue workspace alive after a successful save.
                    # Reset entry variables in place instead of destroying and
                    # rebuilding the form (which used to interrupt rapid entry).
                    defaults = {
                        "date": revenue_date, "customer_type": ("شخص" if code == "BOAT_RENTAL" else "نقدي"),
                        "customer": "", "phone": "", "reservation": "", "water_date": operation_date,
                        "qty": "1", "unit": "", "direct": "0", "total": "0.00",
                        "discount_rate": "0", "discount_amount": "0.00", "net_total": "0.00",
                        "description": "", "method": "نقدي", "cash": "0", "bank": "0",
                        "vodafone": "0", "waffarha": "0", "rental_hours": "1",
                        "rental_start": "09:00", "rental_end": "10:00", "lessor_name": "",
                        "lessor_phone": "", "paddles_count": "0", "life_jackets_count": "0",
                        "rental_cost": "0", "rental_notes": ""
                    }
                    for key, value in defaults.items():
                        if key in vars_:
                            vars_[key].set(value)
                    selected_day["value"] = operation_date
                    refresh_recent()
                    return True
                except Exception as exc:
                    messagebox.showerror("تسجيل الإيراد",str(exc),parent=parent)
                    return False

            # The lower green save button invokes the same validated save routine.
            active_revenue_save["callback"] = save_revenue

            # The shared actionbar was reserved before the expanding content area.
            def save_and_print():
                # Never print a receipt when validation or database saving failed.
                if not save_revenue():
                    return
                tree_widget=recent_tree.get("widget")
                if tree_widget is not None and tree_widget.winfo_exists():
                    self.print_treeview(tree_widget,"إيصال تسجيل الإيراد")
            def cancel_entry():
                if messagebox.askyesno("إلغاء العملية", "هل تريد إلغاء البيانات الحالية والبدء من جديد؟", parent=parent):
                    show_form(code)
            OarActionButton(actionbar,text="حفظ الإيراد",command=save_revenue,bg="#087A36",fg="white",
                font=("Segoe UI",11,"bold"),padx=18,pady=8).pack(side="right",padx=5,pady=4)
            OarActionButton(actionbar,text="حفظ وطباعة",command=save_and_print,bg="#D9EEF9",fg=navy,
                font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="right",padx=3)
            OarActionButton(actionbar,text="إلغاء",command=cancel_entry,bg="#FCE7E7",fg="#9B2020",
                font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="right",padx=3)
            OarActionButton(actionbar,text="العملاء",command=lambda:self.manage_customers_for_segment("KAYAK" if code=="KAYAKING" else "ROWING"),
                bg="#D9EEF9",fg=navy,font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="right",padx=3)
            OarActionButton(actionbar,text="عرض الحجوزات",command=lambda:self.open_workspace_page("الحجوزات والجدول","reservations"),
                bg="#D9EEF9",fg=navy,font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="left",padx=3)
            OarActionButton(actionbar,text="جديد",command=lambda:show_form(code),
                bg="#D9EEF9",fg=navy,font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="left",padx=3)
            if code == "KAYAKING":
                OarActionButton(actionbar,text="فتح ريت الكباتن",command=self.show_kayak_captain_rates,
                    bg="#FFF0C2",fg="#735000",font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="left",padx=3)
            elif code == "ROWING":
                OarActionButton(actionbar,text="فتح أجور كباتن التجديف الشهرية",
                    command=self.add_rowing_monthly_captain_payment,
                    bg="#FFF0C2",fg="#735000",font=("Segoe UI",9,"bold"),padx=8,pady=7).pack(side="left",padx=3)
            if code in ("KAYAKING", "ROWING"):
                # Keep both expense actions visible in each direct-entry screen:
                # open the full expense register, or start a new expense entry.
                OarActionButton(actionbar,text="فتح المصروفات",
                    command=lambda:self.open_workspace_page("سجل المصروفات","expenses"),
                    bg="#DCEFE4",fg="#155B35",font=("Segoe UI",10,"bold"),padx=10,pady=7).pack(side="left",padx=3)
                OarActionButton(actionbar,text="إضافة مصروف",command=self.add_expense,
                    bg="#EAF5EC",fg="#155B35",font=("Segoe UI",9,"bold"),padx=8,pady=7).pack(side="left",padx=3)
            # Stage 160: live financial rail matching the approved Kayak screen composition.
            # This is read-only presentation; the existing posting workflow remains unchanged.
            daily_box = tk.Frame(content_area, bg="#EAF5FC", width=210,
                                 highlightbackground="#A9CDE4", highlightthickness=1)
            daily_box.grid(row=0, column=0, sticky="nsew", padx=(0,4), pady=(0,2))
            daily_box.grid_propagate(False)
            daily_box.grid_columnconfigure(0, weight=1)
            dashboard_title = "ملخص مالي اليوم والكباتن" if code == "KAYAKING" else f"ملخص {title_map.get(code, 'النشاط')} اليوم"
            tk.Label(daily_box, text=dashboard_title, bg="#07518C", fg="white",
                     font=("Segoe UI", 10, "bold"), anchor="e", padx=7, pady=4).pack(fill="x")
            cards = tk.Frame(daily_box, bg="#EAF5FC")
            cards.pack(fill="x", padx=5, pady=5)
            daily_values = {"gross":tk.StringVar(value="0.00"),
                            "commission":tk.StringVar(value="0.00"),
                            "wages":tk.StringVar(value="0.00"),
                            "net":tk.StringVar(value="0.00")}
            daily_metrics = [("إجمالي الإيرادات","gross","#07518C"),
                             ("صافي الإيراد","net","#08764D")]
            if code == "KAYAKING":
                daily_metrics = [("إجمالي الإيرادات","gross","#07518C"),
                                 ("عمولات المنصات","commission","#A32626"),
                                 ("أجور الكباتن","wages","#A32626"),
                                 ("صافي إيراد اليوم","net","#08764D")]
            for metric_title, key, color in daily_metrics:
                card=tk.Frame(cards,bg="white",highlightbackground="#B8D5E8",highlightthickness=1)
                card.pack(fill="x",pady=2)
                tk.Label(card,text=metric_title,bg="white",fg=navy,font=("Segoe UI",9,"bold"),
                         anchor="e").pack(side="right",fill="x",expand=True,padx=7,pady=4)
                tk.Label(card,textvariable=daily_values[key],bg="white",fg=color,
                         font=("Segoe UI",11,"bold")).pack(side="left",padx=7,pady=3)
            collection_frame=tk.Frame(daily_box,bg="#EAF5FC")
            if code == "KAYAKING":
                collection_frame.pack(fill="x",padx=4,pady=(2,4))
                tk.Label(collection_frame,text="ملخص التحصيل اليومي",bg="#D6EAF7",fg=navy,
                         font=("Segoe UI",9,"bold"),anchor="e",padx=6,pady=4).pack(fill="x")
                collection_tree=ttk.Treeview(collection_frame,columns=("method","amount"),
                    show="headings",height=4)
                collection_tree.heading("method",text="وسيلة التحصيل")
                collection_tree.heading("amount",text="المبلغ")
                collection_tree.column("method",width=105,anchor="e",stretch=True)
                collection_tree.column("amount",width=85,anchor="center",stretch=False)
                collection_tree.pack(fill="x")
            else:
                collection_tree=None
            captain_frame=tk.Frame(daily_box,bg="#EAF5FC")
            if code == "KAYAKING":
                captain_frame.pack(fill="both",expand=True,padx=4,pady=(0,4))
                tk.Label(captain_frame,text="الكباتن وتشغيلاتهم وقيمة الريت المسجل",bg="#D6EAF7",fg=navy,
                         font=("Segoe UI",9,"bold"),anchor="e",padx=6,pady=4).pack(fill="x")
            else:
                captain_frame.pack_forget()
            captain_cols=("captain","operations","rate")
            captain_tree=ttk.Treeview(captain_frame,columns=captain_cols,show="headings",height=5)
            captain_headers={"captain":"الكابتن","operations":"عمليات","rate":"ريت التشغيل"}
            captain_widths={"captain":105,"operations":48,"rate":75}
            for col in captain_cols:
                captain_tree.heading(col,text=captain_headers[col])
                captain_tree.column(col,width=captain_widths[col],minwidth=captain_widths[col],
                                    anchor="center",stretch=(col=="captain"))
            captain_tree.pack(fill="both",expand=True)

            def refresh_daily_dashboard(*_):
                day_value=vars_["date"].get().strip()
                try:
                    day_iso=parse_user_date(day_value,"التاريخ").isoformat()
                    with self.conn() as con:
                        totals=con.execute("""SELECT COALESCE(SUM(total_amount),0) gross,
                                COALESCE(SUM(cash_amount),0) cash, COALESCE(SUM(bank_amount),0) bank,
                                COALESCE(SUM(vodafone_amount),0) vodafone,
                                COALESCE(SUM(waffarha_amount),0) waffarha,
                                COALESCE(SUM(waffarha_commission_amount),0) commission
                            FROM revenues WHERE activity_id=? AND date(COALESCE(operation_date,revenue_date))=date(?)""",
                            (activity["activity_id"],day_iso)).fetchone()
                        rowing_subscriptions = 0.0
                        if code == "ROWING":
                            rowing_subscriptions = float(con.execute(
                                """SELECT COALESCE(SUM(amount),0) FROM subscription_sales
                                   WHERE date(sale_date)=date(?) AND status<>'CANCELLED'""",
                                (day_iso,)).fetchone()[0] or 0)
                        captain_rows=[]
                        if code == "KAYAKING":
                            captain_rows=con.execute("""SELECT cp.captain_id,cp.captain_name,
                                COUNT(DISTINCT k.revenue_id) operations,ROUND(SUM(k.rate),2) earned,
                                ROUND(COALESCE((SELECT SUM(p.amount) FROM captain_payments p
                                  WHERE p.captain_id=cp.captain_id AND p.payment_date=?
                                  AND p.wage_type='KAYAK_DAILY'),0),2) paid
                                FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                                JOIN captains cp ON cp.captain_id=k.captain_id
                                WHERE date(COALESCE(r.operation_date,r.revenue_date))=date(?) GROUP BY cp.captain_id,cp.captain_name
                                ORDER BY cp.captain_name""",(day_iso,day_iso)).fetchall()
                    gross=float(totals["gross"] or 0) + rowing_subscriptions
                    commission=float(totals["commission"] or 0)
                    wages=sum(float(x["earned"] or 0) for x in captain_rows)
                    daily_values["gross"].set(f"{gross:,.2f}")
                    daily_values["commission"].set(f"{commission:,.2f}")
                    daily_values["wages"].set(f"{wages:,.2f}")
                    daily_values["net"].set(f"{gross-commission-wages:,.2f}")
                    if collection_tree is not None:
                        for item in collection_tree.get_children(): collection_tree.delete(item)
                        for label,key in (("نقدي","cash"),("بنك","bank"),
                                          ("فودافون كاش","vodafone"),("وفرها","waffarha")):
                            collection_tree.insert("","end",values=(label,f'{float(totals[key] or 0):,.2f}'))
                    for item in captain_tree.get_children(): captain_tree.delete(item)
                    for x in captain_rows:
                        earned=float(x["earned"] or 0); paid=float(x["paid"] or 0)
                        captain_tree.insert("","end",values=(x["captain_name"],x["operations"],f"{earned:,.2f}"))
                except Exception:
                    # A partially typed date must not interrupt normal data entry.
                    return
            operation_date_var = vars_["water_date"] if code == "KAYAKING" else vars_["date"]
            def refresh_selected_operation_day(*_):
                selected_day["value"] = operation_date_var.get().strip()
                refresh_recent()
                refresh_daily_dashboard()
            operation_date_var.trace_add("write",refresh_selected_operation_day)
            selected_day["value"] = operation_date_var.get().strip()
            refresh_recent()
            refresh_daily_dashboard()
            apply_rtl_widget_tree(form_panel)
            apply_rtl_widget_tree(recent_box)
            # Recalculate after Tk has completed all nested grids, labels and
            # payment-table columns for the selected activity.
            form_canvas.after_idle(_refresh_revenue_form_scrollregion)
            form_canvas.after(120, _refresh_revenue_form_scrollregion)

        # The approved Kayak revenue source panel has exactly eight tiles,
        # arranged as four rows by two columns, matching the supplied reference.
        # LANCH remains a supported activity in the database but is not a tile
        # on this approved screen.
        source_buttons = [
            ("الكاياك","KAYAKING","🛶"),("التجديف","ROWING","🚣"),
            ("الأرجوميتر","ERGOMETER","🏋"),("SUP","SUP","🏄"),
            ("اليوجا","YOGA","🧘"),("اللانش","LANCH","🚤"),
            ("تأجير المراكب","BOAT_RENTAL","🛶"),("إيجار الجيم","GYM_RENT","＋"),
            ("إيرادات أخرى","OTHER","＋")
        ]
        source_grid = tk.Frame(source_panel, bg="#E5F2FA")
        source_grid.pack(fill="both", expand=True, padx=6, pady=6)
        source_frames=[]
        source_row_count=(len(source_buttons)+1)//2
        for source_row in range(source_row_count):
            source_grid.grid_rowconfigure(source_row, weight=1, uniform="source_tiles")
        source_frame_colors=["#D69B16","#147DB5","#168A54","#6A55A3","#168A9B","#D07828","#647D91","#B28A25"]
        for i,(label,code,icon) in enumerate(source_buttons):
            row,col=divmod(i,2)
            accent=source_frame_colors[i % len(source_frame_colors)]
            frame=tk.Frame(source_grid,bg=accent,highlightbackground="#B8C7D2",highlightthickness=1,bd=0)
            frame.grid(row=row,column=col,sticky="nsew",padx=4,pady=4)
            btn=OarActionButton(frame,text=f"{icon}\n{label}",command=lambda c=code:show_form(c),
                bg="#EAF6FC" if i==0 else "#F8FCFF",fg=navy,activebackground="#C7E8F8",
                font=("Segoe UI",10,"bold"),width=12,height=2,relief="raised",bd=1,
                highlightbackground=accent,highlightthickness=2,wraplength=100,justify="center",
                padx=4,pady=3)
            btn.pack(fill="both",expand=True,padx=2,pady=2)
            source_frames.append(frame)
            source_grid.grid_columnconfigure(col,weight=1)
        tk.Label(source_panel,text="اختيار النشاط يفتح نموذج التسجيل المناسب",
                 bg="#E5F2FA",fg="#36556C",font=("Segoe UI",9),wraplength=220,
                 justify="center").pack(fill="x",padx=8,pady=6)

        refresh_recent()
        show_form("ERGOMETER")
        apply_rtl_widget_tree(source_panel)
        apply_rtl_widget_tree(recent_box)

    def _apply_revenue_shell_mode(self, enabled):
        """Switch the revenue workspace to the approved vertical-sidebar shell."""
        if not hasattr(self, "_app_body"):
            return
        enabled=bool(enabled)
        if enabled == self._revenue_shell_active:
            return
        body=self._app_body
        if enabled:
            self._app_nav.pack_forget()
            self._app_left_sidebar.grid_remove()
            self._app_right_sidebar.grid_remove()
            body.grid_columnconfigure(0,weight=0,minsize=154)
            body.grid_columnconfigure(1,weight=1,minsize=500)
            body.grid_columnconfigure(2,weight=0,minsize=0)
            if self._revenue_sidebar is None or not self._revenue_sidebar.winfo_exists():
                rail=tk.Frame(body,bg="#073B70",width=150,highlightbackground="#1A8BC2",highlightthickness=2)
                rail.grid(row=0,column=0,sticky="nsew",padx=(3,2),pady=3)
                rail.grid_propagate(False)
                cap=tk.Frame(rail,bg="#052D55",height=78)
                cap.pack(fill="x",padx=4,pady=(5,9)); cap.pack_propagate(False)
                tk.Label(cap,text="OARSAIL\nPLATINUM 2026",bg="#052D55",fg="white",
                         font=("Segoe UI",12,"bold"),justify="center").pack(fill="both",expand=True)
                nav_items=[
                    ("الرئيسية","⌂",lambda:self.open_workspace_page("الرئيسية","home")),
                    ("النماذج المعتمدة","▦",lambda:self.open_workspace_page("النماذج المعتمدة","approved_forms")),
                    ("الإيرادات","▤",lambda:self.open_workspace_page("سجل الإيرادات","revenues")),
                    ("المصروفات","▣",lambda:self.open_workspace_page("سجل المصروفات","expenses")),
                    ("العملاء والأعضاء","♟",lambda:self.open_workspace_page("كل ملفات العملاء","customers")),
                    ("الحجوزات","▦",lambda:self.open_workspace_page("الحجوزات والجدول","reservations")),
                    ("متابعة النزول","⚑",lambda:self.open_workspace_page("إدارة الرحلات","activities")),
                    ("الاشتراكات","▥",lambda:self.open_workspace_page("الاشتراكات","subscriptions")),
                    ("التقارير","▧",lambda:self.open_workspace_page("التقارير المالية","reports")),
                    ("الإعدادات","⚙",lambda:self.open_workspace_page("الإعدادات","settings")),
                ]
                for label,icon,command in nav_items:
                    btn=tk.Frame(rail,bg="#07518C",highlightbackground="#2E9BCB",highlightthickness=1)
                    btn.pack(fill="x",padx=6,pady=4)
                    OarActionButton(btn,text=f"{icon}  {rtl_text(label)}",command=command,
                        bg="#07518C",fg="white",activebackground="#0879B9",activeforeground="white",
                        font=("Segoe UI",10,"bold"),relief="flat",bd=0,padx=5,pady=9,
                        wraplength=130,justify="center").pack(fill="x",padx=1,pady=1)
                self._revenue_sidebar=rail
            else:
                self._revenue_sidebar.grid()
            self._app_center.grid_configure(row=0,column=1,columnspan=2,sticky="nsew",padx=(2,3),pady=3)
        else:
            if self._revenue_sidebar is not None and self._revenue_sidebar.winfo_exists():
                self._revenue_sidebar.grid_remove()
            self._app_left_sidebar.grid()
            self._app_right_sidebar.grid()
            body.grid_columnconfigure(0,weight=0,minsize=198)
            body.grid_columnconfigure(1,weight=1,minsize=360)
            body.grid_columnconfigure(2,weight=0,minsize=198)
            self._app_center.grid_configure(row=0,column=1,columnspan=1,sticky="nsew",padx=2,pady=3)
            self._app_nav.pack(fill="x",before=body)
        self._revenue_shell_active=enabled

    def _designer_on_widget_map(self, event):
        """Reapply saved layout whenever a fresh registration/edit popup is opened."""
        try:
            top = event.widget.winfo_toplevel()
            if top is self or top is getattr(self, "_designer_bar", None):
                return
            if getattr(self, "_designer_apply_pending", False):
                return
            self._designer_apply_pending = True
            def apply_popup():
                self._designer_apply_pending = False
                try:
                    if top.winfo_exists() and top is not getattr(self, "_designer_bar", None):
                        self._apply_saved_designer_styles(top)
                except Exception:
                    pass
            self.after_idle(apply_popup)
        except Exception:
            pass

    def open_workspace_page(self, title, kind):
        # Remember the active workspace route so completed forms refresh the
        # current page (the old notebook-based refresh path is no longer used).
        self.current_workspace_title = title
        self.current_workspace_kind = kind
        self._apply_revenue_shell_mode(kind == "revenues")
        page_modules={"التحويلات":"journals","المردودات":"journals"}
        for child in self.workspace.winfo_children():
            child.destroy()
        if kind != "home":
            mapping = {"reception":"customers", "reservations":"customers", "customers":"customers", "kayak_customers":"customers", "rowing_trainees":"customers", "captains":"captains", "equipment":"settings", "attendance":"subscriptions", "rowing_sessions":"subscriptions",
                       "accounts":"settings", "activities":"settings", "categories":"settings", "plans":"settings", "permits":"kayak_revenue", "boats":"captains", "revenues":"kayak_revenue",
                       "subscriptions":"subscriptions", "expenses":"expenses", "collections":"waffarha", "platform_services":"waffarha", "suppliers":"suppliers", "captains_pay":"wages",
                       "transfers":"journals", "refunds":"journals", "assets":"fixed_assets", "journal":"journals",
                       "reports":"reports", "settings":"settings", "approved_forms":"dashboard", "day_close":"journals",
                       "daily_ops_rowing":"subscriptions", "daily_ops_kayak":"kayak_revenue"}
            module = mapping.get(kind, "dashboard")
            if kind == "refunds":
                if not (self.authorize("journals", "view", show_message=False) or
                        self.authorize("expenses", "view", show_message=False)):
                    messagebox.showwarning("الصلاحيات", "عرض مردودات الإيرادات متاح للمالية أو مسؤول المصروفات.", parent=self)
                    return
            elif not self.authorize(module, "view"):
                return
        heading = tk.Frame(self.workspace, bg="#F4F6F8")
        heading.pack(fill="x", padx=24, pady=(20, 8))
        tk.Label(heading, text=title, bg="#F4F6F8", fg="#102F46", font=("Segoe UI", 19, "bold"), anchor="e").pack(side="right")
        if kind != "home":
            OarActionButton(heading,text="↩ العودة إلى القائمة الرئيسية",
                command=lambda:self.open_workspace_page("الرئيسية","home"),
                bg="#DCECF8",fg="#073B70",activebackground="#C6E2F5",
                relief="ridge",bd=1,font=("Segoe UI",10,"bold"),padx=12,pady=5).pack(side="left")
        OarActionButton(heading,text="✎ وضع التصميم",command=self.start_visual_designer,
            bg="#087A36",fg="#FFFFFF",font=("Segoe UI",10,"bold"),padx=10,pady=5).pack(side="left",padx=6)
        page = tk.Frame(self.workspace, bg="#FFFFFF", highlightbackground="#D8E0E6", highlightthickness=1)
        page.pack(fill="both", expand=True, padx=24, pady=(4, 20))
        if kind == "home":
            self.home_tab(page)
        elif kind == "reception":
            self.customer_reception_page(page)
        elif kind == "approved_forms":
            self.approved_forms_hub(page)
        elif kind == "revenues":
            self.revenue_entry_page(page)
        elif kind in ("reports", "settings"):
            getattr(self, "reports_tab" if kind == "reports" else "settings_tab")(page)
        elif kind == "day_close":
            self.day_close_page(page)
        elif kind == "journal":
            self.unified_journal_page(page)
        elif kind in ("daily_ops_rowing", "daily_ops_kayak"):
            self.daily_operations_page(page, "ROWING" if kind == "daily_ops_rowing" else "KAYAKING")
        else:
            self.list_tab(page, kind)
        self.after(120, lambda p=page: self._apply_saved_designer_styles(p))
        self.after(350, lambda p=page: self._apply_saved_designer_styles(p))

    def approved_forms_hub(self, parent):
        """Unified launchpad for the approved OARSAIL operational and accounting forms."""
        parent.configure(bg="#DDF3FA")
        navy, blue, pale = "#003E68", "#279ACF", "#EAF6FC"
        header=tk.Frame(parent,bg=navy)
        header.pack(fill="x",padx=14,pady=(14,8))
        tk.Label(header,text="النماذج المعتمدة – OARSAIL PLATINUM 2026",
                 bg=navy,fg="white",font=("Segoe UI",16,"bold")).pack(anchor="e",padx=14,pady=12)
        tk.Label(parent,text="اختر النموذج لفتح شاشة التسجيل أو السجل التشغيلي المرتبط به.",
                 bg="#DDF3FA",fg="#003E68",font=("Segoe UI",11)).pack(anchor="e",padx=22,pady=(0,8))
        canvas=tk.Canvas(parent,bg="#DDF3FA",highlightthickness=0)
        scroll=ttk.Scrollbar(parent,orient="vertical",command=canvas.yview)
        body=tk.Frame(canvas,bg="#DDF3FA")
        body.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0),window=body,anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left",fill="both",expand=True,padx=(12,0),pady=8)
        scroll.pack(side="right",fill="y",padx=(0,12),pady=8)
        groups=[
            ("الإيرادات والتحصيل",[
                ("تسجيل إيرادات الكاياك","direct_kayak",lambda:self.open_direct_activity_registration("KAYAKING")),
                ("تسجيل إيرادات التجديف","direct_rowing",lambda:self.open_direct_activity_registration("ROWING")),
                ("سجل الإيرادات","revenues",lambda:self.open_workspace_page("سجل الإيرادات","revenues")),
                ("مردودات الإيرادات","refunds",lambda:self.open_workspace_page("مردودات الإيرادات","refunds")),
            ]),
            ("الكباتن والريت والمدفوعات",[
                ("كشف ريتات وأجور الكباتن","captain_rates",self.show_kayak_captain_rates),
                ("سجل مدفوعات الكباتن","captains_pay",lambda:self.open_workspace_page("مدفوعات الكباتن","captains_pay")),
                ("صرف أجر كابتن / مجموعة","pay_captain",self.add_captain_payment),
                ("كشف أجور الكباتن","wage_report",self.show_captain_wage_balances),
            ]),
            ("تسويات أصحاب مراكب الكاياك",[
                ("نموذج التسوية الشهرية","owner_settlement",self.open_kayak_owner_settlement_form),
                ("إدارة أصحاب المراكب","owners",self.show_kayak_owner_management),
                ("كشف حساب المالك / بوردز","owner_statement",self.show_kayak_owner_statement),
            ]),
            ("المصروفات والموردون",[
                ("سجل المصروفات","expenses",lambda:self.open_workspace_page("سجل المصروفات","expenses")),
                ("تسجيل مصروف جديد","new_expense",self.add_expense),
                ("دليل البنود الرئيسية والفرعية","expense_taxonomy",self.manage_expense_taxonomy),
                ("سجل الموردين","suppliers",lambda:self.open_workspace_page("سجل الموردين","suppliers")),
                ("إضافة مورد","new_supplier",self.manage_suppliers),
            ]),
            ("العملاء والاشتراكات والمخزون والأصول",[
                ("عملاء الكاياك","kayak_customers",lambda:self.open_workspace_page("عملاء الكاياك","kayak_customers")),
                ("متدربو التجديف","rowing_trainees",lambda:self.open_workspace_page("متدربو التجديف","rowing_trainees")),
                ("الاشتراكات والحضور","subscriptions",lambda:self.open_workspace_page("الاشتراكات","subscriptions")),
                ("الأصناف والمخزون","equipment",lambda:self.open_workspace_page("الأصناف والمخزون","equipment")),
                ("الأصول الثابتة","assets",lambda:self.open_workspace_page("الأصول الثابتة","assets")),
            ]),
        ]
        for group_title,items in groups:
            card=tk.Frame(body,bg="#FFFFFF",highlightbackground="#A9CDE4",highlightthickness=1)
            card.pack(fill="x",padx=8,pady=7)
            tk.Label(card,text=group_title,bg="#D9EFFA",fg=navy,
                     font=("Segoe UI",12,"bold"),anchor="e").pack(fill="x",padx=1,pady=1,ipady=6)
            grid=tk.Frame(card,bg="#FFFFFF")
            grid.pack(fill="x",padx=8,pady=8)
            for idx,(label,_key,command) in enumerate(items):
                rr,cc=divmod(idx,3)
                btn=OarActionButton(grid,text=label,command=command,bg=pale,fg=navy,
                    activebackground="#CDEAF8",font=("Segoe UI",10,"bold"),
                    relief="ridge",bd=1,padx=8,pady=10,wraplength=210,justify="center")
                btn.grid(row=rr,column=cc,sticky="nsew",padx=4,pady=4)
                grid.grid_columnconfigure(cc,weight=1)
        apply_rtl_widget_tree(parent)

    def logout(self):
        if self.user and self.session_id:
            with self.conn() as c: security.logout(c,self.session_id,self.user["user_id"])
        self.user=None; self.session_id=None; self.login()

    def on_close(self):
        try:
            if self.user and self.session_id:
                with self.conn() as c: security.logout(c,self.session_id,self.user["user_id"])
        finally:
            self.destroy()

    def require_admin_correction(self, parent=None):
        """Gate record corrections behind the authenticated Admin role."""
        if self.user and self.user.get("role_code") == "ADMIN":
            return True
        messagebox.showwarning("صلاحية التعديل", "تعديل السجلات والبيانات السابقة متاح لمدير النظام فقط.", parent=parent or self)
        return False

    def authorize(self,module,action,show_message=True):
        if not self.user:
            return False
        # Older screens used the word "read" before the security matrix
        # standardized on "view". Keep this safe alias to avoid denying
        # valid read-only reports (notably the general ledger) to Admin.
        if action == "read":
            action = "view"
        with self.conn() as c:
            ok=security.allowed(c,self.user["user_id"],module,action)
            if ok:
                security.audit(c,self.user["user_id"],"ACCESS_"+action.upper(),module,None,"Authorized UI action")
                c.commit()
        if not ok and show_message:
            messagebox.showwarning("الصلاحيات","ليست لديك صلاحية لتنفيذ هذا الإجراء.")
        return ok

    def can_write(self):
        caller=inspect.currentframe().f_back.f_code.co_name
        module_map={
            "manage_customers":"customers","manage_customers_for_segment":"customers","edit_selected_customer":"customers","manage_captains":"captains","edit_selected_captain":"captains","manage_equipment":"settings","add_inventory_movement_ui":"settings",
            "manage_users":"users","manage_accounts":"settings","manage_activities":"settings",
            "manage_categories":"settings","manage_plans":"settings","import_access":"settings",
            "add_reservation":"customers","add_operation_permit":"kayak_revenue","add_boat":"captains",
            "add_revenue":"kayak_revenue","add_subscription":"subscriptions","add_expense":"expenses",
            "add_collection":"waffarha","add_platform_service":"waffarha","add_platform_collection":"waffarha","manage_suppliers":"suppliers","add_captain_payment":"wages","add_transfer":"journals",
            "add_manual_journal":"journals","add_refund":"journals","add_boat_rental_expense":"expenses","add_asset":"fixed_assets",
            "add_attendance":"subscriptions","add_rowing_session":"subscriptions",
            "add_staff_advance":"advances", "repay_staff_advance":"advances",
            "add_gratuity":"expenses", "add_customer_commission":"expenses"
        }
        module=module_map.get(caller)
        if module is None:
            messagebox.showwarning("الصلاحيات","هذا الإجراء غير مسجل في مصفوفة الصلاحيات.")
            return False
        return self.authorize(module,"create")

    def home_tab(self,parent):
        """Scrollable home workspace so every module remains reachable on short screens."""
        parent.configure(bg="#EAF5FC")
        viewport=tk.Frame(parent,bg="#EAF5FC")
        viewport.pack(fill="both",expand=True)
        canvas=tk.Canvas(viewport,bg="#EAF5FC",highlightthickness=0,borderwidth=0)
        scrollbar=ttk.Scrollbar(viewport,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right",fill="y")
        canvas.pack(side="left",fill="both",expand=True)
        content=tk.Frame(canvas,bg="#EAF5FC")
        content_window=canvas.create_window((0,0),window=content,anchor="nw")
        def update_scroll_region(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
        def fit_content_width(event):
            canvas.itemconfigure(content_window,width=event.width)
        content.bind("<Configure>",update_scroll_region)
        canvas.bind("<Configure>",fit_content_width)
        def wheel_scroll(event):
            if getattr(event,"delta",0):
                canvas.yview_scroll(int(-event.delta/120),"units")
            elif getattr(event,"num",None)==4:
                canvas.yview_scroll(-3,"units")
            elif getattr(event,"num",None)==5:
                canvas.yview_scroll(3,"units")
        canvas.bind("<MouseWheel>",wheel_scroll)
        canvas.bind("<Button-4>",wheel_scroll)
        canvas.bind("<Button-5>",wheel_scroll)
        parent=content
        titlebar=tk.Frame(parent,bg="#EAF5FC")
        titlebar.pack(fill="x",padx=14,pady=(10,4))
        tk.Label(titlebar,text="مركز العمليات والإدارة",bg="#EAF5FC",fg="#073B70",
                 font=("Segoe UI",18,"bold")).pack(side="right")
        tk.Label(titlebar,text="اختر الوحدة المطلوبة لبدء العمل",bg="#EAF5FC",fg="#58758B",
                 font=("Segoe UI",9)).pack(side="left",padx=8)

        groups=[
          ("الحجوزات والعمليات","#9A6A12",[
            ("الحجوزات والجدول","customers","reservations"),
            ("جلسات الكاياك","kayak_revenue","revenues"),
            ("كشف ريتات وأجور الكباتن – كاياك وتجديف","wages","captain_rates"),
            ("جلسات التجديف والحضور","subscriptions","attendance"),
            ("تنفيذ سيشنات التجديف","subscriptions","rowing_sessions"),
            ("أذون التشغيل","kayak_revenue","permits"),
            ("سجل عملاء الكاياك","customers","kayak_customers"),
            ("سجل متدربي التجديف","customers","rowing_trainees"),
            ("كل ملفات العملاء","customers","customers"),
            ("المراكب والمعدات","captains","boats"),
            ("فتح وإغلاق يوم التجديف","subscriptions","daily_ops_rowing"),
            ("فتح وإغلاق يوم الكاياك","kayak_revenue","daily_ops_kayak")]),
          ("الإيرادات والمصروفات","#07518C",[
            ("تسجيل كاياك مباشر","kayak_revenue","direct_kayak"),
            ("تسجيل تجديف مباشر","subscriptions","direct_rowing"),
            ("تسجيل الإيرادات","kayak_revenue","revenues"),
            ("تسجيل المصروفات","expenses","expenses"),
            ("صرف أجور كباتن التجديف الشهرية","wages","captains_pay"),
            ("تحصيل وافرها","waffarha","collections"),
            ("مستحقات المنصات (طلبات وTribs)","waffarha","platform_services"),
            ("سجل الموردين","suppliers","suppliers"),
            ("مردودات الإيرادات","journals","refunds"),
            ("الانتقالات وبدلات المواصلات","expenses","transport_allowance")]),
          ("المدينون والدائنون والموردون","#A45A18",[
            ("إضافة مدين / دائن وفتح حساب باسمه","settings","party_new"),
            ("تسجيل حركة على حساب طرف","journals","party_transaction"),
            ("كشف حساب طرف","reports","party_statement"),
            ("سجل الموردين","suppliers","suppliers")]),
          ("المحاسبة والقيود","#08734B",[
            ("دفتر اليومية الموحد","journals","journal"),
            ("الأستاذ العام لكل حساب","journals","general_ledger"),
            ("ترحيل القيود الآلي","journals","journal"),
            ("أرصدة الحسابات وميزان المراجعة","journals","journal"),
            ("الإقفال اليومي والفترات المحاسبية","journals","day_close"),
            ("نموذج التحويلات بين الحسابات","journals","transfers"),
            ("دليل الحسابات","settings","accounts")]),
          ("الأصول والمخزون","#70418B",[
            ("الأصول الثابتة","fixed_assets","assets"),
            ("سجل الأمانات وممتلكات الغير","fixed_assets","custody"),
            ("المخزون والمستهلكات","settings","equipment"),
            ("الصيانة والإصلاحات","settings","settings"),
            ("الجرد وتقييم الأصول","fixed_assets","assets"),
            ("إحصائية الأصول والمعدات والعهد","fixed_assets","assets")]),
          ("التقارير المالية والإدارية","#087E9A",[
            ("التقرير اليومي","reports","reports"),
            ("تقرير الإيرادات","reports","reports"),
            ("تقرير المصروفات","reports","reports"),
            ("صافي الإيراد المالي","reports","reports"),
            ("ميزان المراجعة","reports","reports"),
            ("أصحاب مراكب الكاياك والتسويات","reports","kayak_owners"),
            ("تقرير بوردز","reports","boards_report"),
            ("مطابقة قيود أجور الكباتن القديمة 205/206","reports","legacy_wage_reconciliation"),
            ("تقارير أخرى","reports","reports")]),
          ("الإعدادات والبيانات الأساسية","#8D3037",[
            ("الأنشطة والبرامج","settings","activities"),
            ("القوارب والمعدات","captains","boats"),
            ("الكباتن والأسعار","captains","captains"),
            ("الفئات والتصنيفات","settings","categories"),
            ("طرق الدفع","settings","settings"),
            ("إعدادات النظام","settings","settings")])
        ]
        grid=tk.Frame(parent,bg="#EAF5FC")
        grid.pack(fill="both",expand=True,padx=10,pady=6)
        for col in range(3): grid.columnconfigure(col,weight=1,uniform="dashboard")
        for row in range((len(groups)+2)//3): grid.rowconfigure(row,weight=1,uniform="dashboard")
        for index,(group_name,color,tiles) in enumerate(groups):
            r,c=divmod(index,3)
            panel=tk.Frame(grid,bg="white",highlightbackground=color,highlightthickness=2)
            panel.grid(row=r,column=c,sticky="nsew",padx=5,pady=5)
            tk.Label(panel,text=group_name,bg=color,fg="white",
                     font=("Segoe UI",11,"bold"),pady=7).pack(fill="x")
            tilegrid=tk.Frame(panel,bg="#F6FBFF")
            tilegrid.pack(fill="both",expand=True,padx=5,pady=5)
            tilegrid.columnconfigure(0,weight=1,uniform="home_buttons")
            tilegrid.columnconfigure(1,weight=1,uniform="home_buttons")
            for fixed_row in range(6):
                tilegrid.rowconfigure(fixed_row,weight=1,uniform="home_button_rows",minsize=42)
            for j,(label,module,kind) in enumerate(tiles):
                with self.conn() as con:
                    if kind == "refunds":
                        visible=(security.allowed(con,self.user["user_id"],"journals","view") or
                                 security.allowed(con,self.user["user_id"],"expenses","view"))
                    else:
                        visible=security.allowed(con,self.user["user_id"],module,"view")
                if not visible: continue
                rr,cc=divmod(j,2)
                action_map={"party_new":self.manage_party_account,
                            "party_transaction":self.record_party_transaction_ui,
                            "party_statement":self.show_party_account_statement,
                            "general_ledger":self.show_general_ledger,
                            "kayak_owners":self.show_kayak_owner_management,
                            "boards_report":lambda:self.show_kayak_owner_statement("بوردز"),
                            "legacy_wage_reconciliation":self.show_legacy_wage_reconciliation,
                            "captain_rates":self.show_kayak_captain_rates,
                            "direct_kayak":lambda:self.open_direct_activity_registration("KAYAKING"),
                            "direct_rowing":lambda:self.open_direct_activity_registration("ROWING"),
                            "transport_allowance":self.show_transport_allowance_form}
                b=OarActionButton(tilegrid,text=label,command=(action_map[kind] if kind in action_map else
                            (lambda t=label,k=kind:self.open_workspace_page(t,k))),
                            bg="#EAF4FC",fg="#073B70",activebackground="#D5E9F8",
                            activeforeground="#073B70",relief="ridge",bd=1,
                            font=("Segoe UI",9,"bold"),wraplength=125,justify="center",
                            width=18,height=2,padx=4,pady=5)
                b.grid(row=rr,column=cc,sticky="nsew",padx=3,pady=3)
                tilegrid.rowconfigure(rr,weight=1)
        bottom=tk.Frame(parent,bg="#EAF5FC")
        bottom.pack(fill="x",padx=12,pady=(2,8))
        tk.Label(bottom,text="سلامتك أولاً والانضباط أساس الاستمتاع",
                 bg="#EAF5FC",fg="#557087",font=("Segoe UI",9,"italic")).pack(side="right")
        tk.Label(bottom,text="قاعدة بيانات محلية مستقلة – SQLite",
                 bg="#EAF5FC",fg="#557087",font=("Segoe UI",9,"bold")).pack(side="left")

    def open_direct_activity_registration(self, activity_code):
        """Open the complete, single-window revenue form; never ask for a name first."""
        activity_code=str(activity_code).upper()
        is_rowing=activity_code=="ROWING"
        module="subscriptions" if is_rowing else "kayak_revenue"
        if not self.authorize(module,"create"):
            return
        segment="ROWING" if is_rowing else "KAYAK"
        title="تسجيل تجديف مباشر" if is_rowing else "تسجيل كاياك مباشر"
        with self.conn() as c:
            customers=c.execute("""SELECT cu.customer_id,cu.customer_name
                FROM customers cu JOIN customer_segments cs ON cs.customer_id=cu.customer_id
                WHERE COALESCE(cu.is_active,1)=1 AND cs.segment_code=?
                GROUP BY cu.customer_id,cu.customer_name ORDER BY cu.customer_name COLLATE NOCASE""",(segment,)).fetchall()
            activity=c.execute("SELECT activity_id,activity_name,revenue_account_code FROM activities WHERE UPPER(activity_name)=? AND is_active=1 LIMIT 1",(activity_code,)).fetchone()
            recent_customer_names=[]
            if not is_rowing and activity:
                recent_customer_names=[str(x[0]) for x in c.execute(
                    "SELECT DISTINCT customer_name FROM revenues WHERE activity_id=? AND COALESCE(customer_name,'')<>'' ORDER BY customer_name COLLATE NOCASE",
                    (activity["activity_id"],)).fetchall()]
        if not activity:
            messagebox.showwarning(title,"النشاط غير معرف أو غير نشط.")
            return
        customer_map={str(r["customer_name"]):dict(r) for r in customers}

        # One form from the first click: name selection/typing is inside this form.
        win=OarStandardToplevel(self); win.title(title)
        sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
        width=min(1040,max(820,sw-100)); height=min(760,max(620,sh-100))
        win.geometry(f"{width}x{height}"); win.minsize(900,620)
        # Keep a standard Windows caption and expose in-form window controls too.
        try:
            win.overrideredirect(False)
            win.wm_attributes("-toolwindow", False)
        except tk.TclError:
            pass
        win.resizable(True, True)
        win.grab_set(); win.configure(bg="#EAF5FC")
        win.grid_columnconfigure(0,weight=1); win.grid_rowconfigure(1,weight=1)
        win.grid_rowconfigure(2,weight=0)
        navy="#063B78"; blue="#075AA6"; pale="#DDF3FA"; border="#A9CDE4"
        header=tk.Frame(win,bg=navy,height=54); header.grid(row=0,column=0,sticky="ew")
        header.grid_columnconfigure(0,weight=1)
        tk.Label(header,text=title,bg=navy,fg="white",font=("Segoe UI",17,"bold")).grid(row=0,column=0,padx=16,pady=9,sticky="e")
        window_controls=tk.Frame(header,bg=navy)
        window_controls.grid(row=0,column=1,sticky="w",padx=8)
        def minimize_direct_window():
            try: win.state("iconic")
            except tk.TclError: pass
        def maximize_direct_window():
            try: win.state("zoomed")
            except tk.TclError:
                sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
                win.geometry(f"{sw}x{sh}+0+0")
        def restore_direct_window():
            try:
                win.deiconify()
                win.state("normal")
                win.lift()
            except tk.TclError: pass
        for label,callback in (("تصغير",minimize_direct_window),
                               ("تكبير",maximize_direct_window),
                               ("استعادة",restore_direct_window)):
            OarActionButton(window_controls,text=label,command=callback,
                bg="#D9EAF7",fg=navy,font=("Segoe UI",8,"bold"),padx=7,pady=3).pack(side="left",padx=2)
        content=tk.Frame(win,bg=pale,padx=18,pady=8); content.grid(row=1,column=0,sticky="nsew")
        content.grid_columnconfigure((0,1,2),weight=1)

        date_var=tk.StringVar(value=date.today().strftime("%d-%m-%Y"))
        name_var=tk.StringVar()
        type_values=["Session","Rowing Session"] if is_rowing else ["Kayaking Ride","Yacht Drive"]
        type_var=tk.StringVar(value=type_values[0])
        amount_var=tk.StringVar(); discount_pct=tk.StringVar(value="0"); discount_value=tk.StringVar(value="0")
        net_var=tk.StringVar(value="0.00"); notes_var=tk.StringVar()
        waffarha_commission_var=tk.StringVar(value="0.00")
        waffarha_net_var=tk.StringVar(value="0.00")
        session_count=tk.StringVar(value="1")
        participants_var=tk.StringVar(value="1")
        payment_vars={k:tk.StringVar(value="0.00") for k in ("cash_amount","bank_amount","vodafone_amount","waffarha_amount")}

        def field(parent,label,var,row,col,width=24,values=None,editable=False):
            box=tk.Frame(parent,bg=pale); box.grid(row=row,column=col,sticky="ew",padx=7,pady=6)
            tk.Label(box,text=label,bg=pale,fg="#101820",font=("Segoe UI",11,"bold")).pack(anchor="e")
            if values is not None:
                w=ttk.Combobox(box,textvariable=var,values=values,state=("normal" if editable else "readonly"),justify="right",font=("Segoe UI",11),width=width)
            else:
                w=tk.Entry(box,textvariable=var,justify="right",font=("Segoe UI",11),bg="white",relief="solid",bd=1)
            w.pack(fill="x",ipady=5,pady=(3,0))
            return w

        field(content,"التاريخ",date_var,0,2,18)
        kayak_name_defaults=["عملاء كاياك نقدي","عملاء كاياك وفرها","عملاء كاياك تريبس"]
        name_suggestions=(kayak_name_defaults+sorted(set(recent_customer_names)|set(customer_map),key=str.casefold)) if not is_rowing else sorted(customer_map,key=str.casefold)
        name_box=field(content,"الاسم / جهة التحصيل",name_var,0,1,30,values=name_suggestions,editable=True)
        field(content,"نوع العملية",type_var,0,0,22,values=type_values)
        # Keep the customer field genuinely free-text. Prefix autocomplete used
        # to open/select the first matching dropdown item on every keystroke,
        # which could steal focus after the first character and truncate names.
        # Existing customers remain selectable from the combobox dropdown.
        name_box.configure(state="normal", values=name_suggestions)
        name_box.bind("<FocusOut>",lambda e: name_var.set(name_var.get().strip()), add="+")

        row=1
        if is_rowing:
            field(content,"عدد السيشنات",session_count,row,2,12)
            field(content,"السعر",amount_var,row,1,18)
            field(content,"الخصم %",discount_pct,row,0,12)
        else:
            field(content,"قيمة العملية",amount_var,row,2,18)
            field(content,"الخصم %",discount_pct,row,1,12)
            participant_box=field(content,"عدد الأفراد",participants_var,row,0,10)
            participant_box.configure(validate="key", validatecommand=(win.register(lambda v: v.isdigit() and (v=="" or 1<=int(v)<=100)), "%P"))
            field(content,"قيمة الخصم",discount_value,row+1,0,12)
            row+=1
        row+=1
        summary=tk.Frame(content,bg="#DDF3FA",highlightbackground=border,highlightthickness=1,padx=8,pady=8)
        summary.grid(row=row,column=0,columnspan=3,sticky="ew",padx=7,pady=6)
        tk.Label(summary,text="صافي المبلغ",bg="#DDF3FA",fg="#111",font=("Segoe UI",12,"bold")).pack(side="right",padx=12)
        tk.Label(summary,textvariable=net_var,bg="#DDF3FA",fg="#087A37",font=("Segoe UI",16,"bold")).pack(side="right",padx=12)
        # Show the exact revenue account used by the posting engine before saving.
        with self.conn() as account_con:
            account_row=account_con.execute("SELECT account_name FROM accounts WHERE account_code=? LIMIT 1",(str(activity["revenue_account_code"]),)).fetchone()
        account_name=str(account_row["account_name"]) if account_row else "حساب الإيراد المعتمد للنشاط"
        tk.Label(summary,text=f"حساب الإيراد: {activity['revenue_account_code']} - {account_name}",
                 bg="#DDF3FA",fg=navy,font=("Segoe UI",9,"bold")).pack(side="left",padx=10)
        def update_net(*_):
            try:
                gross=float(amount_var.get() or 0)
                if is_rowing: gross *= max(1,int(session_count.get() or 1))
                pct=float(discount_pct.get() or 0)
                if not 0<=pct<=100: return
                disc=round(gross*pct/100,2)
                discount_value.set(f"{disc:.2f}")
                net_var.set(f"{max(0,gross-disc):.2f}")
            except Exception:
                net_var.set("0.00")
        for v in (amount_var,discount_pct): v.trace_add("write",update_net)
        row+=1
        pay=tk.LabelFrame(content,text="توزيع التحصيل (يمكن استخدام أكثر من وسيلة)",bg=pale,fg=navy,font=("Segoe UI",11,"bold"),padx=8,pady=8)
        pay.grid(row=row,column=0,columnspan=3,sticky="ew",padx=7,pady=7)
        pay.grid_columnconfigure((0,1,2,3),weight=1)
        channels=[("وفرها","waffarha_amount"),("فودافون كاش","vodafone_amount"),("بنك كريدي أجريكول مصر – 11018180253912","bank_amount"),("كاش","cash_amount")]
        for col,(label,key) in enumerate(channels):
            cell=tk.Frame(pay,bg=pale); cell.grid(row=0,column=col,sticky="ew",padx=5)
            tk.Label(cell,text=label,bg=pale,fg="#111",font=("Segoe UI",10,"bold"),wraplength=190).pack(pady=(0,4))
            tk.Entry(cell,textvariable=payment_vars[key],justify="center",font=("Segoe UI",11),bg="white",relief="solid",bd=1).pack(fill="x",ipady=4)
        row+=1
        waffarha_summary=tk.Frame(content,bg="#E7F4FC",highlightbackground=border,highlightthickness=1,padx=8,pady=6)
        waffarha_summary.grid(row=row,column=0,columnspan=3,sticky="ew",padx=7,pady=(0,6))
        waffarha_summary.grid_columnconfigure((0,1,2),weight=1)
        tk.Label(waffarha_summary,text="عمولة وفرها 10%",bg="#E7F4FC",fg=navy,font=("Segoe UI",9,"bold")).grid(row=0,column=2,sticky="e",padx=6)
        tk.Label(waffarha_summary,textvariable=waffarha_commission_var,bg="#E7F4FC",fg="#9A5A00",font=("Segoe UI",10,"bold")).grid(row=1,column=2,sticky="e",padx=6)
        tk.Label(waffarha_summary,text="صافي مستحق وفرها 90%",bg="#E7F4FC",fg=navy,font=("Segoe UI",9,"bold")).grid(row=0,column=1,sticky="e",padx=6)
        tk.Label(waffarha_summary,textvariable=waffarha_net_var,bg="#E7F4FC",fg="#087A37",font=("Segoe UI",10,"bold")).grid(row=1,column=1,sticky="e",padx=6)
        tk.Label(waffarha_summary,text="الصافي لا يغير إجمالي إيراد العميل",bg="#E7F4FC",fg="#506B80",font=("Segoe UI",8)).grid(row=0,column=0,rowspan=2,sticky="e",padx=6)
        def update_waffarha_summary(*_):
            try:
                gross_waffarha=max(0.0,float(payment_vars["waffarha_amount"].get() or 0))
            except (TypeError,ValueError):
                gross_waffarha=0.0
            commission=round(gross_waffarha*0.10,2)
            waffarha_commission_var.set(f"{commission:,.2f}")
            waffarha_net_var.set(f"{gross_waffarha-commission:,.2f}")
        payment_vars["waffarha_amount"].trace_add("write",update_waffarha_summary)
        update_waffarha_summary()
        row+=1
        notes=field(content,"ملاحظات",notes_var,row,0,width=40)
        notes.master.grid(columnspan=3,sticky="ew")
        row+=1
        footer=tk.Frame(content,bg=pale); footer.grid(row=row,column=0,columnspan=3,sticky="ew",pady=(12,0))
        footer.grid_columnconfigure(0,weight=1)
        status=tk.Label(footer,text="",bg=pale,fg="#9B1C1C",font=("Segoe UI",9,"bold")); status.grid(row=0,column=0,sticky="e")

        def save():
            try:
                operation_date=parse_user_date(date_var.get(),"التاريخ").isoformat()
                customer_name=name_var.get().strip()
                if not customer_name: raise ValueError("اكتب اسم العميل أو اختره من القائمة.")
                customer=customer_map.get(customer_name)
                customer_id=int(customer["customer_id"]) if customer else None
                gross=float(amount_var.get() or 0); pct=float(discount_pct.get() or 0)
                if gross<=0: raise ValueError("أدخل قيمة العملية.")
                if not 0<=pct<=100: raise ValueError("نسبة الخصم يجب أن تكون بين صفر و100.")
                net=round(gross-(gross*pct/100),2)
                parts={k:float(v.get() or 0) for k,v in payment_vars.items()}
                if any(x<0 for x in parts.values()): raise ValueError("لا يجوز إدخال تحصيل سالب.")
                if abs(sum(parts.values())-net)>0.009: raise ValueError("مجموع وسائل التحصيل يجب أن يساوي صافي المبلغ.")
                participants=max(1,int(session_count.get() or 1)) if is_rowing else int(participants_var.get() or 0)
                if participants < 1:
                    raise ValueError("أدخل عدد الأفراد بصورة صحيحة.")
                op_type=type_var.get().strip()
                description=op_type
                result=db.add_reception_revenue({
                    "operation_date":operation_date,"customer_id":customer_id,"customer_name":customer_name,
                    "activity_id":activity["activity_id"],"participants":participants,"total_amount":net,
                    "operation_type":op_type,"description":description,"notes":notes_var.get().strip(),**parts
                },self.user["user_id"])
                messagebox.showinfo("تم الحفظ",f"تم تسجيل الإيراد بنجاح. رقم الحركة: {result['revenue_id']}\nيمكنك تسجيل عملية أخرى من الشاشة نفسها.",parent=win)
                # Keep this direct-entry window open for consecutive transactions.
                # Clear only the transaction inputs after the database commit.
                date_var.set(date.today().strftime("%d-%m-%Y"))
                name_var.set("")
                amount_var.set("")
                discount_pct.set("0")
                discount_value.set("0")
                net_var.set("0.00")
                notes_var.set("")
                session_count.set("1")
                participants_var.set("1")
                type_var.set(type_values[0])
                for payment_var in payment_vars.values():
                    payment_var.set("0.00")
                update_waffarha_summary()
                status.configure(text=f"تم حفظ الحركة رقم {result['revenue_id']} – النموذج جاهز للعملية التالية",fg="#087A37")
                if not is_rowing and customer_name and customer_name not in name_suggestions:
                    name_suggestions.append(customer_name)
                    name_box.configure(values=name_suggestions)
                refresh_direct_register(select_id=result['revenue_id'])
                name_box.focus_set()
                self.refresh_current()
                if not is_rowing:
                    self.open_kayak_captain_rate_dialog(result["revenue_id"],op_type,participants,operation_date)
            except Exception as exc:
                messagebox.showerror("تعذر الحفظ",str(exc),parent=win)
        OarActionButton(footer,text="حفظ",command=save,bg="#20A83A",fg="white",font=("Segoe UI",12,"bold"),padx=28,pady=8).grid(row=0,column=2,padx=5)
        OarActionButton(footer,text="طباعة",command=lambda:messagebox.showinfo("طباعة","يمكن طباعة الحركة بعد حفظها من سجل الإيرادات.",parent=win),bg="#D9EAF7",fg=navy,font=("Segoe UI",11,"bold"),padx=20,pady=8).grid(row=0,column=1,padx=5)
        OarActionButton(footer,text="إغلاق",command=win.destroy,bg="#D9EAF7",fg=navy,font=("Segoe UI",11,"bold"),padx=20,pady=8).grid(row=0,column=3,padx=5)

        # Direct forms must provide the operational shortcuts in-place so the
        # operator never has to leave Kayak/Rowing revenue entry to reach costs
        # or the relevant captain-wage workflow.
        tools_bar=tk.Frame(content,bg="#EAF5FC",highlightbackground=border,highlightthickness=1)
        tools_bar.grid(row=row+1,column=0,columnspan=3,sticky="ew",padx=7,pady=(5,7))
        tk.Label(tools_bar,text="اختصارات التشغيل",bg="#EAF5FC",fg=navy,
                 font=("Segoe UI",10,"bold")).pack(side="right",padx=8,pady=5)
        OarActionButton(tools_bar,text="فتح المصروفات",
            command=lambda:self.open_workspace_page("سجل المصروفات","expenses"),
            bg="#DCEFE4",fg="#155B35",font=("Segoe UI",9,"bold"),padx=10,pady=5).pack(side="right",padx=3)
        OarActionButton(tools_bar,text="إضافة مصروف",command=self.add_expense,
            bg="#EAF5EC",fg="#155B35",font=("Segoe UI",9,"bold"),padx=10,pady=5).pack(side="right",padx=3)
        if is_rowing:
            def resolve_direct_rowing_customer():
                customer_name = name_var.get().strip()
                if not customer_name:
                    raise ValueError("اكتب اسم المتدرب أولاً في حقل الاسم.")
                selected = customer_map.get(customer_name)
                if selected:
                    customer_id = int(selected["customer_id"])
                else:
                    with self.conn() as con:
                        existing = con.execute("SELECT customer_id,customer_name FROM customers WHERE lower(trim(customer_name))=lower(?) ORDER BY customer_id LIMIT 1",(customer_name,)).fetchone()
                    if existing:
                        customer_id = int(existing["customer_id"])
                        customer_name = str(existing["customer_name"])
                    else:
                        customer_id = int(db.add_customer({"customer_name":customer_name,"segment_code":"ROWING"},user_id=self.user["user_id"]))
                    customer_map[customer_name] = {"customer_id":customer_id,"customer_name":customer_name}
                    if customer_name not in name_suggestions:
                        name_suggestions.append(customer_name)
                        name_box.configure(values=name_suggestions)
                db.assign_customer_segment(customer_id,"ROWING",self.user["user_id"])
                name_var.set(customer_name)
                return customer_id,customer_name
            def open_rowing_subscription_from_direct():
                try:
                    customer_id,customer_name=resolve_direct_rowing_customer()
                    self.reception_rowing_subscription(customer_id,customer_name)
                except Exception as exc:
                    messagebox.showerror("بيع اشتراك التجديف",str(exc),parent=win)
            def open_rowing_attendance_from_direct():
                try:
                    customer_id,customer_name=resolve_direct_rowing_customer()
                    self.reception_rowing_followup(customer_id,customer_name)
                except Exception as exc:
                    messagebox.showerror("متابعة استخدام الاشتراك",str(exc),parent=win)
            OarActionButton(tools_bar,text="بيع اشتراك شهري",
                command=open_rowing_subscription_from_direct,
                bg="#DFF0E5",fg="#155B35",font=("Segoe UI",9,"bold"),padx=10,pady=5).pack(side="right",padx=3)
            OarActionButton(tools_bar,text="متابعة استخدام الحصص",
                command=open_rowing_attendance_from_direct,
                bg="#E7F1FA",fg=navy,font=("Segoe UI",9,"bold"),padx=10,pady=5).pack(side="right",padx=3)
            OarActionButton(tools_bar,text="صرف أجور كباتن التجديف الشهرية",
                command=self.add_rowing_monthly_captain_payment,
                bg="#FFF0C2",fg="#735000",font=("Segoe UI",9,"bold"),padx=10,pady=5).pack(side="right",padx=3)
        else:
            OarActionButton(tools_bar,text="فتح ريت الكباتن",
                command=self.show_kayak_captain_rates,
                bg="#FFF0C2",fg="#735000",font=("Segoe UI",9,"bold"),padx=10,pady=5).pack(side="right",padx=3)

        # Integrated transaction register: search, navigation, selection and edit
        register=tk.Frame(win,bg="#D7EBF8",highlightbackground=border,highlightthickness=1)
        register.grid(row=2,column=0,sticky="ew",padx=10,pady=(0,8))
        register.grid_columnconfigure(0,weight=1)
        reg_head=tk.Frame(register,bg="#D7EBF8"); reg_head.pack(fill="x",padx=6,pady=(4,2))
        tk.Label(reg_head,text="سجل الإيرادات المسجلة – "+("التجديف" if is_rowing else "الكاياك"),
                 bg="#D7EBF8",fg=navy,font=("Segoe UI",10,"bold")).pack(side="right")
        search_var=tk.StringVar()
        tk.Label(reg_head,text="بحث:",bg="#D7EBF8",fg=navy,font=("Segoe UI",9,"bold")).pack(side="right",padx=(12,3))
        search_entry=tk.Entry(reg_head,textvariable=search_var,width=22,justify="right",font=("Segoe UI",9))
        search_entry.pack(side="right",ipady=3)
        reg_actions=tk.Frame(register,bg="#D7EBF8"); reg_actions.pack(fill="x",padx=5,pady=2)
        reg_cols=("revenue_id","revenue_date","customer_name","total_amount","cash_amount","bank_amount","vodafone_amount","waffarha_amount","waffarha_commission_amount","waffarha_receivable_amount","description")
        reg_tree=ttk.Treeview(register,columns=reg_cols,show="headings",height=5)
        reg_labels={"revenue_id":"رقم","revenue_date":"التاريخ","customer_name":"الاسم","total_amount":"الصافي","cash_amount":"نقدي","bank_amount":"بنك","vodafone_amount":"فودافون","waffarha_amount":"وفرها إجمالي","waffarha_commission_amount":"عمولة 10%","waffarha_receivable_amount":"مستحق وفرها 90%","description":"البيان"}
        reg_widths={"revenue_id":55,"revenue_date":90,"customer_name":150,"total_amount":85,"cash_amount":75,"bank_amount":75,"vodafone_amount":75,"waffarha_amount":85,"waffarha_commission_amount":90,"waffarha_receivable_amount":105,"description":150}
        for col in reg_cols:
            reg_tree.heading(col,text=reg_labels[col]); reg_tree.column(col,width=reg_widths[col],anchor="center",stretch=True)
        reg_tree.pack(fill="x",padx=5,pady=(0,4))
        all_register_rows=[]
        def refresh_direct_register(select_id=None):
            nonlocal all_register_rows
            with self.conn() as con:
                fetched=con.execute("""SELECT r.revenue_id,r.revenue_date,r.customer_name,r.total_amount,
                    r.cash_amount,r.bank_amount,r.vodafone_amount,r.waffarha_amount,
                    COALESCE(r.waffarha_commission_amount,0) AS waffarha_commission_amount,
                    COALESCE(r.waffarha_receivable_amount,0) AS waffarha_receivable_amount,r.description
                    FROM revenues r WHERE r.activity_id=? ORDER BY r.revenue_id DESC""",
                    (int(activity["activity_id"]),)).fetchall()
            all_register_rows=[dict(x) for x in fetched]
            apply_direct_search()
            if select_id is not None:
                for iid in reg_tree.get_children(""):
                    if int(reg_tree.item(iid,"values")[0])==int(select_id):
                        reg_tree.selection_set(iid); reg_tree.focus(iid); reg_tree.see(iid); break
        def apply_direct_search(*_):
            term=search_var.get().strip().casefold()
            reg_tree.delete(*reg_tree.get_children(""))
            for r in all_register_rows:
                vals=(r["revenue_id"],display_user_date(r["revenue_date"]),r["customer_name"] or "",
                      f'{float(r["total_amount"] or 0):,.2f}',f'{float(r["cash_amount"] or 0):,.2f}',
                      f'{float(r["bank_amount"] or 0):,.2f}',f'{float(r["vodafone_amount"] or 0):,.2f}',
                      f'{float(r["waffarha_amount"] or 0):,.2f}',
                      f'{float(r.get("waffarha_commission_amount",0) or 0):,.2f}',
                      f'{float(r.get("waffarha_receivable_amount",0) or 0):,.2f}',r["description"] or "")
                if not term or term in " ".join(map(str,vals)).casefold(): reg_tree.insert("","end",values=vals)
        search_var.trace_add("write",apply_direct_search)
        def navigate_direct(where):
            ids=list(reg_tree.get_children(""))
            if not ids:return
            sel=reg_tree.selection()
            try: idx=ids.index(sel[0]) if sel else 0
            except ValueError: idx=0
            if where=="first":idx=0
            elif where=="last":idx=len(ids)-1
            elif where=="prev":idx=max(0,idx-1)
            elif where=="next":idx=min(len(ids)-1,idx+1)
            reg_tree.selection_set(ids[idx]);reg_tree.focus(ids[idx]);reg_tree.see(ids[idx])
        def edit_direct_selected():
            if not self.authorize(module,"edit"): return
            if not reg_tree.selection():
                messagebox.showwarning("تعديل الإيراد","حدد عملية من السجل أولاً.",parent=win);return
            # Reuse the audited financial correction workflow; it updates the
            # original source and its linked journal without duplicate postings.
            old_tree=getattr(self,"current_workspace_tree",None)
            old_cols=getattr(self,"current_workspace_columns",None)
            self.current_workspace_tree=reg_tree
            self.current_workspace_columns=list(reg_cols)
            try:
                self.correct_selected_revenue_financial_record("subscriptions" if is_rowing else "kayak_revenue")
                refresh_direct_register()
                self.refresh_current()
            finally:
                self.current_workspace_tree=old_tree
                self.current_workspace_columns=old_cols
        for label,where in (("الأول","first"),("السابق","prev"),("التالي","next"),("الأخير","last")):
            OarActionButton(reg_actions,text=label,command=lambda w=where:navigate_direct(w),
                bg="#EAF5FC",fg=navy,font=("Segoe UI",8,"bold"),padx=8,pady=4).pack(side="right",padx=2)
        OarActionButton(reg_actions,text="تعديل المحدد",command=edit_direct_selected,bg="#0879B9",fg="white",
            font=("Segoe UI",9,"bold"),padx=12,pady=4).pack(side="right",padx=4)
        def delete_direct_selected():
            if not reg_tree.selection():
                messagebox.showwarning("حذف عملية الكاياك","حدد العملية المسجلة بالخطأ من سجل الإيرادات أولاً.",parent=win); return
            previous_tree=getattr(self,"current_workspace_tree",None)
            previous_columns=getattr(self,"current_workspace_columns",None)
            self.current_workspace_tree=reg_tree
            self.current_workspace_columns=list(reg_cols)
            try:
                self._financial_delete_permission_override = "subscriptions" if is_rowing else "kayak_revenue"
                try:
                    self.delete_selected_record("REVENUE")
                finally:
                    self._financial_delete_permission_override = None
                refresh_direct_register()
            finally:
                self.current_workspace_tree=previous_tree
                self.current_workspace_columns=previous_columns
        OarActionButton(reg_actions,text="حذف العملية المحددة",command=delete_direct_selected,bg="#F7D9D9",fg="#7A1111",
            font=("Segoe UI",9,"bold"),padx=12,pady=4).pack(side="right",padx=4)
        OarActionButton(reg_actions,text="تحديث السجل",command=refresh_direct_register,bg="#EAF5FC",fg=navy,
            font=("Segoe UI",9,"bold"),padx=10,pady=4).pack(side="right",padx=2)
        refresh_direct_register()
        name_box.focus_set()

    def daily_operations_page(self,parent,activity_code):
        """Daily opening/closing register for Kayak and Rowing operations."""
        parent.configure(bg="#DDF3FA")
        label="التجديف" if activity_code=="ROWING" else "الكاياك"
        title=tk.Label(parent,text=f"فتح وإغلاق يوم {label}",bg="#DDF3FA",fg="#123047",font=("Segoe UI",16,"bold"))
        title.pack(anchor="e",padx=18,pady=(18,8))
        form=tk.Frame(parent,bg="#DDF3FA"); form.pack(fill="x",padx=18,pady=8)
        ttk.Label(form,text="تاريخ التشغيل").grid(row=0,column=3,padx=6,pady=6,sticky="e")
        date_entry=ttk.Entry(form,width=18,justify="right"); date_entry.insert(0,date.today().strftime("%d-%m-%Y")); date_entry.grid(row=0,column=2,padx=6,pady=6)
        ttk.Label(form,text="ملاحظات الفتح / الإغلاق").grid(row=1,column=3,padx=6,pady=6,sticky="e")
        notes=ttk.Entry(form,width=48); notes.grid(row=1,column=1,columnspan=2,padx=6,pady=6,sticky="ew")
        status=tk.Label(parent,text="",bg="#DDF3FA",fg="#123047",font=("Segoe UI",10,"bold")); status.pack(anchor="e",padx=20)
        table=ttk.Treeview(parent,columns=("date","status","opened","closed"),show="headings",height=10)
        for col,txt,w in (("date","التاريخ",150),("status","الحالة",120),("opened","وقت الفتح",180),("closed","وقت الإغلاق",180)):
            table.heading(col,text=txt); table.column(col,width=w,anchor="center")
        table.pack(fill="both",expand=True,padx=18,pady=10)
        def refresh():
            for item in table.get_children(): table.delete(item)
            for row in db.list_daily_operations(path=db.DB_PATH):
                if row["activity_code"]==activity_code:
                    table.insert("","end",iid=str(row["operation_day_id"]),values=(display_user_date(row["operation_date"]),"مفتوح" if row["status"]=="OPEN" else "مغلق",row["opened_at"],row["closed_at"] or "—"))
            try:
                parsed=parse_user_date(date_entry.get(),"تاريخ التشغيل").isoformat()
                current=db.get_daily_operation(activity_code,parsed)
                status.config(text=("حالة اليوم: مفتوح" if current and current["status"]=="OPEN" else "حالة اليوم: مغلق" if current else "حالة اليوم: لم يتم الفتح بعد"))
            except ValueError: status.config(text="أدخل تاريخاً صحيحاً لعرض حالة اليوم.")
        def open_day():
            if not self.authorize("subscriptions" if activity_code=="ROWING" else "kayak_revenue","create"): return
            try:
                d=parse_user_date(date_entry.get(),"تاريخ التشغيل").isoformat()
                row=db.open_daily_operation(activity_code,d,self.user["user_id"],notes.get())
                messagebox.showinfo("فتح التشغيل",f"تم فتح يوم {label} بتاريخ {display_user_date(d)}. رقم التشغيل: {row['operation_day_id']}",parent=parent)
                refresh()
            except Exception as exc: messagebox.showerror("تعذر فتح التشغيل",str(exc),parent=parent)
        def close_day():
            if not self.authorize("subscriptions" if activity_code=="ROWING" else "kayak_revenue","edit"): return
            selected=table.selection()
            if not selected:
                messagebox.showwarning("إغلاق التشغيل","اختر يوم التشغيل من القائمة أولاً.",parent=parent); return
            if not messagebox.askyesno("تأكيد الإغلاق",f"هل تريد إغلاق يوم {label} المحدد؟",parent=parent): return
            try:
                row=db.close_daily_operation(int(selected[0]),self.user["user_id"],notes.get())
                messagebox.showinfo("إغلاق التشغيل",f"تم إغلاق يوم التشغيل رقم {row['operation_day_id']}.",parent=parent)
                refresh()
            except Exception as exc: messagebox.showerror("تعذر الإغلاق",str(exc),parent=parent)
        buttons=tk.Frame(parent,bg="#DDF3FA"); buttons.pack(fill="x",padx=18,pady=(0,14))
        ttk.Button(buttons,text="فتح يوم التشغيل",command=open_day).pack(side="right",padx=5)
        ttk.Button(buttons,text="إغلاق اليوم المحدد",command=close_day).pack(side="right",padx=5)
        ttk.Button(buttons,text="تحديث",command=refresh).pack(side="right",padx=5)
        refresh()

    def customer_reception_page(self,parent):
        """First-stop reception desk: identify/create a customer, then route by activity."""
        parent.configure(bg="#DDF3FA")
        header=tk.Frame(parent,bg="#DDF3FA")
        header.pack(fill="x",padx=22,pady=(24,10))
        tk.Label(header,text="استقبال العملاء وتسجيل العمليات",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",18,"bold")).pack(anchor="e")
        tk.Label(header,text="ابدأ ببيانات العميل، ثم اختر النشاط لاستكمال الحجز أو التشغيل والتحصيل.",
                 bg="#DDF3FA",fg="#000000",font=("Segoe UI",12)).pack(anchor="e",pady=(4,0))

        card=tk.Frame(parent,bg="#DDF3FA",highlightbackground="#8BC9E2",highlightthickness=1)
        card.pack(fill="x",padx=45,pady=18)
        form=tk.Frame(card,bg="#DDF3FA")
        form.pack(fill="x",padx=24,pady=22)
        self.reception_name_var=tk.StringVar()
        self.reception_phone_var=tk.StringVar()
        self.reception_activity_var=tk.StringVar()
        with self.conn() as c:
            activities=c.execute("""SELECT activity_id,activity_name,revenue_account_code
                FROM activities WHERE is_active=1 AND revenue_account_code IS NOT NULL
                ORDER BY CASE UPPER(activity_name)
                  WHEN 'KAYAKING' THEN 1 WHEN 'ROWING' THEN 2 WHEN 'ERGOMETER' THEN 3
                  WHEN 'LANCH' THEN 4 WHEN 'SUP' THEN 5 ELSE 6 END, activity_name""").fetchall()
        self.reception_activity_map={}
        for row in activities:
            raw=row["activity_name"]
            upper=raw.upper()
            if upper=="KAYAKING": label="KAYAKING – الكاياك"
            elif upper=="ROWING": label="ROWING – التجديف"
            elif upper=="ERGOMETER": label="ERGOMETER – جهاز التجديف"
            elif upper=="LANCH": label="LANCH – اللانش"
            elif upper=="SUP": label="SUP – التجديف باللوح"
            elif "يوجا" in raw or upper=="YOGA": label="YOGA – اليوجا"
            else:
                # The reception selector is limited to the six academy activities;
                # accounting-only categories and other income heads stay in their own screens.
                continue
            self.reception_activity_map[label]=dict(row)
        fields=[
            ("اسم العميل",self.reception_name_var,"entry"),
            ("رقم الموبايل",self.reception_phone_var,"entry"),
            ("النشاط",self.reception_activity_var,"combo")
        ]
        for i,(label,var,kind) in enumerate(fields):
            tk.Label(form,text=label,bg="#DDF3FA",fg="#000000",
                     font=("Segoe UI",12,"bold")).grid(row=i,column=1,sticky="e",padx=12,pady=10)
            if kind=="entry":
                widget=tk.Entry(form,textvariable=var,justify="right",font=("Segoe UI",12),takefocus=True,state="normal",
                                bg="#FFFFFF",fg="#000000",relief="solid",bd=1)
            else:
                widget=ttk.Combobox(form,textvariable=var,values=list(self.reception_activity_map),
                                    state="readonly",justify="right",font=("Segoe UI",12),width=38)
                if self.reception_activity_map:
                    widget.current(0)
            widget.grid(row=i,column=0,sticky="ew",padx=12,pady=10,ipady=5)
        form.columnconfigure(0,weight=1)
        actions=tk.Frame(card,bg="#DDF3FA")
        actions.pack(fill="x",padx=24,pady=(0,20))
        OarActionButton(actions,text="متابعة إلى تسجيل العملية",command=self.begin_reception,
                  bg="#B9E3F2",fg="#000000",font=("Segoe UI",12,"bold"),
                  activebackground="#A6D8EB",relief="flat",padx=18,pady=9).pack(side="right")
        OarActionButton(actions,text="قائمة العملاء المسجلين",
                  command=lambda:self.open_workspace_page("سجل العملاء","customers"),
                  bg="#FFFFFF",fg="#000000",font=("Segoe UI",12),
                  activebackground="#EAF7FC",relief="solid",bd=1,padx=14,pady=9).pack(side="right",padx=10)
        note=tk.Label(parent,text="الأنشطة المتاحة: الكاياك، التجديف، ERGOMETER، اللانش، SUP، اليوجا.",
                      bg="#DDF3FA",fg="#000000",font=("Segoe UI",12))
        note.pack(anchor="e",padx=45,pady=6)

    def begin_reception(self):
        name=self.reception_name_var.get().strip()
        phone=self.reception_phone_var.get().strip()
        activity_label=self.reception_activity_var.get().strip()
        if not name:
            return messagebox.showwarning("بيانات العميل","اكتب اسم العميل.")
        if not phone:
            return messagebox.showwarning("بيانات العميل","اكتب رقم الموبايل.")
        if not activity_label or activity_label not in self.reception_activity_map:
            return messagebox.showwarning("النشاط","اختر النشاط المطلوب.")
        if not self.authorize("customers","create"):
            return
        party_size=simpledialog.askinteger("تسجيل الزيارة", "كم عدد الأفراد في المجموعة (شامل العميل)؟", parent=self,
                                           minvalue=1, maxvalue=100, initialvalue=1)
        if party_size is None:
            return
        try:
            with self.conn() as c:
                existing=c.execute("SELECT customer_id,customer_name FROM customers WHERE phone=? AND COALESCE(is_active,1)=1 ORDER BY customer_id DESC LIMIT 1",
                                   (phone,)).fetchone()
            if existing:
                if existing["customer_name"] != name:
                    use_existing=messagebox.askyesno("العميل مسجل بالفعل",
                        f"رقم الموبايل مسجل باسم: {existing['customer_name']}\\nهل تريد استخدام ملف العميل المسجل؟")
                    if not use_existing:
                        return
                customer_id=int(existing["customer_id"])
                customer_name=existing["customer_name"]
            else:
                customer_id=db.add_customer({"customer_name":name,"phone":phone},user_id=self.user["user_id"])
                customer_name=name
            activity=self.reception_activity_map[activity_label]
            activity_code=str(activity["activity_name"]).upper()
            db.record_customer_visit(customer_id,date.today().isoformat(),activity_code,party_size,self.user["user_id"])
            if activity_code=="KAYAKING":
                db.assign_customer_segment(customer_id,"KAYAK",self.user["user_id"])
            elif activity_code=="ROWING":
                db.assign_customer_segment(customer_id,"ROWING",self.user["user_id"])
            self.reception_open_activity(customer_id,customer_name,activity)
        except Exception as exc:
            messagebox.showerror("تعذر بدء العملية",str(exc))

    def reception_open_activity(self,customer_id,customer_name,activity):
        name=str(activity["activity_name"])
        upper=name.upper()
        if upper=="ROWING":
            self.reception_rowing_menu(customer_id,customer_name,activity)
        else:
            self.reception_transaction_dialog(customer_id,customer_name,activity,
                kayak=(upper=="KAYAKING"),description=name)

    def reception_transaction_dialog(self,customer_id,customer_name,activity,kayak=False,description=""):
        """Common payment-aware revenue form for Kayak and the other activities."""
        if not self.authorize("kayak_revenue","create"):
            return
        win=OarStandardToplevel(self); win.title("تسجيل عملية – "+customer_name)
        win.geometry("760x690"); win.grab_set(); win.configure(bg="#DDF3FA")
        body=tk.Frame(win,bg="#DDF3FA"); body.pack(fill="both",expand=True,padx=20,pady=16)
        tk.Label(body,text=f"العميل: {customer_name}",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",14,"bold")).pack(anchor="e",pady=(0,10))
        grid=tk.Frame(body,bg="#DDF3FA"); grid.pack(fill="x")
        date_var=tk.StringVar(value=date.today().strftime("%d-%m-%Y"))
        count_var=tk.StringVar(value="1")
        unit_var=tk.StringVar(value="")
        total_var=tk.StringVar(value="")
        method_var=tk.StringVar(value="نقدي")
        desc_var=tk.StringVar(value=description)
        type_var=tk.StringVar(value="Yacht Drive" if kayak else description)
        with self.conn() as c:
            bookings=c.execute("""SELECT reservation_id,reservation_date,reservation_time,participants,group_name,entity_name
                FROM reservations WHERE activity_id=? AND status IN ('NEW','CONFIRMED')
                  AND (customer_id=? OR customer_id IS NULL) ORDER BY reservation_date,reservation_time,reservation_id""",
                (activity["activity_id"],customer_id)).fetchall()
        reservation_map={"بدون حجز مسبق":None}
        for b in bookings:
            label=f"حجز {b['reservation_id']} | {b['reservation_date']} | {b['group_name'] or b['entity_name'] or 'فردي'} | {b['participants']} أفراد"
            reservation_map[label]=int(b["reservation_id"])
        reservation_var=tk.StringVar(value="بدون حجز مسبق")
        def add_field(row,label,var,widget_type="entry",values=None):
            tk.Label(grid,text=label,bg="#DDF3FA",fg="#000000",
                     font=("Segoe UI",12,"bold")).grid(row=row,column=1,sticky="e",padx=8,pady=7)
            if widget_type=="combo":
                w=ttk.Combobox(grid,textvariable=var,values=values or [],state="readonly",
                               justify="right",width=32,font=("Segoe UI",12))
            else:
                w=tk.Entry(grid,textvariable=var,justify="right",font=("Segoe UI",12),takefocus=True,state="normal",
                           bg="#FFFFFF",fg="#000000",relief="solid",bd=1)
            w.grid(row=row,column=0,sticky="ew",padx=8,pady=7,ipady=4)
            return w
        row=0
        add_field(row,"تاريخ العملية",date_var); row+=1
        if len(reservation_map)>1:
            add_field(row,"ربط بحجز مسبق (اختياري)",reservation_var,"combo",list(reservation_map)); row+=1
        if kayak:
            add_field(row,"نوع التشغيل",type_var,"combo",["Yacht Drive","Kayaking Ride"]); row+=1
        add_field(row,"عدد الأفراد",count_var); row+=1
        add_field(row,"سعر الفرد (اختياري)",unit_var); row+=1
        add_field(row,"إجمالي المبلغ",total_var); row+=1
        grid.columnconfigure(0,weight=1)
        calcbar=tk.Frame(body,bg="#DDF3FA"); calcbar.pack(fill="x",pady=(0,8))
        def calculate_total():
            try:
                count=int(count_var.get())
                price=float(unit_var.get())
                if count<1 or price<0: raise ValueError()
                total_var.set(f"{count*price:.2f}".rstrip("0").rstrip("."))
            except Exception:
                messagebox.showerror("الحساب","أدخل عدد أفراد وسعر فرد صحيحين.")
        OarActionButton(calcbar,text="احسب سعر الفرد × عدد الأفراد",command=calculate_total,
                  bg="#B9E3F2",fg="#000000",font=("Segoe UI",12,"bold"),relief="flat").pack(side="right")
        tk.Label(body,text="طريقة التحصيل",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",12,"bold")).pack(anchor="e",pady=(5,3))
        # Stage 131: all revenue entries accept any combination of collection channels.
        split_frame=tk.LabelFrame(body,text="توزيع التحصيل (يمكن استخدام أكثر من وسيلة)",
                                  bg="#DDF3FA",fg="#000000",font=("Segoe UI",11,"bold"))
        split_frame.pack(fill="x",pady=5)
        split_vars={}
        for label,key in [("نقدي","cash_amount"),("بنك / تحويل بنكي","bank_amount"),
                          ("فودافون كاش","vodafone_amount"),("وفرها","waffarha_amount")]:
            line=tk.Frame(split_frame,bg="#DDF3FA"); line.pack(fill="x",pady=2)
            tk.Label(line,text=label,bg="#DDF3FA",fg="#000000",font=("Segoe UI",11)).pack(side="right",padx=8)
            var=tk.StringVar(value="0"); split_vars[key]=var
            tk.Entry(line,textvariable=var,justify="right",font=("Segoe UI",11),
                     bg="#FFFFFF",fg="#000000",width=18).pack(side="right")
        notes_var=tk.StringVar(value="")
        add_field_row=tk.Frame(body,bg="#DDF3FA"); add_field_row.pack(fill="x",pady=6)
        tk.Label(add_field_row,text="بيان العملية / ملاحظات",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",12)).pack(side="right",padx=8)
        tk.Entry(add_field_row,textvariable=notes_var,justify="right",font=("Segoe UI",12),takefocus=True,state="normal",
                 bg="#FFFFFF",fg="#000000").pack(side="right",fill="x",expand=True,padx=8)
        def save():
            try:
                d=parse_user_date(date_var.get(),"تاريخ العملية").isoformat()
                participants=int(count_var.get())
                amount=float(total_var.get())
                if amount<=0: raise ValueError("أدخل إجمالي المبلغ أو احسبه من سعر الفرد.")
                parts={k:float(v.get() or 0) for k,v in split_vars.items()}
                if any(value < 0 for value in parts.values()):
                    raise ValueError("لا يجوز إدخال مبلغ تحصيل سالب.")
                if abs(sum(parts.values())-amount)>0.009:
                    raise ValueError("إجمالي وسائل التحصيل يجب أن يساوي إجمالي العملية.")
                op_type=type_var.get() if kayak else description
                desc=(f"{op_type} – {customer_name} – عدد الأفراد {participants}")
                if notes_var.get().strip(): desc += " – "+notes_var.get().strip()
                result=db.add_reception_revenue({
                    "operation_date":d,"customer_id":customer_id,"customer_name":customer_name,"activity_id":activity["activity_id"],
                    "reservation_id":reservation_map.get(reservation_var.get()),
                    "participants":participants,"total_amount":amount,"operation_type":op_type,
                    "description":desc,"notes":notes_var.get().strip(),
                    **parts
                },self.user["user_id"])
                # Confirm the actual posted journal rows before telling the user the operation is complete.
                with self.conn() as c:
                    journal_rows=c.execute("SELECT journal_id,transaction_type,is_posted FROM journal_entries WHERE reference_id=? AND transaction_type IN ('REVENUE','WAFFARHA_RECEIVABLE') ORDER BY journal_id",(int(result["revenue_id"]),)).fetchall()
                posted=[r for r in journal_rows if int(r["is_posted"] or 0)==1]
                expected=1 + (1 if parts.get("waffarha_amount",0)>0 and sum(parts.get(k,0) for k in ("cash_amount","bank_amount","vodafone_amount"))>0 else 0)
                if not posted:
                    messagebox.showwarning("تم حفظ العملية دون تأكيد القيد",f"تم حفظ الإيراد رقم {result['revenue_id']}، لكن لم يتم العثور على قيد يومية مرحّل. أوقف المتابعة وراجع دفتر اليومية.")
                else:
                    jids="، ".join(str(r["journal_id"]) for r in posted)
                    messagebox.showinfo("تم الحفظ والترحيل",f"تم حفظ العملية رقم {result['reservation_id']} والإيراد رقم {result['revenue_id']}\nقيود اليومية المرحلة: {jids}\nحالة الترحيل: تم التأكيد.")
                win.destroy()
                if kayak:
                    self.open_kayak_captain_rate_dialog(result["revenue_id"],op_type,participants,d)
                self.refresh_current()
            except Exception as exc:
                messagebox.showerror("تعذر الحفظ",str(exc))
        buttons=tk.Frame(body,bg="#DDF3FA"); buttons.pack(fill="x",pady=12)
        OarActionButton(buttons,text="حفظ العملية والتحصيل",command=save,bg="#B9E3F2",fg="#000000",
                  font=("Segoe UI",12,"bold"),relief="flat",padx=18,pady=8).pack(side="right")
        OarActionButton(buttons,text="إلغاء",command=win.destroy,bg="#FFFFFF",fg="#000000",
                  font=("Segoe UI",12),relief="solid",bd=1,padx=16,pady=8).pack(side="right",padx=8)

    def open_kayak_captain_rate_dialog(self,revenue_id,operation_type,participants,operation_date):
        """Integrated direct-operation rate form: five kayak captains plus one launch captain; cash is paid on save."""
        with self.conn() as c:
            captains=c.execute("""SELECT captain_id,captain_name FROM captains WHERE is_active=1
                AND captain_id NOT IN (SELECT alias_captain_id FROM captain_aliases) ORDER BY captain_name""").fetchall()
        # Show canonical names only; aliases resolve to the same captain identity.
        placeholder=rtl_text("— اكتب اسم الكابتن أو اختره —")
        captain_lookup={rtl_text(str(row['captain_name']).strip()):str(row['captain_name']).strip() for row in captains}
        captain_alias_display={}
        with self.conn() as c:
            alias_rows=c.execute("""SELECT a.alias_name,cp.captain_name FROM captain_aliases a
                JOIN captains cp ON cp.captain_id=a.canonical_captain_id WHERE cp.is_active=1""").fetchall()
        for alias_row in alias_rows:
            canonical_display=rtl_text(str(alias_row['captain_name']).strip())
            if canonical_display in captain_lookup:
                captain_alias_display[rtl_text(str(alias_row['alias_name']).strip())]=canonical_display
        for alias_name,canonical_name in (("عمر الجيوش","عمر الجيوشي"),("عمر الجيوشى","عمر الجيوشي"),
                ("حزة احمد","حمزة احمد"),("حكزة احمد","حمزة احمد"),("خكزة احمد","حمزة احمد")):
            canonical_display=rtl_text(canonical_name)
            if canonical_display in captain_lookup:
                captain_alias_display[rtl_text(alias_name)]=canonical_display
        options=[placeholder]+list(captain_lookup.keys())+list(captain_alias_display.keys())

        win=OarStandardToplevel(self); win.title("تسجيل ريت الكباتن")
        sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
        width=min(1080,max(840,sw-100)); height=min(700,max(560,sh-100))
        win.geometry(f"{width}x{height}+20+20"); win.minsize(900,580)
        try:
            win.overrideredirect(False)
            win.wm_attributes("-toolwindow", False)
        except tk.TclError:
            pass
        win.grab_set(); win.configure(bg="#EAF4FB"); win.resizable(True,True)
        win.grid_rowconfigure(1,weight=1); win.grid_columnconfigure(1,weight=1)

        # Top brand bar with visible minimize/maximize/restore controls.
        top=tk.Frame(win,bg="#063B78",height=54); top.grid(row=0,column=0,columnspan=2,sticky="ew")
        top.grid_propagate(False); top.grid_columnconfigure(1,weight=1)
        tk.Label(top,text="⛵",bg="#063B78",fg="#FFFFFF",font=("Segoe UI",24,"bold")).grid(row=0,column=0,padx=(12,6),sticky="w")
        tk.Label(top,text="OARSAIL PLATINUM 2026",bg="#063B78",fg="#FFFFFF",font=("Segoe UI",14,"bold")).grid(row=0,column=1,sticky="w")
        tk.Label(top,text="تسجيل ريت الكباتن",bg="#063B78",fg="#FFFFFF",font=("Segoe UI",17,"bold")).grid(row=0,column=2,padx=14,sticky="e")
        tk.Label(top,text=f"{APP_VERSION} | STAGE{APP_STAGE}",bg="#063B78",fg="#D8ECFF",font=("Segoe UI",8,"bold")).grid(row=0,column=3,padx=10,sticky="e")
        window_controls=tk.Frame(top,bg="#063B78"); window_controls.grid(row=0,column=4,padx=6,sticky="w")
        def minimize_rate_window():
            try: win.state("iconic")
            except tk.TclError: pass
        def maximize_rate_window():
            try: win.state("zoomed")
            except tk.TclError:
                sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
                win.geometry(f"{sw}x{sh}+0+0")
        def restore_rate_window():
            try:
                win.deiconify(); win.state("normal"); win.lift()
            except tk.TclError: pass
        for label,callback in (("تصغير",minimize_rate_window),("تكبير",maximize_rate_window),("استعادة",restore_rate_window)):
            OarActionButton(window_controls,text=label,command=callback,bg="#D9EAF7",fg="#063B78",
                font=("Segoe UI",8,"bold"),padx=6,pady=3).pack(side="left",padx=1)

        # Compact navigation rail retained from the main application identity.
        nav=tk.Frame(win,bg="#073B70",width=105); nav.grid(row=1,column=0,sticky="ns")
        nav.grid_propagate(False)
        tk.Label(nav,text="OARSAIL\nPLATINUM 2026",bg="#052E59",fg="#FFFFFF",font=("Segoe UI",10,"bold"),justify="center",pady=10).pack(fill="x",padx=8,pady=12)
        for item in ("الرئيسية","الإيرادات","المصروفات","العملاء والأعضاء","الحجوزات","متابعة النزول","الاشتراكات","التقارير","الإعدادات"):
            tk.Label(nav,text=item,bg="#0A4D87",fg="#FFFFFF",font=("Segoe UI",8,"bold"),pady=5,relief="groove",bd=1).pack(fill="x",padx=5,pady=2)

        area=tk.Frame(win,bg="#EAF4FB",padx=8,pady=6); area.grid(row=1,column=1,sticky="nsew")
        area.grid_columnconfigure(0,weight=1); area.grid_rowconfigure(2,weight=1)
        title=tk.Frame(area,bg="#07518E",height=36); title.grid(row=0,column=0,sticky="ew",pady=(0,4)); title.grid_propagate(False)
        tk.Label(title,text="تسجيل ريت الكباتن – الكاياك",bg="#07518E",fg="#FFFFFF",font=("Segoe UI",15,"bold")).pack(expand=True)
        tk.Label(area,text="اكتب اسم الكابتن كاملًا مباشرة، أو اختر اسمًا مسجلًا من الاقتراحات؛ ويمكن إدخال اسم جديد وسيُضاف تلقائيًا لقائمة الكباتن.",bg="#EAF4FB",fg="#073B70",font=("Segoe UI",9,"bold"),anchor="e").grid(row=6,column=0,sticky="ew",pady=(2,0))

        meta=tk.Frame(area,bg="#D7ECFA",highlightbackground="#9BCBE8",highlightthickness=1,padx=6,pady=3)
        meta.grid(row=1,column=0,sticky="ew",pady=(0,4)); meta.grid_columnconfigure((0,1,2),weight=1)
        def meta_cell(col,label,value):
            box=tk.Frame(meta,bg="#D7ECFA"); box.grid(row=0,column=col,sticky="ew",padx=8)
            tk.Label(box,text=label,bg="#D7ECFA",fg="#073B70",font=("Segoe UI",9,"bold")).pack()
            tk.Label(box,text=str(value),bg="#FFFFFF",fg="#101820",font=("Segoe UI",10,"bold"),relief="solid",bd=1,pady=3).pack(fill="x",pady=(2,0))
        meta_cell(0,"رقم الحركة",f"CR-{datetime.now().year}-{int(revenue_id):06d}")
        meta_cell(1,"النشاط",operation_type)
        meta_cell(2,"التاريخ",display_user_date(operation_date))

        table_card=tk.Frame(area,bg="#FFFFFF",highlightbackground="#9BCBE8",highlightthickness=1,padx=5,pady=4)
        table_card.grid(row=2,column=0,sticky="nsew",pady=(0,4)); table_card.grid_columnconfigure(1,weight=1)
        table_card.grid_rowconfigure(1,weight=1)
        table_head=tk.Frame(table_card,bg="#07518E"); table_head.grid(row=0,column=0,columnspan=3,sticky="ew")
        table_head.grid_columnconfigure(1,weight=1)
        for col,text,width_hint in ((0,"م",70),(1,"اسم الكابتن",0),(2,"الريت (جنيه)",230)):
            tk.Label(table_head,text=rtl_text(text),bg="#07518E",fg="#FFFFFF",font=("Segoe UI",13,"bold"),width=(None if width_hint==0 else 10),pady=4).grid(row=0,column=col,sticky="ew",padx=2)
        rows_frame=tk.Frame(table_card,bg="#FFFFFF"); rows_frame.grid(row=1,column=0,columnspan=3,sticky="nsew",pady=4)
        rows_frame.grid_columnconfigure(1,weight=1)
        regular_rows=[]
        for idx in range(5):
            row_bg="#EAF5FC" if idx%2==0 else "#F7FBFE"
            line=tk.Frame(rows_frame,bg=row_bg,highlightbackground="#B7D7EA",highlightthickness=1)
            line.grid(row=idx,column=0,columnspan=3,sticky="ew",pady=1); line.grid_columnconfigure(1,weight=1)
            tk.Label(line,text=str(idx+1),bg="#CBE8FA",fg="#073B70",font=("Segoe UI",10,"bold"),width=4,pady=3).grid(row=0,column=0,padx=4,sticky="ew")
            captain_var=tk.StringVar(value="")
            captain_box=ttk.Combobox(line,textvariable=captain_var,values=options[1:],state="normal",justify="right",font=("Segoe UI",10),height=8)
            captain_box.grid(row=0,column=1,sticky="ew",padx=5,pady=2,ipady=1)
            captain_box.configure(state="normal")  # editable: type a full name or choose a listed name
            self.attach_prefix_search(captain_box,options[1:])
            captain_box.bind("<FocusOut>",lambda _e,v=captain_var:v.set(captain_alias_display.get(v.get()," ".join(v.get().split()))),add="+")
            rate_var=tk.StringVar(value="0.00")
            rate_entry=ttk.Entry(line,textvariable=rate_var,width=12,justify="center",font=("Segoe UI",10))
            rate_entry.grid(row=0,column=2,sticky="ew",padx=5,pady=2,ipady=1)
            regular_rows.append((captain_var,rate_var))

        launch_line=tk.Frame(area,bg="#D7ECFA",highlightbackground="#07518E",highlightthickness=1,padx=6,pady=3)
        launch_line.grid(row=3,column=0,sticky="ew",pady=(0,4)); launch_line.grid_columnconfigure(1,weight=1)
        tk.Label(launch_line,text="كابتن اللنش",bg="#D7ECFA",fg="#073B70",font=("Segoe UI",10,"bold")).grid(row=0,column=2,padx=6)
        launch_var=tk.StringVar(value="")
        launch_box=ttk.Combobox(launch_line,textvariable=launch_var,values=options[1:],state="normal",justify="right",font=("Segoe UI",10),height=8)
        launch_box.grid(row=0,column=1,sticky="ew",padx=10,ipady=5)
        launch_box.configure(state="normal")  # editable: type a full name or choose a listed name
        self.attach_prefix_search(launch_box,options[1:])
        launch_box.bind("<FocusOut>",lambda _e:launch_var.set(captain_alias_display.get(launch_var.get()," ".join(launch_var.get().split()))),add="+")
        launch_rate_var=tk.StringVar(value="0.00")
        ttk.Entry(launch_line,textvariable=launch_rate_var,width=12,justify="center",font=("Segoe UI",10)).grid(row=0,column=0,padx=8,ipady=5)
        tk.Label(launch_line,text="الريت (جنيه)",bg="#D7ECFA",fg="#073B70",font=("Segoe UI",8,"bold")).grid(row=1,column=0,pady=(1,0))

        total_var=tk.StringVar(value="0.00")
        total_box=tk.Frame(area,bg="#FFF1A8",highlightbackground="#F0B800",highlightthickness=2,padx=6,pady=3)
        total_box.grid(row=4,column=0,sticky="ew",pady=(0,4)); total_box.grid_columnconfigure(0,weight=1)
        tk.Label(total_box,text="إجمالي ريت الكباتن",bg="#FFF1A8",fg="#111111",font=("Segoe UI",11,"bold")).grid(row=0,column=1,padx=8)
        tk.Label(total_box,textvariable=total_var,bg="#A9DDF8",fg="#001A2C",font=("Segoe UI",13,"bold"),width=12,relief="solid",bd=1,pady=2).grid(row=0,column=0,sticky="w")
        def update_total(*_):
            total=0.0
            for _,rv in regular_rows:
                try: total+=float(rv.get().strip() or 0)
                except ValueError: pass
            try: total+=float(launch_rate_var.get().strip() or 0)
            except ValueError: pass
            total_var.set(f"{total:,.2f}")
        for _,rv in regular_rows: rv.trace_add("write",update_total)
        launch_rate_var.trace_add("write",update_total)

        def reset_form():
            for cv,rv in regular_rows: cv.set(""); rv.set("0.00")
            launch_var.set(""); launch_rate_var.set("0.00"); update_total()
        def print_form():
            lines=["OARSAIL PLATINUM 2026 - Captain Rates",f"Revenue: {revenue_id}",f"Activity: {operation_type}",f"Date: {operation_date}",""]
            for i,(cv,rv) in enumerate(regular_rows,1):
                name=cv.get().strip()
                if name and name!=options[0]: lines.append(f"{i}. {name} | {rv.get()} EGP")
            launch_name=launch_var.get().strip()
            if launch_name and launch_name!=options[0]: lines.append(f"Launch: {launch_name} | {launch_rate_var.get()} EGP")
            lines.append(f"Total: {total_var.get()} EGP")
            import tempfile
            report_path=Path(tempfile.gettempdir())/f"OARSAIL_Captain_Rates_{revenue_id}.txt"
            report_path.write_text("\n".join(lines),encoding="utf-8-sig")
            try:
                if hasattr(os,"startfile"):
                    os.startfile(str(report_path),"print")
                    messagebox.showinfo("الطباعة","تم إرسال كشف الريت إلى الطابعة الافتراضية.",parent=win)
                else:
                    target=filedialog.asksaveasfilename(parent=win,title="حفظ كشف الريت للطباعة",defaultextension=".txt",filetypes=[("Text","*.txt")],initialfile=report_path.name)
                    if target:
                        Path(target).write_bytes(report_path.read_bytes())
                        messagebox.showinfo("تم الحفظ","تم إعداد كشف الريت للطباعة.",parent=win)
            except Exception as exc:
                messagebox.showerror("تعذر الطباعة",f"تعذر إرسال الكشف للطابعة: {exc}\nالملف محفوظ هنا: {report_path}",parent=win)
        def save_rates():
            try:
                chosen=[]; rates={}; launch_name=None; launch_rate=None
                def selected_captain_value(raw_value):
                    # A selected display name maps back to its unshaped database
                    # name. A manually typed full name is passed through as text.
                    value=" ".join(str(raw_value).split())
                    if not value: return None
                    return captain_lookup.get(value,value)
                for captain_var,rate_var in regular_rows:
                    selected=selected_captain_value(captain_var.get())
                    raw=rate_var.get().strip()
                    if selected is None:
                        if raw not in ("","0","0.0","0.00"): raise ValueError("اكتب اسم الكابتن كاملًا في الصف الذي أدخلت له ريتًا.")
                        continue
                    key=str(selected).strip().casefold()
                    if any(str(x).strip().casefold()==key for x in chosen): raise ValueError("لا يمكن اختيار الكابتن نفسه أكثر من مرة.")
                    if not raw: raise ValueError("أدخل الريت يدويًا لكل كابتن تم اختياره.")
                    amount=float(raw)
                    if amount<=0: raise ValueError("قيمة الريت يجب أن تكون أكبر من صفر.")
                    chosen.append(selected); rates[str(selected)]=amount
                launch_name=selected_captain_value(launch_var.get())
                launch_raw=launch_rate_var.get().strip()
                if launch_name is None and launch_raw not in ("","0","0.0","0.00"): raise ValueError("اكتب اسم كابتن اللنش قبل إدخال ريته.")
                if launch_name is not None:
                    if any(str(launch_name).strip().casefold()==str(x).strip().casefold() for x in chosen): raise ValueError("كابتن اللنش يجب أن يكون مختلفًا عن كباتن الكاياك.")
                    if not launch_raw: raise ValueError("أدخل ريت كابتن اللنش يدويًا.")
                    launch_rate=float(launch_raw)
                    if launch_rate<=0: raise ValueError("ريت كابتن اللنش يجب أن يكون أكبر من صفر.")
                if not chosen and launch_name is None: raise ValueError("اكتب اسم كابتن واحدًا على الأقل وأدخل الريت الخاص به.")
                created=db.record_kayak_captain_rates(revenue_id,operation_type,participants,chosen,self.user["user_id"],
                    captain_rates=rates,launch_captain_id=launch_name,launch_rate=launch_rate,pay_immediately=True)
                summary="\n".join(f"{x['captain_name']} – {'كابتن لنش' if x.get('assignment_role')=='LANCH' else 'كابتن كاياك'}: {x['rate']:.2f} جنيه | قيد الصرف {x.get('payment_journal_id') or '—'}" for x in created)
                messagebox.showinfo("تم تسجيل وصرف ريت الكباتن",f"تم تسجيل ريت الكباتن وصرفه نقديًا فورًا من الصندوق 101:\n{summary}\n\nإجمالي المصروف: {total_var.get()} جنيه",parent=win)
                win.destroy()
            except Exception as exc: messagebox.showerror("تعذر تسجيل الريت",str(exc),parent=win)

        footer=tk.Frame(area,bg="#EAF4FB"); footer.grid(row=5,column=0,sticky="ew",pady=(1,0))
        for col in range(6): footer.grid_columnconfigure(col,weight=1)
        OarActionButton(footer,text="إغلاق",command=win.destroy,bg="#B9E3F2",fg="#000000",font=("Segoe UI",9,"bold"),padx=6,pady=4).grid(row=0,column=0,sticky="ew",padx=4)
        OarActionButton(footer,text="طباعة",command=print_form,bg="#B9E3F2",fg="#000000",font=("Segoe UI",9,"bold"),padx=6,pady=4).grid(row=0,column=1,sticky="ew",padx=4)
        OarActionButton(footer,text="حذف",command=lambda:messagebox.showwarning("حذف الريت","لا توجد سجلات محفوظة للحذف في نافذة الإدخال الجديدة.",parent=win),state="disabled",bg="#F7D9D9",fg="#7A1111",font=("Segoe UI",9,"bold"),padx=6,pady=4).grid(row=0,column=2,sticky="ew",padx=4)
        OarActionButton(footer,text="تعديل",command=lambda:None,state="disabled",bg="#D7EAF8",fg="#073B70",font=("Segoe UI",9,"bold"),padx=6,pady=4).grid(row=0,column=3,sticky="ew",padx=4)
        OarActionButton(footer,text="جديد",command=reset_form,bg="#D7EAF8",fg="#073B70",font=("Segoe UI",9,"bold"),padx=6,pady=4).grid(row=0,column=4,sticky="ew",padx=4)
        OarActionButton(footer,text="حفظ ريت الكباتن",command=save_rates,bg="#16852B",fg="#FFFFFF",font=("Segoe UI",10,"bold"),padx=7,pady=5).grid(row=0,column=5,sticky="ew",padx=4)
        apply_rtl_widget_tree(win)

    def reception_rowing_menu(self,customer_id,customer_name,activity):
        win=OarStandardToplevel(self); win.title("التجديف – "+customer_name); win.geometry("430x250")
        win.grab_set(); win.configure(bg="#DDF3FA")
        tk.Label(win,text=f"العميل: {customer_name}",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",14,"bold")).pack(pady=18)
        tk.Label(win,text="اختر نوع العملية",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",12)).pack(pady=4)
        row=tk.Frame(win,bg="#DDF3FA"); row.pack(pady=18)
        OarActionButton(row,text="جديد",width=14,command=lambda:(win.destroy(),self.reception_rowing_new(customer_id,customer_name,activity)),
                  bg="#B9E3F2",fg="#000000",font=("Segoe UI",12,"bold"),relief="flat",pady=12).pack(side="right",padx=8)
        OarActionButton(row,text="متابعة",width=14,command=lambda:(win.destroy(),self.reception_rowing_followup(customer_id,customer_name)),
                  bg="#B9E3F2",fg="#000000",font=("Segoe UI",12,"bold"),relief="flat",pady=12).pack(side="right",padx=8)
        OarActionButton(win,text="إغلاق",command=win.destroy,bg="#647887",fg="#FFFFFF",font=("Segoe UI",9,"bold"),padx=12,pady=5).pack(pady=(0,10))

    def reception_rowing_new(self,customer_id,customer_name,activity):
        win=OarStandardToplevel(self); win.title("تسجيل جديد – التجديف"); win.geometry("440x260")
        win.grab_set(); win.configure(bg="#DDF3FA")
        tk.Label(win,text=f"العميل: {customer_name}",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",14,"bold")).pack(pady=18)
        tk.Label(win,text="اختر نوع التسجيل",bg="#DDF3FA",fg="#000000",
                 font=("Segoe UI",12)).pack(pady=4)
        row=tk.Frame(win,bg="#DDF3FA"); row.pack(pady=18)
        OarActionButton(row,text="اشتراك",width=14,command=lambda:(win.destroy(),self.reception_rowing_subscription(customer_id,customer_name)),
                  bg="#B9E3F2",fg="#000000",font=("Segoe UI",12,"bold"),relief="flat",pady=12).pack(side="right",padx=8)
        OarActionButton(row,text="سيشن واحد",width=14,command=lambda:(win.destroy(),self.reception_transaction_dialog(
            customer_id,customer_name,activity,False,"سيشن تجديف واحد")),
                  bg="#B9E3F2",fg="#000000",font=("Segoe UI",12,"bold"),relief="flat",pady=12).pack(side="right",padx=8)
        OarActionButton(win,text="إغلاق",command=win.destroy,bg="#647887",fg="#FFFFFF",font=("Segoe UI",9,"bold"),padx=12,pady=5).pack(pady=(0,10))

    def reception_rowing_subscription(self,customer_id,customer_name):
        if not self.authorize("subscriptions","create"):
            return
        with self.conn() as c:
            plans=c.execute("SELECT * FROM subscription_plans WHERE is_active=1 ORDER BY plan_id").fetchall()
        if not plans:
            return messagebox.showwarning("الاشتراكات","لا توجد خطط اشتراك نشطة.")
        with self.conn() as c:
            current=c.execute("""SELECT ss.sale_id,ss.sale_date,ss.expiry_date,ss.sessions_used,sp.plan_name,sp.sessions_count,
                (sp.sessions_count-ss.sessions_used) remaining FROM subscription_sales ss JOIN subscription_plans sp USING(plan_id)
                WHERE ss.customer_id=? AND ss.status='ACTIVE' ORDER BY ss.sale_date DESC,ss.sale_id DESC LIMIT 5""",(customer_id,)).fetchall()
        if current:
            details="\n".join(f"اشتراك {r['sale_id']} – {r['plan_name']} – متبقي {r['remaining']} من {r['sessions_count']} – انتهاء {display_user_date(r['expiry_date']) if r['expiry_date'] else 'بدون تاريخ'}" for r in current)
            messagebox.showinfo("ملف اشتراكات العميل",f"العميل: {customer_name}\nالاشتراكات الحالية / السابقة النشطة:\n{details}\n\nاختر الخطة الجديدة بعد مراجعة الرصيد السابق.")
        pmap={f'{r["plan_name"]} – {r["sessions_count"]} جلسة – {r["price"]:.2f} جنيه – صلاحية {r["validity_days"]} يوم':dict(r) for r in plans}
        fields=[("date","تاريخ البيع","text",None,self.last_operation_date),
                ("plan","الخطة","combo",list(pmap),next(iter(pmap))),
                ("amount","المبلغ (اتركه فارغاً لاستخدام سعر الخطة)","text",None,""),
                ("method","طريقة التحصيل","combo",["Cash","Bank"],"Cash")]
        def save(v,dialog):
            d=parse_user_date(v["date"],"تاريخ البيع")
            plan=pmap[v["plan"]]
            amount=float(v["amount"] or plan["price"])
            if amount<=0: raise ValueError("قيمة الاشتراك يجب أن تكون أكبر من صفر.")
            if customer_id:
                db.assign_customer_segment(customer_id,"ROWING",self.user["user_id"])
            db.add_subscription({"sale_date":d.isoformat(),"plan_id":plan["plan_id"],
                "customer_name":customer_name,"customer_id":customer_id,"amount":amount,"payment_method":v["method"],
                "expiry_date":(d+timedelta(days=plan["validity_days"])).isoformat()},self.user["user_id"])
            dialog.destroy()
            messagebox.showinfo("تم التسجيل","تم تسجيل الاشتراك وترحيله. سيُفتح نموذج جديد لنفس العميل لتسجيل اشتراك آخر عند الحاجة.")
            self.refresh_current()
            self.after(80,lambda:self.reception_rowing_subscription(customer_id,customer_name))
        dialog = FormDialog(self,"بيع اشتراك تجديف",fields,save)
        return dialog

    def reception_rowing_followup(self,customer_id,customer_name):
        if not self.authorize("subscriptions","create"):
            return
        with self.conn() as c:
            boats=c.execute("SELECT * FROM boats WHERE COALESCE(is_active,1)=1 ORDER BY boat_name").fetchall()
            captains=c.execute("SELECT * FROM captains WHERE is_active=1 ORDER BY captain_name").fetchall()
        if not boats or not captains:
            return messagebox.showwarning("بيانات ناقصة","يجب تسجيل المراكب والكباتن أولاً.")
        bmap={f"{r['boat_name']} | السعة {r['participant_capacity']}":r["boat_id"] for r in boats}
        cmap={r["captain_name"]:r["captain_id"] for r in captains}
        fields=[("date","تاريخ التدريب","text",None,date.today().strftime("%d-%m-%Y")),
                ("start","من الساعة (HH:MM)","text",None,"16:00"),
                ("end","إلى الساعة (HH:MM)","text",None,"17:00"),
                ("boat","نوع المركب / المركب","combo",list(bmap),next(iter(bmap))),
                ("captain","الكابتن","combo",list(cmap),next(iter(cmap))),
                ("participants","أسماء المتدربين (اسم في كل سطر، بحد أقصى 4)","memo",None,customer_name),
                ("notes","ملاحظات","memo",None,"")]
        def save(v,dialog):
            d=parse_user_date(v["date"],"تاريخ التدريب").isoformat()
            names=[x.strip() for x in v["participants"].splitlines() if x.strip()]
            sid=db.add_rowing_session({"session_date":d,"start_time":v["start"],"end_time":v["end"],
                "boat_id":bmap[v["boat"]],"captain_id":cmap[v["captain"]],
                "customer_id":customer_id,"participants":names,"notes":v["notes"]},self.user["user_id"])
            dialog.destroy()
            messagebox.showinfo("تم تسجيل المتابعة",f"تم تسجيل سيشن التجديف رقم {sid} وحفظ ريت الكابتن للإحصاء التشغيلي فقط.")
            self.refresh_current()
        return FormDialog(self,"متابعة تدريب التجديف",fields,save)

    def table_page(self,parent,columns,rows,actions,title):
        # Shared OARSAIL visual system for Revenue, Expenses, Rowing and Captains.
        # Keep the approved Segoe UI typography, blue/cyan palette and compact controls.
        parent.configure(bg="#DDF0FB")
        navy, pale, line = "#073B70", "#DDF5FC", "#A9CDE4"
        bar=tk.Frame(parent,bg="#D7EBF8",highlightbackground=line,highlightthickness=1)
        bar.pack(fill="x",padx=8,pady=(8,3))
        tk.Label(bar,text=title,bg="#D7EBF8",fg=navy,font=("Segoe UI",14,"bold")).pack(side="right",padx=10,pady=5)
        search_var=tk.StringVar()
        search=tk.Entry(bar,textvariable=search_var,width=24,justify="right",font=("Segoe UI",9),relief="solid",bd=1)
        search.pack(side="right",padx=5,pady=5)
        tk.Label(bar,text="بحث في السجلات",bg="#D7EBF8",fg=navy,font=("Segoe UI",9,"bold")).pack(side="right",padx=4)
        # Compact command buttons in individually framed color accents.
        ttk.Style().configure("OarActionBar.TFrame",background="#DDF0FB")
        action_bar=ttk.Frame(parent,style="OarActionBar.TFrame")
        action_bar.pack(fill="x",padx=8,pady=(2,6))
        def action_colors(label):
            text=str(label)
            if any(x in text for x in ("حذف","إلغاء","إيقاف")): return ("#B51F25","#FFF1F1")
            if any(x in text for x in ("حفظ","اعتماد","صرف","تحصيل","تسجيل")): return ("#16833D","#EAF8EE")
            if any(x in text for x in ("جديد","إضافة","بيع","إذن")): return ("#D69B16","#FFF8E3")
            return ("#147DB5","#EAF6FC")
        action_frames=[]
        for label,fn in actions:
            accent,fill=action_colors(label)
            frame=tk.Frame(action_bar,bg=accent,highlightbackground="#B8C7D2",highlightthickness=1,bd=0)
            OarActionButton(frame,text=label,command=fn,bg=fill,fg=navy,
                activebackground="#C7E8F8",activeforeground=navy,
                font=("Segoe UI",9,"bold"),padx=6,pady=3,relief="raised",bd=1,
                wraplength=145,justify="center",height=2,
                highlightbackground=accent,highlightthickness=1).pack(fill="both",expand=True,padx=1,pady=1)
            action_frames.append(frame)
        def reflow_actions(event=None):
            available=max(320,(event.width if event is not None else parent.winfo_width())-24)
            columns=max(2,min(8,available//158))
            for col in range(columns):
                action_bar.columnconfigure(col,weight=1,uniform="oar_action_columns")
            for idx,frame in enumerate(action_frames):
                frame.grid(row=idx//columns,column=idx%columns,sticky="nsew",padx=2,pady=2)
        action_bar.bind("<Configure>",reflow_actions,add="+")
        self.after_idle(lambda:reflow_actions())
        date_keys=[x[0] for x in columns if x[0]=="date" or x[0].endswith("_date")]
        period_vars={}
        if date_keys:
            period_bar=ttk.Frame(parent,padding=(10,0,10,6)); period_bar.pack(fill="x")
            today=date.today()
            start_default=today.replace(day=1).strftime("%d-%m-%Y")
            end_default=today.strftime("%d-%m-%Y")
            ttk.Label(period_bar,text="من تاريخ").pack(side="right",padx=(8,3))
            period_vars["from"]=tk.StringVar(value=start_default)
            ttk.Entry(period_bar,textvariable=period_vars["from"],width=13,justify="center").pack(side="right")
            ttk.Label(period_bar,text="إلى تاريخ").pack(side="right",padx=(8,3))
            period_vars["to"]=tk.StringVar(value=end_default)
            ttk.Entry(period_bar,textvariable=period_vars["to"],width=13,justify="center").pack(side="right")
        wrap=tk.Frame(parent,bg="#DDF0FB",highlightbackground=line,highlightthickness=1)
        wrap.pack(fill="both",expand=True,padx=8,pady=(0,8))
        style=ttk.Style()
        style.configure("OarList.Treeview",rowheight=25,font=("Segoe UI",9),background="#FFFFFF",
                         fieldbackground="#FFFFFF",foreground="#17364D")
        style.configure("OarList.Treeview.Heading",font=("Segoe UI",9,"bold"),background="#D9EAF5",
                         foreground="#123B5A",relief="flat")
        style.map("OarList.Treeview",background=[("selected","#8EDCF5")],foreground=[("selected","#073B70")])
        tree=ttk.Treeview(wrap,columns=[x[0] for x in columns],show="headings",style="OarList.Treeview",
                          displaycolumns=[x[0] for x in reversed(columns)])
        tree.tag_configure("row_even",background="#DDF5FC")
        tree.tag_configure("row_odd",background="#FFFFFF")
        vs=ttk.Scrollbar(wrap,orient="vertical",command=tree.yview); hs=ttk.Scrollbar(wrap,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        tree.grid(row=0,column=0,sticky="nsew"); vs.grid(row=0,column=1,sticky="ns"); hs.grid(row=1,column=0,sticky="ew")
        wrap.rowconfigure(0,weight=1); wrap.columnconfigure(0,weight=1)
        for key,label,width in columns:
            tree.heading(key,text=label); tree.column(key,width=width,anchor="e")
        cached=[]
        for row in rows:
            vals=[display_user_date(row.get(x[0], "")) if (x[0] == "date" or x[0].endswith("_date")) else row.get(x[0], "") for x in columns]
            raw_dates={}
            for key in date_keys:
                try:
                    raw_dates[key]=date.fromisoformat(str(row.get(key,""))[:10])
                except (TypeError,ValueError):
                    raw_dates[key]=None
            cached.append((vals,raw_dates))
        def render(*_):
            term=search_var.get().strip().casefold()
            start_day=end_day=None
            if date_keys and period_vars:
                try:
                    start_day=parse_user_date(period_vars["from"].get(),"من تاريخ")
                    end_day=parse_user_date(period_vars["to"].get(),"إلى تاريخ")
                    if start_day>end_day: raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
                except Exception:
                    start_day=end_day=None
            tree.delete(*tree.get_children())
            visible_index=0
            for vals,raw_dates in cached:
                if term and term not in " ".join(str(v) for v in vals).casefold():
                    continue
                if start_day and end_day:
                    available=[d for d in raw_dates.values() if d is not None]
                    if available and not any(start_day<=d<=end_day for d in available):
                        continue
                    if not available:
                        continue
                tag="row_even" if visible_index % 2 == 0 else "row_odd"
                tree.insert("","end",values=vals,tags=(tag,))
                visible_index+=1
        search_var.trace_add("write",render)
        if date_keys and period_vars:
            ttk.Button(period_bar,text="عرض الفترة",command=render).pack(side="right",padx=8)
        render()
        output_bar=tk.Frame(parent,bg="#DDF0FB"); output_bar.pack(fill="x",padx=8,pady=(0,2))
        for label,fn,accent,fill in (
            ("معاينة التقرير",lambda:self.preview_treeview(tree,title),"#7A4AA1","#F3EAF8"),
            ("Excel",lambda:self.export_treeview_xlsx(tree,title),"#16833D","#EAF8EE"),
            ("طباعة / PDF",lambda:self.print_treeview(tree,title),"#147DB5","#EAF6FC")):
            frame=tk.Frame(output_bar,bg=accent,highlightbackground="#B8C7D2",highlightthickness=1)
            frame.pack(side="right",padx=2)
            OarActionButton(frame,text=label,command=fn,bg=fill,fg=navy,font=("Segoe UI",9,"bold"),
                padx=7,pady=2,relief="raised",bd=1,highlightbackground=accent).pack(padx=1,pady=1)

        status_var=tk.StringVar(value=f"عدد السجلات المعروضة: {len(tree.get_children(''))} | حدد سجلاً لعرض التفاصيل أو نسخ بياناته")
        status=tk.Label(parent,textvariable=status_var,bg="#E8F3F8",fg="#24445C",
                        anchor="e",font=("Segoe UI",9,"bold"),padx=10,pady=4)
        status.pack(fill="x",padx=8,pady=(0,6))
        def update_status(_event=None):
            selected=tree.selection()
            total=len(tree.get_children(""))
            if selected:
                values=tree.item(selected[0],"values")
                first=str(values[0]) if values else ""
                status_var.set(f"عدد السجلات المعروضة: {total} | السجل المحدد: {first}")
            else:
                status_var.set(f"عدد السجلات المعروضة: {total} | حدد سجلاً لعرض التفاصيل أو نسخ بياناته")
        tree.bind("<<TreeviewSelect>>",update_status,add="+")
        tree.bind("<Return>",lambda _e:(self.show_selected_workspace_record(),"break")[1],add="+")
        tree.bind("<F5>",lambda _e:(self.refresh_current(),"break")[1],add="+")
        tree.bind("<Control-c>",lambda _e:(self.copy_selected_workspace_record(),"break")[1],add="+")
        update_status()
        return tree

    def copy_selected_workspace_record(self):
        """Copy the selected register row as tab-separated values."""
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("نسخ السجل","حدد سجلاً من القائمة أولاً.",parent=self)
            return
        try:
            item=tree.selection()[0]
            keys=getattr(self,"current_workspace_columns",list(tree["columns"]))
            values=list(tree.item(item,"values"))
            headers=[tree.heading(k,"text") or k for k in keys]
            payload="\n".join(f"{headers[i] if i<len(headers) else keys[i]}\t{value}" for i,value in enumerate(values))
            self.clipboard_clear(); self.clipboard_append(payload)
            messagebox.showinfo("نسخ السجل","تم نسخ بيانات السجل المحدد.",parent=self)
        except Exception as exc:
            messagebox.showerror("نسخ السجل",str(exc),parent=self)

    def show_selected_workspace_record(self):
        """Show all selected-row fields in a scrollable, resizeable read-only window."""
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تفاصيل السجل","حدد سجلاً من القائمة أولاً.",parent=self)
            return
        item=tree.selection()[0]
        keys=getattr(self,"current_workspace_columns",list(tree["columns"]))
        values=list(tree.item(item,"values"))
        title=getattr(self,"current_workspace_title","تفاصيل السجل") or "تفاصيل السجل"
        win=OarStandardToplevel(self)
        win.title("تفاصيل — "+str(title))
        win.geometry("900x680"); win.minsize(640,480); win.configure(bg="#EAF5FC")
        top=tk.Frame(win,bg="#073B70",height=48); top.pack(fill="x"); top.pack_propagate(False)
        tk.Label(top,text="تفاصيل السجل المحدد — "+str(title),bg="#073B70",fg="white",
                 font=("Segoe UI",13,"bold"),anchor="e").pack(fill="both",expand=True,padx=14)
        content=tk.Frame(win,bg="#EAF5FC"); content.pack(fill="both",expand=True,padx=12,pady=10)
        canvas=tk.Canvas(content,bg="#EAF5FC",highlightthickness=0)
        vs=ttk.Scrollbar(content,orient="vertical",command=canvas.yview)
        body=tk.Frame(canvas,bg="#EAF5FC")
        body_id=canvas.create_window((0,0),window=body,anchor="nw")
        body.bind("<Configure>",lambda _e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(body_id,width=e.width))
        canvas.configure(yscrollcommand=vs.set)
        canvas.pack(side="left",fill="both",expand=True); vs.pack(side="right",fill="y")
        body.columnconfigure(0,weight=1); body.columnconfigure(1,weight=0,minsize=230)
        for i,key in enumerate(keys):
            label=tree.heading(key,"text") or str(key)
            value=values[i] if i<len(values) else ""
            row_bg="#FFFFFF" if i%2==0 else "#E6F2F9"
            row=tk.Frame(body,bg=row_bg,highlightbackground="#C5D9E6",highlightthickness=1)
            row.grid(row=i,column=0,sticky="ew",pady=2)
            row.columnconfigure(0,weight=1); row.columnconfigure(1,weight=0,minsize=230)
            tk.Label(row,text=str(value),bg=row_bg,fg="#14364D",font=("Segoe UI",10),
                     anchor="e",justify="right",wraplength=560).grid(row=0,column=0,sticky="ew",padx=12,pady=9)
            tk.Label(row,text=str(label),bg=row_bg,fg="#073B70",font=("Segoe UI",10,"bold"),
                     anchor="e",justify="right",wraplength=210).grid(row=0,column=1,sticky="ew",padx=12,pady=9)
        footer=tk.Frame(win,bg="#D5EAF5",padx=10,pady=8); footer.pack(fill="x")
        OarActionButton(footer,text="نسخ التفاصيل",command=lambda:self._copy_detail_values(keys,values),
            bg="#16833D",fg="white").pack(side="right",padx=4)
        OarActionButton(footer,text="إغلاق",command=win.destroy,bg="#647887",fg="white").pack(side="right",padx=4)
        win.bind("<Escape>",lambda _e:win.destroy())
        apply_rtl_widget_tree(win)
        return win

    def _copy_detail_values(self, keys, values):
        try:
            lines=[f"{key}\t{values[i] if i<len(values) else ''}" for i,key in enumerate(keys)]
            self.clipboard_clear(); self.clipboard_append("\n".join(lines))
            messagebox.showinfo("نسخ التفاصيل","تم نسخ تفاصيل السجل.",parent=self)
        except Exception as exc:
            messagebox.showerror("نسخ التفاصيل",str(exc),parent=self)

    @staticmethod
    def _report_money_columns(headers):
        """Only aggregate monetary columns; never sum IDs, counts, rates, or durations."""
        money_terms = ("مبلغ", "إجمالي", "المستحق", "المدفوع", "المتبقي", "المحصل", "الإيراد", "المصروف", "الرصيد", "عمولة", "نقدي", "بنك", "جنيه", "amount", "total", "revenue", "expense", "balance", "paid", "accrued", "remaining", "debit", "credit")
        non_money_terms = ("عدد", "كود", "رقم", "معرف", "id", "count", "operations", "sessions", "minutes", "rate", "ريت")
        result=[]
        for i, header in enumerate(headers):
            h=str(header).strip().casefold()
            if any(t in h for t in money_terms) and not any(t in h for t in non_money_terms):
                result.append(i)
        return result

    def export_treeview_xlsx(self, tree, title="كشف بيانات"):
        if not self.authorize("reports","export"): return
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
            path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="OarSailPro_Data.xlsx")
            if not path:return
            wb=Workbook(); ws=wb.active; ws.title="البيانات"; ws.sheet_view.rightToLeft=True
            keys=list(reversed(list(tree["columns"]))); all_keys=list(tree["columns"]); positions=[all_keys.index(k) for k in keys]
            ws.append([tree.heading(k,"text") for k in keys])
            data_rows=[[list(tree.item(item,"values"))[i] for i in positions] for item in tree.get_children("")
                       if not (tree.item(item,"values") and str(tree.item(item,"values")[0]).strip()=="الإجمالي")]
            for values in data_rows: ws.append(values)
            # Totals are restricted to monetary columns; IDs, counts and durations are never summed.
            if data_rows:
                headers=[tree.heading(k,"text") for k in keys]
                money_cols=self._report_money_columns(headers)
                total_row=["الإجمالي"]+[None]*(len(keys)-1)
                for idx in money_cols:
                    nums=[]
                    for values in data_rows:
                        raw=values[idx] if idx<len(values) else None
                        try: nums.append(float(str(raw).replace(",","").replace("ج.م","").strip()))
                        except (TypeError,ValueError): nums=[]; break
                    if nums: total_row[idx]=round(sum(nums),2)
                ws.append(total_row)
            for cell in ws[1]:
                cell.font=Font(name="Arial",bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123047")
                cell.alignment=Alignment(horizontal="right")
            for col in ws.columns:
                letter=col[0].column_letter; ws.column_dimensions[letter].width=min(max(max(len(str(x.value or "")) for x in col)+3,12),36)
                for cell in col: cell.alignment=Alignment(horizontal="right")
            ws.freeze_panes="A2"; wb.save(path)
            messagebox.showinfo("تم التصدير",f"تم تصدير {len(tree.get_children(''))} سجل إلى Excel.\n{path}")
        except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc))

    def print_treeview(self, tree, title="كشف بيانات"):
        import html, tempfile
        keys=list(reversed(list(tree["columns"]))); all_keys=list(tree["columns"]); positions=[all_keys.index(k) for k in keys]
        headers=[tree.heading(k,"text") for k in keys]
        rows=[[list(tree.item(item,"values"))[i] for i in positions] for item in tree.get_children("")
              if not (tree.item(item,"values") and str(tree.item(item,"values")[0]).strip()=="الإجمالي")]
        table="<table><thead><tr>"+"".join(f"<th>{html.escape(str(h))}</th>" for h in headers)+"</tr></thead><tbody>"
        table+="".join("<tr>"+"".join(f"<td>{html.escape(str(v))}</td>" for v in row)+"</tr>" for row in rows)
        if rows:
            total_cells=["الإجمالي"]+[""]*(len(headers)-1)
            for idx in self._report_money_columns(headers):
                nums=[]
                for row in rows:
                    try: nums.append(float(str(row[idx]).replace(",","").replace("ج.م","").strip()))
                    except (ValueError,TypeError,IndexError): nums=[]; break
                if nums: total_cells[idx]=f"{sum(nums):,.2f}"
            table+="<tr class='total'>"+"".join(f"<td>{html.escape(str(v))}</td>" for v in total_cells)+"</tr>"
        table+="</tbody></table>"
        style="body{font-family:Arial;margin:22px;color:#111}table{border-collapse:collapse;width:100%;font-size:11px}th,td{border:1px solid #777;padding:6px;text-align:right}th{background:#123047;color:white}.total td{font-weight:bold;background:#dceef5;border-top:2px solid #123047}tr:nth-child(even){background:#eee}@media print{@page{size:A4 landscape;margin:12mm}}"
        doc=f"<!doctype html><html lang='ar' dir='rtl'><meta charset='utf-8'><title>{html.escape(title)}</title><style>{style}</style><h2>OARSAIL PLATINUM 2026</h2><h3>{html.escape(title)}</h3><p>تاريخ الاستخراج: {date.today().strftime('%d-%m-%Y')} — عدد السجلات: {len(rows)}</p>{table}<script>window.onload=()=>window.print()</script></html>"
        fd,path=tempfile.mkstemp(prefix="oarsail_print_",suffix=".html")
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(doc)
        webbrowser.open(Path(path).as_uri())

    def preview_treeview(self, tree, title="معاينة التقرير"):
        """Open a complete, scrollable report preview before the user chooses print/PDF."""
        import html, tempfile
        keys=list(reversed(list(tree["columns"]))); all_keys=list(tree["columns"]); positions=[all_keys.index(k) for k in keys]
        headers=[tree.heading(k,"text") for k in keys]
        rows=[[list(tree.item(item,"values"))[i] for i in positions] for item in tree.get_children("")]
        table="<table><thead><tr>"+"".join(f"<th>{html.escape(str(h))}</th>" for h in headers)+"</tr></thead><tbody>"
        for row in rows:
            vals=list(row)+[""]*max(0,len(headers)-len(row))
            table+="<tr>"+"".join(f"<td>{html.escape(str(v))}</td>" for v in vals[:len(headers)])+"</tr>"
        table+="</tbody></table>"
        style="""*{box-sizing:border-box}body{font-family:Arial,sans-serif;margin:0;color:#111;background:#e8eef2;direction:rtl}.toolbar{position:sticky;top:0;z-index:5;background:#123047;padding:10px 16px;display:flex;gap:8px;justify-content:flex-start;flex-wrap:wrap}.toolbar button{font-size:16px;padding:10px 18px;cursor:pointer;border:1px solid #fff;border-radius:4px;background:#e0f2f8;color:#123047}.paper{background:#fff;padding:24px;max-width:1500px;width:96%;margin:18px auto;box-shadow:0 1px 8px #999;overflow:visible}.paper h2,.paper h3{text-align:center}table{border-collapse:collapse;width:100%;table-layout:fixed;font-size:13px;direction:rtl}thead{display:table-header-group}th,td{border:1px solid #777;padding:8px 7px;text-align:right;white-space:pre-wrap;overflow-wrap:anywhere;word-break:normal;vertical-align:top;line-height:1.55}th{background:#123047;color:white}tr:nth-child(even){background:#eee} @page{size:A4 landscape;margin:12mm} @media print{body{background:white;margin:0}.toolbar{display:none}.paper{box-shadow:none;margin:0;padding:0;width:100%;max-width:none}table{font-size:10pt}th,td{padding:5px;break-inside:avoid}tr{break-inside:avoid}}"""
        doc=f"<!doctype html><html lang='ar' dir='rtl'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title><style>{style}</style><div class='toolbar'><button onclick='window.print()'>طباعة / حفظ PDF</button><button onclick='document.querySelector(`.paper`).style.zoom=(parseFloat(document.querySelector(`.paper`).style.zoom||1)+.1).toFixed(2)'>تكبير التقرير</button><button onclick='document.querySelector(`.paper`).style.zoom=Math.max(.6,parseFloat(document.querySelector(`.paper`).style.zoom||1)-.1).toFixed(2)'>تصغير التقرير</button><button onclick='window.close()'>إغلاق المعاينة</button></div><main class='paper'><h2>OARSAIL PLATINUM 2026</h2><h3>{html.escape(title)}</h3><p>تاريخ الاستخراج: {date.today().strftime('%d-%m-%Y')} — عدد البنود: {len(rows)}</p>{table}</main></html>"
        fd,path=tempfile.mkstemp(prefix="oarsail_preview_",suffix=".html")
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(doc)
        webbrowser.open(Path(path).as_uri())

    def delete_selected_record(self, source_type):
        """Delete only source types covered by the verified backup-and-integrity workflow."""
        supported={"REVENUE","EXPENSE"}
        if source_type not in supported:
            messagebox.showwarning("الحذف المحاسبي",
                "الحذف الآمن لهذا النوع غير متاح حتى الآن. حفاظًا على سجل التدقيق والقيود المرتبطة، استخدم مسار التصحيح أو التسوية المعتمد بدل الحذف المباشر.")
            return
        # Deleting a historical financial source changes its linked journals;
        # enforce the same Admin-only correction gate used by edit operations.
        if not self.require_admin_correction():
            return
        permission = getattr(self, "_financial_delete_permission_override", None) or {"REVENUE":"kayak_revenue", "EXPENSE":"expenses"}[source_type]
        if not self.authorize(permission, "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        keys=getattr(self,"current_workspace_columns",[])
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("حذف العملية","حدد السجل المطلوب حذفه أولًا."); return
        rec=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        pk={"REVENUE":"revenue_id","EXPENSE":"expense_id","SUBSCRIPTION":"sale_id","CAPTAIN_PAYMENT":"payment_id", "COLLECTION":"collection_id", "TRANSFER":"transfer_id", "REFUND":"refund_id"}[source_type]
        try: sid=int(rec[pk])
        except Exception:
            messagebox.showerror("حذف العملية","تعذر تحديد رقم السجل المحدد."); return
        labels={"REVENUE":"الإيراد","EXPENSE":"المصروف","SUBSCRIPTION":"الاشتراك","CAPTAIN_PAYMENT":"أجر الكابتن", "COLLECTION":"تحصيل وافرها", "TRANSFER":"تحويل", "REFUND":"مردود"}
        if not messagebox.askyesno("تأكيد الحذف النهائي",f"هل تريد حذف {labels[source_type]} رقم {sid} نهائيًا؟\n\nسيُنشئ النظام نسخة احتياطية قبل الحذف، ثم يحذف القيود التابعة فقط إذا كانت الفترة مفتوحة ولا توجد ارتباطات أو تسويات تمنع الحذف، دون إنشاء قيد عكسي أو بديل. لا يمكن التراجع من داخل البرنامج."):
            return
        try:
            result=db.delete_financial_source(source_type,sid,self.user["user_id"])
            messagebox.showinfo("تم الحذف",f"تم حذف السجل بعد إنشاء نسخة احتياطية.\nعدد القيود التابعة المحذوفة: {result['journal_count']}\nمسار النسخة الاحتياطية:\n{result.get('backup_path','')}")
            self.refresh_current()
        except Exception as exc:
            messagebox.showerror("تعذر الحذف",str(exc))

    def list_tab(self,parent,kind):
        if kind=="reservations":
            cols=[("reservation_id","رقم",60),("booking_type","نوع الحجز",85),("reservation_date","التاريخ",95),("reservation_time","الوقت",75),
                  ("customer_name","العميل",125),("group_name","المجموعة",115),("entity_name","اسم الجهة",125),("entity_type","نوع الجهة",95),
                  ("supervisor_name","المشرف",110),("contact_phone","التواصل",100),("activity_name","النشاط",100),
                  ("participants","الأفراد",65),("total_amount","قبل الخصم",90),("discount_amount","الخصم المقترح",85),
                  ("net_amount","الصافي المطلوب",90),("paid_amount","المدفوع",80),("remaining_amount","المتبقي",85),("event_location","المكان",110),
                  ("governorate","المحافظة",90),("discount_status","اعتماد الخصم",90),("status","الحالة",85)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("""SELECT r.*,cu.customer_name,a.activity_name FROM reservations r
                LEFT JOIN customers cu USING(customer_id) LEFT JOIN activities a USING(activity_id) ORDER BY reservation_id DESC LIMIT 1000""")]
            acts=[("حجز جديد",self.add_reservation),("اعتماد الخصم",self.approve_selected_reservation_discount),("تحصيل عربون",self.receive_selected_reservation_deposit),("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("reservations")),("تعديل تاريخ المحدد",lambda:self.edit_selected_record_date("reservations"))]
        elif kind=="permits":
            cols=[("permit_id","رقم الإذن",70),("reservation_id","رقم الحجز",80),("operation_date","التاريخ",100),
                  ("participants","المشاركون",90),("kayak_count","كاياك",80),("captain_name","الكابتن",150),
                  ("external_boats_count","مراكب خارجية",110),("external_boat_cost","تكلفة التأجير",110),("status","الحالة",90)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("""SELECT p.*,c.captain_name FROM operation_permits p
                LEFT JOIN captains c USING(captain_id) ORDER BY permit_id DESC LIMIT 1000""")]
            acts=[("إذن تشغيل جديد",self.add_operation_permit),("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("operation_permits")),("تعديل تاريخ المحدد",lambda:self.edit_selected_record_date("operation_permits"))]
        elif kind=="suppliers":
            cols=[("supplier_id","رقم المورد",75),("supplier_name","اسم المورد",220),("phone","الهاتف",130),("email","البريد الإلكتروني",180),("tax_number","الرقم الضريبي",130),("is_active","نشط",70)]
            rows=db.list_suppliers(active_only=False)
            acts=[("إضافة مورد",self.manage_suppliers),
                  ("تعديل المورد المحدد",lambda:self.edit_selected_master_record("suppliers")),
                  ("تفعيل / إيقاف المحدد",lambda:self.toggle_selected_master_record("suppliers")),
                  ("مطابقة فواتير المورد المحدد",self.show_supplier_expense_reconciliation)]
        elif kind=="platform_services":
            cols=[("service_id","رقم",65),("platform_code","المنصة",100),("service_date","تاريخ الخدمة",110),("external_reference","المرجع الخارجي",130),("description","البيان",180),("gross_amount","الإجمالي",100),("commission_amount","العمولة",90),("receivable_amount","صافي المستحق",100),("collected_amount","المحصل",100),("outstanding_amount","المتبقي",100)]
            with self.conn() as c:
                rows=[dict(r) for r in c.execute("""SELECT s.*,
                  COALESCE((SELECT SUM(x.amount) FROM institutional_collections x WHERE x.service_id=s.service_id),0) collected_amount,
                  s.receivable_amount-COALESCE((SELECT SUM(x.amount) FROM institutional_collections x WHERE x.service_id=s.service_id),0) outstanding_amount
                  FROM institutional_services s ORDER BY s.service_id DESC LIMIT 1000""")]
            acts=[("إثبات خدمة منصة",self.add_platform_service),
                  ("تحصيل مستحق منصة",self.add_platform_collection),
                  ("تقرير مستحقات المنصات",lambda:self.show_waffarha_receivables_report(date.today().replace(day=1).isoformat(),date.today().isoformat()))]
        elif kind=="accounts":
            cols=[("account_code","كود الحساب",100),("account_name","اسم الحساب",240),("account_type","نوع الحساب",140),("parent_code","الحساب الرئيسي",120),("is_active","نشط",70)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM accounts ORDER BY account_code")]
            acts=[("إضافة حساب / عميل / جهة",self.manage_accounts),
                  ("تعديل اسم الحساب المحدد",self.edit_selected_account_metadata),
                  ("إنشاء حساب طرف مستقل",self.manage_party_account),
                  ("تسجيل معاملة على حساب طرف",self.record_party_transaction_ui),
                  ("فتح كشف الأستاذ للحساب المحدد",self.show_account_statement),
                  ("أرصدة الأطراف المستقلة",self.show_party_balances_report),
                  ("كشف حساب عميل / طرف",self.show_party_account_statement)]
        elif kind=="activities":
            cols=[("activity_id","رقم",65),("activity_name","النشاط",220),("revenue_account_code","حساب الإيراد",120),("is_active","نشط",70)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM activities ORDER BY activity_name")]
            acts=[("إضافة نشاط",self.manage_activities),("تعديل النشاط المحدد",lambda:self.edit_selected_record_fields("activities"))]
        elif kind=="categories":
            cols=[("category_id","رقم",65),("category_name","تصنيف المصروف",220),("expense_account_code","حساب المصروف",120),("is_transfer","تحويل",70)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM expense_categories ORDER BY category_name")]
            acts=[("إضافة تصنيف",self.manage_categories),
                  ("تعديل التصنيف المحدد",self.edit_selected_expense_category),
                  ("فتح دليل المصروفات الرئيسي والفرعي",self.manage_expense_taxonomy)]
        elif kind=="plans":
            cols=[("plan_id","كود الخطة",90),("plan_name","الخطة",220),("sessions_count","عدد الجلسات",100),("price","السعر",100),("validity_days","الصلاحية بالأيام",120),("is_active","نشط",70)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM subscription_plans ORDER BY plan_id")]
            acts=[("إدارة خطط الاشتراكات والأسعار",self.manage_plans)]
        elif kind in ("customers","kayak_customers","rowing_trainees"):
            cols=[("customer_id","رقم",65),("customer_name","اسم العميل",190),("phone","الهاتف",130),("email","البريد الإلكتروني",170),("kayak_flag","عميل كاياك",90),("rowing_flag","متدرب تجديف",100),("whatsapp_opt_in","موافقة واتساب",100),("is_active","نشط",65),("notes","ملاحظات",190)]
            if kind=="kayak_customers":
                rows=db.customer_segment_list("KAYAK")
                acts=[("إضافة عميل كاياك",lambda:self.manage_customers_for_segment("KAYAK")),("تعديل الملف المحدد",self.edit_selected_customer),("حذف العميل المحدد",self.delete_selected_customer),("سجل الزيارات والتجديف",self.show_customer_activity_history)]
            elif kind=="rowing_trainees":
                rows=db.customer_segment_list("ROWING")
                acts=[("إضافة متدرب تجديف",lambda:self.manage_customers_for_segment("ROWING")),("تعديل الملف المحدد",self.edit_selected_customer),("حذف العميل المحدد",self.delete_selected_customer),("سجل الزيارات والتجديف",self.show_customer_activity_history)]
            else:
                with self.conn() as c:
                    rows=[dict(r) for r in c.execute("""SELECT cu.*,
                      CASE WHEN EXISTS(SELECT 1 FROM customer_segments cs WHERE cs.customer_id=cu.customer_id AND cs.segment_code='KAYAK') THEN 'نعم' ELSE '' END kayak_flag,
                      CASE WHEN EXISTS(SELECT 1 FROM customer_segments cs WHERE cs.customer_id=cu.customer_id AND cs.segment_code='ROWING') THEN 'نعم' ELSE '' END rowing_flag
                      FROM customers cu ORDER BY customer_name""")]
                acts=[("إضافة ملف عميل",self.manage_customers),("تعديل الملف المحدد",self.edit_selected_customer),("حذف العميل المحدد",self.delete_selected_customer),("سجل الزيارات والتجديف",self.show_customer_activity_history)]
        elif kind=="captains":
            cols=[("captain_id","رقم",65),("captain_name","اسم الكابتن",180),("phone","الهاتف",130),("email","البريد الإلكتروني",170),("whatsapp_opt_in","موافقة واتساب",100),("is_active","نشط",70)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM captains ORDER BY captain_name")]
            acts=[("إضافة كابتن",self.manage_captains),
                  ("تعديل المحدد",lambda:self.edit_selected_master_record("captains")),
                  ("تفعيل / إيقاف المحدد",lambda:self.toggle_selected_master_record("captains"))]
        elif kind=="equipment":
            cols=[("equipment_id","رقم",55),("equipment_name","اسم الصنف",190),("quantity","الرصيد المتاح",85),
                  ("unit","الوحدة",70),("average_unit_cost","متوسط تكلفة الوحدة",120),("stock_value","قيمة المخزون",120),
                  ("minimum_quantity","حد التنبيه",85),("status","حالة المخزون",165),("condition_status","حالة الصنف",105)]
            valuation=db.inventory_valuation_report(None,date.today().isoformat())
            with self.conn() as c: items=[dict(r) for r in c.execute("SELECT * FROM equipment_inventory ORDER BY equipment_name")]
            balance_map={int(r["equipment_id"]):r for r in valuation["rows"]}
            rows=[]
            for item in items:
                bal=balance_map.get(int(item["equipment_id"]),{})
                rows.append({**item,"quantity":bal.get("quantity",item.get("quantity",0)),
                    "average_unit_cost":bal.get("average_unit_cost",0),"stock_value":bal.get("stock_value",0),
                    "minimum_quantity":bal.get("minimum_quantity",0),"status":bal.get("status","—")})
            acts=[("إضافة صنف جديد",self.manage_equipment),("إضافة كمية للمخزون",self.receive_inventory_stock_ui),
                  ("صرف من المخزون",self.issue_inventory_stock_ui),("تسجيل رصيد افتتاحي",self.post_inventory_opening_ui),
                  ("سجل حركات المخزون",self.show_inventory_movement_register),
                  ("تقرير المخزون والتقييم",lambda:self.show_advanced_accounting_report("حركة وتقييم المخزون",date.today().replace(day=1).isoformat(),date.today().isoformat())),
                  ("تعديل بيانات الصنف المحدد",lambda:self.edit_selected_record_fields("equipment_inventory"))]
        elif kind=="attendance":
            cols=[("attendance_id","رقم",65),("attendance_date","التاريخ",110),("customer_name","العضو",180),("plan_name","الاشتراك",170),("activity_name","النشاط",130),("notes","ملاحظات",220)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("""SELECT a.attendance_id,a.attendance_date,s.customer_name,p.plan_name,a.activity_name,a.notes
                FROM subscription_attendance a JOIN subscription_sales s USING(sale_id)
                JOIN subscription_plans p USING(plan_id) ORDER BY a.attendance_id DESC LIMIT 1000""")]
            acts=[("تسجيل جلسة",self.add_attendance),("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("subscription_attendance")),("تعديل تاريخ المحدد",lambda:self.edit_selected_record_date("subscription_attendance"))]
        elif kind=="rowing_sessions":
            cols=[("rowing_session_id","رقم السيشن",75),("session_date","التاريخ",100),("start_time","من",75),("end_time","إلى",75),("duration_minutes","المدة بالدقائق",95),("boat_name","المركب",150),("captain_name","الكابتن",150),("participant_count","الأفراد",70),("captain_rate","الريت",80)]
            with self.conn() as c:
                rows=[dict(r) for r in c.execute("""SELECT rs.*,b.boat_name,cp.captain_name FROM rowing_sessions rs JOIN boats b USING(boat_id) JOIN captains cp USING(captain_id) ORDER BY rs.rowing_session_id DESC LIMIT 1000""")]
            acts=[("تسجيل نزول مركب",self.add_rowing_session), ("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("rowing_sessions")), ("تعديل تاريخ المحدد",lambda:self.edit_selected_record_date("rowing_sessions")), ("كشف ريتات التجديف الشهري",self.show_rowing_monthly_report)]
        elif kind=="boats":
            cols=[("boat_id","ID",60),("boat_code","الكود",100),("boat_name","اسم المركب",180),("boat_type","النوع",120),
                  ("participant_capacity","السعة",80),("status","الحالة",100),("is_active","نشط",70),("notes","ملاحظات",220)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM boats ORDER BY boat_id DESC")]
            acts=[("إضافة مركب",self.add_boat),
                  ("تعديل بيانات المحدد",lambda:self.edit_selected_master_record("boats")),
                  ("تفعيل / إيقاف المحدد",lambda:self.toggle_selected_master_record("boats"))]
        elif kind=="revenues":
            cols=[("revenue_id","رقم",65),("revenue_date","التاريخ",100),("activity_name","النشاط",140),("description","البيان",220),("total_amount","الإجمالي",100),("cash_amount","نقدي",90),("bank_amount","بنك",90),("vodafone_amount","فودافون",90),("waffarha_amount","وافرها",90)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("""SELECT r.*,a.activity_name FROM revenues r JOIN activities a USING(activity_id) ORDER BY revenue_id DESC LIMIT 1000""")]
            acts=[("إضافة إيراد",self.add_revenue),("تسجيل مردود إيرادات",self.add_refund),
                  ("مردودات الإيرادات المسجلة",lambda:self.open_workspace_page("مردودات الإيرادات","refunds")),
                  ("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("revenues")),
                  ("تعديل تاريخ الإيراد المحدد",lambda:self.edit_selected_record_date("revenues")),
                  ("تعديل ريت الكباتن للعملية المحددة",self.edit_selected_kayak_captain_rates),
                  ("تسجيل ريت الكباتن للعملية المحددة",self.assign_selected_kayak_captain_rates),
                  ("كشف ريت كباتن الكاياك",self.show_kayak_captain_rates),
                  ("حذف الإيراد المحدد",lambda:self.delete_selected_record("REVENUE"))]
        elif kind=="subscriptions":
            cols=[("sale_id","رقم",60),("sale_date","تاريخ البيع",95),("plan_name","الخطة",145),
                  ("customer_name","العميل",145),("amount","القيمة",90),("payment_method","السداد",80),
                  ("sessions_count","إجمالي الجلسات",95),("sessions_used","جلسات مستخدمة",95),
                  ("sessions_remaining","جلسات متبقية",95),("expiry_date","تاريخ الانتهاء",95),("status","الحالة",85)]
            with self.conn() as c:
                rows=[dict(r) for r in c.execute("""SELECT s.*,p.plan_name,p.sessions_count,
                    MAX(0,p.sessions_count-s.sessions_used) AS sessions_remaining
                    FROM subscription_sales s JOIN subscription_plans p USING(plan_id)
                    ORDER BY sale_id DESC LIMIT 1000""")]
            subscription_total=round(sum(float(r.get("amount") or 0) for r in rows),2)
            subscription_sessions=sum(int(r.get("sessions_count") or 0) for r in rows)
            subscription_remaining=sum(int(r.get("sessions_remaining") or 0) for r in rows)
            rows.append({"sale_id":"—","sale_date":"","plan_name":"الإجمالي",
                "customer_name":f"{len(rows)} اشتراك","amount":subscription_total,"payment_method":"—",
                "sessions_count":subscription_sessions,"sessions_used":"—",
                "sessions_remaining":subscription_remaining,"expiry_date":"—","status":"—"})
            acts=[("بيع اشتراك",self.add_subscription),("تسجيل جلسة",self.add_attendance),
                  ("تصحيح بيانات الاشتراك المحدد",self.correct_selected_subscription_sale)]
        elif kind=="expenses":
            cols=[("expense_id","رقم",65),("expense_date","التاريخ",100),
                  ("activity_name","النشاط",125),("main_category_name","البند الرئيسي",185),
                  ("sub_category_name","البند الفرعي",220),("supplier_name","المورد",140),
                  ("description","البيان",190),("amount","صافي المبلغ",100),
                  ("cash_amount","نقدي",80),("bank_amount","بنك",80),
                  ("vodafone_amount","فودافون",85),("other_bank_amount","بنك آخر",85),
                  ("expense_account_code","الحساب",85)]
            with self.conn() as c:
                rows=[dict(r) for r in c.execute("""SELECT e.*,
                    COALESCE(a.activity_name,'مصروف مشترك / غير موزع') AS activity_name,
                    COALESCE(s.supplier_name,'بدون مورد') AS supplier_name,
                    COALESCE(m.main_category_name,'غير مصنف') AS main_category_name,
                    COALESCE(sc.sub_category_name,ec.category_name,'غير مصنف') AS sub_category_name
                    FROM expenses e
                    LEFT JOIN activities a ON a.activity_id=e.activity_id
                    LEFT JOIN suppliers s ON s.supplier_id=e.supplier_id
                    LEFT JOIN expense_categories ec ON ec.category_id=e.category_id
                    LEFT JOIN expense_main_categories m ON m.main_category_id=COALESCE(e.main_category_id,ec.main_category_id)
                    LEFT JOIN expense_subcategories sc ON sc.sub_category_id=COALESCE(e.sub_category_id,ec.sub_category_id)
                    ORDER BY e.expense_id DESC LIMIT 1000""")]
            expense_total=round(sum(float(r.get("amount") or 0) for r in rows),2)
            rows.append({"expense_id":"—","expense_date":"","activity_name":"—","main_category_name":"الإجمالي",
                         "sub_category_name":"","supplier_name":"—","description":f"عدد العمليات: {len(rows)}",
                         "amount":expense_total,"cash_amount":"—","bank_amount":"—","vodafone_amount":"—",
                         "other_bank_amount":"—","expense_account_code":"—"})
            acts=[("إضافة مصروف",self.add_expense),("تأجير مراكب من الغير",self.add_boat_rental_expense),("إدارة دليل المصروفات",self.manage_expense_taxonomy),
                  ("تسجيل مردود إيرادات",self.add_refund),
                  ("تعديل بيانات المحدد",lambda:self.edit_selected_record_fields("expenses")),
                  ("حذف المصروف المحدد",lambda:self.delete_selected_record("EXPENSE"))]
        elif kind=="collections":
            cols=[("collection_id","رقم",65),("collection_date","التاريخ",100),("revenue_id","رقم الإيراد",100),("amount","المبلغ",100),("bank_account_code","حساب البنك",100)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM waffarha_collections ORDER BY collection_id DESC LIMIT 1000")]
            acts=[("تسجيل تحصيل",self.add_collection),("عرض تفاصيل التحصيل المحدد",self.show_selected_workspace_record)]
        elif kind=="captains_pay":
            cols=[("payment_id","رقم",60),("payment_date","تاريخ الصرف الفعلي",115),("captain_name","الكابتن",145),
                  ("wage_type_label","نوع الأجر",115),("payment_status","حالة العملية",105),
                  ("amount","المبلغ المصروف نقدًا",125),
                  ("payment_account_code","حساب الصرف",85),("notes","ملاحظات",180)]
            with self.conn() as c:
                raw=[dict(r) for r in c.execute("""SELECT p.*,c.captain_name,
                    CASE WHEN EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id) THEN 'ملغي بعكس محاسبي' ELSE 'ساري' END payment_status
                    FROM captain_payments p JOIN captains c USING(captain_id) ORDER BY payment_id DESC LIMIT 1000""")]
                rows=[]
                for r in raw:
                    label="كاياك يومي" if r["wage_type"]=="KAYAK_DAILY" else "تجديف شهري"
                    r.update({"wage_type_label":label})
                    rows.append(r)
            wage_total=round(sum(float(r.get("amount") or 0) for r in rows if r.get("payment_status")!="ملغي بعكس محاسبي"),2)
            rows.append({"payment_id":"—","payment_date":"","captain_name":"الإجمالي","wage_type_label":"","payment_status":"",
                         "amount":wage_total,"payment_account_code":"101","notes":f"{len(raw)} عملية صرف"})
            acts=[("صرف ريت التجديف الشهري",self.add_rowing_monthly_captain_payment),
                  ("كشف الأجور المصروفة نقدًا",self.show_captain_wage_balances),
                  ("تصحيح بيانات الأجر المحدد",self.correct_selected_captain_payment),
                  ("إلغاء صرف الأجر المحدد بقيد عكسي",self.cancel_selected_captain_payment),
                  ("تعديل ملاحظات المحدد",lambda:self.edit_selected_record_fields("captain_payments")),
                  ("عرض تفاصيل الأجر المحدد",self.show_selected_workspace_record)]
        elif kind=="transfers":
            cols=[("transfer_id","رقم",65),("transfer_date","التاريخ",100),("from_account_code","من حساب",100),("to_account_code","إلى حساب",100),("amount","المبلغ",100),("fee_amount","المصروف البنكي",105),("description","البيان",220)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM account_transfers ORDER BY transfer_id DESC LIMIT 1000")]
            acts=[("تحويل جديد",self.add_transfer),("عرض تفاصيل التحويل المحدد",self.show_selected_workspace_record)]
        elif kind=="refunds":
            cols=[("refund_id","رقم",65),("refund_date","التاريخ",100),("source_type","المصدر",120),("source_id","رقم المصدر",100),("amount","المبلغ",100),("payment_account_code","حساب الصرف",100),("reason","السبب",220)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM refunds ORDER BY refund_id DESC LIMIT 1000")]
            acts=[("مردود جديد",self.add_refund),("عرض تفاصيل المردود المحدد",self.show_selected_workspace_record)]
        elif kind=="custody":
            cols=[("custody_id","رقم",60),("item_name","العهدة / المعدة",180),("owner_name","المالك",140),("category","الفئة",110),("quantity","العدد",70),("received_date","تاريخ الاستلام",100),("location","الموقع",120),("condition","الحالة",100),("document_ref","مستند الاستلام",110),("status","الحالة الحالية",100),("return_date","تاريخ الرد",100)]
            rows=db.list_custody_items()
            acts=[("إضافة عهدة / ممتلكات الغير",self.add_custody_item),("رد العهدة المحددة",self.return_selected_custody_item),("تحديث",lambda:self.open_workspace_page("سجل الأمانات وممتلكات الغير","custody"))]
        elif kind=="assets":
            cols=[("asset_id","رقم",55),("asset_code","كود الأصل",95),("asset_name","اسم المعدة / الأصل",190),("category","التصنيف",130),("quantity","العدد",65),("acquisition_date","تاريخ الورود",105),("acquisition_cost","تكلفة الاقتناء (جنيه)",125),("market_value","القيمة السوقية الحالية (جنيه)",145),("valuation_date","تاريخ التقييم",105),("location","الموقع",130),("condition_status","الحالة",110),("custodian","المسؤول",130),("useful_life_months","العمر بالشهور",90),("acquisition_journal_id","قيد محاسبي",85),("notes","ملاحظات",180)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("SELECT * FROM fixed_assets WHERE is_active=1 ORDER BY acquisition_date DESC,asset_id DESC")]
            acts=[("إضافة أصل وقيد اقتنائه",self.add_asset),
                  ("تعديل البيانات الوصفية",self.edit_selected_fixed_asset_metadata),
                  ("استبعاد / بيع الأصل المحدد",self.dispose_selected_fixed_asset),
                  ("تسجيل صيانة مدفوعة للأصل",self.add_selected_asset_maintenance),
                  ("سجل تكاليف الصيانة",self.show_fixed_asset_maintenance),
                  ("سجل التقييمات السوقية",self.show_selected_asset_valuations),
                  ("تقرير الإهلاك",lambda:self.show_advanced_accounting_report("سجل وإهلاك الأصول الثابتة",date.today().replace(day=1).isoformat(),date.today().isoformat())),
                  ("تقرير الأصول المستبعدة",self.show_fixed_asset_disposals),
                  ("إحصائية الأصول والمعدات والعهد",self.show_fixed_asset_statistics),
                  ("تحديث القائمة",lambda:self.open_workspace_page("سجل الأصول والمعدات وأسعار الشراء","assets"))]
        elif kind=="journal":
            cols=[("journal_id","رقم القيد",80),("journal_date","التاريخ",100),("transaction_type","النوع",130),("description","البيان",230),("customer_name","اسم العميل / المتدرب",180),("debit","مدين",120),("credit","دائن",120),("difference","الفرق",100)]
            with self.conn() as c: rows=[dict(r) for r in c.execute("""SELECT j.journal_id,j.journal_date,j.transaction_type,j.description,
            CASE j.transaction_type
              WHEN 'REVENUE' THEN (SELECT NULLIF(TRIM(r.customer_name),'') FROM revenues r WHERE r.revenue_id=j.reference_id)
              WHEN 'SUBSCRIPTION' THEN (SELECT NULLIF(TRIM(s.customer_name),'') FROM subscription_sales s WHERE s.sale_id=j.reference_id)
              ELSE NULL END AS customer_name,
            ROUND(SUM(l.debit),2) debit,ROUND(SUM(l.credit),2) credit,ROUND(SUM(l.debit)-SUM(l.credit),2) difference
            FROM journal_entries j JOIN journal_lines l USING(journal_id) GROUP BY j.journal_id ORDER BY j.journal_id DESC LIMIT 1500""")]
            for row in rows:
                if not row.get("customer_name") and row.get("transaction_type") in ("REVENUE","SUBSCRIPTION"):
                    row["customer_name"]="الاسم غير مسجل"
                elif not row.get("customer_name"):
                    row["customer_name"]="—"
            acts=[("تحديث",lambda:self.refresh_tab(kind,parent))]
            if self.authorize("journals","create",show_message=False):
                acts.insert(0,("قيد يومية يدوي",self.add_manual_journal))
        active_tables={"accounts":("accounts","account_code","account_code"),
                       "kayak_customers":("customers","customer_id","customer_id"),
                       "rowing_trainees":("customers","customer_id","customer_id"),
                       "activities":("activities","activity_id","activity_id"),
                       "categories":("expense_categories","category_id","category_id"),
                       "plans":("subscription_plans","plan_id","plan_id"),
                       "customers":("customers","customer_id","customer_id"),
                       "captains":("captains","captain_id","captain_id"),
                       "boats":("boats","boat_id","boat_id")}
        if kind in active_tables and kind not in {"captains", "boats"}:
            table,pk,label=active_tables[kind]
            def toggle_active():
                selected=tree.selection()
                if not selected:
                    messagebox.showwarning("اختيار سجل","اختر سجلًا أولًا."); return
                values=tree.item(selected[0],"values")
                keys=[x[0] for x in cols]
                record=dict(zip(keys,values))
                record_id=record.get(pk)
                if record_id in (None,""):
                    messagebox.showerror("خطأ","تعذر تحديد السجل."); return
                module_for_kind={"accounts":"settings","kayak_customers":"customers","rowing_trainees":"customers","activities":"settings","categories":"settings",
                                 "plans":"settings","captains":"captains","boats":"captains"}[kind]
                if not self.authorize(module_for_kind,"edit"):
                    return
                with self.conn() as c:
                    current=c.execute(f'SELECT is_active FROM "{table}" WHERE "{pk}"=?',(record_id,)).fetchone()
                    if current is None:
                        messagebox.showwarning("السجل غير موجود","ربما تم حذف السجل من جلسة أخرى.")
                        return
                    new_value=0 if int(current[0]) else 1
                    c.execute(f'UPDATE "{table}" SET is_active=? WHERE "{pk}"=?',(new_value,record_id))
                    security.audit(c,self.user["user_id"],"ACTIVATE" if new_value else "DEACTIVATE",table,record_id,
                                   f"Set is_active={new_value}")
                    c.commit()
                messagebox.showinfo("تم","تم تحديث حالة السجل.")
                self.open_workspace_page({"accounts":"دليل الحسابات","activities":"الأنشطة والبرامج",
                    "categories":"تصنيفات المصروفات","plans":"خطط الاشتراكات","customers":"كل ملفات العملاء","kayak_customers":"سجل عملاء الكاياك","rowing_trainees":"سجل متدربي التجديف","captains":"سجل الكباتن",
                    "boats":"سجل المراكب"}[kind],kind)
            acts.append(("تفعيل / إيقاف المحدد",toggle_active))
        acts.append(("تحديث القائمة",lambda:self.open_workspace_page({"reservations":"سجل الحجوزات","permits":"أذون التشغيل","boats":"سجل المراكب","accounts":"دليل الحسابات","activities":"الأنشطة والبرامج","categories":"تصنيفات المصروفات","plans":"خطط الاشتراكات","customers":"كل ملفات العملاء","kayak_customers":"سجل عملاء الكاياك","rowing_trainees":"سجل متدربي التجديف","captains":"سجل الكباتن","equipment":"سجل المعدات والمخزون","attendance":"سجل حضور الجلسات","rowing_sessions":"تنفيذ سيشنات التجديف","revenues":"سجل الإيرادات","subscriptions":"سجل الاشتراكات","expenses":"سجل المصروفات","collections":"تحصيلات وافرها","captains_pay":"أجور الكباتن","suppliers":"سجل الموردين","platform_services":"مستحقات المنصات","transfers":"التحويلات بين الحسابات","refunds":"مردودات الإيرادات","assets":"الأصول الثابتة","journal":"دفتر اليومية"}[kind],kind)))
        if kind != "journal":
            acts.extend([("عرض تفاصيل المحدد",self.show_selected_workspace_record),
                         ("نسخ بيانات المحدد",self.copy_selected_workspace_record)])
        else:
            acts.append(("عرض بنود القيد المحدد",lambda:self.show_journal_lines(tree) if getattr(self,"current_workspace_tree",None) else None))
        tree=self.table_page(parent,cols,rows,acts,{"reservations":"سجل الحجوزات","permits":"أذون التشغيل","boats":"سجل المراكب","accounts":"دليل الحسابات","activities":"الأنشطة والبرامج","categories":"تصنيفات المصروفات","plans":"خطط الاشتراكات","customers":"كل ملفات العملاء","kayak_customers":"سجل عملاء الكاياك","rowing_trainees":"سجل متدربي التجديف","captains":"سجل الكباتن","equipment":"سجل المعدات والمخزون","attendance":"سجل حضور الجلسات","rowing_sessions":"تنفيذ سيشنات التجديف","revenues":"سجل الإيرادات","subscriptions":"سجل الاشتراكات","expenses":"سجل المصروفات","collections":"تحصيلات وافرها","captains_pay":"أجور الكباتن","suppliers":"سجل الموردين","platform_services":"مستحقات المنصات","transfers":"التحويلات بين الحسابات","refunds":"مردودات الإيرادات","assets":"الأصول الثابتة","journal":"دفتر اليومية"}[kind])
        self.current_workspace_tree=tree
        self.current_workspace_columns=[x[0] for x in cols]
        if kind=="captains":
            self.current_captains_tree=tree
        if kind in ("customers","kayak_customers","rowing_trainees"):
            self.current_customers_tree=tree
        if kind=="journal":
            tree.bind("<Double-1>",lambda e:self.show_journal_lines(tree))
        else:
            tree.bind("<Double-1>",lambda e:self.show_selected_workspace_record())

    def _selected_workspace_record(self, pk):
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("اختيار سجل","حدد سجلًا من القائمة أولاً.")
            return None
        values=tree.item(tree.selection()[0],"values")
        record=dict(zip(getattr(self,"current_workspace_columns",[]),values))
        try:
            return int(record[pk])
        except (TypeError,ValueError,KeyError):
            messagebox.showerror("اختيار سجل","تعذر قراءة رقم السجل المحدد.")
            return None

    def edit_selected_master_record(self, kind):
        """Edit captains, boats and suppliers through the audited master-data allow-list."""
        if not self.require_admin_correction():
            return
        modules={"captains":"captains","boats":"captains","suppliers":"suppliers"}
        if kind not in modules or not self.authorize(modules[kind],"edit"):
            return
        pks={"captains":"captain_id","boats":"boat_id","suppliers":"supplier_id"}
        rid=self._selected_workspace_record(pks[kind])
        if rid is None: return
        fields_by_kind={
            "captains":[("captain_name","اسم الكابتن","text"),("phone","الهاتف","text"),("email","البريد الإلكتروني","text"),("whatsapp_opt_in","موافقة واتساب (1/0)","text")],
            "boats":[("boat_code","كود المركب","text"),("boat_name","اسم المركب","text"),("boat_type","نوع المركب","text"),("participant_capacity","سعة الأفراد","text"),("status","الحالة","text"),("notes","ملاحظات","memo")],
            "suppliers":[("supplier_name","اسم المورد","text"),("phone","الهاتف","text"),("email","البريد الإلكتروني","text"),("tax_number","الرقم الضريبي","text"),("address","العنوان","text"),("notes","ملاحظات","memo")],
        }
        try:
            with self.conn() as c:
                pk=pks[kind]
                row=c.execute(f'SELECT * FROM "{kind}" WHERE "{pk}"=?',(rid,)).fetchone()
            if row is None: raise ValueError("السجل المحدد غير موجود.")
            fields=[(key,label,widget,None,row[key] if key in row.keys() and row[key] is not None else "") for key,label,widget in fields_by_kind[kind]]
            def save(v):
                data={key:v[key] for key,_,_ in fields_by_kind[kind]}
                if kind=="captains":
                    raw=str(data.get("whatsapp_opt_in",0)).strip()
                    if raw not in {"0","1"}: raise ValueError("موافقة واتساب يجب أن تكون 0 أو 1.")
                    data["whatsapp_opt_in"]=int(raw)
                db.update_master_record(kind,rid,data,self.user["user_id"])
                self.refresh_current()
            self.dialog("تعديل بيانات السجل رقم "+str(rid),fields,save)
        except Exception as exc:
            messagebox.showerror("تعذر تعديل السجل",str(exc))

    def toggle_selected_master_record(self, kind):
        """Archive/restore master records without physically deleting linked history."""
        if not self.require_admin_correction():
            return
        modules={"captains":"captains","boats":"captains","suppliers":"suppliers"}
        pks={"captains":"captain_id","boats":"boat_id","suppliers":"supplier_id"}
        if kind not in modules or not self.authorize(modules[kind],"edit"):
            return
        rid=self._selected_workspace_record(pks[kind])
        if rid is None: return
        try:
            with self.conn() as c:
                row=c.execute(f'SELECT * FROM "{kind}" WHERE "{pks[kind]}"=?',(rid,)).fetchone()
            if row is None: raise ValueError("السجل المحدد غير موجود.")
            active=(row["status"]!="INACTIVE") if kind=="boats" else bool(row["is_active"])
            new_active=not active
            action="إيقاف" if active else "استعادة / تفعيل"
            if not messagebox.askyesno("تأكيد حالة السجل",f"هل تريد {action} هذا السجل؟\nرقم السجل: {rid}\nلن يتم حذف أي بيانات أو حركات مرتبطة."):
                return
            db.set_master_record_active(kind,rid,new_active,self.user["user_id"])
            self.refresh_current()
            messagebox.showinfo("تم تحديث الحالة","تم تحديث حالة السجل مع الاحتفاظ بكامل تاريخه.")
        except Exception as exc:
            messagebox.showerror("تعذر تحديث الحالة",str(exc))

    def edit_selected_record_fields(self, table):
        """Open the appropriate audited editor for the selected record."""
        if not self.require_admin_correction():
            return
        if table == "revenues":
            return self.correct_selected_revenue_financial_record()
        if table == "expenses":
            return self.correct_selected_expense_financial_record()
        configs={
            "activities": ("settings", "activity_id", [("activity_name","اسم النشاط","text"),("revenue_account_code","حساب الإيراد","text"),("is_active","نشط (1/0)","text")]),
            "boats": ("captains", "boat_id", [("boat_name","اسم المركب","text"),("boat_type","نوع المركب","text"),("participant_capacity","السعة","text"),("status","الحالة","text"),("notes","ملاحظات","memo")]),
            "reservations": ("customers", "reservation_id", [("reservation_time","وقت الحجز","text"),("participants","عدد المشاركين","text"),
                ("group_name","اسم المجموعة","text"),("supervisor_name","اسم المشرف","text"),("contact_phone","رقم التواصل","text"),
                ("entity_type","نوع الجهة","text"),("entity_name","اسم الجهة","text"),("event_location","مكان النشاط","text"),
                ("governorate","المحافظة","text"),("status","الحالة","text"),("notes","ملاحظات","memo")]),
            "operation_permits": ("kayak_revenue", "permit_id", [("participants","عدد المشاركين","text"),("kayak_count","عدد الكاياك","text"),("external_boats_count","عدد المراكب الخارجية","text"),("status","الحالة","text"),("notes","ملاحظات","memo")]),
            "rowing_sessions": ("subscriptions", "rowing_session_id", [("start_time","وقت البداية","text"),("end_time","وقت النهاية","text"),("notes","ملاحظات","memo"),("status","الحالة","text")]),
            "subscription_sales": ("subscriptions", "sale_id", [("customer_name","اسم العميل","text"),("expiry_date","تاريخ الانتهاء","text"),("status","الحالة","text")]),
            "revenues": ("kayak_revenue", "revenue_id", [("description","البيان","memo"),("customer_name","اسم العميل","text")]),
            "expenses": ("expenses", "expense_id", [("description","البيان","memo")]),
            "captain_payments": ("wages", "payment_id", [("notes","ملاحظات","memo")]),
            "equipment_inventory": ("settings", "equipment_id", [("equipment_name","اسم الصنف","text"),("unit","الوحدة","text"),("minimum_quantity","حد تنبيه إعادة الطلب","text"),("condition_status","الحالة","text"),("notes","ملاحظات","memo")]),
            "subscription_attendance": ("subscriptions", "attendance_id", [("activity_name","النشاط","text"),("notes","ملاحظات","memo")]),
        }
        if table not in configs:
            messagebox.showwarning("التعديل", "لا توجد حقول آمنة معتمدة لهذا النموذج بعد.")
            return
        module, pk, fields_cfg = configs[table]
        if not self.authorize(module, "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("التعديل", "حدد سجلًا من القائمة أولًا.")
            return
        values=tree.item(tree.selection()[0],"values")
        keys=getattr(self,"current_workspace_columns",[])
        record=dict(zip(keys,values))
        try: record_id=int(record[pk])
        except Exception:
            messagebox.showerror("التعديل", "تعذر تحديد رقم السجل.")
            return
        with self.conn() as c:
            row=c.execute(f'SELECT * FROM "{table}" WHERE "{pk}"=?',(record_id,)).fetchone()
        if row is None:
            messagebox.showwarning("التعديل", "السجل المطلوب غير موجود.")
            return
        fields=[]
        for key,label,kind in fields_cfg:
            default=row[key] if key in row.keys() else ""
            fields.append((key,label,kind,None,default))
        def save(v):
            changes={k:v[k] for k,_,_ in fields_cfg if k in v}
            # Admin can edit without entering a reason; the audit trail records before/after values.
            db.edit_record(table,record_id,changes,self.user["user_id"],"")
        self.dialog("تعديل بيانات السجل رقم "+str(record_id),fields,save)

    def correct_selected_revenue_financial_record(self, module="kayak_revenue"):
        """Admin-only in-place correction of revenue source and its posted journal."""
        if not self.authorize(module, "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تعديل الإيراد","حدد عملية إيراد من الجدول أولًا.")
            return
        keys=getattr(self,"current_workspace_columns",[])
        selected=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        try:
            revenue_id=int(selected.get("revenue_id"))
        except (TypeError,ValueError):
            messagebox.showerror("تعديل الإيراد","تعذر تحديد رقم العملية المحددة.")
            return
        with self.conn() as c:
            row=c.execute("SELECT * FROM revenues WHERE revenue_id=?",(revenue_id,)).fetchone()
            accounts=c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 ORDER BY account_code").fetchall()
        if row is None:
            messagebox.showwarning("تعديل الإيراد","العملية غير موجودة.")
            return
        account_options={f"{a['account_code']} - {a['account_name']}":str(a['account_code']) for a in accounts}
        current_account=next((label for label,code in account_options.items() if code==str(row['revenue_account_code'])),None)
        if current_account is None:
            messagebox.showerror("تعديل الإيراد","حساب الإيراد الحالي غير موجود أو غير نشط؛ أوقفنا التعديل حفاظًا على القيود.")
            return
        fields=[
            ("revenue_date","تاريخ العملية (YYYY-MM-DD)","text",None,row["revenue_date"]),
            ("customer_name","اسم العميل / الجهة","text",None,row["customer_name"] or ""),
            ("description","البيان","memo",None,row["description"] or ""),
            ("gross_amount","الإجمالي قبل الخصم","text",None,str(row["gross_amount"] if "gross_amount" in row.keys() else row["total_amount"])),
            ("discount_amount","قيمة الخصم","text",None,str(row["discount_amount"] if "discount_amount" in row.keys() else 0)),
            ("total_amount","صافي الإيراد","text",None,str(row["total_amount"])),
            ("cash_amount","نقدي","text",None,str(row["cash_amount"])),
            ("bank_amount","تحويل بنكي","text",None,str(row["bank_amount"])),
            ("vodafone_amount","فودافون كاش","text",None,str(row["vodafone_amount"])),
            ("waffarha_amount","وفرها","text",None,str(row["waffarha_amount"])),
            ("revenue_account","حساب الإيراد","combo",list(account_options),current_account),
            ("correction_date","تاريخ التصحيح","text",None,date.today().isoformat()),
        ]
        def save(v):
            changes={
                "revenue_date":parse_user_date(v["revenue_date"],"تاريخ العملية").isoformat(),
                "customer_name":str(v["customer_name"] or "").strip(),
                "description":str(v["description"] or "").strip(),
                "gross_amount":float(v["gross_amount"]),
                "discount_amount":float(v["discount_amount"]),
                "total_amount":float(v["total_amount"]),
                "cash_amount":float(v["cash_amount"]),
                "bank_amount":float(v["bank_amount"]),
                "vodafone_amount":float(v["vodafone_amount"]),
                "waffarha_amount":float(v["waffarha_amount"]),
                "revenue_account_code":account_options[v["revenue_account"]],
            }
            db.correct_source_financial_record(
                "REVENUE",revenue_id,changes,
                parse_user_date(v["correction_date"],"تاريخ التصحيح").isoformat(),
                "تصحيح بيانات الإيراد بواسطة المدير",self.user["user_id"])
        self.dialog(f"تعديل مالي شامل للإيراد رقم {revenue_id}",fields,save,width=940)

    def correct_selected_expense_financial_record(self):
        """Admin-only full expense correction, including linked taxonomy and dimensions."""
        if not self.authorize("expenses", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تعديل المصروف","حدد مصروفًا من الجدول أولًا.")
            return
        keys=getattr(self,"current_workspace_columns",[])
        selected=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        try:
            expense_id=int(selected.get("expense_id"))
        except (TypeError,ValueError):
            messagebox.showerror("تعديل المصروف","تعذر تحديد رقم المصروف المحدد.")
            return
        with self.conn() as c:
            row=c.execute("SELECT * FROM expenses WHERE expense_id=?",(expense_id,)).fetchone()
            mains=c.execute("SELECT main_category_id,main_category_name FROM expense_main_categories WHERE is_active=1 ORDER BY main_category_id").fetchall()
            subs=c.execute("""SELECT s.sub_category_id,s.main_category_id,s.sub_category_name,
                    s.account_code,s.classification,ec.category_id
                FROM expense_subcategories s
                JOIN expense_main_categories m ON m.main_category_id=s.main_category_id
                LEFT JOIN expense_categories ec ON ec.main_category_id=s.main_category_id AND ec.sub_category_id=s.sub_category_id
                WHERE s.is_active=1 AND m.is_active=1 ORDER BY s.main_category_id,s.sub_category_id""").fetchall()
            accounts=c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 ORDER BY account_code").fetchall()
            activities=c.execute("SELECT activity_id,activity_name,is_active FROM activities ORDER BY activity_name").fetchall()
            suppliers=c.execute("SELECT supplier_id,supplier_name,is_active FROM suppliers ORDER BY supplier_name").fetchall()
        if row is None:
            messagebox.showwarning("تعديل المصروف","المصروف غير موجود.")
            return
        main_map={str(r["main_category_name"]):int(r["main_category_id"]) for r in mains}
        sub_maps={int(r["main_category_id"]):{} for r in mains}
        sub_by_id={}
        for r in subs:
            item=dict(r)
            sub_maps.setdefault(int(r["main_category_id"]),{})[str(r["sub_category_name"])]=item
            sub_by_id[int(r["sub_category_id"])]=item
        current_main_id=int(row["main_category_id"] or 0)
        current_sub_id=int(row["sub_category_id"] or 0)
        current_sub=sub_by_id.get(current_sub_id)
        if current_sub and current_main_id not in main_map.values():
            current_main_id=int(current_sub["main_category_id"])
        main_name=next((k for k,v in main_map.items() if v==current_main_id),None)
        sub_name=(current_sub or {}).get("sub_category_name", "")
        if not main_name or not current_sub:
            messagebox.showerror("تعديل المصروف","تصنيف المصروف الحالي غير موجود ضمن البنود النشطة. راجع دليل المصروفات قبل التعديل.")
            return
        account_options={f"{a['account_code']} - {a['account_name']}":str(a['account_code']) for a in accounts}
        current_account=next((label for label,code in account_options.items() if code==str(row['expense_account_code'])),str(row['expense_account_code'] or "غير محدد"))
        activity_map={"مصروف مشترك / غير موزع":None}
        activity_by_id={}
        for a in activities:
            activity_map[str(a["activity_name"])]=int(a["activity_id"])
            activity_by_id[int(a["activity_id"])]=str(a["activity_name"])
        current_activity_id=row["activity_id"]
        if current_activity_id is not None and int(current_activity_id) not in activity_by_id:
            activity_map[f"{current_activity_id} - نشاط غير نشط"]=int(current_activity_id)
            activity_by_id[int(current_activity_id)]=f"{current_activity_id} - نشاط غير نشط"
        activity_name=activity_by_id.get(int(current_activity_id)) if current_activity_id is not None else "مصروف مشترك / غير موزع"
        supplier_map={"بدون مورد":None}
        supplier_by_id={}
        for supplier in suppliers:
            supplier_map[str(supplier["supplier_name"])]=int(supplier["supplier_id"])
            supplier_by_id[int(supplier["supplier_id"])]=str(supplier["supplier_name"])
        current_supplier_id=row["supplier_id"]
        if current_supplier_id is not None and int(current_supplier_id) not in supplier_by_id:
            supplier_map[f"{current_supplier_id} - مورد غير نشط"]=int(current_supplier_id)
            supplier_by_id[int(current_supplier_id)]=f"{current_supplier_id} - مورد غير نشط"
        supplier_name=supplier_by_id.get(int(current_supplier_id)) if current_supplier_id is not None else "بدون مورد"
        fields=[
            ("expense_date","تاريخ المصروف (YYYY-MM-DD)","text",None,row["expense_date"]),
            ("main_category","البند الرئيسي","combo",list(main_map),main_name),
            ("sub_category","البند الفرعي التابع","combo",list(sub_maps.get(current_main_id,{})),sub_name),
            ("activity","النشاط المرتبط","combo",list(activity_map),activity_name),
            ("supplier","المورد","combo",list(supplier_map),supplier_name),
            ("description","بيان المصروف","memo",None,row["description"] or ""),
            ("invoice_amount","إجمالي الفاتورة","text",None,str(row["invoice_amount"] or row["amount"])),
            ("discount_amount","قيمة الخصم","text",None,str(row["discount_amount"] or 0)),
            ("discount_kind","نوع الخصم","combo",["NONE","INVOICE","EARNED"],row["discount_kind"] or "NONE"),
            ("amount","صافي المبلغ المدفوع","text",None,str(row["amount"])),
            ("cash_amount","نقدي","text",None,str(row["cash_amount"])),
            ("bank_amount","تحويل بنكي","text",None,str(row["bank_amount"])),
            ("other_bank_amount","بنك آخر","text",None,str(row["other_bank_amount"])),
            ("vodafone_amount","فودافون كاش","text",None,str(row["vodafone_amount"])),
            ("expense_account","الحساب المرتبط بالبند الفرعي","readonly",None,current_account),
            ("correction_date","تاريخ التصحيح","text",None,date.today().isoformat()),
        ]
        dlg=self.dialog(f"تعديل كامل للمصروف رقم {expense_id}",fields,lambda v:self._save_expense_correction(v,expense_id,row,main_map,sub_maps,activity_map,supplier_map),width=1000)
        main_widget=dlg.widgets["main_category"][0]
        sub_widget=dlg.widgets["sub_category"][0]
        account_widget=dlg.widgets["expense_account"][0]
        def set_readonly(widget,value):
            widget.configure(state="normal"); widget.delete(0,"end"); widget.insert(0,str(value or "غير محدد")); widget.configure(state="readonly")
        def refresh_subs(_event=None):
            mid=main_map.get(main_widget.get())
            options=list(sub_maps.get(mid,{}))
            sub_widget.configure(values=options)
            if sub_widget.get() not in options:
                sub_widget.set(options[0] if options else "")
            refresh_account()
        def refresh_account(_event=None):
            mid=main_map.get(main_widget.get())
            item=sub_maps.get(mid,{}).get(sub_widget.get())
            if not item:
                set_readonly(account_widget,"اختر بنداً فرعياً")
                return
            account_code=item.get("account_code") or ""
            label=next((k for k,v in account_options.items() if v==str(account_code)),account_code or "لا يوجد حساب مرتبط")
            if item.get("classification")!="EXPENSE":
                label += " — يتبع نموذجاً آخر"
            set_readonly(account_widget,label)
        main_widget.bind("<<ComboboxSelected>>",refresh_subs,add="+")
        sub_widget.bind("<<ComboboxSelected>>",refresh_account,add="+")
        refresh_account()

    def _save_expense_correction(self, values, expense_id, original_row, main_map, sub_maps, activity_map, supplier_map):
        main_id=main_map.get(values.get("main_category"))
        if not main_id:
            raise ValueError("اختر البند الرئيسي.")
        sub=sub_maps.get(main_id,{}).get(values.get("sub_category"))
        if not sub:
            raise ValueError("اختر البند الفرعي التابع للبند الرئيسي المحدد.")
        if sub.get("classification")!="EXPENSE" or not sub.get("category_id") or not sub.get("account_code"):
            raise ValueError("هذا البند يتبع نموذجاً محاسبياً آخر، ولا يمكن تسجيله أو تصحيحه كمصروف عادي.")
        activity_name=values.get("activity")
        supplier_name=values.get("supplier")
        if activity_name not in activity_map or supplier_name not in supplier_map:
            raise ValueError("اختر النشاط والمورد من القوائم.")
        changes={
            "expense_date":parse_user_date(values["expense_date"],"تاريخ المصروف").isoformat(),
            "description":str(values["description"] or "").strip(),
            "invoice_amount":float(values["invoice_amount"]),
            "discount_amount":float(values["discount_amount"]),
            "discount_kind":str(values["discount_kind"] or "NONE").upper(),
            "amount":float(values["amount"]),
            "cash_amount":float(values["cash_amount"]),
            "bank_amount":float(values["bank_amount"]),
            "other_bank_amount":float(values["other_bank_amount"]),
            "vodafone_amount":float(values["vodafone_amount"]),
            "expense_account_code":str(sub["account_code"]),
            "main_category_id":int(sub["main_category_id"]),
            "sub_category_id":int(sub["sub_category_id"]),
            "category_id":int(sub["category_id"]),
        }
        new_activity=activity_map[activity_name]
        old_activity=original_row["activity_id"]
        if (None if new_activity is None else int(new_activity)) != (None if old_activity is None else int(old_activity)):
            changes["activity_id"]=new_activity
        new_supplier=supplier_map[supplier_name]
        old_supplier=original_row["supplier_id"]
        if (None if new_supplier is None else int(new_supplier)) != (None if old_supplier is None else int(old_supplier)):
            changes["supplier_id"]=new_supplier
        db.correct_source_financial_record(
            "EXPENSE",expense_id,changes,
            parse_user_date(values["correction_date"],"تاريخ التصحيح").isoformat(),
            "تصحيح شامل لبيانات وتصنيف المصروف بواسطة المدير",self.user["user_id"])

    def cancel_selected_captain_payment(self):
        """Admin-only audited cancellation that preserves the original payout and posts a reversal."""
        if not self.require_admin_correction():
            return
        if not self.authorize("wages", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("إلغاء صرف أجر الكابتن","حدد عملية صرف من الجدول أولًا.")
            return
        keys=getattr(self,"current_workspace_columns",[])
        selected=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        try:
            payment_id=int(selected.get("payment_id"))
        except (TypeError,ValueError):
            messagebox.showerror("إلغاء صرف أجر الكابتن","لا يمكن إلغاء صف الإجمالي أو سجل غير محدد.")
            return
        if str(selected.get("payment_status") or "").startswith("ملغي"):
            messagebox.showinfo("إلغاء صرف أجر الكابتن","هذه العملية ملغاة بالفعل.")
            return
        if not messagebox.askyesno("تأكيد إلغاء الصرف",
            f"سيتم إلغاء صرف الأجر رقم {payment_id} دون حذف السجل أو القيد الأصلي.\nسيُنشأ قيد عكسي متوازن وتُحفظ نسخة احتياطية وسجل تدقيق. هل تريد المتابعة؟"):
            return
        try:
            result=db.cancel_captain_payment(payment_id,date.today().isoformat(),
                "إلغاء صرف أجر الكابتن بناءً على اعتماد المدير",self.user["user_id"])
            messagebox.showinfo("تم إلغاء الصرف",
                f"تم إلغاء مبلغ {result['original_amount']:,.2f} جنيه.\nالقيد الأصلي: {result['original_journal_id']}\nالقيد العكسي: {result['reversal_journal_id']}\nالنسخة الاحتياطية: {result['backup_path']}")
            self.refresh_current()
        except Exception as exc:
            messagebox.showerror("تعذر إلغاء الصرف",str(exc))

    def correct_selected_captain_payment(self):
        """Admin-only correction of a captain payout and its existing journal entry."""
        if not self.require_admin_correction():
            return
        if not self.authorize("wages", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تصحيح أجر الكابتن","حدد عملية صرف من الجدول أولًا.")
            return
        keys=getattr(self,"current_workspace_columns",[])
        selected=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        try:
            payment_id=int(selected.get("payment_id"))
        except (TypeError,ValueError):
            messagebox.showerror("تصحيح أجر الكابتن","لا يمكن تعديل صف الإجمالي أو سجل غير محدد.")
            return
        with self.conn() as c:
            row=c.execute("SELECT p.*,c.captain_name FROM captain_payments p JOIN captains c USING(captain_id) WHERE payment_id=?",(payment_id,)).fetchone()
        if row is None:
            messagebox.showwarning("تصحيح أجر الكابتن","سجل الصرف غير موجود.")
            return
        fields=[
            ("captain_name","اسم الكابتن","text",None,row["captain_name"]),
            ("wage_type_label","نوع الأجر","text",None,"كاياك يومي" if row["wage_type"]=="KAYAK_DAILY" else "تجديف شهري"),
            ("payment_date","تاريخ الصرف (YYYY-MM-DD)","text",None,row["payment_date"]),
            ("amount","المبلغ المدفوع","text",None,str(row["amount"])),
            ("payment_account","حساب الصرف","text",None,"101 - الصندوق (نقدًا)"),
            ("notes","ملاحظات","memo",None,row["notes"] or ""),
            ("correction_date","تاريخ التصحيح (YYYY-MM-DD)","text",None,date.today().isoformat()),
        ]
        def save(v):
            changes={
                "payment_date":parse_user_date(v["payment_date"],"تاريخ الصرف").isoformat(),
                "amount":float(v["amount"]),
                "payment_account_code":"101",
                "notes":str(v["notes"] or "").strip(),
            }
            result=db.correct_captain_payment(payment_id,changes,
                parse_user_date(v["correction_date"],"تاريخ التصحيح").isoformat(),
                "تصحيح بيانات صرف الكابتن بواسطة المدير",self.user["user_id"])
            messagebox.showinfo("تم التصحيح",f"تم تحديث سجل الصرف رقم {payment_id} والقيد الأصلي رقم {result['updated_journal_ids'][0]} دون إنشاء قيد بديل.")
            self.refresh_current()
        self.dialog(f"تصحيح أجر الكابتن رقم {payment_id}",fields,save,width=820)

    def correct_selected_subscription_sale(self):
        """Correct a posted subscription through the dedicated audited accounting path."""
        if not self.require_admin_correction():
            return
        if not self.authorize("subscriptions", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تصحيح الاشتراك","حدد اشتراكًا من الجدول أولًا."); return
        keys=getattr(self,"current_workspace_columns",[])
        record=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        try: sale_id=int(record["sale_id"])
        except Exception:
            messagebox.showerror("تصحيح الاشتراك","لا يمكن تصحيح صف الإجمالي أو سجل غير محدد."); return
        with self.conn() as c:
            row=c.execute("SELECT * FROM subscription_sales WHERE sale_id=?",(sale_id,)).fetchone()
        if row is None:
            messagebox.showwarning("تصحيح الاشتراك","السجل غير موجود."); return
        method_labels={"نقدي":"Cash","تحويل بنكي":"Bank"}
        current_method="نقدي" if row["payment_method"]=="Cash" else "تحويل بنكي"
        fields=[
            ("sale_date","تاريخ الاشتراك","text",None,row["sale_date"]),
            ("customer_name","اسم العميل","text",None,row["customer_name"] or ""),
            ("amount","قيمة الاشتراك","text",None,str(row["amount"])),
            ("payment_method","طريقة السداد","combo",list(method_labels),current_method),
            ("expiry_date","تاريخ انتهاء الاشتراك","text",None,row["expiry_date"] or ""),
            ("correction_date","تاريخ التصحيح","text",None,date.today().isoformat())]
        def save(v):
            method=method_labels[v["payment_method"]]
            account="101" if method=="Cash" else "102"
            changes={"sale_date":parse_user_date(v["sale_date"],"تاريخ الاشتراك").isoformat(),
                     "customer_name":v["customer_name"].strip(),"amount":float(v["amount"]),
                     "payment_method":method,"payment_account_code":account,
                     "expiry_date":parse_user_date(v["expiry_date"],"تاريخ الانتهاء").isoformat()}
            if not changes["customer_name"]: raise ValueError("اسم العميل مطلوب.")
            result=db.correct_subscription_sale(sale_id,changes,
                parse_user_date(v["correction_date"],"تاريخ التصحيح").isoformat(),"",self.user["user_id"])
            messagebox.showinfo("تم التصحيح",f"تم تصحيح الاشتراك رقم {sale_id} وتحديث قيد اليومية المرتبط رقم {result['updated_journal_ids'][0]}.")
            self.refresh_current()
        self.dialog("تصحيح اشتراك رقم "+str(sale_id),fields,save)

    def edit_selected_record_date(self, table):
        """Correct a supported record date and synchronize its linked journal in one audited transaction."""
        if not self.require_admin_correction():
            return
        config={
            "captain_payments":("payment_id","payment_date","wages"),
            "revenues":("revenue_id","revenue_date","kayak_revenue"),
            "expenses":("expense_id","expense_date","expenses"),
            "reservations":("reservation_id","reservation_date","customers"),
            "operation_permits":("permit_id","operation_date","kayak_revenue"),
            "rowing_sessions":("rowing_session_id","session_date","captains"),
            "subscription_attendance":("attendance_id","attendance_date","subscriptions"),
            "account_transfers":("transfer_id","transfer_date","journals"),
            "refunds":("refund_id","refund_date","journals"),
        }
        if table not in config:
            messagebox.showwarning("التعديل","هذا النوع غير مدعوم حاليًا من شاشة التصحيح.")
            return
        pk,date_field,module=config[table]
        if not self.authorize(module,"edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("التعديل","حدد سجلًا من القائمة أولًا.")
            return
        values=tree.item(tree.selection()[0],"values")
        keys=getattr(self,"current_workspace_columns",[])
        record=dict(zip(keys,values))
        try: record_id=int(record[pk])
        except Exception:
            messagebox.showerror("التعديل","تعذر تحديد رقم السجل.")
            return
        with self.conn() as c:
            row=c.execute(f'SELECT "{date_field}" FROM "{table}" WHERE "{pk}"=?',(record_id,)).fetchone()
        if row is None:
            messagebox.showwarning("التعديل","السجل غير موجود.")
            return
        fields=[("new_date","التاريخ الجديد (DD-MM-YYYY أو YYYY-MM-DD)","text",None,display_user_date(row[0]))]
        def save(v):
            new_day=parse_user_date(v["new_date"],"التاريخ الجديد").isoformat()
            reason=""
            if table=="revenues":
                correct_journal=messagebox.askyesno("تصحيح القيد المحاسبي","هل تريد تصحيح القيد المحاسبي؟")
                result=db.correct_revenue_date(record_id,new_day,date.today().isoformat(),reason,
                    self.user["user_id"],correct_journal=correct_journal)
                if correct_journal:
                    messagebox.showinfo("تم التصحيح",f"تم تعديل تاريخ الإيراد وتحديث {len(result.get('updated_journal_ids', []))} قيد/قيود مرتبطة مباشرةً مع الحفاظ على أرقام القيود ومبالغها.")
                else:
                    messagebox.showinfo("تم تعديل التاريخ","تم تعديل تاريخ العملية، مع الإبقاء على القيود المرحلة كما هي دون تغيير.")
            else:
                db.edit_record(table,record_id,{date_field:new_day},self.user["user_id"],reason)
        self.dialog("تصحيح تاريخ السجل رقم "+str(record_id),fields,save,width=760)

    def refresh_tab(self,kind,parent):
        idx=self.tabs.index(parent); title=self.tabs.tab(idx,"text")
        self.tabs.forget(idx); frame=ttk.Frame(self.tabs); self.tabs.insert(idx,frame,text=title); self.tabs.select(idx)
        self.list_tab(frame,kind)

    def attach_captain_name_picker(self, widget, values=None):
        """One canonical, prefix-searchable captain selector for every form.

        Searches canonical names and registered spelling aliases, but always returns
        the canonical name/ID to the caller. This prevents spelling variants from
        splitting captain reports and wage totals.
        """
        supplied=[str(v) for v in (values or []) if str(v).strip()]
        try:
            with self.conn() as c:
                rows=c.execute("""SELECT captain_id,captain_name FROM captains
                    WHERE is_active=1 AND captain_id NOT IN
                    (SELECT alias_captain_id FROM captain_aliases) ORDER BY captain_name""").fetchall()
                aliases=c.execute("""SELECT a.alias_name,cp.captain_name FROM captain_aliases a
                    JOIN captains cp ON cp.captain_id=a.canonical_captain_id
                    WHERE cp.is_active=1 ORDER BY a.alias_name""").fetchall()
            canonical=[str(r['captain_name']).strip() for r in rows]
            alias_map={str(r['alias_name']).strip():str(r['captain_name']).strip() for r in aliases}
        except Exception:
            canonical=supplied
            alias_map={}
        # Known legacy misspellings are search aliases even when there is no duplicate row.
        for alias,correct in (("عمر الجيوش","عمر الجيوشي"),("عمر الجيوشى","عمر الجيوشي"),
                              ("حزة احمد","حمزة احمد"),("حزة أحمد","حمزة احمد"),
                              ("خكزة احمد","حمزة احمد"),("خكزة أحمد","حمزة احمد"),
                              ("حكزة احمد","حمزة احمد"),("حكزة أحمد","حمزة احمد"),
                              ("حمزه احمد","حمزة احمد"),("حمزة أحمد","حمزة احمد")):
            if correct in canonical:
                alias_map.setdefault(alias,correct)
        # Keep special choices (e.g. no assistant captain) while suppressing duplicate aliases.
        special=[v for v in supplied if v not in canonical and v not in alias_map]
        source=sorted(dict.fromkeys(canonical+special),key=str.casefold)
        def norm(value):
            return " ".join(str(value or "").split()).casefold()
        alias_pairs=[(norm(a),c) for a,c in alias_map.items()]
        def canonicalize(_event=None):
            current=" ".join(widget.get().split())
            mapped=next((c for a,c in alias_map.items() if norm(a)==norm(current)),None)
            if mapped:
                widget.set(mapped)
                return
            # Case/spacing normalization for exact canonical matches.
            found=next((n for n in canonical if norm(n)==norm(current)),None)
            if found: widget.set(found)
        def filter_names(_event=None):
            typed=norm(widget.get())
            if not typed:
                matches=source
            else:
                matches=[n for n in canonical if norm(n).startswith(typed)]
                for alias_norm,canonical_name in alias_pairs:
                    if alias_norm.startswith(typed) and canonical_name in canonical:
                        matches.append(canonical_name)
                matches=list(dict.fromkeys(matches))
                if not matches:
                    matches=[v for v in special if norm(v).startswith(typed)]
            widget.configure(values=matches or source)
            if matches:
                try: widget.event_generate("<Down>")
                except Exception: pass
        widget.configure(state="normal",values=source)
        widget.bind("<KeyRelease>",filter_names,add="+")
        widget.bind("<<Paste>>",lambda _e:widget.after_idle(filter_names),add="+")
        widget.bind("<FocusOut>",canonicalize,add="+")
        return widget

    def attach_prefix_search(self, widget, values):
        """Filter a typeable combobox by the first characters entered; keep full labels visible."""
        source=sorted((str(v) for v in values if str(v)), key=str.casefold)
        child=widget
        child.configure(state="normal")
        child.configure(values=source)
        prefix_lookup=source  # canonical sorted lookup values for this control
        def filter_values(_event=None):
            typed=widget.get()
            if not typed:
                matches=source
            else:
                matches=[v for v in source if v.casefold().startswith(typed.casefold())]
            widget.configure(values=matches or source)
            if matches:
                try: widget.event_generate("<Down>")
                except Exception: pass
        widget.bind("<KeyRelease>", filter_values, add="+")
        widget.bind("<FocusOut>", lambda _e: widget.configure(values=source), add="+")
        return widget

    def dialog(self,title,fields,handler,width=860):
        def save(values,win):
            try:
                validate_form_dates(values, fields)
                handler(values)
                self._remember_operation_date(values, fields)
                win.destroy()
                messagebox.showinfo("تم الحفظ","تم حفظ العملية وترحيل القيد عند انطباقه.")
                self.refresh_current()
            except Exception as e: messagebox.showerror("تعذر الحفظ",str(e))
        return FormDialog(self,title,fields,save,width=width)

    def refresh_current(self):
        """Rebuild the active workspace page after a successful data change."""
        kind=getattr(self,"current_workspace_kind",None)
        title=getattr(self,"current_workspace_title",None)
        if kind and title and hasattr(self,"workspace") and self.workspace.winfo_exists():
            self.open_workspace_page(title,kind)


    def _selected_reservation_id(self):
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("الحجوزات","حدد حجزًا من القائمة أولًا."); return None
        cols=getattr(self,"current_workspace_columns",[])
        rec=dict(zip(cols,tree.item(tree.selection()[0],"values")))
        try: return int(rec.get("reservation_id"))
        except (TypeError,ValueError):
            messagebox.showerror("الحجوزات","تعذر قراءة رقم الحجز المحدد."); return None

    def approve_selected_reservation_discount(self):
        if not self.authorize("journals","edit"): return
        rid=self._selected_reservation_id()
        if rid is None: return
        fields=[("reason","سبب الاعتماد / ملاحظة","memo",None,"اعتماد الخصم")]
        def save(v):
            db.approve_reservation_discount(rid,self.user["user_id"],v["reason"])
            messagebox.showinfo("تم الاعتماد",f"تم اعتماد الخصم للحجز رقم {rid}.")
            self.open_workspace_page("سجل الحجوزات","reservations")
        self.dialog(f"اعتماد خصم الحجز رقم {rid}",fields,save)

    def receive_selected_reservation_deposit(self):
        if not self.authorize("journals","edit"): return
        rid=self._selected_reservation_id()
        if rid is None: return
        fields=[("date","تاريخ التحصيل","text",None,date.today().isoformat()),
                ("amount","قيمة العربون","text",None,"0"),
                ("method","وسيلة التحصيل","combo",["نقدي","تحويل بنكي","فودافون كاش"],"نقدي"),
                ("notes","ملاحظات","memo",None,"")]
        def save(v):
            db.record_reservation_deposit({"reservation_id":rid,"deposit_date":parse_user_date(v["date"],"تاريخ التحصيل").isoformat(),
                "amount":v["amount"],"payment_method":v["method"],"notes":v["notes"]},self.user["user_id"])
            messagebox.showinfo("تم التحصيل",f"تم تسجيل العربون للحجز رقم {rid} كدفعة مقدمة من العميل.")
            self.open_workspace_page("سجل الحجوزات","reservations")
        self.dialog(f"تحصيل عربون الحجز رقم {rid}",fields,save)

    def add_reservation(self):
        if not self.can_write(): return
        with self.conn() as c:
            customers=c.execute("SELECT * FROM customers WHERE COALESCE(is_active,1)=1 ORDER BY customer_name").fetchall()
            activities=c.execute("SELECT * FROM activities WHERE is_active=1 AND revenue_account_code IS NOT NULL AND activity_name IN ('KAYAKING','ROWING') ORDER BY activity_name").fetchall()
        cmap={"":None,**{r["customer_name"]:r["customer_id"] for r in customers}}
        amap={r["activity_name"]:r["activity_id"] for r in activities}
        fields=[
            ("booking_type","نوع الحجز","combo",["INDIVIDUAL","GROUP"],"INDIVIDUAL"),
            ("date","يوم وتاريخ الحجز","text",None,date.today().isoformat()),
            ("time","وقت الحضور","text",None,""),
            ("activity","النشاط","combo",list(amap),None),
            ("customer","العميل (للأفراد)","combo",list(cmap),""),
            ("group_name","اسم المجموعة","text",None,""),
            ("participants","عدد الأفراد","text",None,"1"),
            ("entity_type","نوع الجهة (جامعة / شركة / رحلة / أخرى)","text",None,""),
            ("entity_name","اسم الجهة","text",None,""),
            ("supervisor","اسم المشرف / مسؤول الحجز","text",None,""),
            ("phone","رقم التواصل","text",None,""),
            ("location","مكان تنفيذ النشاط","text",None,""),
            ("governorate","المحافظة","text",None,""),
            ("unit_price","سعر الفرد (اختياري)","text",None,"0"),
            ("amount","الإجمالي قبل الخصم (عند عدم إدخال سعر الفرد)","text",None,"0"),
            ("discount_type","نوع الخصم المقترح","combo",["NONE","PERCENT","AMOUNT"],"NONE"),
            ("discount_value","قيمة الخصم المقترح (نسبة أو مبلغ)","text",None,"0"),
            ("status","حالة الحجز","combo",["NEW","CONFIRMED","CANCELLED","NO_SHOW","ARRIVED"],"CONFIRMED"),
            ("notes","ملاحظات إضافية","memo",None,"")
        ]
        def handler(v):
            booking_type="GROUP" if v["booking_type"]=="GROUP" else "INDIVIDUAL"
            if booking_type=="GROUP" and not v["group_name"].strip(): raise ValueError("أدخل اسم المجموعة.")
            if v["supervisor"].strip() and not v["phone"].strip(): raise ValueError("أدخل رقم تواصل المشرف.")
            if booking_type=="GROUP" and not v["entity_name"].strip() and not v["group_name"].strip():
                raise ValueError("أدخل اسم المجموعة أو الجهة.")
            discount_map={"NONE":"NONE","PERCENT":"PERCENT","AMOUNT":"AMOUNT"}
            db.add_reservation({"reservation_date":parse_user_date(v["date"],"تاريخ الحجز").isoformat(),
                "reservation_time":v["time"],"customer_id":cmap[v["customer"]],"activity_id":amap[v["activity"]],
                "participants":v["participants"],"unit_price":v["unit_price"],"total_amount":v["amount"],
                "discount_type":discount_map[v["discount_type"]],"discount_value":v["discount_value"],
                "paid_amount":0,"status":v["status"],"notes":v["notes"],
                "booking_type":booking_type,"group_name":v["group_name"],"supervisor_name":v["supervisor"],
                "contact_phone":v["phone"],"booking_day":parse_user_date(v["date"],"تاريخ الحجز").strftime("%A"),
                "entity_type":v["entity_type"],"entity_name":v["entity_name"],
                "event_location":v["location"],"governorate":v["governorate"]},self.user["user_id"])
            self.refresh_current()
        self.dialog("حجز مسبق – كاياك / تجديف",fields,handler)

    def add_operation_permit(self):
        if not self.can_write():return
        with self.conn() as c:
            reservations=c.execute("""SELECT r.*,a.activity_name FROM reservations r LEFT JOIN activities a USING(activity_id)
                WHERE r.status IN ('CONFIRMED','OPERATING') ORDER BY r.reservation_id DESC""").fetchall()
            captains=c.execute("SELECT * FROM captains WHERE is_active=1 ORDER BY captain_name").fetchall()
        rmap={f'{r["reservation_id"]} | {r["activity_name"] or ""} | {r["reservation_date"]} | أفراد {r["participants"]}':dict(r) for r in reservations}
        cmap={"":None,**{r["captain_name"]:r["captain_id"] for r in captains}}
        if not rmap:return messagebox.showinfo("لا توجد حجوزات","سجل حجزًا مؤكدًا أولًا.")
        fields=[("reservation","الحجز","combo",list(rmap),None),("date","تاريخ التشغيل","text",None,self.last_operation_date),
                ("participants","عدد المشاركين","text",None,"1"),("kayaks","عدد قوارب الكاياك","text",None,"0"),
                ("captain","الكابتن","combo",list(cmap),""),("external","عدد المراكب الخارجية","text",None,"0"),
                ("cost","تكلفة تأجير المراكب الخارجية","text",None,"0"),("notes","ملاحظات","memo",None,"")]
        def handler(v):
            r=rmap[v["reservation"]]
            db.add_operation_permit({"reservation_id":r["reservation_id"],"operation_date":v["date"],
                "participants":v["participants"],"kayak_count":v["kayaks"],"captain_id":cmap[v["captain"]],
                "external_boats_count":v["external"],"external_boat_cost":v["cost"],"notes":v["notes"]},self.user["user_id"])
        self.dialog("إذن تشغيل قارب",fields,handler)

    def add_rowing_session(self):
        """Stage 232: compact branded rowing attendance form, separate from subscription payment."""
        if not self.can_write(): return
        with self.conn() as c:
            boats=c.execute("SELECT * FROM boats WHERE COALESCE(is_active,1)=1 ORDER BY boat_name").fetchall()
            captains=c.execute("SELECT captain_id,captain_name FROM captains WHERE is_active=1 ORDER BY captain_name").fetchall()
            customers=c.execute("SELECT cu.customer_id,cu.customer_name FROM customers cu JOIN customer_segments cs ON cs.customer_id=cu.customer_id AND cs.segment_code='ROWING' WHERE COALESCE(cu.is_active,1)=1 ORDER BY cu.customer_name COLLATE NOCASE").fetchall()
        if not boats or not captains or not customers:
            return messagebox.showwarning("بيانات ناقصة","يجب تسجيل المراكب والكباتن والعملاء أولاً.")
        boat_map={f"{r['boat_name']} | السعة {r['participant_capacity']}":int(r['boat_id']) for r in boats}
        captain_map={str(r['captain_name']):int(r['captain_id']) for r in captains}
        customer_map={str(r['customer_name']):dict(r) for r in customers}
        subs_by_customer={}
        subscription_sale_ids={}
        for customer in customers:
            subs=db.active_customer_rowing_subscriptions(int(customer['customer_id']),date.today().isoformat())
            labels=["بدون اشتراك"]
            for sub_index,x in enumerate(subs,1):
                label=f"{x['plan_name']} — متبقي {x['sessions_remaining']} جلسة"
                if label in subscription_sale_ids:
                    label+=f" — اختيار {sub_index}"
                subscription_sale_ids[label]=int(x['sale_id']); labels.append(label)
            subs_by_customer[int(customer['customer_id'])]=labels
        win=OarStandardToplevel(self); win.title("متابعة حضور حصص التجديف – OARSAIL PLATINUM 2026")
        sw,sh=win.winfo_screenwidth(),win.winfo_screenheight(); ww,hh=min(1450,sw-50),min(850,sh-70)
        win.geometry(f"{ww}x{hh}+{max(0,(sw-ww)//2)}+{max(0,(sh-hh)//2)}")
        win.minsize(1050,680); win.grab_set(); win.configure(bg="#DDF0FB")
        win.grid_columnconfigure(0,weight=1); win.grid_rowconfigure(3,weight=1)
        navy="#073B70"; sky="#BFE6FA"; pale="#EAF7FD"; border="#8FC5E5"
        header=tk.Frame(win,bg=navy,height=58); header.grid(row=0,column=0,sticky="ew"); header.grid_propagate(False)
        tk.Label(header,text="⛵  OARSAIL PLATINUM 2026",bg=navy,fg="white",font=("Segoe UI",15,"bold")).pack(side="left",padx=14)
        tk.Label(header,text="متابعة حضور حصص التجديف",bg=navy,fg="white",font=("Segoe UI",19,"bold")).pack(side="right",padx=18)
        meta=tk.Frame(win,bg=pale,padx=8,pady=7); meta.grid(row=1,column=0,sticky="ew",padx=10,pady=7)
        for i in range(6): meta.grid_columnconfigure(i,weight=1)
        date_var=tk.StringVar(value=display_user_date(date.today().isoformat())); start_var=tk.StringVar(value="16:00"); end_var=tk.StringVar(value="17:00")
        sid_var=tk.StringVar(value="تلقائي")
        def field(parent,label,var,col,width=16,values=None):
            box=tk.Frame(parent,bg=pale); box.grid(row=0,column=col,sticky="ew",padx=4)
            tk.Label(box,text=label,bg=pale,fg=navy,font=("Segoe UI",9,"bold")).pack(anchor="e")
            w=ttk.Combobox(box,textvariable=var,values=values,state="readonly" if values is not None else "normal",justify="right",width=width,font=("Segoe UI",10)) if values is not None else ttk.Entry(box,textvariable=var,width=width,justify="center",font=("Segoe UI",10))
            w.pack(fill="x",ipady=4); return w
        field(meta,"رقم الحصة",sid_var,5); field(meta,"تاريخ الحصة",date_var,4); field(meta,"وقت النهاية",end_var,3); field(meta,"وقت البداية",start_var,2)
        boat_var=tk.StringVar(value=next(iter(boat_map))); captain_var=tk.StringVar(value=next(iter(captain_map))); assistant_var=tk.StringVar(value="بدون كابتن مرافق")
        captain_values=list(captain_map); assistant_values=["بدون كابتن مرافق"]+captain_values
        team=tk.Frame(win,bg=pale,highlightbackground=border,highlightthickness=1,padx=8,pady=7); team.grid(row=2,column=0,sticky="ew",padx=10,pady=(0,7))
        for i in range(3): team.grid_columnconfigure(i,weight=1)
        field(team,"نوع المركب *",boat_var,2,values=list(boat_map))
        captain_prefix=field(team,"الكابتن المسؤول *",captain_var,1,values=captain_values)
        assistant_prefix=field(team,"الكابتن المرافق",assistant_var,0,values=assistant_values)
        self.attach_captain_name_picker(captain_prefix,captain_values)
        self.attach_captain_name_picker(assistant_prefix,assistant_values)
        table=tk.Frame(win,bg="white",highlightbackground=border,highlightthickness=1,padx=8,pady=6); table.grid(row=3,column=0,sticky="nsew",padx=10,pady=(0,7))
        table.grid_columnconfigure(1,weight=3); table.grid_columnconfigure(2,weight=3); table.grid_columnconfigure(3,weight=2); table.grid_rowconfigure(1,weight=1)
        tk.Label(table,text="قائمة المتدربين في الحصة (بحد أقصى 4)",bg=sky,fg=navy,font=("Segoe UI",14,"bold"),pady=7).grid(row=0,column=0,columnspan=5,sticky="ew",pady=(0,6))
        headers=[("م",0),("اسم المتدرب",1),("الاشتراك / الجلسات المتبقية",2),("حالة الحضور *",3),("ملاحظات",4)]
        for label,col in headers: tk.Label(table,text=label,bg="#168AC6",fg="white",font=("Segoe UI",10,"bold"),pady=6).grid(row=1,column=col,sticky="ew",padx=1)
        rows=[]
        for idx in range(4):
            bg="#F0F8FD" if idx%2==0 else "#FFFFFF"; line=tk.Frame(table,bg=bg); line.grid(row=idx+2,column=0,columnspan=5,sticky="ew",pady=2)
            line.grid_columnconfigure(1,weight=3); line.grid_columnconfigure(2,weight=3); line.grid_columnconfigure(3,weight=2)
            tk.Label(line,text=str(idx+1),bg=bg,fg=navy,font=("Segoe UI",10,"bold"),width=4).grid(row=0,column=0,padx=3)
            cust=tk.StringVar(value=""); sub=tk.StringVar(value="بدون اشتراك"); status=tk.StringVar(value="حاضر"); note=tk.StringVar(value="")
            cb=ttk.Combobox(line,textvariable=cust,values=[""]+list(customer_map),state="normal",justify="right",font=("Segoe UI",10)); cb.grid(row=0,column=1,sticky="ew",padx=3,pady=3,ipady=4)
            self.attach_prefix_search(cb,list(customer_map))
            sb=ttk.Combobox(line,textvariable=sub,values=["بدون اشتراك"],state="readonly",justify="right",font=("Segoe UI",9)); sb.grid(row=0,column=2,sticky="ew",padx=3,pady=3,ipady=3)
            st=ttk.Combobox(line,textvariable=status,values=["حاضر","غائب"],state="readonly",justify="center",font=("Segoe UI",9)); st.grid(row=0,column=3,sticky="ew",padx=3,pady=3,ipady=3)
            ne=ttk.Entry(line,textvariable=note,justify="right",font=("Segoe UI",9)); ne.grid(row=0,column=4,sticky="ew",padx=3,pady=3,ipady=3)
            def refresh_subs(_event=None, cust=cust, sub=sub, sb=sb):
                customer=customer_map.get(cust.get()); cid=int(customer['customer_id']) if customer else None
                opts=subs_by_customer.get(cid,["بدون اشتراك"]); sb.configure(values=opts)
                # Choose the newest valid subscription automatically after trainee selection.
                sub.set(opts[1] if len(opts)>1 else "بدون اشتراك")
            cb.bind("<<ComboboxSelected>>",refresh_subs)
            rows.append((cust,sub,status,note))
        footer=tk.Frame(win,bg="#DDF0FB",padx=10,pady=5); footer.grid(row=4,column=0,sticky="ew")
        summary=tk.Frame(footer,bg="#E7F7E7",highlightbackground="#58B85B",highlightthickness=1,padx=10,pady=7); summary.pack(fill="x",pady=(0,6))
        present_var=tk.StringVar(value="0"); rate_var=tk.StringVar(value="0.00 جنيه")
        tk.Label(summary,text="عدد الحاضرين",bg="#E7F7E7",fg="#111",font=("Segoe UI",11,"bold")).pack(side="right",padx=8)
        tk.Label(summary,textvariable=present_var,bg="#CFF4CE",fg="#145A19",font=("Segoe UI",12,"bold"),width=5).pack(side="right")
        tk.Label(summary,text="ريت الحصة",bg="#E7F7E7",fg="#111",font=("Segoe UI",11,"bold")).pack(side="right",padx=8)
        tk.Label(summary,textvariable=rate_var,bg="#FFF0B5",fg="#111",font=("Segoe UI",12,"bold"),width=12).pack(side="right")
        tk.Label(summary,text="1–2 فرد: 90 جنيه  |  3–4 أفراد: 100 جنيه",bg="#E7F7E7",fg=navy,font=("Segoe UI",10,"bold")).pack(side="left",padx=8)
        def recalc(*_):
            n=sum(1 for cust,sub,status,note in rows if cust.get() and status.get()=="حاضر")
            present_var.set(str(n)); rate_var.set(("90.00" if n<=2 else "100.00")+" جنيه" if n else "0.00 جنيه")
        for cust,sub,status,note in rows:
            cust.trace_add("write",recalc); status.trace_add("write",recalc)
        def save():
            try:
                selected=[]
                for cust,sub,status,note in rows:
                    if not cust.get():
                        if sub.get()!="بدون اشتراك": raise ValueError("اختر المتدرب قبل اختيار اشتراكه.")
                        continue
                    customer=customer_map[cust.get()]; cid=int(customer['customer_id'])
                    sale_id=None
                    if sub.get()!="بدون اشتراك":
                        sale_id=subscription_sale_ids.get(sub.get())
                        if not sale_id: raise ValueError("اختر اشتراكًا صالحًا من القائمة.")
                    selected.append({"customer_id":cid,"participant_name":customer['customer_name'],"subscription_sale_id":sale_id,
                                     "attendance_status":"PRESENT" if status.get()=="حاضر" else "ABSENT","notes":note.get().strip()})
                if not selected: raise ValueError("اختر متدرباً واحداً على الأقل.")
                d=parse_user_date(date_var.get(),"تاريخ الحصة").isoformat()
                assistant_id=None if assistant_var.get()=="بدون كابتن مرافق" else captain_map[assistant_var.get()]
                sid=db.add_rowing_session({"session_date":d,"start_time":start_var.get().strip(),"end_time":end_var.get().strip(),
                    "boat_id":boat_map[boat_var.get()],"captain_id":captain_map[captain_var.get()],"assistant_captain_id":assistant_id,
                    "participants":selected,"notes":""},self.user["user_id"])
                messagebox.showinfo("تم تسجيل الحضور",f"تم حفظ حصة التجديف رقم {sid}.\nتم استهلاك اشتراكات الحاضرين فقط، وحفظ ريت الكابتن المسؤول في الإحصاء التشغيلي فقط؛ ولا ينشأ عنه مستحق مالي.",parent=win)
                win.destroy(); self.refresh_current()
            except Exception as exc: messagebox.showerror("تعذر حفظ الحضور",str(exc),parent=win)
        def clear():
            for cust,sub,status,note in rows: cust.set(""); sub.set("بدون اشتراك"); status.set("حاضر"); note.set("")
            date_var.set(display_user_date(date.today().isoformat())); start_var.set("16:00"); end_var.set("17:00")
            recalc()
        actions=tk.Frame(footer,bg="#DDF0FB"); actions.pack(fill="x")
        OarActionButton(actions,text="خروج",command=win.destroy,bg="#B51F25",fg="white",font=("Segoe UI",10,"bold"),padx=12,pady=7).pack(side="left",padx=3)
        OarActionButton(actions,text="طباعة",command=lambda:messagebox.showinfo("الطباعة","احفظ الحصة أولاً ثم اطبع كشف الحضور من سجل التجديف.",parent=win),bg="white",fg=navy,font=("Segoe UI",10,"bold"),padx=12,pady=7).pack(side="right",padx=3)
        OarActionButton(actions,text="جديد / مسح",command=clear,bg="white",fg=navy,font=("Segoe UI",10,"bold"),padx=12,pady=7).pack(side="right",padx=3)
        OarActionButton(actions,text="حفظ الحضور واحتساب الريت",command=save,bg="#16852B",fg="white",font=("Segoe UI",10,"bold"),padx=14,pady=7).pack(side="right",padx=3)

    def assign_selected_kayak_captain_rates(self):
        """Open the kayak captain-rate dialog for the selected saved kayak revenue."""
        if not self.authorize("wages", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        keys=getattr(self,"current_workspace_columns",[])
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تسجيل ريت الكباتن","حدد عملية كاياك من سجل الإيرادات أولاً."); return
        record=dict(zip(keys,tree.item(tree.selection()[0],"values")))
        try:
            revenue_id=int(record.get("revenue_id"))
            with self.conn() as c:
                revenue=c.execute("""SELECT r.revenue_id,r.revenue_date,COALESCE(rs.participants,r.quantity,1) participants,r.description,a.activity_name
                    FROM revenues r JOIN activities a USING(activity_id)
                    LEFT JOIN reservations rs USING(reservation_id) WHERE r.revenue_id=?""",(revenue_id,)).fetchone()
                exists=c.execute("SELECT COUNT(*) FROM kayak_operation_captains WHERE revenue_id=?",(revenue_id,)).fetchone()[0]
            if not revenue: raise ValueError("عملية الإيراد غير موجودة.")
            if str(revenue["activity_name"]).upper()!="KAYAKING": raise ValueError("اختر عملية إيراد لنشاط الكاياك فقط.")
            if exists: raise ValueError("تم تسجيل ريت الكباتن لهذه العملية بالفعل؛ راجع كشف الريت لمنع التكرار.")
            desc=str(revenue["description"] or "Kayaking Ride")
            operation_type="Yacht Drive" if "Yacht Drive" in desc else "Kayaking Ride"
            participants=max(1,int(revenue["participants"] or 1))
            self.open_kayak_captain_rate_dialog(revenue_id,operation_type,participants,revenue["revenue_date"])
        except Exception as exc:
            messagebox.showerror("تعذر فتح تسجيل الريت",str(exc))

    def edit_selected_kayak_captain_rates(self):
        """Admin editor showing the stored values beside the proposed new values."""
        if not self.require_admin_correction():
            return
        if not self.authorize("wages", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("تعديل ريت الكباتن","حدد عملية إيراد من سجل الإيرادات أولاً."); return
        record=dict(zip(getattr(self,"current_workspace_columns",[]),tree.item(tree.selection()[0],"values")))
        try:
            revenue_id=int(record.get("revenue_id"))
        except (TypeError,ValueError):
            messagebox.showwarning("تعديل ريت الكباتن","حدد عملية صحيحة، وليس صف الإجمالي."); return
        try:
            with self.conn() as c:
                assignments=[dict(r) for r in c.execute("""SELECT k.assignment_id,k.captain_id,k.rate,k.assignment_role,k.rate_date,
                    c.captain_name FROM kayak_operation_captains k JOIN captains c USING(captain_id)
                    WHERE k.revenue_id=? ORDER BY k.assignment_id""",(revenue_id,))]
                operation=c.execute("SELECT revenue_date FROM revenues WHERE revenue_id=?",(revenue_id,)).fetchone()
                captains=[dict(r) for r in c.execute("SELECT captain_id,captain_name FROM captains WHERE is_active=1 ORDER BY captain_name")]
            if not assignments: raise ValueError("لا توجد سجلات ريت مرتبطة بهذه العملية.")
            if not captains: raise ValueError("لا توجد أسماء كباتن نشطة للاختيار.")
            win=OarStandardToplevel(self)
            win.title(f"تعديل ريت الكباتن – العملية {revenue_id}")
            win.configure(bg="#DDF3FA")
            win.grab_set()
            ww=min(900,self.winfo_screenwidth()-80); wh=min(620,self.winfo_screenheight()-100)
            win.geometry(f"{ww}x{wh}+{(self.winfo_screenwidth()-ww)//2}+{(self.winfo_screenheight()-wh)//2}")
            win.minsize(760,540)
            body=ttk.Frame(win,padding=16); body.pack(fill="both",expand=True)
            ttk.Label(body,text=f"تعديل ريت الكابتن للعملية رقم {revenue_id}",font=("Segoe UI",15,"bold")).pack(anchor="e",pady=(0,12))
            assignment_labels={f"{a['assignment_id']} | {a['captain_name']} | {float(a['rate']):.2f} جنيه | {'لنش' if a['assignment_role']=='LANCH' else 'كاياك'}":a for a in assignments}
            selector=ttk.Frame(body); selector.pack(fill="x",pady=5)
            ttk.Label(selector,text="سجل الريت المراد تعديله").pack(side="right",padx=8)
            assignment_var=tk.StringVar()
            assignment_box=ttk.Combobox(selector,textvariable=assignment_var,values=list(assignment_labels),state="readonly",width=65,justify="right")
            assignment_box.pack(side="right",fill="x",expand=True)
            preferred_id=None
            try: preferred_id=int(record.get("assignment_id"))
            except (TypeError,ValueError): pass
            preferred=next((label for label,a in assignment_labels.items() if preferred_id is not None and int(a["assignment_id"])==preferred_id),next(iter(assignment_labels)))
            assignment_var.set(preferred)

            columns=ttk.Frame(body); columns.pack(fill="both",expand=True,pady=10)
            old_box=ttk.LabelFrame(columns,text="البيانات القديمة المسجلة",padding=12)
            new_box=ttk.LabelFrame(columns,text="البيانات الجديدة بعد التعديل",padding=12)
            old_box.pack(side="right",fill="both",expand=True,padx=(5,8))
            new_box.pack(side="right",fill="both",expand=True,padx=(8,5))
            old_captain=tk.StringVar(); old_rate=tk.StringVar(); old_date=tk.StringVar(); old_role=tk.StringVar()
            new_captain=tk.StringVar(); new_rate=tk.StringVar(); new_date=tk.StringVar()
            def readonly_field(parent,label,var,row):
                ttk.Label(parent,text=label).grid(row=row,column=1,sticky="e",padx=6,pady=8)
                entry=ttk.Entry(parent,textvariable=var,width=30,justify="center",state="readonly")
                entry.grid(row=row,column=0,sticky="ew",padx=6,pady=8)
            def editable_field(parent,label,var,row,values=None):
                ttk.Label(parent,text=label).grid(row=row,column=1,sticky="e",padx=6,pady=8)
                if values is None:
                    widget=ttk.Entry(parent,textvariable=var,width=30,justify="center")
                else:
                    widget=ttk.Combobox(parent,textvariable=var,values=values,state="normal",width=30,justify="right")
                widget.grid(row=row,column=0,sticky="ew",padx=6,pady=8)
                return widget
            for parent in (old_box,new_box): parent.columnconfigure(0,weight=1)
            readonly_field(old_box,"اسم الكابتن",old_captain,0)
            readonly_field(old_box,"قيمة الريت بالجنيه",old_rate,1)
            readonly_field(old_box,"تاريخ الريت",old_date,2)
            readonly_field(old_box,"نوع التكليف",old_role,3)
            captain_lookup={r["captain_name"]:int(r["captain_id"]) for r in captains}
            captain_names=list(captain_lookup)
            captain_box=editable_field(new_box,"اسم الكابتن الجديد",new_captain,0,captain_names)
            rate_entry=editable_field(new_box,"قيمة الريت الجديدة بالجنيه",new_rate,1)
            date_entry=editable_field(new_box,"تاريخ الريت الجديد",new_date,2)
            new_role=tk.StringVar()
            readonly_field(new_box,"نوع التكليف (ثابت)",new_role,3)
            ttk.Label(body,text="سيتم تحديث القيد المحاسبي المرتبط نفسه، مع الاحتفاظ بالقيم السابقة في سجل التدقيق. لا يتغير تاريخ الإيراد.",wraplength=850,foreground="#164D70").pack(anchor="e",pady=8)
            def load_assignment(_event=None):
                a=assignment_labels.get(assignment_var.get())
                if not a: return
                old_captain.set(a["captain_name"])
                old_rate.set(f"{float(a['rate']):.2f}")
                effective_date=a.get("rate_date") or (operation["revenue_date"] if operation else "")
                old_date.set(display_user_date(effective_date))
                old_role.set("لنش" if a.get("assignment_role")=="LANCH" else "كاياك")
                new_captain.set(a["captain_name"])
                new_rate.set(f"{float(a['rate']):.2f}")
                new_date.set(display_user_date(effective_date))
                new_role.set(old_role.get())
            self.attach_captain_name_picker(captain_box,captain_names)
            assignment_box.bind("<<ComboboxSelected>>",load_assignment)
            load_assignment()
            footer=ttk.Frame(body); footer.pack(fill="x",pady=(10,0))
            def save():
                try:
                    a=assignment_labels.get(assignment_var.get())
                    if not a: raise ValueError("اختر سجل ريت صحيحًا.")
                    name=new_captain.get().strip()
                    if name not in captain_lookup: raise ValueError("اختر اسم كابتن موجودًا من القائمة.")
                    amount=float(new_rate.get().strip())
                    if amount<=0: raise ValueError("قيمة الريت يجب أن تكون أكبر من صفر.")
                    new_iso=parse_user_date(new_date.get(),"تاريخ الريت").isoformat()
                    result=db.correct_kayak_captain_rate(a["assignment_id"],captain_lookup[name],amount,
                        new_iso,"",self.user["user_id"],correct_journal=True)
                    win.destroy(); self.refresh_current()
                    messagebox.showinfo("تم التعديل",f"تم تعديل سجل الريت وتحديث القيد رقم {result['journal_id']} مباشرةً.\nالتاريخ الجديد: {display_user_date(result['date'])}.")
                except Exception as exc:
                    messagebox.showerror("تعذر تعديل الريت",str(exc),parent=win)
            ttk.Button(footer,text="حفظ التعديل",command=save).pack(side="right",padx=6)
            ttk.Button(footer,text="إلغاء",command=win.destroy).pack(side="right",padx=6)
        except Exception as exc:
            messagebox.showerror("تعذر فتح تعديل الريت",str(exc))

    def show_kayak_captain_rates(self):
        """Read-only operational rate and actual cash payment report; no wage liabilities."""
        if not self.authorize("wages", "view"):
            return
        win=OarStandardToplevel(self); win.title("كشف أجور الكباتن – كاياك يومي وتجديف شهري"); win.geometry("1240x680")
        top=ttk.Frame(win,padding=10); top.pack(fill="x")
        ttk.Label(top,text="سياسة الصرف: الكاياك يوميًا نقدًا في يوم التشغيل | التجديف دفعة نقدية واحدة في آخر الشهر",
                  foreground="#164D70").pack(side="right",padx=8)
        ttk.Label(top,text="من تاريخ").pack(side="right",padx=4)
        start=ttk.Entry(top,width=14,justify="right")
        start.insert(0,date.today().replace(day=1).strftime("%d-%m-%Y")); start.pack(side="right")
        ttk.Label(top,text="إلى تاريخ").pack(side="right",padx=4)
        end=ttk.Entry(top,width=14,justify="right")
        end.insert(0,date.today().strftime("%d-%m-%Y")); end.pack(side="right")
        notebook=ttk.Notebook(win)
        notebook.pack(fill="both",expand=True,padx=12,pady=8)
        summary_tab=ttk.Frame(notebook); detail_tab=ttk.Frame(notebook)
        notebook.add(summary_tab,text="ملخص الريت التشغيلي والصرف")
        notebook.add(detail_tab,text="سجلات الريت التفصيلية")
        cols=("captain_name","activity","operations","rate_total","paid")
        tree=ttk.Treeview(summary_tab,columns=cols,show="headings")
        labels={"captain_name":"اسم الكابتن","activity":"النشاط","operations":"عدد العمليات","rate_total":"إجمالي الريت التشغيلي",
                "paid":"إجمالي الصرف النقدي"}
        widths={"captain_name":190,"activity":120,"operations":110,"rate_total":160,"paid":160}
        for col in cols:
            tree.heading(col,text=labels[col]); tree.column(col,width=widths[col],anchor="center")
        tree.pack(fill="both",expand=True,padx=8,pady=8)
        detail_cols=("assignment_id","rate_date","captain_name","operation_type","revenue_id","assignment_role","rate","journal_id")
        detail_tree=ttk.Treeview(detail_tab,columns=detail_cols,show="headings")
        detail_labels={"assignment_id":"رقم السجل","rate_date":"تاريخ الريت","captain_name":"اسم الكابتن",
                       "operation_type":"نوع العملية","revenue_id":"رقم الإيراد","assignment_role":"الدور","rate":"قيمة الريت","journal_id":"رقم القيد"}
        detail_widths={"assignment_id":85,"rate_date":110,"captain_name":180,"operation_type":150,"revenue_id":90,"assignment_role":90,"rate":100,"journal_id":90}
        for col in detail_cols:
            detail_tree.heading(col,text=detail_labels[col]); detail_tree.column(col,width=detail_widths[col],anchor="center")
        detail_tree.pack(fill="both",expand=True,padx=8,pady=8)
        detail_actions=ttk.Frame(detail_tab); detail_actions.pack(fill="x",padx=8,pady=(0,8))
        totals=tk.Label(summary_tab,text="",anchor="e",font=("Segoe UI",11,"bold"))
        totals.pack(fill="x",padx=10,pady=6)
        def run():
            try:
                d1=parse_user_date(start.get(),"من تاريخ").isoformat()
                d2=parse_user_date(end.get(),"إلى تاريخ").isoformat()
                if d1>d2: raise ValueError("تاريخ البداية أكبر من النهاية.")
                summary=db.captain_wage_period_summary(d1,d2)
                for item in tree.get_children(): tree.delete(item)
                for item in detail_tree.get_children(): detail_tree.delete(item)
                with self.conn() as c:
                    detail_rows=c.execute("""SELECT k.assignment_id,COALESCE(k.rate_date,r.revenue_date) AS rate_date,
                        cp.captain_name,k.operation_type,k.revenue_id,k.assignment_role,k.rate,
                        COALESCE(k.wage_journal_id,(SELECT je.journal_id FROM captain_payments p
                            JOIN journal_entries je ON je.transaction_type='KAYAK_WAGE_SETTLEMENT'
                                AND je.reference_id=p.payment_id AND je.is_posted=1
                            WHERE p.revenue_id=k.revenue_id AND p.captain_id=k.captain_id
                              AND p.wage_type='KAYAK_DAILY'
                              AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                            ORDER BY p.payment_id DESC LIMIT 1)) AS wage_journal_id
                        FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                        JOIN captains cp ON cp.captain_id=k.captain_id
                        WHERE date(COALESCE(k.rate_date,r.revenue_date)) BETWEEN date(?) AND date(?)
                        ORDER BY date(COALESCE(k.rate_date,r.revenue_date)),k.assignment_id""",(d1,d2)).fetchall()
                for item in detail_rows:
                    role_label="كابتن لنش" if item["assignment_role"]=="LANCH" else "كاياك"
                    detail_tree.insert("","end",values=(item["assignment_id"],display_user_date(item["rate_date"]),
                        item["captain_name"],item["operation_type"],item["revenue_id"],role_label,
                        f"{float(item['rate'] or 0):.2f}",item["wage_journal_id"] or ""))
                total_rate=float(summary["totals"]["accrued_amount"])
                total_paid=float(summary["totals"]["paid_amount"])
                for row in summary["rows"]:
                    rate_total=round(float(row.get("accrued_amount") or 0),2)
                    paid=round(float(row.get("paid_amount") or 0),2)
                    tree.insert("","end",values=(row["captain_name"],row["activity"],row["operations"],
                        f"{rate_total:.2f}",f"{paid:.2f}"))
                tree.insert("","end",values=("الإجمالي","كل الأنشطة","",f"{total_rate:.2f}",f"{total_paid:.2f}"),tags=("report_total",))
                tree.tag_configure("report_total",background="#DCEEF5",font=("Segoe UI",10,"bold"))
                totals.config(text=(
                    f"الكاياك — ريت مسجل: {summary['totals']['kayak_accrued']:.2f} | صرف نقدي مسجل: {summary['totals']['kayak_paid']:.2f} جنيه    "
                    f"التجديف — ريت تشغيلي مسجل: {summary['totals']['rowing_accrued']:.2f} | صرف نقدي مسجل: {summary['totals']['rowing_paid']:.2f} جنيه    "
                    f"الإجمالي — ريتات مسجلة: {total_rate:.2f} | صرف نقدي مسجل: {total_paid:.2f} جنيه"))
            except Exception as exc:
                messagebox.showerror("كشف ريت الكاياك",str(exc),parent=win)
        ttk.Button(top,text="عرض / تحديث الكشف",command=run).pack(side="right",padx=8)
        def move_full_rate_day():
            if not self.authorize("wages","edit"):
                return
            dialog=OarStandardToplevel(win); dialog.title("تصحيح تاريخ ريت الكباتن بالكامل"); dialog.geometry("520x230"); dialog.grab_set()
            box=ttk.Frame(dialog,padding=14); box.pack(fill="both",expand=True)
            ttk.Label(box,text="نقل جميع عمليات ريت الكباتن من تاريخ إلى تاريخ آخر",font=("Segoe UI",11,"bold")).grid(row=0,column=0,columnspan=2,sticky="e",pady=(0,12))
            ttk.Label(box,text="التاريخ المسجل بالخطأ").grid(row=1,column=1,sticky="e",padx=6,pady=3)
            old_entry=ttk.Entry(box,width=18,justify="center"); old_entry.insert(0,"01-11-2026"); old_entry.grid(row=1,column=0,sticky="w",padx=6,pady=3)
            ttk.Label(box,text="التاريخ الصحيح").grid(row=2,column=1,sticky="e",padx=6,pady=3)
            new_entry=ttk.Entry(box,width=18,justify="center"); new_entry.insert(0,"31-10-2026"); new_entry.grid(row=2,column=0,sticky="w",padx=6,pady=3)
            ttk.Label(box,text="سيتم نقل عمليات الريت فقط، مع تحديث تواريخ القيود المرتبطة دون تغيير المبالغ أو إنشاء قيود جديدة.",wraplength=470,foreground="#164D70").grid(row=3,column=0,columnspan=2,sticky="e",pady=10)
            def save_move():
                try:
                    old=parse_user_date(old_entry.get(),"التاريخ المسجل").isoformat()
                    new=parse_user_date(new_entry.get(),"التاريخ الصحيح").isoformat()
                    if not messagebox.askyesno("تأكيد تصحيح التاريخ",f"سيتم نقل كل عمليات ريت الكباتن من {display_user_date(old)} إلى {display_user_date(new)}. هل تريد المتابعة؟",parent=dialog):
                        return
                    result=db.shift_kayak_captain_rate_day(old,new,self.user["user_id"])
                    dialog.destroy(); run()
                    messagebox.showinfo("تم تصحيح التاريخ",f"عدد العمليات: {result['operations']}\nعدد سجلات الكباتن: {result['assignments']}\nالقيود التي تم تحديث تواريخها: {result['journals_updated']}",parent=win)
                except Exception as exc:
                    messagebox.showerror("تعذر تصحيح التاريخ",str(exc),parent=dialog)
            ttk.Button(box,text="تنفيذ التصحيح",command=save_move).grid(row=4,column=0,pady=8,sticky="w")
            ttk.Button(box,text="إلغاء",command=dialog.destroy).grid(row=4,column=1,pady=8,sticky="e")
        def edit_detail_rate():
            selected=detail_tree.selection()
            if not selected:
                messagebox.showwarning("تعديل ريت الكباتن","اختر سجل ريت من الجدول التفصيلي أولاً.",parent=win); return
            values=detail_tree.item(selected[0],"values")
            try: revenue_id=int(values[4])
            except (TypeError,ValueError):
                messagebox.showerror("تعديل ريت الكباتن","رقم العملية المرتبطة غير صحيح.",parent=win); return
            # Reuse the validated editor for the selected operation; it allows choosing
            # the exact captain assignment and updates the linked journal in place.
            previous_tree=getattr(self,"current_workspace_tree",None)
            previous_columns=getattr(self,"current_workspace_columns",None)
            self.current_workspace_tree=detail_tree
            self.current_workspace_columns=list(detail_cols)
            try:
                self.edit_selected_kayak_captain_rates()
            finally:
                self.current_workspace_tree=previous_tree
                self.current_workspace_columns=previous_columns
            run()
        ttk.Button(detail_actions,text="تعديل السجل المحدد",command=edit_detail_rate).pack(side="right",padx=4)
        def delete_detail_operation():
            selected=detail_tree.selection()
            if not selected:
                messagebox.showwarning("حذف عملية الكاياك","اختر سجل ريت من الجدول التفصيلي أولاً.",parent=win); return
            values=detail_tree.item(selected[0],"values")
            try: revenue_id=int(values[4])
            except (TypeError,ValueError):
                messagebox.showerror("حذف عملية الكاياك","رقم الإيراد المرتبط غير صحيح.",parent=win); return
            previous_tree=getattr(self,"current_workspace_tree",None)
            previous_columns=getattr(self,"current_workspace_columns",None)
            self.current_workspace_tree=detail_tree
            self.current_workspace_columns=list(detail_cols)
            try:
                # The selected rate identifies the whole kayak operation. The shared
                # revenue deletion workflow removes all captains' accruals and safely
                # reverses any linked cash payout before removing the revenue.
                self.delete_selected_record("REVENUE")
            finally:
                self.current_workspace_tree=previous_tree
                self.current_workspace_columns=previous_columns
            run()
        ttk.Button(detail_actions,text="حذف عملية الكاياك المحددة بالكامل",command=delete_detail_operation).pack(side="right",padx=4)
        ttk.Button(top,text="تصحيح تاريخ يوم كامل",command=move_full_rate_day).pack(side="right",padx=4)
        ttk.Button(detail_actions,text="تصدير تفاصيل Excel",command=lambda:self.export_treeview_xlsx(detail_tree,"سجلات ريت الكباتن التفصيلية")).pack(side="right",padx=4)
        ttk.Button(detail_actions,text="طباعة / PDF التفاصيل",command=lambda:self.print_treeview(detail_tree,"سجلات ريت الكباتن التفصيلية")).pack(side="right",padx=4)
        ttk.Button(top,text="تصدير ملخص Excel",command=lambda:self.export_treeview_xlsx(tree,"كشف ريت الكباتن – كاياك وتجديف")).pack(side="right",padx=4)
        ttk.Button(top,text="طباعة / PDF الملخص",command=lambda:self.print_treeview(tree,"كشف ريت الكباتن – كاياك وتجديف")).pack(side="right",padx=4)
        run()

    def show_rowing_monthly_report(self):
        win=OarStandardToplevel(self); win.title("كشف الريت التشغيلي والصرف النقدي للتجديف"); win.geometry("850x500")
        top=ttk.Frame(win,padding=10); top.pack(fill="x")
        ttk.Label(top,text="من تاريخ").pack(side="right",padx=4)
        start=ttk.Entry(top,width=14,justify="right"); start.insert(0,date.today().replace(day=1).strftime("%d-%m-%Y")); start.pack(side="right")
        ttk.Label(top,text="إلى تاريخ").pack(side="right",padx=4)
        end=ttk.Entry(top,width=14,justify="right"); end.insert(0,date.today().strftime("%d-%m-%Y")); end.pack(side="right")
        cols=("captain_name","sessions","participants","duration_minutes","accrued_amount","paid_amount","remaining_amount","payment_status")
        table_wrap=ttk.Frame(win,padding=(10,4)); table_wrap.pack(fill="both",expand=True)
        tree=ttk.Treeview(table_wrap,columns=cols,show="headings")
        for col,label in zip(cols,["الكابتن","عدد الريتات","عدد الأفراد","إجمالي الدقائق","ريت الشهر المسجل","المصروف نقدًا","المتبقي للصرف*","الحالة"]): tree.heading(col,text=label); tree.column(col,width=125,anchor="center",stretch=True)
        tv=ttk.Scrollbar(table_wrap,orient="vertical",command=tree.yview); th=ttk.Scrollbar(table_wrap,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=tv.set,xscrollcommand=th.set)
        tree.grid(row=0,column=0,sticky="nsew"); tv.grid(row=0,column=1,sticky="ns"); th.grid(row=1,column=0,sticky="ew")
        table_wrap.rowconfigure(0,weight=1); table_wrap.columnconfigure(0,weight=1)
        def run():
            try:
                d1=parse_user_date(start.get(),"من تاريخ"); d2=parse_user_date(end.get(),"إلى تاريخ")
                if d1>d2: raise ValueError("تاريخ البداية أكبر من النهاية.")
                for item in tree.get_children(): tree.delete(item)
                for row in db.rowing_monthly_report(d1.isoformat(),d2.isoformat()): tree.insert("","end",values=tuple(row.get(k,"") for k in cols))
            except Exception as exc: messagebox.showerror("خطأ",str(exc))
        ttk.Button(top,text="عرض الكشف",command=run).pack(side="right",padx=8)
        ttk.Label(win,text="* المتبقي للصرف مؤشر متابعة تشغيلية للريت حتى تسجيل دفعة نهاية الشهر، وليس مديونية محاسبية ولا يُرحّل إلى حساب 205.",foreground="#164D70").pack(fill="x",padx=12,pady=(0,4))
        actions=ttk.Frame(win,padding=(10,4,10,10)); actions.pack(side="bottom",fill="x")
        ttk.Button(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"كشف ريتات التجديف الشهري")).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"كشف ريتات التجديف الشهري")).pack(side="right",padx=4)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        win.bind("<F5>",lambda _e:run())
        run()

    def show_monthly_activity_registry(self, activity_code):
        """Monthly operational register; separates activity, wage accrual and actual payments."""
        if not self.authorize("reports", "view"):
            return
        code=str(activity_code or "").upper()
        if code not in {"KAYAKING","ROWING"}:
            return messagebox.showerror("تقرير التسجيلات","النشاط المحدد غير معروف.")
        report_title="الكاياك المسجل خلال الشهر" if code=="KAYAKING" else "التجديف المسجل خلال الشهر"
        today=date.today()
        initial_start=getattr(self,"_monthly_register_start",None)
        initial_end=getattr(self,"_monthly_register_end",None)
        win=OarStandardToplevel(self)
        win.title(report_title)
        win.geometry("1240x720")
        win.minsize(1050,600)
        win.configure(bg="#DDF3FA")
        top=ttk.Frame(win,padding=10); top.pack(fill="x")
        ttk.Label(top,text="من تاريخ").pack(side="right",padx=4)
        start=ttk.Entry(top,width=14,justify="right")
        start.insert(0,initial_start or today.replace(day=1).strftime("%d-%m-%Y")); start.pack(side="right",padx=3)
        ttk.Label(top,text="إلى تاريخ").pack(side="right",padx=4)
        end=ttk.Entry(top,width=14,justify="right")
        end.insert(0,initial_end or today.strftime("%d-%m-%Y")); end.pack(side="right",padx=3)
        ttk.Label(top,text="الفترة حسب").pack(side="right",padx=(10,3))
        basis_var=tk.StringVar(value="تاريخ التسجيل")
        basis_combo=ttk.Combobox(top,textvariable=basis_var,state="readonly",width=15,justify="right",
                                  values=("تاريخ التسجيل","تاريخ العملية"))
        basis_combo.pack(side="right",padx=3)
        ttk.Label(top,text="العرض").pack(side="right",padx=(10,3))
        limit=ttk.Combobox(top,state="readonly",width=14,justify="right",values=("كل العمليات","آخر 10 عمليات"))
        limit.set("كل العمليات"); limit.pack(side="right",padx=3)
        ttk.Label(top,text="بحث").pack(side="right",padx=4)
        search=ttk.Entry(top,width=22,justify="right"); search.pack(side="right",padx=3)

        summary=ttk.Frame(win,padding=(10,0,10,8)); summary.pack(fill="x")
        summary_vars={key:tk.StringVar(value="—") for key in
            ("revenue","wages","paid","last_revenue","last_wage","last_paid","count")}
        summary_specs=[("revenue","إجمالي الإيرادات / الاشتراكات"),("wages","ريتات الكباتن التشغيلية المسجلة"),
                       ("paid","مدفوعات الكباتن الفعلية"),("last_revenue","آخر إيراد / اشتراك مسجل"),
                       ("last_wage","آخر ريت تشغيلي مسجل"),("last_paid","آخر صرف كابتن"),("count","عدد الحركات")]
        for idx,(key,label) in enumerate(summary_specs):
            card=ttk.LabelFrame(summary,text=label,padding=(7,5))
            card.grid(row=idx//4,column=idx%4,sticky="nsew",padx=3,pady=3)
            ttk.Label(card,textvariable=summary_vars[key],font=("Segoe UI",9,"bold"),foreground=COLORS["blue"]).pack(anchor="e")
        for col in range(4): summary.columnconfigure(col,weight=1,uniform="activity_report_cards")

        table_wrap=ttk.Frame(win,padding=(10,2,10,2)); table_wrap.pack(fill="both",expand=True)
        cols=("record_type","operation_date","recorded_at","reference","description","person","amount")
        tree=ttk.Treeview(table_wrap,columns=cols,show="headings",height=18)
        headers={"record_type":"نوع الحركة","operation_date":"تاريخ العملية","recorded_at":"تاريخ ووقت التسجيل",
                 "reference":"رقم الحركة","description":"البيان / التفاصيل","person":"الكابتن / العميل","amount":"قيمة الحركة"}
        widths={"record_type":185,"operation_date":105,"recorded_at":145,"reference":105,
                "description":330,"person":160,"amount":105}
        for col in cols:
            tree.heading(col,text=headers[col])
            tree.column(col,width=widths[col],anchor="center" if col in ("operation_date","recorded_at","reference","amount") else "e",
                        stretch=col in ("description","person"))
        tree.tag_configure("revenue",background="#E8F4E8",foreground="#172D1A")
        tree.tag_configure("wage",background="#FFF4DD",foreground="#4B3410")
        tree.tag_configure("paid",background="#E7F0FA",foreground="#17324D")
        yscroll=ttk.Scrollbar(table_wrap,orient="vertical",command=tree.yview)
        xscroll=ttk.Scrollbar(table_wrap,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set)
        tree.grid(row=0,column=0,sticky="nsew"); yscroll.grid(row=0,column=1,sticky="ns"); xscroll.grid(row=1,column=0,sticky="ew")
        table_wrap.rowconfigure(0,weight=1); table_wrap.columnconfigure(0,weight=1)

        state={"rows":[], "by_iid":{}}
        def stamp(value):
            if not value: return "-"
            raw=str(value)
            try:
                parsed=datetime.fromisoformat(raw)
                return format_datetime_display(raw)
            except ValueError:
                return display_user_date(raw)
        def refresh():
            try:
                d1=parse_user_date(start.get(),"من تاريخ").isoformat()
                d2=parse_user_date(end.get(),"إلى تاريخ").isoformat()
                if d1>d2: raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
                date_basis="recorded" if basis_var.get()=="تاريخ التسجيل" else "operation"
                data=db.monthly_activity_registry(code,d1,d2,date_basis=date_basis)
                rows=[]
                total_revenue=0.0
                total_accrued=0.0
                total_paid=0.0
                # Operations contain income only; do not add captain wage values here.
                for row in data["operations"]:
                    amount=float(row.get("amount") or 0)
                    total_revenue+=amount
                    rows.append({"record_type":"إيراد كاياك" if code=="KAYAKING" else "إيراد نشاط تجديف",
                        "operation_date":row.get("operation_date"),"recorded_at":row.get("recorded_at"),
                        "reference":f"REV-{row.get('revenue_id')}","description":row.get("description") or "إيراد نشاط",
                        "person":row.get("customer_name") or "-","amount":amount})
                for row in data["sessions"]:
                    rows.append({"record_type":"سيشن تجديف","operation_date":row.get("operation_date"),
                        "recorded_at":row.get("recorded_at"),"reference":f"ROW-{row.get('rowing_session_id')}",
                        "description":f"{row.get('start_time')}–{row.get('end_time')} | {row.get('boat_name')} | {row.get('participant_count')} متدربين",
                        "person":row.get("captain_name") or "-","amount":0.0})
                for row in data["subscriptions"]:
                    amount=float(row.get("amount") or 0)
                    total_revenue+=amount
                    rows.append({"record_type":"بيع اشتراك تجديف","operation_date":row.get("operation_date"),
                        "recorded_at":row.get("recorded_at"),"reference":f"SUB-{row.get('sale_id')}",
                        "description":row.get("plan_name") or "اشتراك","person":row.get("customer_name") or "-","amount":amount})
                for row in data["accruals"]:
                    total_accrued+=float(row["rate"] or 0)
                    ref=f"KAYAK-WAGE-{row.get('assignment_id')}" if code=="KAYAKING" else f"ROW-WAGE-{row.get('rowing_session_id')}"
                    detail=(f"{'كابتن لنش' if row.get('assignment_role')=='LANCH' else 'كابتن كاياك'} | {row.get('operation_type')} | {row.get('participants')} أفراد | مجموعة {row.get('group_number')}"
                            if code=="KAYAKING" else f"ريت السيشن | {row.get('boat_name')} | {row.get('participant_count')} متدربين")
                    rows.append({"record_type":"استحقاق أجر كابتن","operation_date":row.get("operation_date"),
                        "recorded_at":row.get("recorded_at"),"reference":ref,"description":detail,
                        "person":row.get("captain_name") or "-","amount":float(row["rate"] or 0)})
                for row in data["payments"]:
                    total_paid+=float(row["amount"] or 0)
                    rows.append({"record_type":"صرف أجر كابتن","operation_date":row.get("operation_date"),
                        "recorded_at":row.get("recorded_at"),"reference":f"PAY-{row.get('payment_id')}",
                        "description":row.get("notes") or row.get("wage_type") or "صرف أجر","person":row.get("captain_name") or "-",
                        "amount":float(row["amount"] or 0)})
                rows.sort(key=lambda r:(str(r.get("recorded_at") or ""),str(r.get("reference") or "")),reverse=True)
                state["rows"]=rows
                state["by_iid"]={}
                summary_vars["revenue"].set(f"{total_revenue:,.2f} ج.م")
                summary_vars["wages"].set(f"{total_accrued:,.2f} ج.م")
                summary_vars["paid"].set(f"{total_paid:,.2f} ج.م")
                summary_vars["last_revenue"].set(stamp(data["latest_revenue"].get("recorded_at")) if data.get("latest_revenue") else "لا يوجد")
                latest_accrual=max(data["accruals"],key=lambda x:str(x.get("recorded_at") or ""),default=None)
                latest_payment=max(data["payments"],key=lambda x:str(x.get("recorded_at") or ""),default=None)
                summary_vars["last_wage"].set(stamp(latest_accrual.get("recorded_at")) if latest_accrual else "لا يوجد")
                summary_vars["last_paid"].set(stamp(latest_payment.get("recorded_at")) if latest_payment else "لا يوجد")
                summary_vars["count"].set(str(len(rows)))
                apply_filter()
            except Exception as exc:
                messagebox.showerror("تقرير التسجيلات الشهرية",str(exc),parent=win)
        def apply_filter(_event=None):
            for item in tree.get_children(""): tree.delete(item)
            visible=state["rows"]
            term=search.get().strip().casefold()
            if term:
                visible=[r for r in visible if any(term in str(r.get(k," ")).casefold()
                    for k in ("record_type","operation_date","recorded_at","reference","description","person","amount"))]
            if limit.get()=="آخر 10 عمليات": visible=visible[:10]
            for row in visible:
                kind=row["record_type"]
                tag="paid" if kind.startswith("صرف أجر") else "wage" if "أجر" in kind else "revenue"
                iid=f"{row['reference']}"
                tree.insert("","end",iid=iid,values=(kind,display_user_date(row["operation_date"]),stamp(row["recorded_at"]),
                    row["reference"],row["description"],row["person"],f"{row['amount']:,.2f}"),tags=(tag,))
                state["by_iid"][iid]=row
        search.bind("<KeyRelease>",apply_filter)
        limit.bind("<<ComboboxSelected>>",apply_filter)
        basis_combo.bind("<<ComboboxSelected>>",lambda _e:refresh())
        actions=ttk.Frame(win,padding=8); actions.pack(fill="x")
        def delete_selected_activity():
            selected=tree.selection()
            if not selected:
                messagebox.showwarning("حذف الحركة","حدد حركة واحدة من التقرير أولاً.",parent=win); return
            row=state["by_iid"].get(selected[0],{})
            ref=str(row.get("reference") or "")
            if not ref.startswith("SUB-"):
                messagebox.showwarning("حذف الحركة","الحذف المباشر من هذه الشاشة متاح حاليًا لبيع اشتراك التجديف فقط. بقية أنواع الحركات تحتاج مسارها المحاسبي المختص.",parent=win); return
            if not self.require_admin_correction() or not self.authorize("subscriptions","edit"):
                return
            try: sale_id=int(ref.split("-",1)[1])
            except Exception:
                messagebox.showerror("حذف الحركة","تعذر قراءة رقم الاشتراك المحدد.",parent=win); return
            if not messagebox.askyesno("تأكيد حذف اشتراك التجديف",
                    f"سيتم حذف الاشتراك SUB-{sale_id} للعميل {row.get('person','')} بقيمة {float(row.get('amount') or 0):,.2f} جنيه، مع الحضور والقيد المرتبط، بعد إنشاء نسخة احتياطية. هل تريد المتابعة؟",parent=win):
                return
            try:
                result=db.delete_subscription_sale(sale_id,self.user["user_id"])
                messagebox.showinfo("تم الحذف",f"تم حذف الاشتراك والحركات التابعة.\nالقيود المحذوفة: {result['journal_count']}\nسجلات الحضور المحذوفة: {result['attendance_count']}\nالنسخة الاحتياطية: {result['backup_path']}",parent=win)
                refresh()
            except Exception as exc:
                messagebox.showerror("تعذر الحذف",str(exc),parent=win)
        ttk.Button(actions,text="حذف الاشتراك المحدد",command=delete_selected_activity).pack(side="right",padx=4)
        ttk.Button(actions,text="عرض / تحديث",command=refresh).pack(side="right",padx=4)
        ttk.Button(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,report_title)).pack(side="right",padx=4)
        ttk.Button(actions,text="معاينة",command=lambda:self.preview_treeview(tree,report_title)).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF",command=lambda:self.print_treeview(tree,report_title)).pack(side="right",padx=4)
        ttk.Label(actions,text="الأخضر: إيراد / اشتراك | الأصفر: استحقاق كابتن | الأزرق: صرف فعلي",
                  font=("Segoe UI",9)).pack(side="left",padx=5)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def add_boat(self):
        if not self.can_write():return
        fields=[("code","كود المركب","text",None,""),("name","اسم المركب","text",None,""),
                ("type","النوع","combo",["KAYAK","ROWING","LANCH","SUP","OTHER"],"KAYAK"),
                ("capacity","سعة الأفراد","text",None,"1"),("status","الحالة","combo",["AVAILABLE","MAINTENANCE","OUT_OF_SERVICE"],"AVAILABLE"),
                ("notes","ملاحظات","memo",None,"")]
        def handler(v):
            db.add_boat({"boat_code":v["code"],"boat_name":v["name"],"boat_type":v["type"],
                "participant_capacity":v["capacity"],"status":v["status"],"notes":v["notes"]})
        self.dialog("إضافة مركب",fields,handler)

    def manage_revenue_items(self):
        if not self.authorize("settings","view"): return
        win=OarStandardToplevel(self); win.title("مدير بنود الإيرادات"); win.geometry("820x520")
        wrap=ttk.Frame(win,padding=12); wrap.pack(fill="both",expand=True)
        ttk.Label(wrap,text="إدارة بنود الإيرادات وربطها بالنشاط والحساب المحاسبي",font=("Segoe UI",13,"bold")).pack(anchor="e",pady=(0,8))
        cols=("revenue_item_id","item_name","activity_name","revenue_account_code","is_active")
        tree=ttk.Treeview(wrap,columns=cols,show="headings",height=15)
        for col,label,width in ((cols[0],"رقم",65),(cols[1],"بند الإيراد",230),(cols[2],"النشاط",180),(cols[3],"حساب الإيراد",130),(cols[4],"نشط",75)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True)
        def refresh():
            tree.delete(*tree.get_children())
            with self.conn() as c:
                rows=c.execute("SELECT ri.revenue_item_id,ri.item_name,a.activity_name,ri.revenue_account_code,ri.is_active FROM revenue_items ri JOIN activities a USING(activity_id) ORDER BY ri.item_name").fetchall()
            for row in rows: tree.insert("","end",values=tuple(row))
        def add_item():
            if not self.authorize("settings","create"): return
            with self.conn() as c:
                activities=c.execute("SELECT activity_id,activity_name,revenue_account_code FROM activities WHERE is_active=1 AND revenue_account_code IS NOT NULL ORDER BY activity_name").fetchall()
                accounts=c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 AND account_type='REVENUE' ORDER BY account_code").fetchall()
            if not activities or not accounts:
                messagebox.showwarning("بنود الإيرادات","يجب تفعيل نشاط وحساب إيراد أولاً.",parent=win); return
            amap={r["activity_name"]:dict(r) for r in activities}; cmap={account_display_label(r["account_code"], r["account_name"]):r["account_code"] for r in accounts}
            fields=[("name","اسم بند الإيراد","text",None,""),("activity","النشاط","combo",list(amap),next(iter(amap))),("account","الحساب المحاسبي","combo",list(cmap),next(iter(cmap)))]
            def save(v):
                db.add_revenue_item(v["name"],amap[v["activity"]]["activity_id"],cmap[v["account"]],self.user["user_id"])
                refresh()
            self.dialog("إضافة بند إيراد",fields,save)
        def rename_item():
            if not self.authorize("settings","edit"): return
            sel=tree.selection()
            if not sel: messagebox.showwarning("مدير الإيرادات","حدد بنداً أولاً.",parent=win); return
            vals=tree.item(sel[0],"values"); item_id=int(vals[0])
            fields=[("name","اسم بند الإيراد الجديد","text",None,str(vals[1]))]
            def save(v): db.rename_revenue_item(item_id,v["name"],self.user["user_id"]); refresh()
            self.dialog("تعديل بند الإيراد",fields,save)
        def toggle():
            if not self.authorize("settings","edit"): return
            sel=tree.selection()
            if not sel: messagebox.showwarning("مدير الإيرادات","حدد بنداً أولاً.",parent=win); return
            vals=tree.item(sel[0],"values"); item_id=int(vals[0]); active=str(vals[4]) in ("1","True","نشط")
            db.set_revenue_item_active(item_id,not active,self.user["user_id"]); refresh()
        bar=ttk.Frame(wrap); bar.pack(fill="x",pady=8)
        ttk.Button(bar,text="إضافة بند جديد",command=add_item).pack(side="right",padx=4)
        ttk.Button(bar,text="تعديل اسم المحدد",command=rename_item).pack(side="right",padx=4)
        ttk.Button(bar,text="تفعيل / إيقاف المحدد",command=toggle).pack(side="right",padx=4)
        ttk.Button(bar,text="تحديث",command=refresh).pack(side="right",padx=4)
        ttk.Button(bar,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def _add_revenue_legacy(self):
        if not self.can_write(): return
        with self.conn() as c: acts=c.execute("SELECT * FROM activities WHERE is_active=1 AND revenue_account_code IS NOT NULL ORDER BY activity_name").fetchall()
        amap={r["activity_name"]:dict(r) for r in acts}
        with self.conn() as c:
            reservations=c.execute("SELECT reservation_id FROM reservations WHERE status IN ('CONFIRMED','OPERATING') ORDER BY reservation_id DESC").fetchall()
            revenue_items=c.execute("SELECT ri.*,a.activity_name FROM revenue_items ri JOIN activities a USING(activity_id) WHERE ri.is_active=1 ORDER BY ri.item_name").fetchall()
        item_map={r["item_name"]:dict(r) for r in revenue_items}
        rids=[""]+[str(r["reservation_id"]) for r in reservations]
        fields=[("date","تاريخ الإيراد","text",None,self.last_operation_date),("activity","النشاط","combo",list(amap),None),
                ("revenue_item","بند الإيراد (اختياري)","combo",[""]+list(item_map),""),
                ("reservation","رقم الحجز (اختياري)","combo",rids,""),("description","البيان","text",None,""),("customer","العميل","text",None,""),("total","إجمالي الإيراد قبل الخصم","text",None,""),("discount","الخصم المسموح به (مبلغ)","text",None,"0"),("net_display","صافي الإيراد بعد الخصم","text",None,""),
                ("cash","نقدي - من صافي الإيراد","text",None,"0"),("bank","بنك - من صافي الإيراد","text",None,"0"),("vodafone","فودافون كاش - من صافي الإيراد","text",None,"0"),("waffarha","وفرها – المبلغ الإجمالي","text",None,"0"),
                ("waffarha_commission_display","عمولة وفرها 10% (تلقائي)","text",None,"0.00"),("waffarha_net_display","صافي مستحق وفرها (90%)","text",None,"0.00")]
        def handler(v):
            a=amap[v["activity"]]
            selected_item=item_map.get(v.get("revenue_item")) if v.get("revenue_item") else None
            if selected_item and int(selected_item["activity_id"]) != int(a["activity_id"]):
                raise ValueError("بند الإيراد المختار لا يتبع النشاط المحدد.")
            description=v["description"] or (selected_item["item_name"] if selected_item else "")
            revenue_account=selected_item["revenue_account_code"] if selected_item else a["revenue_account_code"]
            db.add_revenue({"revenue_date":v["date"],"activity_id":a["activity_id"],"description":description,"customer_name":v["customer"],
                "total_amount":v["total"],"discount_amount":v["discount"],"cash_amount":v["cash"],"bank_amount":v["bank"],"vodafone_amount":v["vodafone"],
                "waffarha_amount":v["waffarha"],"revenue_account_code":revenue_account,
                "reservation_id":int(v["reservation"]) if v["reservation"] else None},self.user["user_id"])
        dlg=self.dialog("تسجيل إيراد",fields,handler)
        net_widget,net_kind=dlg.widgets["net_display"]
        net_widget.configure(state="readonly")
        def update_revenue_net(_event=None):
            try: gross=float(dlg.widgets["total"][0].get() or 0); disc=float(dlg.widgets["discount"][0].get() or 0)
            except ValueError: gross=disc=0.0
            net=max(0.0,gross-disc)
            net_widget.configure(state="normal"); net_widget.delete(0,"end"); net_widget.insert(0,f"{net:.2f}"); net_widget.configure(state="readonly")
        dlg.widgets["total"][0].bind("<KeyRelease>",update_revenue_net)
        dlg.widgets["discount"][0].bind("<KeyRelease>",update_revenue_net)
        update_revenue_net()
        # Live commission preview appears as soon as an amount is entered in the Waffarha field.
        commission_widget,commission_kind=dlg.widgets["waffarha_commission_display"]
        net_widget,net_kind=dlg.widgets["waffarha_net_display"]
        for widget in (commission_widget,net_widget): widget.configure(state="readonly")
        def update_waffarha_preview(_event=None):
            try: gross=round(float(dlg.widgets["waffarha"][0].get() or 0),2)
            except ValueError: gross=0.0
            commission=round(gross*0.10,2); net=round(gross-commission,2)
            for widget,value in ((commission_widget,commission),(net_widget,net)):
                widget.configure(state="normal"); widget.delete(0,"end"); widget.insert(0,f"{value:.2f}"); widget.configure(state="readonly")
        dlg.widgets["waffarha"][0].bind("<KeyRelease>",update_waffarha_preview)
        update_waffarha_preview()

    def add_subscription(self):
        if not self.can_write(): return
        with self.conn() as c:
            plans=c.execute("SELECT * FROM subscription_plans WHERE is_active=1 ORDER BY plan_name COLLATE NOCASE").fetchall()
            customers=c.execute("""SELECT cu.customer_id,cu.customer_name
                FROM customers cu JOIN customer_segments cs ON cs.customer_id=cu.customer_id
                WHERE COALESCE(cu.is_active,1)=1 AND cs.segment_code='ROWING'
                GROUP BY cu.customer_id,cu.customer_name ORDER BY cu.customer_name COLLATE NOCASE""").fetchall()
        # Display clean, human-readable plan names only; keep database IDs internal.
        pmap={}
        for p in plans:
            count=int(p["sessions_count"] or 0)
            label=("سيشن" if count==1 else f"باقة {count} جلسات")
            display=f"{p['plan_name']} — {label}"
            pmap[display]=dict(p)
        cmap={str(r["customer_name"]):dict(r) for r in customers}
        if not pmap or not cmap: return messagebox.showwarning("الاشتراكات","أضف خطة اشتراك وملف متدرب أولاً.")
        fields=[("date","تاريخ البيع","text",None,self.last_operation_date),
                ("plan","اختيار السيشن / الباقة","combo_editable",list(pmap),next(iter(pmap))),
                ("customer","اسم العميل","combo_editable",list(cmap),next(iter(cmap))),
                ("amount","المبلغ","text",None,""),
                ("method","طريقة الدفع","combo",["Cash","Bank"],"Cash")]
        def handler(v):
            plan_key=v["plan"].strip(); customer_key=v["customer"].strip()
            if plan_key not in pmap: raise ValueError("اختر سيشنًا أو باقة صحيحة من القائمة.")
            if customer_key not in cmap: raise ValueError("اختر اسم المتدرب من القائمة.")
            p=pmap[plan_key]; customer=cmap[customer_key]
            sale_date=parse_user_date(v["date"], "تاريخ البيع")
            amount=float(v["amount"] or p["price"])
            if amount<=0: raise ValueError("قيمة الاشتراك يجب أن تكون أكبر من صفر.")
            db.add_subscription({"sale_date":sale_date.isoformat(),"plan_id":p["plan_id"],"customer_name":customer["customer_name"],"customer_id":customer["customer_id"],"amount":amount,
                "payment_method":v["method"],"expiry_date":(sale_date+timedelta(days=p["validity_days"])).isoformat()},self.user["user_id"])
        dlg=self.dialog("بيع اشتراك",fields,handler,width=1120)
        plan_widget=dlg.widgets["plan"][0]; customer_widget=dlg.widgets["customer"][0]; amount_widget=dlg.widgets["amount"][0]
        self.attach_prefix_search(plan_widget,list(pmap)); self.attach_prefix_search(customer_widget,list(cmap))
        def set_plan_amount(_event=None):
            selected=plan_widget.get().strip()
            plan=pmap.get(selected)
            if plan is None:
                # If the user typed a prefix, only use an exact selected list item.
                return
            amount_widget.delete(0,"end"); amount_widget.insert(0,f"{float(plan['price']):.2f}")
        plan_widget.bind("<<ComboboxSelected>>",set_plan_amount,add="+")
        set_plan_amount()

    def _payment_account_options(self):
        with self.conn() as c:
            rows=c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='ASSET' AND is_active=1 AND account_code IN ('101','102','103','104') ORDER BY account_code").fetchall()
        return {account_display_label(r["account_code"], r["account_name"]):r["account_code"] for r in rows}

    def add_staff_advance(self):
        if not self.can_write(): return
        accounts=self._payment_account_options()
        if not accounts: return messagebox.showwarning("السلف","لا توجد حسابات خزينة أو بنوك نشطة.")
        staff=db.list_staff_members(active_only=True)
        staff_map={f"{x['full_name']} | رقم {x['staff_id']}":x for x in staff}
        fields=[("date","تاريخ السلفة","text",None,date.today().isoformat()),
                ("staff","العامل / الموظف (اختياري للعمالة غير المسجلة)","combo",list(staff_map),next(iter(staff_map),"")),
                ("type","فئة المستفيد","combo",["موظف","عامل","فني","عمالة مؤقتة","أخرى"],"عامل"),
                ("name","اسم المستفيد","text",None,""),("amount","قيمة السلفة","text",None,""),
                ("account","حساب الصرف","combo",list(accounts),next(iter(accounts))),("notes","سبب السلفة / ملاحظات","memo",None,"")]
        def handler(v):
            selected=staff_map.get(v["staff"])
            name=(selected["full_name"] if selected else v["name"].strip())
            if not name: raise ValueError("اختر العامل أو أدخل اسم المستفيد.")
            db.add_staff_advance({"advance_date":parse_user_date(v["date"]).isoformat(),"beneficiary_type":v["type"],"beneficiary_name":name,
                "staff_id":selected["staff_id"] if selected else None,"amount":v["amount"],"payment_account_code":accounts[v["account"]],"notes":v["notes"]},self.user["user_id"])
        self.dialog("تسجيل سلفة عامل / موظف",fields,handler)

    def show_staff_settlement_center(self):
        if not self.authorize("staff", "read") and not self.can_write(): return
        win=OarStandardToplevel(self); win.title("السلف ومخالصات نهاية الخدمة"); win.geometry("1180x650"); win.configure(bg="#EAF5FB")
        top=tk.Frame(win,bg="#EAF5FB"); top.pack(fill="x",padx=10,pady=8)
        cols=("no","date","staff","reason","benefits","deductions","advance","net","paid","remaining","approval","status")
        tree=ttk.Treeview(win,columns=cols,show="headings",height=18)
        heads=["رقم المخالصة","التاريخ","العامل / الموظف","السبب","المستحقات","الخصومات","تسوية السلف","الصافي","المدفوع","المتبقي","حالة الاعتماد","حالة الصرف"]
        for col,label in zip(cols,heads): tree.heading(col,text=label); tree.column(col,width=105,anchor="e")
        tree.pack(fill="both",expand=True,padx=10,pady=6)
        rows=[]
        def refresh():
            nonlocal rows
            rows=db.list_staff_final_settlements()
            tree.delete(*tree.get_children())
            for r in rows:
                tree.insert("","end",iid=str(r["settlement_id"]),values=(r["settlement_no"],display_user_date(r["settlement_date"]),r["full_name"],r["reason"],f"{r['benefits_amount']:,.2f}",f"{r['deductions_amount']:,.2f}",f"{r['advance_offset']:,.2f}",f"{r['net_amount']:,.2f}",f"{r['paid_amount']:,.2f}",f"{r['net_amount']-r['paid_amount']:,.2f}",r.get("approval_status","بانتظار الاعتماد"),r["status"]))
        def create_settlement():
            if not self.can_write(): return
            staff=db.list_staff_members(active_only=False)
            smap={f"{x['full_name']} | رقم {x['staff_id']}":x for x in staff}
            if not smap: return messagebox.showwarning("المخالصة","لا يوجد عاملون مسجلون.",parent=win)
            fields=[("staff","العامل / الموظف","combo",list(smap),next(iter(smap))),
                    ("date","تاريخ المخالصة","text",None,date.today().isoformat()),
                    ("reason","سبب المخالصة","combo",["انتهاء خدمة","استقالة","إنهاء تعاقد","تقاعد","أخرى"],"انتهاء خدمة"),
                    ("benefits","إجمالي المستحقات","text",None,"0"),("deductions","خصومات أخرى","text",None,"0"),("offset","خصم السلف المفتوحة","text",None,"0")]
            def save(v):
                person=smap[v["staff"]]
                balance=db.get_staff_advance_balance(person["staff_id"])
                try: requested=float(v["offset"] or 0)
                except ValueError: raise ValueError("قيمة تسوية السلف غير صحيحة.")
                if requested>balance["remaining"]+0.009: raise ValueError(f"رصيد السلف المفتوح {balance['remaining']:.2f} جنيه فقط.")
                sid=db.create_staff_final_settlement({"staff_id":person["staff_id"],"settlement_date":parse_user_date(v["date"]).isoformat(),"reason":v["reason"],"benefits_amount":v["benefits"],"deductions_amount":v["deductions"],"advance_offset":requested},self.user["user_id"])
                refresh(); messagebox.showinfo("تم إنشاء المخالصة",f"تم إنشاء المخالصة رقم {sid} وترحيل الاستحقاق وتسوية السلف المحددة.",parent=win)
            self.dialog("إنشاء مخالصة نهاية خدمة",fields,lambda v:save(v))
        def approve_settlement():
            if not self.user or self.user.get("role_code")!="ADMIN":
                return messagebox.showwarning("الاعتماد","اعتماد المخالصة متاح لمدير النظام فقط.",parent=win)
            sel=tree.selection()
            if not sel:return messagebox.showwarning("الاعتماد","اختر مخالصة أولاً.",parent=win)
            try:
                result=db.approve_staff_final_settlement(int(sel[0]),self.user["user_id"])
                refresh(); messagebox.showinfo("تم الاعتماد",f"تم اعتماد المخالصة رقم {result['settlement_id']}.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر الاعتماد",str(exc),parent=win)
        def pay_settlement():
            if not self.can_write(): return
            sel=tree.selection()
            if not sel: return messagebox.showwarning("الصرف","اختر مخالصة أولاً.",parent=win)
            row=next(x for x in rows if x["settlement_id"]==int(sel[0])); remaining=round(row["net_amount"]-row["paid_amount"],2)
            if remaining<=0.009: return messagebox.showinfo("الصرف","تم صرف المخالصة بالكامل.",parent=win)
            amount=simpledialog.askfloat("صرف المخالصة",f"المتبقي: {remaining:,.2f} جنيه. أدخل مبلغ الصرف:",parent=win,minvalue=0.01)
            if amount is None:return
            accounts=self._payment_account_options(); labels=list(accounts)
            if not labels:return messagebox.showwarning("الصرف","لا توجد حسابات مالية نشطة.",parent=win)
            chosen={"account":labels[0]}
            account_dialog=self.dialog("اختيار حساب صرف المخالصة",[("account","حساب الصرف","combo",labels,labels[0])],lambda v:chosen.update(v),width=760)
            win.wait_window(account_dialog)
            if chosen["account"] not in accounts:return
            account=chosen["account"]
            try:
                result=db.pay_staff_final_settlement({"settlement_id":row["settlement_id"],"payment_date":date.today().isoformat(),"amount":amount,"payment_account_code":accounts[account]},self.user["user_id"])
                messagebox.showinfo("تم الصرف",f"رقم الإيصال: {result['receipt_no']}\nرقم قيد اليومية: {result['journal_id']}\nالمتبقي: {result['remaining']:.2f} جنيه",parent=win); refresh()
            except Exception as exc: messagebox.showerror("تعذر الصرف",str(exc),parent=win)
        def show_settlement_details():
            sel=tree.selection()
            if not sel:return messagebox.showwarning("التفاصيل","اختر مخالصة أولاً.",parent=win)
            try: report=db.get_staff_final_settlement_report(int(sel[0]))
            except Exception as exc:return messagebox.showerror("تعذر عرض التفاصيل",str(exc),parent=win)
            detail=OarStandardToplevel(win); detail.title(f"تفاصيل المخالصة {report['settlement_no']}"); detail.geometry("980x680"); detail.configure(bg="#EAF5FB")
            summary=tk.Frame(detail,bg="#EAF5FB"); summary.pack(fill="x",padx=14,pady=10)
            values=[("اسم العامل",report["full_name"]),("رقم العامل",report["staff_id"]),("الوظيفة",report.get("job_title") or "—"),("سبب المخالصة",report["reason"]),("تاريخ المخالصة",display_user_date(report["settlement_date"])),("المستحقات",f"{report['benefits_amount']:,.2f} جنيه"),("الخصومات",f"{report['deductions_amount']:,.2f} جنيه"),("تسوية السلف",f"{report['advance_offset']:,.2f} جنيه"),("صافي المخالصة",f"{report['net_amount']:,.2f} جنيه"),("المدفوع",f"{report['paid_amount']:,.2f} جنيه"),("المتبقي",f"{report['remaining_amount']:,.2f} جنيه"),("الاعتماد",report.get("approval_status") or "بانتظار الاعتماد"),("المعتمد",report.get("approved_by_name") or "—"),("تاريخ الاعتماد",report.get("approved_at") or "—")]
            for idx,(label,value) in enumerate(values):
                r,c=divmod(idx,2); tk.Label(summary,text=f"{label}: {value}",anchor="e",justify="right",bg="#EAF5FB",fg="#003E68",font=("Segoe UI",10,"bold")).grid(row=r,column=c,sticky="ew",padx=10,pady=4)
            summary.columnconfigure(0,weight=1); summary.columnconfigure(1,weight=1)
            tk.Label(detail,text="تفاصيل الصرف الفعلي",bg="#EAF5FB",fg="#003E68",font=("Segoe UI",11,"bold")).pack(anchor="e",padx=14)
            pcols=("receipt","date","amount","account","journal","by")
            payments=ttk.Treeview(detail,columns=pcols,show="headings",height=7)
            for col,label in zip(pcols,["رقم الإيصال","التاريخ","المبلغ","حساب الصرف","قيد اليومية","المسجل"]):payments.heading(col,text=label);payments.column(col,width=145,anchor="e")
            for item in report["payments"]:payments.insert("","end",values=(item["receipt_no"],display_user_date(item["payment_date"]),f"{item['amount']:,.2f}",f"{item['payment_account_code']} - {item.get('account_name') or ''}",item["journal_id"],item.get("created_by_name") or "—"))
            payments.pack(fill="x",padx=14,pady=6)
            tk.Label(detail,text="السلف التي تمت تسويتها من المخالصة",bg="#EAF5FB",fg="#003E68",font=("Segoe UI",11,"bold")).pack(anchor="e",padx=14)
            acols=("advance","date","name","amount","notes"); advances=ttk.Treeview(detail,columns=acols,show="headings",height=5)
            for col,label in zip(acols,["رقم السلفة","تاريخ السلفة","المستفيد","المسوى","ملاحظات"]):advances.heading(col,text=label);advances.column(col,width=170,anchor="e")
            for item in report["advance_offsets"]:advances.insert("","end",values=(item["advance_id"],display_user_date(item["advance_date"]),item["beneficiary_name"],f"{item['amount']:,.2f}",item.get("notes") or ""))
            advances.pack(fill="x",padx=14,pady=6)
            tk.Label(detail,text=f"إجمالي المدفوع فعلياً: {report['total_payments']:,.2f} جنيه     |     إجمالي السلف المسواة: {report['total_advance_offsets']:,.2f} جنيه",bg="#EAF5FB",fg="#003E68",font=("Segoe UI",10,"bold")).pack(anchor="e",padx=14,pady=5)
            print_tree=ttk.Treeview(detail,columns=("section","item","date","amount","reference"),show="headings")
            for col,label in zip(("section","item","date","amount","reference"),("القسم","البيان","التاريخ","المبلغ","المرجع / الحساب")):
                print_tree.heading(col,text=label); print_tree.column(col,width=180,anchor="e")
            for label,value in values: print_tree.insert("","end",values=("بيانات المخالصة",label,"",value,""))
            for item in report["payments"]: print_tree.insert("","end",values=("دفعة صرف",item["receipt_no"],display_user_date(item["payment_date"]),f"{item['amount']:,.2f}",f"{item['payment_account_code']} / قيد {item['journal_id']}"))
            for item in report["advance_offsets"]: print_tree.insert("","end",values=("تسوية سلفة",f"سلفة رقم {item['advance_id']} - {item['beneficiary_name']}",display_user_date(item["advance_date"]),f"{item['amount']:,.2f}",item.get("notes") or ""))
            actions=tk.Frame(detail,bg="#EAF5FB");actions.pack(fill="x",padx=12,pady=8)
            OarActionButton(actions,text="طباعة تفاصيل المخالصة",command=lambda:self.preview_treeview(print_tree,"مخالصة نهاية خدمة "+report["settlement_no"])).pack(side="right",padx=4)
            OarActionButton(actions,text="إغلاق",command=detail.destroy).pack(side="right",padx=4)
        def print_selected():
            sel=tree.selection()
            if not sel:return messagebox.showwarning("الطباعة","اختر مخالصة.",parent=win)
            show_settlement_details()
        OarActionButton(top,text="إنشاء مخالصة",command=create_settlement,bg="#279ACF",fg="white").pack(side="right",padx=5)
        OarActionButton(top,text="اعتماد المدير",command=approve_settlement).pack(side="right",padx=5)
        OarActionButton(top,text="صرف كلي / جزئي",command=pay_settlement).pack(side="right",padx=5)
        OarActionButton(top,text="تفاصيل المخالصة",command=show_settlement_details).pack(side="right",padx=5)
        OarActionButton(top,text="طباعة التفاصيل",command=print_selected).pack(side="right",padx=5)
        OarActionButton(top,text="تحديث",command=refresh).pack(side="right",padx=5)
        refresh()

    def repay_staff_advance(self):
        if not self.can_write(): return
        with self.conn() as c:
            rows=c.execute("SELECT a.advance_id,a.beneficiary_name,a.amount-COALESCE((SELECT SUM(r.amount) FROM staff_advance_repayments r WHERE r.advance_id=a.advance_id),0) remaining FROM staff_advances a ORDER BY a.advance_id DESC").fetchall()
        choices={f'#{r["advance_id"]} | {r["beneficiary_name"]} | متبقي {r["remaining"]:.2f}':r["advance_id"] for r in rows if r["remaining"]>0.009}
        accounts=self._payment_account_options()
        if not choices: return messagebox.showinfo("استرداد السلف","لا توجد سلف مفتوحة للاسترداد.")
        fields=[("date","تاريخ الاسترداد","text",None,date.today().isoformat()),("advance","السلفة","combo",list(choices),next(iter(choices))),("amount","المبلغ المسترد","text",None,""),("account","حساب الإيداع","combo",list(accounts),next(iter(accounts))),("notes","ملاحظات","memo",None,"")]
        def handler(v):
            db.add_staff_advance_repayment({"advance_id":choices[v["advance"]],"repayment_date":parse_user_date(v["date"]).isoformat(),"amount":v["amount"],"receipt_account_code":accounts[v["account"]],"notes":v["notes"]},self.user["user_id"])
        self.dialog("استرداد سلفة",fields,handler)

    def add_gratuity(self):
        if not self.can_write(): return
        accounts=self._payment_account_options()
        if not accounts: return messagebox.showwarning("الإكراميات","لا توجد حسابات صرف نشطة.")
        fields=[("date","تاريخ الإكرامية","text",None,date.today().isoformat()),("type","نوع المستفيد","combo",["كابتن","عامل","فني / مقدم خدمة","أخرى"],"كابتن"),("name","اسم المستفيد","text",None,""),("service","الخدمة المقدمة","text",None,""),("customer","اسم العميل (اختياري)","text",None,""),("amount","قيمة الإكرامية","text",None,""),("account","حساب الصرف","combo",list(accounts),next(iter(accounts))),("notes","ملاحظات","memo",None,"")]
        def handler(v):
            db.add_gratuity({"gratuity_date":parse_user_date(v["date"]).isoformat(),"beneficiary_type":v["type"],"beneficiary_name":v["name"],"service_description":v["service"],"customer_name":v["customer"],"amount":v["amount"],"payment_account_code":accounts[v["account"]],"notes":v["notes"]},self.user["user_id"])
        self.dialog("تسجيل إكرامية نظير خدمة",fields,handler)

    def add_customer_commission(self):
        if not self.can_write(): return
        accounts=self._payment_account_options()
        if not accounts: return messagebox.showwarning("العمولات","لا توجد حسابات صرف نشطة.")
        fields=[("date","تاريخ العمولة","text",None,date.today().isoformat()),("customer","اسم العميل / الاتفاق","text",None,""),("beneficiary","اسم الوسيط / المستفيد","text",None,""),("collected","المبلغ المحصل فعليًا","text",None,""),("rate","نسبة العمولة %","text",None,"5"),("account","حساب الصرف","combo",list(accounts),next(iter(accounts))),("notes","ملاحظات","memo",None,"")]
        def handler(v):
            db.add_customer_commission({"commission_date":parse_user_date(v["date"]).isoformat(),"customer_name":v["customer"],"beneficiary_name":v["beneficiary"],"collected_amount":v["collected"],"commission_rate":v["rate"],"payment_account_code":accounts[v["account"]],"notes":v["notes"]},self.user["user_id"])
        self.dialog("عمولة اتفاق مع عميل",fields,handler)

    def add_expense(self):
        """Expense entry with the approved main-category -> subcategory cascade."""
        if not self.can_write(): return
        with self.conn() as c:
            mains=c.execute("""SELECT main_category_id,main_category_name FROM expense_main_categories
                WHERE is_active=1 ORDER BY main_category_id""").fetchall()
            subs=c.execute("""SELECT s.sub_category_id,s.main_category_id,s.sub_category_name,
                    s.account_code,s.classification,m.main_category_name,ec.category_id
                FROM expense_subcategories s
                JOIN expense_main_categories m ON m.main_category_id=s.main_category_id
                LEFT JOIN expense_categories ec ON ec.main_category_id=s.main_category_id
                    AND ec.sub_category_id=s.sub_category_id
                WHERE s.is_active=1 AND m.is_active=1
                ORDER BY s.main_category_id,s.sub_category_id""").fetchall()
            acts=c.execute("SELECT * FROM activities WHERE is_active=1 ORDER BY activity_name").fetchall()
            suppliers=c.execute("SELECT supplier_id,supplier_name FROM suppliers WHERE is_active=1 ORDER BY supplier_name").fetchall()
        if not mains:
            return messagebox.showwarning("تصنيف المصروفات","لا توجد بنود رئيسية نشطة. راجع إعدادات التصنيفات.")
        main_map={r["main_category_name"]:int(r["main_category_id"]) for r in mains}
        sub_maps={int(r["main_category_id"]):{} for r in mains}
        for r in subs:
            sub_maps.setdefault(int(r["main_category_id"]),{})[r["sub_category_name"]]=dict(r)
        amap={"مصروف مشترك / غير موزع":None,**{r["activity_name"]:dict(r) for r in acts}}
        smap={"بدون مورد":None,**{r["supplier_name"]:r["supplier_id"] for r in suppliers}}
        first_main=mains[0]["main_category_name"]
        fields=[("date","تاريخ المصروف","text",None,self.last_operation_date),
                ("main_category","البند الرئيسي (اكتب للبحث)","combo_editable",list(main_map),first_main),
                ("sub_category","البند الفرعي (اكتب للبحث)","combo_editable",[""],""),
                ("activity","نشاط المصروف / أو مصروف مشترك","combo_editable",list(amap),"مصروف مشترك / غير موزع"),
                ("supplier","المورد (اختياري - اكتب للبحث)","combo_editable",list(smap),"بدون مورد"),
                ("description","البيان / رقم الفاتورة","text",None,""),
                ("invoice_amount","قيمة الفاتورة قبل الخصم","text",None,""),
                ("discount_kind","نوع الخصم","combo",["بدون خصم","خصم مثبت بالفاتورة","خصم مكتسب عند السداد"],"بدون خصم"),
                ("discount_amount","قيمة الخصم - اكتب 0 إن لم يوجد","text",None,"0"),
                ("amount","صافي الفاتورة بعد الخصم (للمراجعة)","text",None,""),
                ("cash","نقدي - من صافي الفاتورة","text",None,"0"),
                ("bank","بنك - من صافي الفاتورة","text",None,"0"),
                ("vodafone","فودافون - من صافي الفاتورة","text",None,"0"),
                ("other","بنك آخر - من صافي الفاتورة","text",None,"0")]
        def handler(v):
            main_id=main_map.get(v.get("main_category"))
            if not main_id:
                raise ValueError("اختر البند الرئيسي أولاً.")
            cat=sub_maps.get(main_id,{}).get(v.get("sub_category"))
            if not cat:
                raise ValueError("اختر البند الفرعي التابع للبند الرئيسي المحدد.")
            if v.get("activity") not in amap:
                raise ValueError("حدد نشاط المصروف أو اختر المصروف المشترك / غير الموزع صراحةً.")
            act=amap[v.get("activity")]
            if cat["classification"] != "EXPENSE":
                route={"CAPTAIN_WAGE":"مدفوعات الكباتن","ASSET":"إدارة الأصول الثابتة / اقتناء الأصول",
                       "ADVANCE":"السلف والعهد","TRANSFER":"التحويلات المالية"}.get(cat["classification"],"المسار المحاسبي المختص")
                raise ValueError(f'البند «{cat["sub_category_name"]}» يتبع {route} وليس المصروفات العادية. لم يتم إنشاء أي قيد.')
            if not cat["category_id"] or not cat["account_code"]:
                raise ValueError("هذا البند غير مربوط بحساب مصروف معتمد. راجع إعدادات الحسابات.")
            gross=round(float(v["invoice_amount"] or 0),2)
            discount=round(float(v["discount_amount"] or 0),2)
            net=round(gross-discount,2)
            if net<=0: raise ValueError("الخصم يجب أن يكون أقل من قيمة الفاتورة.")
            entered_net=round(float(v["amount"] or 0),2)
            if entered_net and abs(entered_net-net)>0.009:
                raise ValueError("صافي الفاتورة غير مطابق لقيمة الفاتورة ناقص الخصم.")
            expense_day=parse_user_date(v["date"],"تاريخ المصروف").isoformat()
            discount_kind_map={"بدون خصم":"NONE","خصم مثبت بالفاتورة":"INVOICE","خصم مكتسب عند السداد":"EARNED"}
            discount_kind=discount_kind_map.get(v.get("discount_kind"),"NONE")
            if discount<=0: discount_kind="NONE"
            elif discount_kind=="NONE": raise ValueError("حدد نوع الخصم.")
            db.add_expense({"expense_date":expense_day,"activity_id":act["activity_id"] if act else None,
                "category_id":cat["category_id"],"description":v["description"] or cat["sub_category_name"],
                "amount":net,"invoice_amount":gross,"discount_amount":discount,"discount_kind":discount_kind,
                "cash_amount":v["cash"],"bank_amount":v["bank"],"vodafone_amount":v["vodafone"],
                "other_bank_amount":v["other"],"expense_account_code":cat["account_code"],
                "main_category_id":cat["main_category_id"],"sub_category_id":cat["sub_category_id"],
                "supplier_id":smap.get(v.get("supplier","بدون مورد"))},self.user["user_id"])
        dlg=self.dialog("تسجيل مصروف",fields,handler,width=1000)
        main_widget=dlg.widgets["main_category"][0]
        sub_widget=dlg.widgets["sub_category"][0]
        def bind_search(widget, source):
            def filter_values(_event=None):
                typed=widget.get().strip().casefold()
                options=[x for x in source() if typed in str(x).casefold()] if typed else list(source())
                widget.configure(values=options or list(source()))
            widget.bind("<KeyRelease>",filter_values,add="+")
        def update_subcategories(_event=None):
            main_id=main_map.get(main_widget.get())
            options=[""]+list(sub_maps.get(main_id,{}).keys())
            sub_widget.configure(values=options)
            sub_widget.set("")
            bind_search(sub_widget,lambda: [""]+list(sub_maps.get(main_id,{}).keys()))
        main_widget.bind("<<ComboboxSelected>>",update_subcategories)
        bind_search(main_widget,lambda:list(main_map))
        update_subcategories()
        bind_search(dlg.widgets["activity"][0],lambda:list(amap))
        bind_search(dlg.widgets["supplier"][0],lambda:list(smap))

    def show_transport_allowance_form(self):
        """Unified, traceable transport/road-fee allowance register."""
        if not self.authorize("expenses","view"):
            return
        win=OarStandardToplevel(self)
        win.title("الانتقالات وبدلات المواصلات")
        win.geometry("1080x680")
        win.minsize(900,560)
        win.configure(bg="#EAF5FC")
        header=ttk.Frame(win,padding=10); header.pack(fill="x")
        ttk.Label(header,text="سجل الانتقالات وبدلات المواصلات",font=("Segoe UI",14,"bold")).pack(side="right")
        ttk.Label(header,text="تسجيل كل بدل مع المستفيد والتاريخ والسبب والقيد المحاسبي",foreground="#45657B").pack(side="left")
        cols=("date","type","beneficiary","activity","reason","amount","payment","journal","status")
        holder=ttk.Frame(win,padding=(10,4)); holder.pack(fill="both",expand=True)
        tree=ttk.Treeview(holder,columns=cols,show="headings",height=16)
        headings={"date":"اليوم","type":"نوع البدل","beneficiary":"الاسم","activity":"النشاط المرتبط","reason":"سبب الصرف","amount":"المبلغ","payment":"وسيلة الصرف","journal":"رقم القيد","status":"الحالة"}
        widths={"date":105,"type":150,"beneficiary":160,"activity":150,"reason":240,"amount":100,"payment":125,"journal":85,"status":90}
        for col in cols:
            tree.heading(col,text=headings[col]); tree.column(col,width=widths[col],anchor="e" if col in ("type","beneficiary","reason") else "center")
        ybar=ttk.Scrollbar(holder,orient="vertical",command=tree.yview)
        xbar=ttk.Scrollbar(holder,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=ybar.set,xscrollcommand=xbar.set)
        tree.grid(row=0,column=0,sticky="nsew"); ybar.grid(row=0,column=1,sticky="ns"); xbar.grid(row=1,column=0,sticky="ew")
        holder.rowconfigure(0,weight=1); holder.columnconfigure(0,weight=1)
        payment_labels={"الصندوق (101)":"101","بنك كريدي أجريكول (102)":"102",
                        "بنك آخر (103)":"103","فودافون كاش (104)":"104"}
        with self.conn() as con:
            activity_rows=con.execute("SELECT activity_id,activity_name FROM activities WHERE is_active=1 ORDER BY activity_id").fetchall()
        activity_labels={"مصروف مشترك / غير موزع":None}
        for activity_row in activity_rows:
            activity_labels[str(activity_row["activity_name"])]=int(activity_row["activity_id"])
        type_values=["بدل مواصلات","رسوم طرق","بدل انتقال","انتقالات عمل","انتقالات إدارية","بدلات انتقال الموظفين","بدلات انتقال الكباتن","أخرى"]
        def refresh():
            tree.delete(*tree.get_children())
            try:
                rows=db.transport_allowances_list(path=db.DB_PATH)
                for row in rows:
                    payment_name=next((k for k,v in payment_labels.items() if v==row["payment_account_code"]),row["payment_account_code"])
                    tree.insert("","end",iid=str(row["transport_id"]),values=(
                        display_user_date(row["allowance_date"]),row["allowance_type"],row["beneficiary_name"],
                        row.get("activity_name") or "مصروف مشترك / غير موزع",row["reason"],
                        f'{row["amount"]:,.2f}',payment_name,row.get("journal_id") or "", "ساري" if row.get("status","ACTIVE")=="ACTIVE" else "ملغى"))
            except Exception as exc:
                messagebox.showerror("تعذر تحديث السجل",str(exc),parent=win)
        def new_allowance():
            if not self.authorize("expenses","create"):
                return
            fields=[
                ("allowance_type","نوع البدل (يمكن كتابة نوع جديد)","combo_editable",type_values,"بدل مواصلات"),
                ("beneficiary_name","اسم المستفيد (موظف / كابتن / شخص)","text",None,""),
                ("allowance_date","اليوم / تاريخ الصرف","text",None,date.today().isoformat()),
                ("amount","المبلغ بالجنيه","text",None,""),
                ("activity","النشاط المرتبط بالمصروف","combo",list(activity_labels),"مصروف مشترك / غير موزع"),
                ("reason","سبب صرف البدل","memo",None,""),
                ("origin","من (اختياري)","text",None,""),
                ("destination","إلى (اختياري)","text",None,""),
                ("payment_account","وسيلة الصرف","combo",list(payment_labels),"الصندوق (101)"),
                ("notes","ملاحظات إضافية","memo",None,"")]
            def save(values):
                result=db.add_transport_allowance({
                    "allowance_type":values["allowance_type"],
                    "beneficiary_name":values["beneficiary_name"],
                    "allowance_date":parse_user_date(values["allowance_date"],"تاريخ الصرف").isoformat(),
                    "amount":float(values["amount"]),
                    "activity_id":activity_labels.get(values.get("activity")),
                    "reason":values["reason"],
                    "origin":values.get("origin"),"destination":values.get("destination"),
                    "payment_account_code":payment_labels.get(values["payment_account"],"101"),
                    "notes":values.get("notes")
                },self.user["user_id"])
                refresh()
                self.refresh_current()
                messagebox.showinfo("تم الحفظ",f"تم تسجيل البدل وترحيل القيد رقم {result['journal_id']} بقيمة {result['amount']:,.2f} جنيه.",parent=win)
            FormDialog(win,"تسجيل بدل انتقال / مواصلات",fields,lambda v,w:self._handle_dialog(v,w,save),width=850)
        def show_transport_summary():
            try:
                summary=db.transport_allowance_summary(path=db.DB_PATH)
                lines=[f"إجمالي بدلات الانتقالات: {summary['total_amount']:,.2f} جنيه",
                       f"عدد العمليات: {summary['transaction_count']}","", "ملخص المستفيدين:"]
                for item in summary["beneficiaries"]:
                    lines.append(f"{item['beneficiary_name']}: {item['total_amount']:,.2f} جنيه ({item['transaction_count']} عملية)")
                lines.append("\nالحساب الموحد للعمليات الجديدة: 5107 – بدل انتقالات ومواصلات")
                messagebox.showinfo("ملخص بدل الانتقالات","\n".join(lines),parent=win)
            except Exception as exc: messagebox.showerror("تعذر إعداد الملخص",str(exc),parent=win)

        def show_ahmed_ateeqaudit():
            try:
                candidates=db.transport_legacy_candidates("أحمد عتيق",100.0,path=db.DB_PATH)
                if not candidates:
                    candidates=db.transport_legacy_candidates("احمد عتيق",100.0,path=db.DB_PATH)
                if not candidates:
                    messagebox.showinfo("مراجعة بدل أحمد عتيق","لم أعثر على مصروف مطابق بالاسم والمبلغ 100 جنيه. لم يتم إنشاء مصروف جديد.",parent=win)
                    return
                lines=["هذه حركات قديمة محتملة للمراجعة فقط؛ لم يتم تعديلها أو تكرارها:"]
                for row in candidates:
                    lines.append(f"مصروف #{row['expense_id']} | {row['expense_date']} | {row['description']} | {float(row['amount']):,.2f} جنيه | الحساب {row['expense_account_code']} | القيد {row.get('journal_id') or 'غير مرتبط'}")
                lines.append("\nيلزم اعتماد رقم المصروف الصحيح قبل إعادة تصنيف القيد إلى 5107.")
                messagebox.showinfo("مراجعة بدل أحمد عتيق", "\n".join(lines),parent=win)
            except Exception as exc: messagebox.showerror("تعذر مراجعة الحركة القديمة",str(exc),parent=win)

        def cancel_selected_allowance():
            selected=tree.selection()
            if not selected:
                messagebox.showwarning("إلغاء بدل","اختر عملية بدل من السجل أولاً.",parent=win); return
            if not self.require_admin_correction(win): return
            reason=simpledialog.askstring("سبب إلغاء البدل","أدخل سبب الإلغاء؛ سيُنشأ قيد عكسي ولن يُحذف القيد الأصلي:",parent=win)
            if not reason: return
            try:
                result=db.cancel_transport_allowance(int(selected[0]),date.today().isoformat(),reason,self.user["user_id"],db.DB_PATH)
                refresh()
                messagebox.showinfo("تم إلغاء البدل",f"تم عكس القيد الأصلي رقم {result['original_journal_id']} بقيد عكسي رقم {result['reversal_journal_id']}. لم تُحذف الحركة الأصلية.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر إلغاء البدل",str(exc),parent=win)

        buttons=ttk.Frame(win,padding=8); buttons.pack(fill="x")
        ttk.Button(buttons,text="تسجيل بدل جديد",command=new_allowance).pack(side="right",padx=4)
        ttk.Button(buttons,text="إلغاء / عكس العملية المحددة",command=cancel_selected_allowance).pack(side="right",padx=4)
        ttk.Button(buttons,text="تحديث السجل",command=refresh).pack(side="right",padx=4)
        ttk.Button(buttons,text="ملخص حسب المستفيد",command=show_transport_summary).pack(side="right",padx=4)
        ttk.Button(buttons,text="مراجعة بدل أحمد عتيق 100 جنيه",command=show_ahmed_ateeqaudit).pack(side="right",padx=4)
        ttk.Button(buttons,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"الانتقالات وبدلات المواصلات")).pack(side="left",padx=4)
        ttk.Button(buttons,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"الانتقالات وبدلات المواصلات")).pack(side="left",padx=4)
        ttk.Button(buttons,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()
        apply_rtl_widget_tree(win)

    def add_boat_rental_expense(self):
        """Dedicated expense form for boats hired by the academy from third parties."""
        if not self.can_write(): return
        fields=[
            ("date","تاريخ التأجير / المصروف","text",None,self.last_operation_date),
            ("lessor","اسم المؤجر","text",None,""),("phone","رقم موبايل المؤجر","text",None,""),
            ("boat_type","نوع المركب","combo",["كاياك","سكيف","يوليت","دبل","باير","كتر","لانش","SUP","أخرى"],"كاياك"),
            ("count","عدد المراكب","text",None,"1"),("rate","سعر الساعة للمركب","text",None,"0"),
            ("hours","عدد الساعات المؤجرة","text",None,"1"),
            ("start","وقت الاستلام (HH:MM)","text",None,"09:00"),("end","وقت الإرجاع (HH:MM)","text",None,"10:00"),
            ("paddles","عدد المجاديف المستلمة","text",None,"0"),("jackets","عدد اللايف جاكيت المستلمة","text",None,"0"),
            ("cost","إجمالي تكلفة التأجير","text",None,"0"),
            ("cash","المدفوع نقدًا","text",None,"0"),("bank","المدفوع بنكيًا","text",None,"0"),
            ("vodafone","المدفوع فودافون كاش","text",None,"0"),("other","المدفوع من بنك آخر","text",None,"0"),
            ("notes","ملاحظات / حالة المركب والملحقات","memo",None,"")]
        def handler(v):
            count=int(v["count"] or 0); hours=float(v["hours"] or 0); rate=float(v["rate"] or 0)
            expected=round(count*hours*rate,2)
            entered=round(float(v["cost"] or 0),2)
            if abs(expected-entered)>0.009:
                raise ValueError(f"إجمالي التكلفة الصحيح هو {expected:,.2f} = عدد المراكب × الساعات × سعر الساعة.")
            db.add_boat_rental_expense({
                "expense_date":parse_user_date(v["date"],"تاريخ التأجير").isoformat(),
                "lessor_name":v["lessor"],"lessor_phone":v["phone"],"boat_type":v["boat_type"],
                "boat_count":count,"hourly_rate":rate,"rental_hours":hours,"rental_start":v["start"],
                "rental_end":v["end"],"paddles_count":v["paddles"],"life_jackets_count":v["jackets"],
                "rental_cost":entered,"cash_amount":v["cash"],"bank_amount":v["bank"],
                "vodafone_amount":v["vodafone"],"other_bank_amount":v["other"],"notes":v["notes"]
            },self.user["user_id"])
            messagebox.showinfo("تم تسجيل المصروف","تم تسجيل تأجير المراكب من الغير كمصروف مستقل على حساب 5116 وربطه بملف المؤجر.")
            self.open_workspace_page("سجل المصروفات","expenses")
        self.dialog("تأجير المراكب من الغير – مصروف",fields,handler)

    def add_collection(self):
        if not self.can_write(): return
        with self.conn() as c:
            revs=c.execute("SELECT r.*,a.activity_name FROM revenues r JOIN activities a USING(activity_id) WHERE waffarha_amount>0 ORDER BY revenue_id").fetchall()
            banks=c.execute("SELECT account_code,account_name FROM accounts WHERE account_code IN ('102','103')").fetchall()
            collected={r["revenue_id"]:r["v"] for r in c.execute("SELECT revenue_id,SUM(amount) v FROM waffarha_collections GROUP BY revenue_id")}
        opts={}
        for r in revs:
            remain=round(r["waffarha_amount"]-collected.get(r["revenue_id"],0),2)
            if remain>0: opts[f'{r["revenue_id"]} | {r["activity_name"]} | متبقي {remain:.2f}']= (r["revenue_id"],remain)
        if not opts: return messagebox.showinfo("لا توجد مستحقات","لا توجد مستحقات وافرها غير محصلة.")
        fields=[("date","تاريخ التحصيل","text",None,date.today().isoformat()),("revenue","عملية الإيراد","combo",list(opts),None),
                ("amount","مبلغ التحصيل","text",None,""),("bank","حساب البنك","combo",[account_display_label(r["account_code"],r["account_name"]) for r in banks],account_display_label("102","بنك كريدي أجريكول مصر"))]
        def handler(v):
            rid,remain=opts[v["revenue"]]
            if float(v["amount"])>remain: raise ValueError(f"المبلغ أكبر من المستحق المتبقي {remain:.2f}")
            db.add_waffarha_collection({"collection_date":v["date"],"revenue_id":rid,"amount":v["amount"],"bank_account_code":("102" if str(v["bank"]).startswith("102 -") else str(v["bank"]).split(" - ",1)[0])},self.user["user_id"])
        self.dialog("تحصيل وافرها",fields,handler)

    def show_captain_wage_balances(self):
        """Show actual cash wage payments only; session rates are operational data, not liabilities."""
        if not self.authorize("wages", "view"):
            return
        win=OarStandardToplevel(self); win.title("كشف أجور الكباتن المصروفة نقدًا"); win.geometry("1080x650"); win.minsize(820,500)
        win.configure(bg="#DDF3FA")
        tk.Label(win,text="كشف أجور الكباتن المصروفة نقدًا",bg="#0B4778",fg="white",font=("Segoe UI",15,"bold"),pady=9).pack(fill="x")
        frame=ttk.Frame(win); frame.pack(fill="both",expand=True,padx=12,pady=12)
        cols=("period","payment_date","captain","type","paid")
        tree=ttk.Treeview(frame,columns=cols,show="headings")
        headings=[("period","الشهر",110),("payment_date","تاريخ الصرف الفعلي",150),("captain","الكابتن",250),("type","النشاط",160),("paid","المبلغ المصروف نقدًا",180)]
        for key,label,width in headings:
            tree.heading(key,text=label); tree.column(key,width=width,anchor="center",stretch=key=="captain")
        y=ttk.Scrollbar(frame,orient="vertical",command=tree.yview); x=ttk.Scrollbar(frame,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        tree.grid(row=0,column=0,sticky="nsew"); y.grid(row=0,column=1,sticky="ns"); x.grid(row=1,column=0,sticky="ew")
        frame.rowconfigure(0,weight=1); frame.columnconfigure(0,weight=1)
        totals_var=tk.StringVar(value="إجمالي الأجور المصروفة نقدًا: 0.00 جنيه")
        ttk.Label(win,textvariable=totals_var,anchor="e",padding=9,font=("Segoe UI",11,"bold")).pack(fill="x",padx=12)
        def refresh():
            with self.conn() as c:
                rows=c.execute("""SELECT p.payment_date,p.captain_id,cp.captain_name,p.wage_type,ROUND(p.amount,2) amount
                    FROM captain_payments p JOIN captains cp ON cp.captain_id=p.captain_id
                    WHERE NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                    ORDER BY date(p.payment_date) DESC,cp.captain_name,p.payment_id""").fetchall()
                aliases={int(r[0]):str(r[1]) for r in c.execute("""SELECT a.alias_captain_id,cp.captain_name
                    FROM captain_aliases a JOIN captains cp ON cp.captain_id=a.canonical_captain_id""").fetchall()}
            tree.delete(*tree.get_children()); total=0.0
            for r in rows:
                name=aliases.get(int(r["captain_id"]),r["captain_name"])
                amount=float(r["amount"] or 0); total+=amount
                label="كاياك يومي" if r["wage_type"]=="KAYAK_DAILY" else "تجديف شهري" if r["wage_type"]=="ROWING_MONTHLY" else str(r["wage_type"])
                tree.insert("","end",values=(str(r["payment_date"] or "")[:7],display_user_date(r["payment_date"]),name,label,f"{amount:,.2f}"))
            totals_var.set(f"عدد عمليات الصرف: {len(rows)} | إجمالي الأجور المصروفة نقدًا: {total:,.2f} جنيه. لا يعرض هذا الكشف أرصدة مستحقة أو متبقية.")
        buttons=ttk.Frame(win,padding=(12,2,12,10)); buttons.pack(fill="x")
        ttk.Button(buttons,text="تحديث البيانات",command=refresh).pack(side="right",padx=4)
        ttk.Button(buttons,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"كشف أجور الكباتن المصروفة نقدًا")).pack(side="right",padx=4)
        ttk.Button(buttons,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"كشف أجور الكباتن المصروفة نقدًا")).pack(side="right",padx=4)
        ttk.Button(buttons,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh(); apply_rtl_widget_tree(win)

    def add_rowing_monthly_captain_payment(self):
        """Open the shared cash wage form with monthly rowing preselected."""
        self._captain_payment_default_wage_type = "ROWING_MONTHLY"
        try:
            self.add_captain_payment()
        finally:
            self._captain_payment_default_wage_type = None

    def add_captain_payment(self):
        """Register up to six cash-only captain wage payments in one compact form."""
        if not self.can_write(): return
        with self.conn() as c:
            caps=c.execute("SELECT captain_id,captain_name FROM captains WHERE is_active=1 AND captain_id NOT IN (SELECT alias_captain_id FROM captain_aliases) ORDER BY captain_name").fetchall()
            aliases=c.execute("SELECT a.alias_name,a.canonical_captain_id FROM captain_aliases a JOIN captains cp ON cp.captain_id=a.canonical_captain_id WHERE cp.is_active=1 ORDER BY a.alias_name").fetchall()
            cash=c.execute("SELECT account_code,account_name FROM accounts WHERE account_code='101' AND is_active=1").fetchone()
        if not caps: return messagebox.showwarning("الكباتن","أضف الكباتن أولًا من الإعدادات.")
        if not cash: return messagebox.showerror("حساب النقدية","حساب الصندوق 101 غير موجود أو غير نشط؛ لا يمكن تسجيل صرف أجور الكباتن.")

        cmap={r["captain_name"]:int(r["captain_id"]) for r in caps}
        for alias in aliases:
            cmap[str(alias["alias_name"])]=int(alias["canonical_captain_id"])
        # Known misspellings are accepted as search aliases even when no old duplicate
        # captain row exists in this particular database. They always resolve to the
        # single canonical captain ID, never create a second person.
        alias_targets={"عمر الجيوش":"عمر الجيوشي","عمر الجيوشى":"عمر الجيوشي",
                       "حزة احمد":"حمزة احمد","حزة أحمد":"حمزة احمد",
                       "خكزة احمد":"حمزة احمد","خكزة أحمد":"حمزة احمد"}
        for alias_name,canonical_name in alias_targets.items():
            if canonical_name in cmap: cmap[alias_name]=cmap[canonical_name]
        captain_names=list(cmap)
        cash_label=account_display_label(cash["account_code"], cash["account_name"])
        wage_type_labels={"أجر كاياك يومي":"KAYAK_DAILY","أجر تجديف شهري":"ROWING_MONTHLY"}
        default_date=getattr(self,"last_operation_date",None) or date.today().isoformat()

        win=OarStandardToplevel(self)
        win.title("صرف أجور الكباتن – نقدًا")
        win.geometry("760x610")
        win.minsize(700,560)
        win.grab_set(); win.configure(bg="#DDF3FA")
        win.columnconfigure(0,weight=1)
        tk.Label(win,text="تسجيل أجور الكباتن",bg="#0B4778",fg="white",
                 font=("Segoe UI",15,"bold"),pady=10).pack(fill="x")

        body=tk.Frame(win,bg="#DDF3FA"); body.pack(fill="both",expand=True,padx=18,pady=12)
        body.columnconfigure(1,weight=1)
        date_var=tk.StringVar(value=default_date)
        default_type = "أجر تجديف شهري" if getattr(self, "_captain_payment_default_wage_type", None) == "ROWING_MONTHLY" else "أجر كاياك يومي"
        type_var=tk.StringVar(value=default_type)
        account_var=tk.StringVar(value=f"نقدي فقط – {cash_label}")
        # Replaces the former single-captain dialog field:
        # ("account","طريقة الصرف (ثابتة)","readonly",None,f"نقدي فقط – {cash_label}")
        notes_var=tk.StringVar(value="")
        def add_labeled_entry(row,label,var,width=30,readonly=False):
            tk.Label(body,text=label,bg="#DDF3FA",fg="#111111",font=("Segoe UI",10,"bold"),anchor="e").grid(row=row,column=2,sticky="e",padx=8,pady=5)
            entry=ttk.Entry(body,textvariable=var,width=width,justify="right",state=("readonly" if readonly else "normal"))
            entry.grid(row=row,column=0,columnspan=2,sticky="ew",padx=8,pady=5)
            return entry
        date_entry=add_labeled_entry(0,"تاريخ الصرف",date_var)
        tk.Label(body,text="نوع الأجر",bg="#DDF3FA",fg="#111111",font=("Segoe UI",10,"bold"),anchor="e").grid(row=1,column=2,sticky="e",padx=8,pady=5)
        available_wage_types = ["أجر تجديف شهري"] if default_type == "أجر تجديف شهري" else list(wage_type_labels)
        type_box=ttk.Combobox(body,textvariable=type_var,values=available_wage_types,state="readonly",justify="right",width=28)
        type_box.grid(row=1,column=0,columnspan=2,sticky="ew",padx=8,pady=5)
        add_labeled_entry(2,"طريقة الصرف (ثابتة)",account_var,readonly=True)

        tk.Label(body,text="الكابتن",bg="#C5E4F4",fg="#123A56",font=("Segoe UI",10,"bold")).grid(row=3,column=2,sticky="ew",padx=4,pady=(12,3))
        tk.Label(body,text="المبلغ (جنيه)",bg="#C5E4F4",fg="#123A56",font=("Segoe UI",10,"bold")).grid(row=3,column=0,sticky="ew",padx=4,pady=(12,3))
        tk.Label(body,text="م",bg="#C5E4F4",fg="#123A56",font=("Segoe UI",10,"bold")).grid(row=3,column=1,sticky="ew",padx=4,pady=(12,3))
        captain_vars=[]; amount_vars=[]; amount_entries=[]; captain_boxes=[]
        for idx in range(6):
            row=4+idx
            cv=tk.StringVar(value=""); av=tk.StringVar(value="")
            captain_vars.append(cv); amount_vars.append(av)
            cb=ttk.Combobox(body,textvariable=cv,values=captain_names,state="normal",justify="right")
            cb.grid(row=row,column=2,sticky="ew",padx=4,pady=4)
            amount=ttk.Entry(body,textvariable=av,justify="right")
            amount.grid(row=row,column=0,sticky="ew",padx=4,pady=4)
            amount_entries.append(amount); captain_boxes.append(cb)
            tk.Label(body,text=str(idx+1),bg="#DDF3FA",fg="#111111",font=("Segoe UI",10)).grid(row=row,column=1,sticky="ew",padx=4,pady=4)
            self.attach_captain_name_picker(cb,captain_names)

        add_labeled_entry(10,"ملاحظات",notes_var)
        summary_var=tk.StringVar(value="إجمالي المبالغ: 0.00 جنيه | عدد الكباتن: 0")
        payroll_hint_var=tk.StringVar(value="أجر التجديف الشهري يُدخل بالقيمة المعتمدة التي تم صرفها فعليًا نقدًا؛ ريت الجلسات بيانات تشغيلية فقط.")
        def update_summary(*_):
            total=0.0; count=0
            for cv,av in zip(captain_vars,amount_vars):
                if cv.get().strip() and av.get().strip():
                    try: total+=float(av.get()); count+=1
                    except ValueError: pass
            summary_var.set(f"إجمالي المبالغ: {total:,.2f} جنيه | عدد الكباتن: {count}")
        for var in captain_vars+amount_vars: var.trace_add("write",update_summary)
        tk.Label(body,textvariable=summary_var,bg="#FFF2BF",fg="#111111",font=("Segoe UI",10,"bold"),pady=8).grid(row=11,column=0,columnspan=3,sticky="ew",padx=4,pady=8)
        tk.Label(body,textvariable=payroll_hint_var,bg="#DDF3FA",fg="#123A56",font=("Segoe UI",9),anchor="e",justify="right",wraplength=680).grid(row=12,column=0,columnspan=3,sticky="ew",padx=4,pady=3)

        def set_payment_date_for_type(_event=None):
            if type_var.get()=="أجر تجديف شهري":
                try: current=parse_user_date(date_var.get(),"تاريخ الصرف")
                except Exception: current=date.today()
                next_month=date(current.year+1,1,1) if current.month==12 else date(current.year,current.month+1,1)
                date_var.set(date.fromordinal(next_month.toordinal()-1).isoformat())
            else:
                date_var.set(default_date)
        def refresh_rowing_amounts(*_):
            """Auto-fill each rowing captain's month-end cash payout from recorded session rates."""
            if type_var.get() != "أجر تجديف شهري":
                payroll_hint_var.set("أجر الكاياك: أدخل قيمة الريت المصروفة نقدًا في يوم التشغيل.")
                return
            for entry in amount_entries:
                entry.configure(state="normal")
            try:
                pay_day=parse_user_date(date_var.get(),"تاريخ الصرف")
                month_label=pay_day.strftime("%Y-%m")
                payroll=db.rowing_monthly_payroll(month_label)
                payroll_by_id={int(row["captain_id"]):row for row in payroll}
                auto_filled=[]
                for cv,av in zip(captain_vars,amount_vars):
                    captain_id=cmap.get(cv.get().strip())
                    if not captain_id:
                        continue
                    row=payroll_by_id.get(int(captain_id))
                    if row and float(row.get("accrued_amount") or 0)>0:
                        amount=round(float(row["accrued_amount"]),2)
                        av.set(f"{amount:.2f}")
                        auto_filled.append(f"{row['captain_name']}: {amount:,.2f}")
                detail=(" | ".join(auto_filled)) if auto_filled else "اختر اسم الكابتن لإظهار إجمالي ريت جلساته تلقائيًا."
                payroll_hint_var.set(
                    f"شهر الريت: {month_label}. إجمالي الريت يُجمع من جلسات الشهر ويُملأ تلقائيًا عند اختيار الكابتن. "
                    f"{detail} الصرف نقدًا مرة واحدة في نهاية الشهر؛ لا يُنشأ قيد مديونية أثناء تسجيل الجلسات."
                )
            except Exception as exc:
                payroll_hint_var.set(f"تعذر تحميل ريت الشهر تلقائيًا: {exc}")

        type_box.bind("<<ComboboxSelected>>",set_payment_date_for_type)
        type_box.bind("<<ComboboxSelected>>",refresh_rowing_amounts,add="+")
        date_entry.bind("<FocusOut>",refresh_rowing_amounts,add="+")
        for cb in captain_boxes:
            cb.bind("<<ComboboxSelected>>",refresh_rowing_amounts,add="+")
            cb.bind("<FocusOut>",refresh_rowing_amounts,add="+")
            cb.bind("<KeyRelease>",lambda _e: update_summary(),add="+")

        ttk.Button(body,text="توضيح طريقة إدخال الأجر الشهري",command=refresh_rowing_amounts).grid(
            row=13,column=0,columnspan=3,sticky="ew",padx=4,pady=(4,2))

        def save_batch():
            entries=[]; seen=set()
            try:
                payment_day=parse_user_date(date_var.get(),"تاريخ الصرف").isoformat()
                if account_var.get()!=f"نقدي فقط – {cash_label}":
                    raise ValueError("صرف أجور الكباتن نقدًا من الصندوق فقط؛ لا توجد وسيلة دفع بديلة.")
                wage_type=wage_type_labels.get(type_var.get())
                if wage_type not in {"KAYAK_DAILY","ROWING_MONTHLY"}: raise ValueError("اختر نوع الأجر الصحيح.")
                for index,(cv,av) in enumerate(zip(captain_vars,amount_vars),start=1):
                    name=cv.get().strip(); amount_text=av.get().strip()
                    if not name and not amount_text: continue
                    if not name or not amount_text: raise ValueError(f"أكمل اسم الكابتن والمبلغ في السطر رقم {index}.")
                    captain_id=cmap.get(name)
                    if captain_id is None: raise ValueError(f"اختر كابتنًا مسجلًا من القائمة في السطر رقم {index}.")
                    if captain_id in seen: raise ValueError(f"الكابتن {name} مكرر؛ لا يمكن تسجيله مرتين في نفس النموذج.")
                    amount_text=amount_text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")).replace("٬", "").replace(",", "").replace("٫", ".")
                    amount=float(amount_text)
                    if amount<=0:
                        if wage_type == "ROWING_MONTHLY":
                            raise ValueError(f"أدخل قيمة الأجر الشهري المدفوع للكابتن {name}؛ ريت الجلسات لا ينشئ مستحقات مالية.")
                        raise ValueError(f"مبلغ {name} يجب أن يكون أكبر من صفر.")
                    seen.add(captain_id)
                    entries.append((index,name,captain_id,amount))
                if not entries: raise ValueError("أدخل بيانات كابتن واحد على الأقل.")
            except Exception as exc:
                return messagebox.showerror("مراجعة بيانات الصرف",str(exc),parent=win)

            saved=[]
            for index,name,captain_id,amount in entries:
                try:
                    db.add_captain_payment({"payment_date":payment_day,"captain_id":captain_id,"wage_type":wage_type,
                        "payment_account_code":"101","amount":amount,"notes":notes_var.get().strip()},self.user["user_id"])
                    saved.append((index,name,amount))
                    captain_vars[index-1].set(""); amount_vars[index-1].set("")
                except Exception as exc:
                    self.last_operation_date=payment_day if saved else getattr(self,"last_operation_date",default_date)
                    messagebox.showerror("تعذر استكمال صرف الكباتن",
                        ("تم حفظ الأسطر التالية بالفعل:\n"+"\n".join(f"{n}: {a:,.2f} جنيه" for _,n,a in saved)+"\n\n" if saved else "")+
                        f"توقف الحفظ عند السطر {index} – {name}:\n{exc}\n\nلن يُعاد حفظ الأسطر التي تم تسجيلها بالفعل.",parent=win)
                    return
            self.last_operation_date=payment_day
            total=sum(x[2] for x in saved)
            messagebox.showinfo("تم صرف أجور الكباتن",
                "تم تسجيل الصرف النقدي للكباتن التاليين:\n"+"\n".join(f"{n}: {a:,.2f} جنيه" for _,n,a in saved)+
                f"\n\nالإجمالي: {total:,.2f} جنيه",parent=win)
            win.destroy()

        if default_type == "أجر تجديف شهري":
            set_payment_date_for_type()
            refresh_rowing_amounts()

        footer=tk.Frame(win,bg="#DDF3FA"); footer.pack(fill="x",padx=18,pady=(0,14))
        OarActionButton(footer,text="حفظ صرف الكباتن",command=save_batch,bg="#16833D",fg="white",font=("Segoe UI",11,"bold"),padx=20,pady=9).pack(side="right",padx=5)
        OarActionButton(footer,text="إلغاء",command=win.destroy,bg="#FFFFFF",fg="#000000",font=("Segoe UI",11),relief="solid",bd=1,padx=20,pady=9).pack(side="right",padx=5)

    def add_transfer(self):
        if not self.can_write(): return
        with self.conn() as c:
            ac=c.execute("SELECT * FROM accounts WHERE is_active=1 ORDER BY account_code").fetchall()
            expenses=c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='EXPENSE' AND is_active=1 ORDER BY account_code").fetchall()
        opts=[account_display_label(r["account_code"], r["account_name"]) for r in ac]
        fee_opts=[account_display_label(r["account_code"], r["account_name"]) for r in expenses]
        def code(s): return s.split(" - ")[0] if s else None
        fields=[("date","تاريخ التحويل","text",None,date.today().strftime("%d-%m-%Y")),("from","من حساب","combo",opts,opts[0] if opts else None),
                ("to","إلى حساب","combo",opts,opts[1] if len(opts)>1 else (opts[0] if opts else None)),
                ("amount","إجمالي المبلغ المسحوب","text",None,""),("fee_amount","المصروف البنكي (إن وجد)","text",None,"0"),
                ("fee_account","حساب المصروف البنكي","combo",fee_opts,fee_opts[0] if fee_opts else None),
                ("description","البيان","text",None,"تحويل بين الحسابات")]
        def handler(v):
            db.add_transfer({"transfer_date":parse_user_date(v["date"],"تاريخ التحويل").isoformat(),"from_account_code":code(v["from"]),"to_account_code":code(v["to"]),
                "amount":v["amount"],"fee_amount":v["fee_amount"],"fee_account_code":code(v["fee_account"]),"description":v["description"]},self.user["user_id"])
        self.dialog("تحويل بين الحسابات",fields,handler)

    def add_manual_journal(self):
        if not self.can_write():return
        with self.conn() as c: accounts=c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 ORDER BY account_code").fetchall()
        amap={account_display_label(r["account_code"], r["account_name"]):r["account_code"] for r in accounts}
        fields=[("date","تاريخ القيد","text",None,date.today().isoformat()),("description","البيان","text",None,"قيد تسوية / افتتاحي")]
        for i in range(1,5):
            fields += [(f"account_{i}",f"الحساب {i}","combo",list(amap),None),
                       (f"debit_{i}",f"مدين {i}","text",None,"0"),(f"credit_{i}",f"دائن {i}","text",None,"0")]
        def handler(v):
            data={"journal_date":v["date"],"description":v["description"]}
            for i in range(1,5):
                data[f"account_{i}"]=amap.get(v.get(f"account_{i}"),v.get(f"account_{i}"))
                data[f"debit_{i}"]=v[f"debit_{i}"];data[f"credit_{i}"]=v[f"credit_{i}"]
            db.add_manual_journal(data,self.user["user_id"])
        self.dialog("قيد يومية يدوي",fields,handler)

    def add_refund(self):
        """Register a partial/full refund against a real collected revenue or subscription.

        Refund entry is available to Finance users with journal-create permission and
        to the dedicated Expenses role with expense-create permission. The database
        still validates the source balance and posts the contra-revenue journal.
        """
        journal_allowed = self.authorize("journals", "create", show_message=False)
        expense_allowed = False if journal_allowed else self.authorize("expenses", "create", show_message=False)
        if not (journal_allowed or expense_allowed):
            messagebox.showwarning("الصلاحيات", "تسجيل مردود الإيرادات يتطلب صلاحية إنشاء قيود مالية أو تسجيل المصروفات.", parent=self)
            return
        try:
            sources=db.get_refund_sources()
        except Exception as exc:
            messagebox.showerror("مردودات الإيرادات",f"تعذر تحميل العمليات القابلة للاسترداد: {exc}",parent=self)
            return
        # Always open the registration form. An empty source list is shown inside
        # the form with a clear explanation instead of making the button appear dead.
        source_map={}
        source_choices=[]
        for item in sources:
            kind="إيراد" if item["source_type"]=="REVENUE" else "اشتراك"
            label=(f"{kind} #{item['source_id']} | {item['source_date']} | {item['activity_name']} | "
                   f"{item['customer_name']} | {item['description']} | المتبقي {item['remaining_amount']:,.2f} ج.م")
            source_map[label]=item
            source_choices.append(label)
        with self.conn() as c:
            accounts=c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 AND account_code IN ('101','102','103','104') ORDER BY account_code").fetchall()
        account_choices=[account_display_label(r["account_code"],r["account_name"]) for r in accounts]
        account_map={account_display_label(r["account_code"],r["account_name"]):r["account_code"] for r in accounts}
        source_status=("اختر عملية محصلة أو اكتب رقمها/جزءاً من بيانها" if source_choices else
                       "لا توجد عمليات محصلة متاحة للاسترداد؛ سجّل إيراداً أو اشتراكاً محصلاً أولاً.")
        source_date_default=(sources[0].get("source_date") or date.today().isoformat()) if sources else date.today().isoformat()
        account_status=("اختر حساب الصرف" if account_choices else
                        "لا يوجد حساب نقدي أو بنكي نشط؛ راجع دليل الحسابات.")
        fields=[
            ("source_status","حالة العمليات المتاحة","readonly",None,source_status),
            ("source","العملية الأصلية (اكتب أو الصق اسمها أو رقمها)","text",None,source_choices[0] if source_choices else ""),
            ("date","تاريخ الاسترداد","text",None,date.today().strftime("%d-%m-%Y")),
            ("source_revenue_date","تاريخ الإيراد الفعلي","text",None,source_date_default),
            ("amount","مبلغ الاسترداد (كلي أو جزئي)","text",None,""),
            ("account_status","حالة حساب الصرف","readonly",None,account_status),
            ("account","وسيلة رد المبلغ / حساب الصرف","combo",account_choices,account_choices[0] if account_choices else ""),
            ("reason","سبب الاسترداد","memo",None,"")]
        def handler(v):
            typed_source=(v.get("source") or "").strip()
            selected=source_map.get(typed_source)
            if selected is None and typed_source:
                selected=next((x for x in sources if str(x["source_id"])==typed_source),None)
            if selected is None and typed_source:
                matches=[item for label,item in source_map.items() if typed_source.casefold() in label.casefold()]
                if len(matches)==1:
                    selected=matches[0]
            if not source_choices:
                raise ValueError("لا توجد عملية محصلة متاحة للاسترداد. سجّل الإيراد أو الاشتراك المحصل أولاً ثم افتح النموذج مرة أخرى.")
            if not account_choices:
                raise ValueError("لا يوجد حساب صرف نقدي أو بنكي نشط. راجع دليل الحسابات أولاً.")
            if not selected:
                raise ValueError("اختر العملية الأصلية المراد استردادها.")
            refund_date=parse_user_date(v["date"],"تاريخ الاسترداد").isoformat()
            source_revenue_date=parse_user_date(v["source_revenue_date"],"تاريخ الإيراد الفعلي").isoformat()
            amount=round(float(v["amount"] or 0),2)
            if amount<=0:
                raise ValueError("أدخل مبلغ استرداد أكبر من صفر.")
            if amount>selected["remaining_amount"]+0.009:
                raise ValueError(f"المبلغ يتجاوز المتبقي القابل للاسترداد ({selected['remaining_amount']:,.2f} جنيه).")
            db.add_refund({"refund_date":refund_date,"source_revenue_date":source_revenue_date,
                "source_type":selected["source_type"],"source_id":int(selected["source_id"]),"amount":amount,
                "payment_account_code":account_map[v["account"]],"reason":v["reason"] or "مردود إيراد"},
                self.user["user_id"])
        def save_refund(values, dialog):
            try:
                validate_form_dates(values, fields)
                handler(values)
                dialog.destroy()
                messagebox.showinfo("تم الحفظ","تم تسجيل مردود الإيراد وترحيل قيده المحاسبي.",parent=self)
                self.refresh_current()
            except Exception as exc:
                messagebox.showerror("تعذر حفظ المردود",str(exc),parent=dialog)
        try:
            form=FormDialog(self,"تسجيل استرداد / مردود إيراد",fields,save_refund,width=980)
            form.transient(self)
            form.lift()
            form.focus_force()
            return form
        except Exception as exc:
            messagebox.showerror("تعذر فتح نموذج المردود",str(exc),parent=self)
            return None

    def show_forms_print_center(self):
        """Central index of printable operational/accounting documents and their current implementation status."""
        win=OarStandardToplevel(self); win.title("مركز الاستمارات والطباعة"); win.geometry("1050x650"); win.minsize(850,500)
        tk.Label(win,text="مركز الاستمارات والطباعة",bg="#003E68",fg="white",font=("Segoe UI",16,"bold"),pady=10).pack(fill="x")
        tk.Label(win,text="اختر نوع المستند. العناصر المرتبطة بنموذج فعلي يمكن فتحها من الأزرار أدناه؛ أما ما يحتاج دورة تشغيل مستقلة فموضح بحالته دون اعتباره منفذاً.",bg="white",fg="#123047",anchor="e",justify="right",wraplength=980,pady=10).pack(fill="x",padx=12)
        cols=("category","document","status")
        tree=ttk.Treeview(win,columns=cols,show="headings",height=17)
        for c,h,w in [("category","التصنيف",190),("document","اسم الاستمارة / المستند",540),("status","حالة التنفيذ",180)]: tree.heading(c,text=h); tree.column(c,width=w,anchor="e")
        tree.pack(fill="both",expand=True,padx=12,pady=8)
        rows=[
          ("العاملون والعمالة","استمارة بيانات موظف / عامل","منفذ"),("العاملون والعمالة","كشف العاملين النشطين والمتوقفين","منفذ"),
          ("الحضور والانصراف","كشف الحضور والانصراف بالفترة","منفذ - تسجيل وبحث"),("المرتبات والأجور","مسير المرتبات الشهرية","منفذ - استحقاق"),
          ("المرتبات والأجور","مسير أجور العمالة اليومية","منفذ - حسب الحضور"),("المرتبات والأجور","إيصال استلام أجر / صرف جزئي","منفذ - مرتبط بقيد الصرف"),
          ("المرتبات والأجور","مفردات مرتب تفصيلية","يحتاج استكمال تنسيق مستقل"),("المرتبات والأجور","كشف إضافي ومكافآت وخصومات معتمد","يحتاج استكمال دورة اعتماد"),
          ("المرتبات والأجور","مخالصة نهاية خدمة","يحتاج استكمال"),("العملاء والمتدربون","استمارة تسجيل عميل / متدرب","مرتبط بنموذج التسجيل"),
          ("التشغيل والحجوزات","استمارة حجز / تشغيل","مرتبط بنموذج التشغيل"),("الاشتراكات والتدريب","إيصال اشتراك / حضور","مرتبط بنماذج الاشتراكات"),
          ("الخزينة والبنوك","سند قبض عام مرقم","منفذ - ترقيم وقيد يومية"),("الخزينة والبنوك","سند صرف عام مرقم","منفذ - ترقيم وقيد يومية"),
          ("الكباتن والمراكب","إيصال ريت الكابتن اليومي","مرتبط بدورة الكباتن"),("الكباتن والمراكب","إيصال أجر كابتن التجديف الشهري","مرتبط بدورة الكباتن"),
          ("الموردون والدائنون","كشف حساب مورد / أعمار الدائنين","مرتبط بالتقارير"),("المشتريات والمخازن","إذن إضافة / صرف مخزني","مرتبط بالمخزون"),
          ("الأصول الثابتة","بطاقة أصل ثابت / الإهلاك","مرتبط بسجل الأصول"),("الصيانة والمعدات","طلب صيانة واعتماد","منفذ"),
          ("التقارير المحاسبية","ميزان المراجعة / الأستاذ / القوائم","مرتبط بمركز التقارير"),("التقارير الإدارية","التقرير الإداري الشامل","مرتبط بمركز التقارير")]
        for row in rows: tree.insert("","end",values=row)
        actions=tk.Frame(win,bg="#EAF5FB"); actions.pack(fill="x",padx=12,pady=8)
        OarActionButton(actions,text="العاملون والمرتبات",command=lambda:(win.destroy(),self.show_staff_center()),bg="#279ACF",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="سندات القبض والصرف",command=lambda:(win.destroy(),self.show_treasury_vouchers()),bg="#279ACF",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="طلب صيانة جديد",command=lambda:(win.destroy(),self.show_maintenance_request_form())).pack(side="right",padx=4)
        OarActionButton(actions,text="التقارير المالية",command=lambda:(win.destroy(),self.show_financial_statement_report("ميزان المراجعة"))).pack(side="right",padx=4)
        OarActionButton(actions,text="طباعة فهرس الاستمارات",command=lambda:self.print_treeview(tree,"فهرس الاستمارات والطباعة")).pack(side="right",padx=4)
        OarActionButton(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)

    def show_treasury_vouchers(self):
        """Numbered general receipt/payment register, separate from revenue and expense source forms."""
        if not self.authorize("journals", "create"): return
        win=OarStandardToplevel(self); win.title("سندات القبض والصرف العامة"); win.geometry("1120x680"); win.minsize(900,560)
        tk.Label(win,text="سندات القبض والصرف العامة",bg="#003E68",fg="white",font=("Segoe UI",16,"bold"),pady=10).pack(fill="x")
        tk.Label(win,text="هذه السندات للعمليات المالية غير المسجلة مسبقاً في الإيرادات أو المصروفات؛ لا تستخدمها لتكرار حركة مسجلة في شاشة تشغيل أخرى.",bg="white",fg="#8A3B12",anchor="e",justify="right",wraplength=1050,pady=8).pack(fill="x",padx=10)
        cols=("no","date","type","party","desc","amount","cash","offset","journal","status")
        tree=ttk.Treeview(win,columns=cols,show="headings",height=18)
        for c,h,w in zip(cols,["رقم السند","التاريخ","النوع","الطرف","البيان","المبلغ","الخزينة / البنك","الحساب المقابل","قيد اليومية","الحالة"],[140,95,90,150,210,100,130,150,90,85]):
            tree.heading(c,text=h); tree.column(c,width=w,anchor="e")
        tree.pack(fill="both",expand=True,padx=10,pady=8)
        def refresh():
            tree.delete(*tree.get_children())
            for r in db.list_treasury_vouchers():
                typ="قبض" if r["voucher_type"]=="RECEIPT" else "صرف"
                tree.insert("","end",values=(r["voucher_no"],r["voucher_date"],typ,r["party_name"],r["description"],f'{r["amount"]:,.2f}',r["cash_account_name"],r["offset_account_name"],r["journal_id"],("ملغى" if r["status"]=="VOID" else "مرحل")))
        def cancel_selected():
            if not self.authorize("journals", "edit"): return
            sel=tree.selection()
            if not sel:
                messagebox.showwarning("اختر سنداً","حدد السند المراد إلغاؤه أولاً.",parent=win); return
            vals=tree.item(sel[0],"values")
            if vals[9]=="ملغى":
                messagebox.showinfo("حالة السند","هذا السند ملغى بالفعل.",parent=win); return
            rows=db.list_treasury_vouchers()
            rec=next((r for r in rows if r["voucher_no"]==vals[0]),None)
            if not rec: messagebox.showerror("خطأ","تعذر العثور على بيانات السند.",parent=win); return
            reason=simpledialog.askstring("إلغاء سند","اكتب سبب الإلغاء (إلزامي):",parent=win)
            if reason is None: return
            cancel_date=simpledialog.askstring("تاريخ الإلغاء","أدخل تاريخ الإلغاء بصيغة يوم-شهر-سنة:",initialvalue=date.today().strftime("%d-%m-%Y"),parent=win)
            if not cancel_date: return
            try:
                parsed=parse_user_date(cancel_date,"تاريخ الإلغاء").isoformat()
                result=db.cancel_treasury_voucher(rec["voucher_id"],parsed,reason,self.user["user_id"])
                refresh()
                messagebox.showinfo("تم إلغاء السند",f"السند: {result['voucher_no']}\nالقيد الأصلي: {result['original_journal_id']}\nقيد العكس: {result['reversal_journal_id']}\nتم الاحتفاظ بالسند والقيد الأصلي وإنشاء قيد عكسي مستقل.",parent=win)
            except Exception as exc:
                messagebox.showerror("تعذر إلغاء السند",str(exc),parent=win)
        def add(kind):
            dlg=OarStandardToplevel(win); dlg.title("إنشاء سند قبض عام" if kind=="RECEIPT" else "إنشاء سند صرف عام"); dlg.geometry("590x500"); dlg.grab_set()
            with self.conn() as c:
                accts=[(r["account_code"],r["account_name"]) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 ORDER BY account_code")]
                cash=[(code,name) for code,name in accts if code in {"101","102","103","104"}]
                others=[(code,f"{code} - {name}") for code,name in accts if code not in {"101","102","103","104"}]
            box=tk.Frame(dlg,bg="white",padx=16,pady=12); box.pack(fill="both",expand=True); widgets={}
            fields=[("التاريخ",date.today().strftime("%d-%m-%Y")),("اسم الطرف",""),("البيان",""),("المبلغ",""),("حساب الخزينة / البنك",[f"{c} - {n}" for c,n in cash]),("الحساب المقابل",[v for _,v in others]),("ملاحظات","")]
            for i,(label,value) in enumerate(fields):
                tk.Label(box,text=label,bg="white",anchor="e").grid(row=i,column=1,sticky="ew",pady=7)
                if isinstance(value,list): w=ttk.Combobox(box,values=value,state="readonly",justify="right"); w.set(value[0] if value else "")
                else: w=ttk.Entry(box,justify="right"); w.insert(0,value)
                w.grid(row=i,column=0,sticky="ew",padx=8); widgets[label]=w
            box.columnconfigure(0,weight=1)
            def save():
                try:
                    cd=widgets["حساب الخزينة / البنك"].get().split(" - ",1)[0]
                    od=widgets["الحساب المقابل"].get().split(" - ",1)[0]
                    result=db.create_treasury_voucher({"voucher_type":kind,"voucher_date":parse_user_date(widgets["التاريخ"].get(),"التاريخ").isoformat(),"party_name":widgets["اسم الطرف"].get(),"description":widgets["البيان"].get(),"amount":float(widgets["المبلغ"].get()),"cash_account_code":cd,"offset_account_code":od,"notes":widgets["ملاحظات"].get()},self.user["user_id"])
                    dlg.destroy(); refresh()
                    messagebox.showinfo("تم الترحيل",f"رقم السند: {result['voucher_no']}\nالمبلغ: {result['amount']:,.2f} جنيه\nرقم قيد اليومية: {result['journal_id']}\nتم ترحيل القيد المتوازن.",parent=win)
                except Exception as exc: messagebox.showerror("تعذر حفظ السند",str(exc),parent=dlg)
            OarActionButton(box,text="حفظ وترحيل السند",command=save,bg="#279ACF",fg="white",font=("Segoe UI",11,"bold")).grid(row=len(fields),column=0,pady=16,sticky="e")
            OarActionButton(box,text="إلغاء",command=dlg.destroy).grid(row=len(fields),column=1,pady=16,sticky="w")
        def staff_statement():
            sid=selected_staff_id()
            if sid is None: return
            try: report=db.get_staff_payroll_statement(sid)
            except Exception as exc: messagebox.showerror("تعذر عرض الكشف",str(exc),parent=win); return
            dlg=OarStandardToplevel(win); dlg.title("كشف حساب الموظف / العامل"); dlg.geometry("1000x600")
            person=report["staff"]
            tk.Label(dlg,text=f"كشف حساب: {person['full_name']}  |  {person['job_title']}",bg="#003E68",fg="white",font=("Segoe UI",14,"bold"),pady=9).pack(fill="x")
            totals=report["totals"]
            tk.Label(dlg,text=f"إجمالي المستحق: {totals['net']:,.2f} جنيه    |    المدفوع فعلياً: {totals['paid']:,.2f} جنيه    |    المتبقي: {totals['remaining']:,.2f} جنيه",font=("Segoe UI",11,"bold"),fg="#003E68").pack(pady=10)
            cs=("period","base","add","ded","net","paid","remain")
            t=ttk.Treeview(dlg,columns=cs,show="headings",height=12)
            for c,h,w in zip(cs,["الفترة","الأساسي","الإضافات","الخصومات","الصافي","المدفوع","المتبقي"],[190,110,100,100,110,110,110]): t.heading(c,text=h); t.column(c,width=w,anchor="e")
            t.pack(fill="both",expand=True,padx=12,pady=8)
            for r in report["payroll_lines"]: t.insert("","end",values=(f"{r['period_from']} إلى {r['period_to']}",f"{r['base_amount']:,.2f}",f"{r['additions']:,.2f}",f"{r['deductions']:,.2f}",f"{r['net_amount']:,.2f}",f"{r['paid_amount']:,.2f}",f"{r['remaining']:,.2f}"))
            OarActionButton(dlg,text="طباعة كشف الحساب",command=lambda:self.print_treeview(t,"كشف حساب العامل - "+person['full_name'])).pack(anchor="e",padx=12,pady=8)
            OarActionButton(dlg,text="إغلاق",command=dlg.destroy).pack(anchor="e",padx=12,pady=4)
            if not report["payroll_lines"]: tk.Label(dlg,text="لا توجد مسيرات أجور مسجلة لهذا العامل حتى الآن.",fg="#666").pack(pady=6)
        actions=tk.Frame(win,bg="#EAF5FB"); actions.pack(fill="x",padx=10,pady=8)
        OarActionButton(actions,text="سند قبض جديد",command=lambda:add("RECEIPT"),bg="#279ACF",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="سند صرف جديد",command=lambda:add("PAYMENT"),bg="#279ACF",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="إلغاء السند المحدد",command=cancel_selected,bg="#A83232",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="تحديث",command=refresh).pack(side="right",padx=4)
        OarActionButton(actions,text="طباعة الكشف",command=lambda:self.print_treeview(tree,"سجل سندات القبض والصرف")).pack(side="right",padx=4)
        OarActionButton(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def show_staff_center(self):
        """Staff register and printable personnel roster; payroll payment remains a separately posted cash transaction."""
        win=OarStandardToplevel(self); win.title("سجل العاملين والعمالة"); win.geometry("1080x650"); win.minsize(850,500)
        tk.Label(win,text="سجل العاملين والعمالة",bg="#003E68",fg="white",font=("Segoe UI",16,"bold"),pady=10).pack(fill="x")
        bar=tk.Frame(win,bg="#EAF5FB"); bar.pack(fill="x",padx=10,pady=8)
        cols=("name","type","job","wage_type","wage","phone","start")
        tree=ttk.Treeview(win,columns=cols,show="headings",height=16)
        labels={"name":"اسم العامل","type":"الفئة","job":"المسمى الوظيفي","wage_type":"نظام الأجر","wage":"الأجر المتفق","phone":"الهاتف","start":"تاريخ التعيين"}
        widths={"name":190,"type":110,"job":150,"wage_type":100,"wage":100,"phone":120,"start":110}
        for col in cols: tree.heading(col,text=labels[col]); tree.column(col,width=widths[col],anchor="e")
        tree.pack(fill="both",expand=True,padx=10,pady=5)
        def refresh():
            tree.delete(*tree.get_children())
            for r in db.list_staff_members():
                tree.insert("","end",iid=str(r["staff_id"]),values=(r["full_name"],r["staff_type"],r["job_title"],r["wage_type"],f'{r["agreed_wage"]:,.2f}',r.get("phone") or "",r.get("start_date") or ""))
        def add():
            dlg=OarStandardToplevel(win); dlg.title("تسجيل موظف أو عامل جديد"); dlg.geometry("570x560"); dlg.grab_set()
            fields=[("full_name","الاسم الكامل",""),("staff_type","الفئة",["موظف","عامل","فني","عمالة مؤقتة","عامل يومية","أخرى"]),("job_title","المسمى الوظيفي",""),("wage_type","نظام الأجر",["شهري","يومي","حسب المهمة"]),("agreed_wage","الأجر المتفق عليه","0"),("phone","رقم الهاتف",""),("start_date","تاريخ بدء العمل",date.today().strftime("%d-%m-%Y")),("notes","ملاحظات","")]
            widgets={}; box=tk.Frame(dlg,bg="white",padx=16,pady=12); box.pack(fill="both",expand=True)
            for i,(key,label,default) in enumerate(fields):
                tk.Label(box,text=label,bg="white",anchor="e",font=("Segoe UI",10,"bold")).grid(row=i,column=1,sticky="ew",pady=5)
                if isinstance(default,list):
                    w=ttk.Combobox(box,values=default,state="readonly",justify="right"); w.set(default[0])
                else: w=ttk.Entry(box,justify="right"); w.insert(0,default)
                w.grid(row=i,column=0,sticky="ew",padx=8,pady=5); widgets[key]=w
            box.columnconfigure(0,weight=1)
            def save():
                try:
                    v={k:w.get().strip() for k,w in widgets.items()}
                    v["agreed_wage"]=float(v["agreed_wage"] or 0)
                    if v["start_date"]: v["start_date"]=parse_user_date(v["start_date"],"تاريخ بدء العمل").isoformat()
                    db.add_staff_member(v,self.user["user_id"]); refresh(); dlg.destroy()
                    messagebox.showinfo("تم الحفظ","تم تسجيل بيانات العامل بنجاح.",parent=win)
                except Exception as exc: messagebox.showerror("تعذر الحفظ",str(exc),parent=dlg)
            OarActionButton(box,text="حفظ بيانات العامل",command=save,bg="#279ACF",fg="white",font=("Segoe UI",11,"bold"),padx=18,pady=8).grid(row=len(fields),column=0,pady=14,sticky="e")
            OarActionButton(box,text="إلغاء",command=dlg.destroy).grid(row=len(fields),column=1,pady=14,sticky="w")
        def selected_staff_id():
            sel=tree.selection()
            if not sel:
                messagebox.showwarning("اختيار عامل","اختر العامل أولاً.",parent=win); return None
            return int(sel[0])
        def edit_staff():
            sid=selected_staff_id()
            if sid is None:return
            rec=next((x for x in db.list_staff_members() if x["staff_id"]==sid),None)
            if not rec:return
            dlg=OarStandardToplevel(win); dlg.title("تعديل بيانات العامل"); dlg.geometry("520x430"); dlg.grab_set()
            box=tk.Frame(dlg,bg="white",padx=16,pady=12); box.pack(fill="both",expand=True)
            specs=[("full_name","الاسم",rec["full_name"]),("staff_type","الفئة",["موظف","عامل","فني","عمالة مؤقتة","عامل يومية","أخرى"]),("job_title","المسمى الوظيفي",rec["job_title"]),("wage_type","نظام الأجر",["شهري","يومي","حسب المهمة"]),("agreed_wage","الأجر المتفق",str(rec["agreed_wage"])),("phone","الهاتف",rec.get("phone") or ""),("notes","ملاحظات",rec.get("notes") or "")]
            widgets={}
            for i,(key,label,value) in enumerate(specs):
                tk.Label(box,text=label,bg="white",anchor="e").grid(row=i,column=1,sticky="ew",pady=6)
                if isinstance(value,list):
                    w=ttk.Combobox(box,values=value,state="readonly",justify="right"); w.set(rec[key])
                else:
                    w=ttk.Entry(box,justify="right"); w.insert(0,value)
                w.grid(row=i,column=0,sticky="ew",padx=8); widgets[key]=w
            active=tk.IntVar(value=int(rec["active"]))
            ttk.Checkbutton(box,text="عامل نشط",variable=active).grid(row=len(specs),column=0,sticky="e",pady=8)
            box.columnconfigure(0,weight=1)
            def save_edit():
                try:
                    v={k:w.get().strip() for k,w in widgets.items()}; v["agreed_wage"]=float(v["agreed_wage"] or 0); v["active"]=active.get()
                    db.update_staff_member(sid,v,self.user["user_id"]); refresh(); dlg.destroy()
                except Exception as exc: messagebox.showerror("تعذر التعديل",str(exc),parent=dlg)
            OarActionButton(box,text="حفظ التعديلات",command=save_edit,bg="#279ACF",fg="white").grid(row=len(specs)+1,column=0,pady=12,sticky="e")
            OarActionButton(box,text="إلغاء",command=dlg.destroy).grid(row=len(specs)+1,column=1,pady=12,sticky="w")
        def attendance_form():
            staff=db.list_staff_members(active_only=True)
            if not staff:
                messagebox.showinfo("الحضور","لا يوجد عاملون نشطون.",parent=win); return
            dlg=OarStandardToplevel(win); dlg.title("تسجيل الحضور والانصراف"); dlg.geometry("560x430"); dlg.grab_set()
            box=tk.Frame(dlg,bg="white",padx=16,pady=12); box.pack(fill="both",expand=True)
            names=[f"{x['staff_id']} - {x['full_name']}" for x in staff]; fields={}
            specs=[("العامل",names),("التاريخ",date.today().strftime("%d-%m-%Y")),("الحالة",["حاضر","غائب","إجازة","مأمورية"]),("وقت الحضور","08:00"),("وقت الانصراف","16:00"),("ساعات إضافية","0"),("ملاحظات","")]
            for i,(label,default) in enumerate(specs):
                tk.Label(box,text=label,bg="white",anchor="e").grid(row=i,column=1,sticky="ew",pady=5)
                if isinstance(default,list): w=ttk.Combobox(box,values=default,state="readonly",justify="right"); w.set(default[0])
                else: w=ttk.Entry(box,justify="right"); w.insert(0,default)
                w.grid(row=i,column=0,sticky="ew",padx=8); fields[label]=w
            box.columnconfigure(0,weight=1)
            def save_att():
                try:
                    sid=int(fields["العامل"].get().split(" - ",1)[0]); day=parse_user_date(fields["التاريخ"].get(),"التاريخ").isoformat()
                    db.save_staff_attendance({"staff_id":sid,"attendance_date":day,"status":fields["الحالة"].get(),"check_in":fields["وقت الحضور"].get(),"check_out":fields["وقت الانصراف"].get(),"overtime_hours":float(fields["ساعات إضافية"].get() or 0),"notes":fields["ملاحظات"].get()},self.user["user_id"])
                    messagebox.showinfo("تم الحفظ","تم حفظ الحضور والانصراف.",parent=dlg); dlg.destroy()
                except Exception as exc: messagebox.showerror("تعذر الحفظ",str(exc),parent=dlg)
            OarActionButton(box,text="حفظ الحضور",command=save_att,bg="#279ACF",fg="white").grid(row=len(specs),column=0,pady=12,sticky="e")
            OarActionButton(box,text="إلغاء",command=dlg.destroy).grid(row=len(specs),column=1,pady=12,sticky="w")
        def attendance_report():
            dlg=OarStandardToplevel(win); dlg.title("كشف الحضور والانصراف"); dlg.geometry("1000x560")
            top=tk.Frame(dlg,bg="#EAF5FB"); top.pack(fill="x",padx=8,pady=8)
            a=ttk.Entry(top,width=14,justify="right"); a.insert(0,date.today().replace(day=1).isoformat()); a.pack(side="right",padx=4)
            b=ttk.Entry(top,width=14,justify="right"); b.insert(0,date.today().isoformat()); b.pack(side="right",padx=4)
            cols=("date","name","status","in","out","overtime","notes"); t=ttk.Treeview(dlg,columns=cols,show="headings")
            for c,h,w in zip(cols,["التاريخ","العامل","الحالة","الحضور","الانصراف","إضافي","ملاحظات"],[110,190,100,90,90,80,220]): t.heading(c,text=h); t.column(c,width=w,anchor="e")
            t.pack(fill="both",expand=True,padx=8,pady=8)
            def load():
                try:
                    start=parse_user_date(a.get(),"من تاريخ").isoformat(); end=parse_user_date(b.get(),"إلى تاريخ").isoformat(); t.delete(*t.get_children())
                    for r in db.list_staff_attendance(start,end): t.insert("","end",values=(r['attendance_date'],r['full_name'],r['status'],r.get('check_in') or '',r.get('check_out') or '',r['overtime_hours'],r.get('notes') or ''))
                except Exception as exc: messagebox.showerror("تعذر عرض الحضور",str(exc),parent=dlg)
            bar2=tk.Frame(dlg,bg="#EAF5FB"); bar2.pack(fill="x",padx=8,pady=6)
            OarActionButton(bar2,text="بحث / تحديث",command=load).pack(side="right",padx=4)
            OarActionButton(bar2,text="طباعة الكشف",command=lambda:self.print_treeview(t,"كشف الحضور والانصراف")).pack(side="right",padx=4)
            OarActionButton(bar2,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(t,"كشف الحضور والانصراف")).pack(side="right",padx=4)
            OarActionButton(bar2,text="إغلاق",command=dlg.destroy).pack(side="left",padx=4)
            load()
        def payroll_center():
            dlg=OarStandardToplevel(win); dlg.title("مسيرات المرتبات والأجور"); dlg.geometry("1000x620")
            top=tk.Frame(dlg,bg="#EAF5FB"); top.pack(fill="x",padx=8,pady=8)
            tk.Label(top,text="من تاريخ",bg="#EAF5FB").pack(side="right"); d1=ttk.Entry(top,width=13,justify="right"); d1.insert(0,date.today().replace(day=1).strftime("%d-%m-%Y")); d1.pack(side="right",padx=4)
            tk.Label(top,text="إلى تاريخ",bg="#EAF5FB").pack(side="right"); d2=ttk.Entry(top,width=13,justify="right"); d2.insert(0,date.today().strftime("%d-%m-%Y")); d2.pack(side="right",padx=4)
            cols=("id","period","count","due","paid","remaining","status")
            grid=ttk.Treeview(dlg,columns=cols,show="headings",height=15)
            for c,h,w in zip(cols,["رقم المسير","الفترة","عدد العاملين","المستحق","المدفوع","المتبقي","الحالة"],[90,200,100,120,120,120,100]): grid.heading(c,text=h); grid.column(c,width=w,anchor="e")
            grid.pack(fill="both",expand=True,padx=8,pady=8)
            def refresh_payroll():
                grid.delete(*grid.get_children())
                for r in db.list_staff_payroll(): grid.insert("","end",iid=str(r["payroll_id"]),values=(r["payroll_id"],f"{r['period_from']} - {r['period_to']}",r["staff_count"],f"{r['total_due']:,.2f}",f"{r['total_paid']:,.2f}",f"{r['total_due']-r['total_paid']:,.2f}",r["status"]))
            def create_run():
                try:
                    a=parse_user_date(d1.get(),"من تاريخ").isoformat(); b=parse_user_date(d2.get(),"إلى تاريخ").isoformat()
                    task_amounts={}; additions={}; deductions={}
                    for person in db.list_staff_members(active_only=True):
                        key=str(person["staff_id"])
                        if person["wage_type"]=="حسب المهمة":
                            value=simpledialog.askfloat("أجر حسب المهمة",f"أدخل إجمالي أجر المهام المعتمد لـ {person['full_name']} خلال الفترة:",parent=dlg,minvalue=0)
                            if value is None:return
                            task_amounts[key]=value
                        extra=simpledialog.askfloat("إضافات ومكافآت",f"إجمالي الإضافات والمكافآت لـ {person['full_name']} (إن لم توجد اتركها صفر):",parent=dlg,minvalue=0,initialvalue=0.0)
                        if extra is None:return
                        deduction=simpledialog.askfloat("الخصومات",f"إجمالي الخصومات المعتمدة لـ {person['full_name']} (إن لم توجد اتركها صفر):",parent=dlg,minvalue=0,initialvalue=0.0)
                        if deduction is None:return
                        additions[key]=extra; deductions[key]=deduction
                    pid=db.create_staff_payroll({"period_from":a,"period_to":b,"payroll_date":b,"task_amounts":task_amounts,"additions":additions,"deductions":deductions},self.user["user_id"]); refresh_payroll()
                    messagebox.showinfo("تم إنشاء المسير",f"تم إنشاء المسير رقم {pid} وترحيل قيد الاستحقاق. الأجر اليومي محسوب من أيام الحضور، وأجر المهمة والإضافات والخصومات أدخلت واعتمدت في المسير.",parent=dlg)
                except Exception as exc: messagebox.showerror("تعذر إنشاء المسير",str(exc),parent=dlg)
            def show_lines():
                sel=grid.selection()
                if not sel: messagebox.showwarning("اختيار مسير","اختر مسيراً.",parent=dlg); return
                pid=int(sel[0]); lines=db.get_staff_payroll_lines(pid)
                sub=OarStandardToplevel(dlg); sub.title(f"تفاصيل المسير {pid}"); sub.geometry("900x520")
                cs=("line","name","job","wage","due","paid","remain"); t=ttk.Treeview(sub,columns=cs,show="headings")
                for c,h in zip(cs,["البند","العامل","الوظيفة","نظام الأجر","الصافي","المدفوع","المتبقي"]): t.heading(c,text=h); t.column(c,width=120,anchor="e")
                t.pack(fill="both",expand=True,padx=8,pady=8)
                for x in lines: t.insert("","end",iid=str(x["line_id"]),values=(x["line_id"],x["full_name"],x["job_title"],x["wage_type"],f"{x['net_amount']:,.2f}",f"{x['paid_amount']:,.2f}",f"{x['net_amount']-x['paid_amount']:,.2f}"))
                def pay_line():
                    chosen=t.selection()
                    if not chosen: messagebox.showwarning("اختيار بند","اختر بند العامل.",parent=sub); return
                    line_id=int(chosen[0]); line=next(x for x in lines if x["line_id"]==line_id)
                    amount=simpledialog.askfloat("صرف الأجر",f"المتبقي للعامل {line['full_name']}: {line['net_amount']-line['paid_amount']:,.2f} جنيه\nأدخل مبلغ الصرف:",parent=sub,minvalue=0.01)
                    if amount is None:return
                    try:
                        result=db.pay_staff_payroll_line({"line_id":line_id,"payment_date":date.today().isoformat(),"amount":amount,"payment_account_code":"101"},self.user["user_id"])
                        receipt_win=OarStandardToplevel(sub); receipt_win.title("إيصال استلام أجر"); receipt_win.geometry("620x360")
                        tk.Label(receipt_win,text="OARSAIL PLATINUM 2026",font=("Segoe UI",15,"bold"),fg="#003E68").pack(pady=8)
                        tk.Label(receipt_win,text="إيصال استلام أجر",font=("Segoe UI",14,"bold")).pack(pady=4)
                        receipt_text=f"رقم الإيصال: {result['receipt_no']}\nاسم المستلم: {result['staff_name']}\nالمبلغ: {result['amount']:,.2f} جنيه\nتاريخ الصرف: {date.today().strftime('%d-%m-%Y')}\nوسيلة الصرف: نقداً - الصندوق\nرقم قيد اليومية: {result['journal_id']}\nتوقيع المستلم: ____________________    اعتماد: ____________________"
                        receipt_cols=("field","value"); receipt_tree=ttk.Treeview(receipt_win,columns=receipt_cols,show="headings",height=6)
                        receipt_tree.heading("field",text="البيان"); receipt_tree.heading("value",text="التفاصيل")
                        receipt_tree.column("field",width=170,anchor="e"); receipt_tree.column("value",width=390,anchor="e")
                        receipt_tree.pack(fill="both",expand=True,padx=14,pady=8)
                        for label,value in [("رقم الإيصال",result['receipt_no']),("اسم المستلم",result['staff_name']),("المبلغ",f"{result['amount']:,.2f} جنيه"),("تاريخ الصرف",date.today().strftime('%d-%m-%Y')),("وسيلة الصرف","نقداً - الصندوق"),("رقم قيد اليومية",result['journal_id']),("توقيع المستلم","____________________")]: receipt_tree.insert("","end",values=(label,value))
                        receipt_actions=tk.Frame(receipt_win); receipt_actions.pack(fill="x",padx=12,pady=8)
                        OarActionButton(receipt_actions,text="طباعة الإيصال",command=lambda:self.print_treeview(receipt_tree,"إيصال استلام أجر")).pack(side="right")
                        OarActionButton(receipt_actions,text="إغلاق",command=receipt_win.destroy).pack(side="right",padx=6)
                        lines[:]=db.get_staff_payroll_lines(pid); t.delete(*t.get_children())
                        for x in lines: t.insert("","end",iid=str(x["line_id"]),values=(x["line_id"],x["full_name"],x["job_title"],x["wage_type"],f"{x['net_amount']:,.2f}",f"{x['paid_amount']:,.2f}",f"{x['net_amount']-x['paid_amount']:,.2f}"))
                        refresh_payroll()
                    except Exception as exc: messagebox.showerror("تعذر الصرف",str(exc),parent=sub)
                OarActionButton(sub,text="صرف نقدي وإصدار إيصال",command=pay_line,bg="#279ACF",fg="white").pack(anchor="e",padx=8,pady=8)
                OarActionButton(sub,text="إغلاق",command=sub.destroy).pack(anchor="e",padx=8,pady=4)
            OarActionButton(top,text="إنشاء مسير للفترة",command=create_run,bg="#279ACF",fg="white").pack(side="right",padx=8)
            OarActionButton(top,text="تفاصيل / صرف / إيصالات",command=show_lines).pack(side="right",padx=8)
            OarActionButton(top,text="إغلاق",command=dlg.destroy).pack(side="left",padx=8)
            refresh_payroll()
        actions=tk.Frame(win,bg="#EAF5FB"); actions.pack(fill="x",padx=10,pady=8)
        OarActionButton(actions,text="تسجيل موظف / عامل",command=add,bg="#279ACF",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="تعديل / إيقاف عامل",command=edit_staff).pack(side="right",padx=4)
        OarActionButton(actions,text="تسجيل الحضور والانصراف",command=attendance_form).pack(side="right",padx=4)
        OarActionButton(actions,text="كشف الحضور",command=attendance_report).pack(side="right",padx=4)
        OarActionButton(actions,text="مسيرات المرتبات والأجور",command=payroll_center).pack(side="right",padx=4)
        OarActionButton(actions,text="كشف حساب العامل",command=staff_statement).pack(side="right",padx=4)
        OarActionButton(actions,text="السلف والمخالصة",command=self.show_staff_settlement_center,bg="#279ACF",fg="white").pack(side="right",padx=4)
        OarActionButton(actions,text="تحديث",command=refresh).pack(side="right",padx=4)
        OarActionButton(actions,text="طباعة كشف العاملين",command=lambda:self.print_treeview(tree,"كشف العاملين والعمالة")).pack(side="right",padx=4)
        OarActionButton(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"كشف العاملين والعمالة")).pack(side="right",padx=4)
        OarActionButton(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def show_maintenance_request_form(self):
        """Create a maintenance request and open a printable A4 approval form."""
        if not self.authorize("expenses", "create"):
            return
        fields=[
            ("request_date","تاريخ الطلب","text",None,date.today().strftime("%d-%m-%Y")),
            ("equipment_name","اسم المعدة / المركب","text",None,""),
            ("equipment_code","كود المعدة (اختياري)","text",None,""),
            ("fault_description","وصف العطل بالتفصيل","memo",None,""),
            ("requester_name","اسم طالب الصيانة","text",None,self.user.get("display_name") or self.user.get("username") or ""),
            ("proposed_amount","المبلغ المقترح (جنيه)","text",None,"0"),
            ("required_parts","قطع الغيار المطلوبة","memo",None,""),
            ("technical_notes","ملاحظات فنية / عروض أسعار","memo",None,"")]
        def save(values, dialog):
            try:
                request_date=parse_user_date(values["request_date"],"تاريخ الطلب").isoformat()
                payload={**values,"request_date":request_date}
                rid=db.add_maintenance_request(payload,self.user["user_id"])
                dialog.destroy()
                self.print_maintenance_request({**payload,"request_id":rid})
                messagebox.showinfo("تم التسجيل",f"تم حفظ طلب الصيانة رقم {rid} ويمكن طباعة استمارته.",parent=self)
            except Exception as exc:
                messagebox.showerror("تعذر حفظ طلب الصيانة",str(exc),parent=dialog)
        try:
            form=FormDialog(self,"طلب صيانة معدة / مركب",fields,save,width=980)
            form.transient(self); form.lift(); form.focus_force()
            return form
        except Exception as exc:
            messagebox.showerror("طلب صيانة",f"تعذر فتح نموذج طلب الصيانة: {exc}",parent=self)
            return None

    def print_maintenance_request(self, request):
        import html, tempfile
        esc=lambda value: html.escape(str(value or ""))
        amount=f"{float(request.get('proposed_amount') or 0):,.2f} جنيه"
        labels=[
            ("رقم الطلب",request.get("request_id")),("تاريخ الطلب",request.get("request_date")),
            ("المعدة / المركب",request.get("equipment_name")),("كود المعدة",request.get("equipment_code")),
            ("طالب الصيانة",request.get("requester_name")),("المبلغ المقترح",amount),
            ("وصف العطل",request.get("fault_description")),("قطع الغيار اللازمة",request.get("required_parts")),
            ("ملاحظات فنية",request.get("technical_notes"))]
        rows="".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k,v in labels)
        doc=f"""<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>طلب صيانة</title>
        <style>body{{font-family:Arial;margin:28px;color:#111}}h2,h3{{text-align:center}}table{{width:100%;border-collapse:collapse}}
        th,td{{border:1px solid #555;padding:10px;text-align:right;vertical-align:top}}th{{width:25%;background:#e7f3fa}}
        .approval{{display:flex;gap:24px;margin-top:55px}}.approval div{{width:50%;height:115px;border:1px solid #333;padding:12px}}
        @media print{{@page{{size:A4;margin:14mm}}}}</style>
        <h2>OARSAIL PLATINUM 2026</h2><h3>استمارة طلب صيانة معدة / مركب</h3>
        <table>{rows}</table><section class="approval">
        <div><b>موافقة المدير المالي والإداري</b><br><br>الاسم والتوقيع: __________________<br>التاريخ: __________</div>
        <div><b>موافقة مجلس الإدارة</b><br><br>الاسم والتوقيع: __________________<br>التاريخ: __________</div></section>
        <script>window.onload=()=>window.print()</script></html>"""
        fd,path=tempfile.mkstemp(prefix="oarsail_maintenance_",suffix=".html")
        with os.fdopen(fd,"w",encoding="utf-8") as f:f.write(doc)
        webbrowser.open(Path(path).as_uri())

    def add_custody_item(self):
        if not self.authorize("fixed_assets", "create"): return
        fields=[("name","اسم الأصل / المعدة","text",None,""),("owner","المالك / الجهة","text",None,""),("category","الفئة","text",None,""),("quantity","العدد","text",None,"1"),("received","تاريخ الاستلام","text",None,date.today().isoformat()),("location","موقع العهدة","text",None,""),("condition","الحالة","text",None,"سليم"),("document","رقم محضر الاستلام","text",None,""),("notes","ملاحظات","memo",None,"")]
        def save(v):
            item_id=db.register_custody_item({"item_name":v["name"],"owner_name":v["owner"],"category":v["category"],"quantity":v["quantity"],"received_date":parse_user_date(v["received"],"تاريخ الاستلام").isoformat(),"location":v["location"],"condition":v["condition"],"document_ref":v["document"],"notes":v["notes"]},self.user["user_id"])
            messagebox.showinfo("تم التسجيل",f"تم تسجيل العهدة رقم {item_id}. لم يُنشأ أي قيد محاسبي لأنها من ممتلكات الغير.",parent=self)
            self.open_workspace_page("سجل الأمانات وممتلكات الغير","custody")
        self.dialog("تسجيل أمانة / ممتلكات الغير — دون ترحيل محاسبي",fields,save)

    def return_selected_custody_item(self):
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("رد العهدة","حدد العهدة المراد ردها أولاً.",parent=self)
        vals=tree.item(tree.selection()[0],"values")
        if not vals or not str(vals[0]).isdigit(): return
        fields=[("date","تاريخ الرد","text",None,date.today().isoformat())]
        def save(v):
            db.return_custody_item(int(vals[0]),parse_user_date(v["date"],"تاريخ الرد").isoformat(),self.user["user_id"])
            self.open_workspace_page("سجل الأمانات وممتلكات الغير","custody")
        self.dialog("إثبات رد العهدة",fields,save)

    def add_asset(self):
        if not self.authorize("fixed_assets", "create"):
            return
        with self.conn() as c:
            asset_accounts=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='ASSET' AND is_active=1 AND account_code IN ('1501','1502','1503','1504') ORDER BY account_code")]
            contra=c.execute("SELECT account_code,account_name FROM accounts WHERE account_code='1591' AND is_active=1").fetchone()
            expenses=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='EXPENSE' AND is_active=1 ORDER BY account_code")]
            payment_accounts=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='ASSET' AND is_active=1 AND account_code IN ('101','102','103','104') ORDER BY account_code")]
        asset_labels=[account_display_label(r["account_code"],r["account_name"]) for r in asset_accounts]
        expense_labels=[account_display_label(r["account_code"],r["account_name"]) for r in expenses]
        payment_labels=[account_display_label(r["account_code"],r["account_name"]) for r in payment_accounts]
        if not asset_labels or not expense_labels or not contra or not payment_labels:
            return messagebox.showerror("الأصول","حسابات الأصل أو مجمع الإهلاك أو السداد غير مكتملة.",parent=self)
        mode_labels={"إنشاء قيد اقتناء جديد":"POST","ربط بقيد اقتناء مرحّل سابقاً":"LINK","إثبات أصل تاريخي مقابل تسوية الأرصدة الافتتاحية":"OPEN"}
        fields=[("code","كود الأصل (اختياري)","text",None,""),
                ("name","اسم الأصل","text",None,""),
                ("category","الفئة","text",None,""),
                ("quantity","الكمية","text",None,"1"),
                ("acquisition_date","تاريخ الورود / الاقتناء","text",None,date.today().isoformat()),
                ("cost","تكلفة الاقتناء الرأسمالية","text",None,""),
                ("market_value","القيمة السوقية الحالية (جنيه)","text",None,""),
                ("valuation_date","تاريخ آخر تقييم سوقي","text",None,date.today().isoformat()),
                ("location","موقع الأصل","text",None,""),
                ("condition_status","حالة الأصل","text",None,"جديد / جيد / يحتاج صيانة"),
                ("custodian","المسؤول عن العهدة","text",None,""),
                ("residual","القيمة المتبقية","text",None,"0"),
                ("life","العمر الإنتاجي بالشهور","text",None,""),
                ("asset_account","حساب الأصل","combo",asset_labels,asset_labels[0]),
                ("depreciation_account","حساب مجمع الإهلاك","combo",[account_display_label(contra["account_code"],contra["account_name"])],account_display_label(contra["account_code"],contra["account_name"])),
                ("expense_account","حساب مصروف الإهلاك","combo",expense_labels,next((x for x in expense_labels if x.startswith("5600 -")),expense_labels[0])),
                ("posting_mode","طريقة إثبات الاقتناء","combo",list(mode_labels),"إثبات أصل تاريخي مقابل تسوية الأرصدة الافتتاحية"),
                ("payment_account","حساب السداد عند إنشاء قيد جديد","combo",payment_labels,payment_labels[0]),
                ("existing_journal_id","رقم قيد الاقتناء المرحّل عند اختيار الربط","text",None,""),
                ("depreciation_start_date","تاريخ بدء الإهلاك (إن اختلف)","text",None,""),
                ("notes","ملاحظات ومستندات الاقتناء","memo",None,"")]
        def save(v):
            ac=next((r["account_code"] for r in asset_accounts if account_display_label(r["account_code"],r["account_name"])==v["asset_account"]),None)
            ec=next((r["account_code"] for r in expenses if account_display_label(r["account_code"],r["account_name"])==v["expense_account"]),None)
            dc=contra["account_code"]
            pay=next((r["account_code"] for r in payment_accounts if account_display_label(r["account_code"],r["account_name"])==v["payment_account"]),None)
            dd=parse_user_date(v["acquisition_date"],"تاريخ الاقتناء").isoformat()
            dep_start=parse_user_date(v["depreciation_start_date"],"تاريخ بدء الإهلاك").isoformat() if v.get("depreciation_start_date","").strip() else ("" if mode_labels.get(v["posting_mode"])=="OPEN" else dd)
            result=db.register_fixed_asset({
                "asset_code":v["code"],"asset_name":v["name"],"category":v["category"],
                "quantity":v["quantity"],"acquisition_date":dd,"acquisition_cost":v["cost"],"market_value":v.get("market_value") or v["cost"],
                "valuation_date":parse_user_date(v["valuation_date"],"تاريخ آخر تقييم سوقي").isoformat(),
                "location":v["location"],"condition_status":v["condition_status"],"custodian":v["custodian"],
                "residual_value":v["residual"],"useful_life_months":v["life"],
                "asset_account_code":ac,"depreciation_account_code":dc,
                "depreciation_expense_account_code":ec,"posting_mode":mode_labels.get(v["posting_mode"]),
                "payment_account_code":pay,"existing_journal_id":v["existing_journal_id"],
                "depreciation_start_date":dep_start,"notes":v["notes"]},self.user["user_id"])
            messagebox.showinfo("تم تسجيل الأصل",f'تم تسجيل الأصل رقم {result["asset_id"]}.\nالقيد رقم {result["journal_id"]}.\n'+("تم إنشاء قيد افتتاحي مقابل حساب 3090." if result.get("opening_balance") else ("تم إنشاء قيد الاقتناء الآن." if result["acquisition_posted"] else "تم ربط القيد السابق دون إنشاء حركة نقدية جديدة.")),parent=self)
        self.dialog("تسجيل أصل ثابت وربطه بدفتر اليومية",fields,save)

    def dispose_selected_fixed_asset(self):
        if not self.authorize("fixed_assets", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("استبعاد أصل","حدد الأصل المراد استبعاده أولاً.",parent=self)
        vals=tree.item(tree.selection()[0],"values")
        if not vals or not str(vals[0]).isdigit(): return
        asset_id=int(vals[0])
        with self.conn() as c:
            accounts=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='ASSET' AND is_active=1 AND account_code IN ('101','102','103','104') ORDER BY account_code")]
            asset=c.execute("SELECT asset_name FROM fixed_assets WHERE asset_id=? AND is_active=1",(asset_id,)).fetchone()
        if not asset: return messagebox.showerror("استبعاد أصل","الأصل غير موجود أو سبق استبعاده.",parent=self)
        labels=[account_display_label(r["account_code"],r["account_name"]) for r in accounts]
        fields=[("date","تاريخ البيع / الاستبعاد","text",None,date.today().isoformat()),
                ("proceeds","متحصلات البيع بالجنيه (صفر عند الاستبعاد دون مقابل)","text",None,"0"),
                ("account","حساب تحصيل المتحصلات عند البيع","combo",labels,labels[0] if labels else None),
                ("reason","سبب الاستبعاد / بيانات البيع","memo",None,"")]
        def save(v):
            amount=float(v["proceeds"] or 0)
            code=next((r["account_code"] for r in accounts if account_display_label(r["account_code"],r["account_name"])==v["account"]),None)
            result=db.dispose_fixed_asset(asset_id,parse_user_date(v["date"],"تاريخ الاستبعاد").isoformat(),amount,code if amount else None,v["reason"],self.user["user_id"])
            messagebox.showinfo("تم استبعاد الأصل",f"تم استبعاد {asset['asset_name']} وإنشاء القيد رقم {result['journal_id']}.\nصافي القيمة الدفترية: {result['carrying_amount']:.2f}\nربح البيع: {result['gain']:.2f}\nخسارة الاستبعاد: {result['loss']:.2f}",parent=self)
            self.open_workspace_page("سجل الأصول والمعدات وأسعار الشراء","assets")
        self.dialog(f"بيع / استبعاد الأصل رقم {asset_id} — {asset['asset_name']}",fields,save)

    def add_selected_asset_maintenance(self):
        if not self.authorize("fixed_assets", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("صيانة الأصل","حدد الأصل المراد تسجيل صيانته أولاً.",parent=self)
        vals=tree.item(tree.selection()[0],"values")
        if not vals or not str(vals[0]).isdigit(): return
        asset_id=int(vals[0])
        with self.conn() as c:
            asset=c.execute("SELECT asset_name FROM fixed_assets WHERE asset_id=? AND is_active=1",(asset_id,)).fetchone()
            expenses=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='EXPENSE' AND is_active=1 ORDER BY account_code")]
            payments=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='ASSET' AND is_active=1 AND account_code IN ('101','102','103','104') ORDER BY account_code")]
        if not asset: return messagebox.showerror("صيانة الأصل","الأصل غير موجود أو غير نشط.",parent=self)
        exp_labels=[account_display_label(r["account_code"],r["account_name"]) for r in expenses]
        pay_labels=[account_display_label(r["account_code"],r["account_name"]) for r in payments]
        fields=[("date","تاريخ الصيانة","text",None,date.today().isoformat()),
            ("kind","نوع الصيانة","combo",["وقائية","إصلاح عطل","فحص","أخرى"],"إصلاح عطل"),
            ("description","وصف أعمال الصيانة","memo",None,""),
            ("vendor","اسم الورشة / المورد","text",None,""),
            ("cost","التكلفة المدفوعة بالجنيه","text",None,"0"),
            ("expense","حساب مصروف الصيانة","combo",exp_labels,next((x for x in exp_labels if x.startswith("5200")),exp_labels[0] if exp_labels else None)),
            ("payment","حساب السداد","combo",pay_labels,pay_labels[0] if pay_labels else None),
            ("notes","ملاحظات","memo",None,"")]
        kinds={"وقائية":"PREVENTIVE","إصلاح عطل":"REPAIR","فحص":"INSPECTION","أخرى":"OTHER"}
        def save(v):
            exp_code=next((r["account_code"] for r in expenses if account_display_label(r["account_code"],r["account_name"])==v["expense"]),None)
            pay_code=next((r["account_code"] for r in payments if account_display_label(r["account_code"],r["account_name"])==v["payment"]),None)
            result=db.add_fixed_asset_maintenance({"asset_id":asset_id,"service_date":parse_user_date(v["date"],"تاريخ الصيانة").isoformat(),
                "maintenance_type":kinds.get(v["kind"],"OTHER"),"description":v["description"],"vendor_name":v["vendor"],
                "cost":float(v["cost"] or 0),"expense_account_code":exp_code,"payment_account_code":pay_code,"notes":v["notes"]},self.user["user_id"])
            messagebox.showinfo("تم تسجيل الصيانة",f"تم تسجيل الصيانة للأصل {asset['asset_name']} وإنشاء القيد رقم {result['journal_id']}.",parent=self)
            self.open_workspace_page("سجل الأصول والمعدات وأسعار الشراء","assets")
        self.dialog(f"تسجيل صيانة الأصل — {asset['asset_name']}",fields,save)

    def show_fixed_asset_maintenance(self):
        if not self.authorize("fixed_assets", "view"):
            return
        report=db.fixed_asset_maintenance_report()
        if not report["rows"]:
            return messagebox.showinfo("سجل الصيانة","لا توجد عمليات صيانة مسجلة.",parent=self)
        lines=[f"{r['service_date']} | {r['asset_name']} | {r['description']} | {r['vendor_name']} | {r['cost']:.2f} جنيه | قيد {r['journal_id']}" for r in report["rows"]]
        messagebox.showinfo("سجل تكاليف صيانة الأصول","\n".join(lines)+f"\n\nعدد العمليات: {report['count']}\nإجمالي التكلفة: {report['total_cost']:.2f} جنيه",parent=self)

    def show_selected_asset_valuations(self):
        if not self.authorize("fixed_assets", "view"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("سجل التقييمات","حدد الأصل المطلوب أولاً.",parent=self)
        vals=tree.item(tree.selection()[0],"values")
        if not vals or not str(vals[0]).isdigit(): return
        report=db.fixed_asset_valuation_report(int(vals[0]))
        if not report["rows"]:
            return messagebox.showinfo("سجل التقييمات","لا توجد تقييمات مسجلة لهذا الأصل.",parent=self)
        lines=[]
        for r in report["rows"]:
            lines.append(f"{r['valuation_date']} | {r['market_value']:.2f} جنيه | {r['valuation_basis'] or 'غير محدد'} | {r['appraiser_name'] or 'جهة التقييم غير مسجلة'}")
        messagebox.showinfo("التاريخ الكامل لتقييمات الأصل","\n".join(lines)+f"\n\nعدد التقييمات: {report['count']}",parent=self)

    def show_fixed_asset_disposals(self):
        if not self.authorize("fixed_assets", "view"):
            return
        report=db.fixed_asset_disposal_report()
        rows=report["rows"]
        if not rows:
            return messagebox.showinfo("تقرير الاستبعادات","لا توجد أصول مستبعدة مسجلة.",parent=self)
        lines=[f"{r['disposal_date']} | {r['asset_name']} | متحصلات {r['proceeds']:.2f} | قيمة دفترية {r['carrying_amount']:.2f} | ربح {r['gain_amount']:.2f} | خسارة {r['loss_amount']:.2f} | قيد {r['journal_id']}" for r in rows]
        messagebox.showinfo("تقرير الأصول المستبعدة", "\n".join(lines)+f"\n\nإجمالي المتحصلات: {report['total_proceeds']:.2f}\nإجمالي الأرباح: {report['total_gain']:.2f}\nإجمالي الخسائر: {report['total_loss']:.2f}",parent=self)

    def show_fixed_asset_statistics(self):
        if not self.authorize("fixed_assets", "view"):
            return
        try:
            report = db.fixed_asset_statistics(date.today().isoformat())
        except Exception as exc:
            return messagebox.showerror("إحصائية الأصول والمعدات", str(exc), parent=self)
        win = OarStandardToplevel(self)
        win.title("إحصائية الأصول والمعدات والعهد")
        win.geometry("1180x700")
        win.minsize(900, 560)
        win.configure(bg="#DDF0FB")
        win.transient(self)
        header = tk.Frame(win, bg="#D7EBF8", highlightbackground="#A9CDE4", highlightthickness=1)
        header.pack(fill="x", padx=10, pady=10)
        tk.Label(header, text=f"إحصائية الأصول والمعدات حتى {report['as_of_date']}",
                 bg="#D7EBF8", fg="#073B70", font=("Segoe UI", 15, "bold")).pack(anchor="e", padx=12, pady=8)
        cards = tk.Frame(win, bg="#DDF0FB")
        cards.pack(fill="x", padx=8, pady=(0, 8))
        card_data = [
            ("عدد الأصول المملوكة", f"{report['asset_count']:,}"),
            ("إجمالي الكميات", f"{report['asset_quantity']:,.2f}"),
            ("تكلفة الاقتناء", f"{report['acquisition_cost']:,.2f} ج"),
            ("القيمة السوقية", f"{report['market_value']:,.2f} ج"),
            ("القيمة الدفترية للأصول المرتبطة", f"{report['net_book_value_linked']:,.2f} ج"),
            ("أصول تحتاج ربط قيد اقتناء", f"{report['unlinked_asset_count']:,}"),
            ("أصناف معدات بالمخزون", f"{report['equipment_item_types']:,} / كمية {report['equipment_quantity']:,.2f}"),
            ("أنواع عهد وأمانات لدى الأكاديمية", f"{report['custody_item_types']:,} / كمية {report['custody_quantity']:,.2f}"),
        ]
        for idx, (label, value) in enumerate(card_data):
            box = tk.Frame(cards, bg="#FFFFFF", highlightbackground="#A9CDE4", highlightthickness=1)
            box.grid(row=idx // 4, column=idx % 4, sticky="nsew", padx=3, pady=3)
            cards.columnconfigure(idx % 4, weight=1)
            tk.Label(box, text=label, bg="#FFFFFF", fg="#617585", font=("Segoe UI", 9, "bold"),
                     wraplength=220, justify="right").pack(anchor="e", padx=8, pady=(7, 1))
            tk.Label(box, text=value, bg="#FFFFFF", fg="#073B70", font=("Segoe UI", 12, "bold"),
                     wraplength=240, justify="right").pack(anchor="e", padx=8, pady=(1, 7))
        tabs = ttk.Notebook(win)
        tabs.pack(fill="both", expand=True, padx=10, pady=5)
        asset_tab = tk.Frame(tabs, bg="white")
        category_tab = tk.Frame(tabs, bg="white")
        equipment_tab = tk.Frame(tabs, bg="white")
        custody_tab = tk.Frame(tabs, bg="white")
        tabs.add(asset_tab, text="الأصول المملوكة وتواريخ وأسعار الاقتناء")
        tabs.add(category_tab, text="ملخص حسب التصنيف")
        tabs.add(equipment_tab, text="معدات المخزون")
        tabs.add(custody_tab, text="العهد والأمانات")
        def add_table(parent, columns, rows, widths):
            frame = tk.Frame(parent, bg="white")
            frame.pack(fill="both", expand=True, padx=6, pady=6)
            tree = ttk.Treeview(frame, columns=columns, show="headings")
            for col, heading, width in zip(columns, columns, widths):
                tree.heading(col, text=heading, anchor="e")
                tree.column(col, width=width, anchor="e", stretch=True)
            y = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
            x = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
            tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
            tree.grid(row=0, column=0, sticky="nsew")
            y.grid(row=0, column=1, sticky="ns")
            x.grid(row=1, column=0, sticky="ew")
            frame.rowconfigure(0, weight=1); frame.columnconfigure(0, weight=1)
            for row in rows:
                tree.insert("", "end", values=row)
            return tree
        add_table(asset_tab,
            ("رقم", "الكود", "اسم الأصل / المعدة", "التصنيف", "الكمية", "تاريخ الاقتناء", "تكلفة الاقتناء", "القيمة السوقية", "صافي القيمة الدفترية", "الموقع", "المسؤول", "حالة الربط"),
            [(a['asset_id'],a.get('asset_code') or '',a['asset_name'],a.get('category') or 'غير مصنف',a.get('quantity') or 0,a.get('acquisition_date') or '',
              f"{float(a.get('acquisition_cost') or 0):,.2f}",f"{float(a.get('market_value') or 0):,.2f}",
              (f"{a['net_book_value']:,.2f}" if a.get('net_book_value') is not None else 'غير محسوب'),a.get('location') or '',a.get('custodian') or '',a.get('acquisition_link_status') or '') for a in report['assets']],
            (55,90,190,120,65,105,110,110,130,110,110,150))
        add_table(category_tab,
            ("التصنيف", "عدد الأصول", "إجمالي الكمية", "تكلفة الاقتناء", "القيمة السوقية"),
            [(r['category'],r['asset_count'],r['quantity'],f"{r['acquisition_cost']:,.2f}",f"{r['market_value']:,.2f}") for r in report['categories']],
            (220,100,110,150,150))
        add_table(equipment_tab,
            ("رقم", "اسم المعدة", "الكمية", "الوحدة", "الحالة", "ملاحظات"),
            [(r['equipment_id'],r['equipment_name'],r['quantity'],r.get('unit') or '',r.get('condition_status') or '',r.get('notes') or '') for r in report['equipment']],
            (60,240,100,100,120,300))
        add_table(custody_tab,
            ("رقم", "العهدة", "المالك", "التصنيف", "الكمية", "تاريخ الاستلام", "الموقع", "الحالة"),
            [(r['custody_id'],r['item_name'],r['owner_name'],r.get('category') or '',r['quantity'],r['received_date'],r.get('location') or '',r.get('condition') or '') for r in report['custody']],
            (60,180,150,120,70,110,120,120))
        note = tk.Label(win, text=report['note'], bg="#DDF0FB", fg="#617585", anchor="e", justify="right", wraplength=1120)
        note.pack(fill="x", padx=12, pady=(0, 5))
        OarActionButton(win, text="إغلاق", command=win.destroy, bg="#279ACF", fg="white", font=("Segoe UI", 10, "bold"),
                  padx=18, pady=5).pack(pady=(0, 10))
        apply_rtl_widget_tree(win)

    def edit_selected_fixed_asset_metadata(self):
        if not self.authorize("fixed_assets", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("تعديل الأصل","حدد أصلاً من القائمة أولاً.",parent=self)
        vals=tree.item(tree.selection()[0],"values")
        if not vals or not str(vals[0]).isdigit():
            return messagebox.showwarning("تعديل الأصل","تعذر قراءة رقم الأصل المحدد.",parent=self)
        asset_id=int(vals[0])
        with self.conn() as c:
            row=c.execute("SELECT * FROM fixed_assets WHERE asset_id=?",(asset_id,)).fetchone()
        if not row:
            return messagebox.showerror("تعديل الأصل","الأصل المحدد غير موجود.",parent=self)
        fields=[("name","اسم الأصل / المعدة","text",None,row["asset_name"]),
                ("category","الفئة","text",None,row["category"] or ""),
                ("quantity","العدد","text",None,str(row["quantity"])),
                ("market_value","القيمة السوقية الحالية","text",None,str(row["market_value"] or row["acquisition_cost"] or 0)),
                ("valuation_date","تاريخ آخر تقييم","text",None,str(row["valuation_date"] or row["acquisition_date"] or "")),
                ("valuation_basis","أساس التقييم / مصدر السعر","text",None,""),
                ("appraiser_name","اسم المقيم / الجهة","text",None,""),
                ("location","موقع الأصل","text",None,str(row["location"] or "")),
                ("condition_status","حالة الأصل","text",None,str(row["condition_status"] or "")),
                ("custodian","المسؤول عن العهدة","text",None,str(row["custodian"] or "")),
                ("notes","ملاحظات","memo",None,row["notes"] or "")]
        def save(v):
            db.update_fixed_asset_register(asset_id,{"asset_name":v["name"],"category":v["category"],"quantity":v["quantity"],"market_value":v["market_value"],"valuation_date":parse_user_date(v["valuation_date"],"تاريخ آخر تقييم").isoformat(),
                "valuation_basis":v["valuation_basis"],"appraiser_name":v["appraiser_name"],
                "location":v["location"],"condition_status":v["condition_status"],"custodian":v["custodian"],"notes":v["notes"]},self.user["user_id"])
            self.open_workspace_page("الأصول الثابتة","assets")
        self.dialog(f'تعديل بيانات الأصل رقم {asset_id} — دون تغيير القيد أو التكلفة',fields,save)

    def add_attendance(self):
        if not self.can_write(): return
        with self.conn() as c: sales=c.execute("""SELECT s.sale_id,s.customer_name,p.plan_name,p.sessions_count,
            s.sessions_used,s.sale_date,s.expiry_date FROM subscription_sales s
            JOIN subscription_plans p USING(plan_id)
            WHERE s.status='ACTIVE' AND s.sessions_used<p.sessions_count
            AND (s.expiry_date IS NULL OR date(s.expiry_date)>=date('now'))
            ORDER BY date(s.sale_date) DESC,s.sale_id DESC""").fetchall()
        opts={f'{r["sale_id"]} | {r["customer_name"]} | {r["plan_name"]} | المتبقي {r["sessions_count"]-r["sessions_used"]} | ينتهي {r["expiry_date"] or "غير محدد"}':dict(r) for r in sales}
        if not opts: return messagebox.showinfo("لا توجد اشتراكات","لا توجد اشتراكات نشطة.")
        fields=[("sale","الاشتراك","combo",list(opts),None),("date","تاريخ الجلسة","text",None,date.today().isoformat()),
                ("activity","النشاط","text",None,"ROWING"),("notes","ملاحظات","text",None,"")]
        def handler(v):
            s=opts[v["sale"]]
            attendance_day=parse_user_date(v["date"],"تاريخ الجلسة").isoformat()
            if s["sessions_used"]>=s["sessions_count"]: raise ValueError("تم استهلاك كل الجلسات.")
            if s["expiry_date"] and attendance_day>s["expiry_date"]:
                raise ValueError("تاريخ الجلسة بعد انتهاء صلاحية الاشتراك.")
            if attendance_day<s["sale_date"]:
                raise ValueError("لا يمكن تسجيل جلسة قبل تاريخ بيع الاشتراك.")
            with self.conn() as c:
                c.execute("BEGIN IMMEDIATE")
                current=c.execute("""SELECT s.sessions_used,s.status,p.sessions_count,s.expiry_date,s.sale_date
                    FROM subscription_sales s JOIN subscription_plans p USING(plan_id)
                    WHERE s.sale_id=?""",(s["sale_id"],)).fetchone()
                if not current or current["status"]!="ACTIVE" or current["sessions_used"]>=current["sessions_count"]:
                    raise ValueError("الاشتراك لم يعد نشطًا أو استُهلكت جلساته.")
                if current["expiry_date"] and attendance_day>current["expiry_date"]:
                    raise ValueError("انتهت صلاحية الاشتراك قبل تاريخ الجلسة.")
                if attendance_day<current["sale_date"]:
                    raise ValueError("تاريخ الجلسة يسبق تاريخ الاشتراك.")
                c.execute("INSERT INTO subscription_attendance(sale_id,attendance_date,activity_name,notes,created_by) VALUES(?,?,?,?,?)",
                          (s["sale_id"],attendance_day,v["activity"],v["notes"],self.user["user_id"]))
                used=current["sessions_used"]+1
                status="COMPLETED" if used>=s["sessions_count"] else "ACTIVE"
                c.execute("UPDATE subscription_sales SET sessions_used=?,status=? WHERE sale_id=?",(used,status,s["sale_id"]))
                db.audit(c,self.user["user_id"],"ATTENDANCE","subscription_sales",s["sale_id"])
        self.dialog("تسجيل جلسة اشتراك",fields,handler)

    def unified_journal_page(self, parent):
        """Date-filtered unified journal with debit and credit sides displayed in parallel."""
        parent.configure(bg="#DDF0FB")
        navy, pale, border = "#073B70", "#DDF5FC", "#A9CDE4"
        toolbar=tk.Frame(parent,bg="#D7EBF8",highlightbackground=border,highlightthickness=1)
        toolbar.pack(fill="x",padx=10,pady=(10,5))
        ttk.Label(toolbar,text="من تاريخ").pack(side="right",padx=(10,4),pady=6)
        today=date.today()
        from_var=tk.StringVar(value=today.replace(day=1).strftime("%d-%m-%Y"))
        from_entry=ttk.Entry(toolbar,textvariable=from_var,width=13,justify="center")
        from_entry.pack(side="right",padx=3,pady=5)
        ttk.Label(toolbar,text="إلى تاريخ").pack(side="right",padx=(10,4),pady=6)
        to_var=tk.StringVar(value=today.strftime("%d-%m-%Y"))
        to_entry=ttk.Entry(toolbar,textvariable=to_var,width=13,justify="center")
        to_entry.pack(side="right",padx=3,pady=5)
        ttk.Label(toolbar,text="حالة القيد").pack(side="right",padx=(10,4),pady=6)
        status_var=tk.StringVar(value="الكل")
        status_combo=ttk.Combobox(toolbar,textvariable=status_var,state="readonly",width=14,
                                  values=("الكل","مرحّل فقط","غير مرحّل فقط"),justify="right")
        status_combo.pack(side="right",padx=3,pady=5)
        ttk.Label(toolbar,text="بحث").pack(side="right",padx=(10,4),pady=6)
        search_var=tk.StringVar()
        search_entry=ttk.Entry(toolbar,textvariable=search_var,width=22,justify="right")
        search_entry.pack(side="right",padx=3,pady=5)

        note=tk.Label(parent,
            text="يعرض كل قيد بجانبين متقابلين: الحساب ومبلغ المدين، ثم مبلغ الدائن والحساب. في القيود المركبة تتم محاذاة السطور للعرض فقط؛ ويظل إجمالي المدين مساوياً لإجمالي الدائن هو أساس التوازن.",
            bg="#DDF0FB",fg="#49697E",font=("Segoe UI",9),anchor="e",justify="right",wraplength=1200)
        note.pack(fill="x",padx=12,pady=(2,5))

        summary=tk.Frame(parent,bg="#EAF5FC",highlightbackground=border,highlightthickness=1)
        summary.pack(fill="x",padx=10,pady=(0,6))
        debit_total_var=tk.StringVar(value="0.00")
        credit_total_var=tk.StringVar(value="0.00")
        difference_var=tk.StringVar(value="0.00")
        count_var=tk.StringVar(value="0")
        for caption,var in (("عدد القيود",count_var),("إجمالي المدين",debit_total_var),
                            ("إجمالي الدائن",credit_total_var),("الفرق",difference_var)):
            block=tk.Frame(summary,bg="#EAF5FC")
            block.pack(side="right",padx=18,pady=6)
            tk.Label(block,text=caption,bg="#EAF5FC",fg="#42657D",font=("Segoe UI",9,"bold")).pack(anchor="e")
            tk.Label(block,textvariable=var,bg="#EAF5FC",fg=navy,font=("Segoe UI",11,"bold")).pack(anchor="e")

        # The column sequence is intentionally reversed for Arabic RTL reading:
        # rightmost is debit amount, then debit account, credit amount/account, date.
        columns=("description","status","journal_id","journal_date",
                 "credit_account","credit_amount","debit_account","debit_amount")
        headers={"description":"البيان","status":"الحالة","journal_id":"رقم القيد",
                 "journal_date":"التاريخ","credit_account":"الحساب الدائن",
                 "credit_amount":"مبلغ الدائن","debit_account":"الحساب المدين",
                 "debit_amount":"مبلغ المدين"}
        widths={"description":230,"status":75,"journal_id":85,"journal_date":100,
                "credit_account":190,"credit_amount":120,"debit_account":190,"debit_amount":120}
        shell=tk.Frame(parent,bg="#DDF0FB",highlightbackground=border,highlightthickness=1)
        shell.pack(fill="both",expand=True,padx=10,pady=(0,7))
        style=ttk.Style()
        style.configure("UnifiedJournal.Treeview",rowheight=27,font=("Segoe UI",9),
                        background="#FFFFFF",fieldbackground="#FFFFFF",foreground="#17364D")
        style.configure("UnifiedJournal.Treeview.Heading",font=("Segoe UI",9,"bold"),
                        background="#D9EAF5",foreground="#123B5A",relief="flat")
        tree=ttk.Treeview(shell,columns=columns,show="headings",style="UnifiedJournal.Treeview")
        tree.tag_configure("row_even",background="#DDF5FC")
        tree.tag_configure("row_odd",background="#FFFFFF")
        tree.tag_configure("unposted",foreground="#9B2626")
        tree.tag_configure("entry_first",font=("Segoe UI",9,"bold"))
        vbar=ttk.Scrollbar(shell,orient="vertical",command=tree.yview)
        hbar=ttk.Scrollbar(shell,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=vbar.set,xscrollcommand=hbar.set)
        tree.grid(row=0,column=0,sticky="nsew"); vbar.grid(row=0,column=1,sticky="ns"); hbar.grid(row=1,column=0,sticky="ew")
        shell.rowconfigure(0,weight=1); shell.columnconfigure(0,weight=1)
        for col in columns:
            tree.heading(col,text=headers[col])
            tree.column(col,width=widths[col],anchor="e",stretch=col in ("description","debit_account","credit_account"))

        cached=[]
        row_to_journal={}
        def load_entries():
            try:
                d1=parse_user_date(from_var.get(),"من تاريخ").isoformat()
                d2=parse_user_date(to_var.get(),"إلى تاريخ").isoformat()
                if d1>d2: raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
            except Exception as exc:
                messagebox.showerror("فترة غير صحيحة",str(exc),parent=parent)
                return
            try:
                with self.conn() as c:
                    raw=c.execute("""SELECT j.journal_id,j.journal_date,j.transaction_type,j.description,j.is_posted,
                        l.line_id,l.account_code,a.account_name,l.debit,l.credit
                        FROM journal_entries j
                        LEFT JOIN journal_lines l ON l.journal_id=j.journal_id
                        LEFT JOIN accounts a ON a.account_code=l.account_code
                        WHERE date(j.journal_date)>=date(?) AND date(j.journal_date)<=date(?)
                        ORDER BY date(j.journal_date) DESC,j.journal_id DESC,l.line_id""",(d1,d2)).fetchall()
            except Exception as exc:
                messagebox.showerror("تعذر قراءة دفتر اليومية",str(exc),parent=parent)
                return
            groups={}
            for r in raw:
                jid=int(r["journal_id"])
                if jid not in groups:
                    groups[jid]={"journal_id":jid,"journal_date":r["journal_date"],
                        "transaction_type":r["transaction_type"],"description":r["description"],
                        "is_posted":int(r["is_posted"]),"debits":[],"credits":[],"total_debit":0.0,"total_credit":0.0}
                if r["line_id"] is not None:
                    line={"account_code":r["account_code"],"account_name":r["account_name"],
                          "amount":round(float(r["debit"] or 0),2) if float(r["debit"] or 0)>0 else round(float(r["credit"] or 0),2)}
                    if float(r["debit"] or 0)>0:
                        groups[jid]["debits"].append(line); groups[jid]["total_debit"]+=float(r["debit"] or 0)
                    if float(r["credit"] or 0)>0:
                        groups[jid]["credits"].append(line); groups[jid]["total_credit"]+=float(r["credit"] or 0)
            cached.clear()
            for group in groups.values():
                group["total_debit"]=round(group["total_debit"],2)
                group["total_credit"]=round(group["total_credit"],2)
                group["difference"]=round(group["total_debit"]-group["total_credit"],2)
                cached.append(group)
            render()

        def render(*_args):
            term=search_var.get().strip().casefold()
            selected_status=status_var.get()
            tree.delete(*tree.get_children())
            row_to_journal.clear()
            shown=[]
            for group in cached:
                if selected_status=="مرحّل فقط" and not group["is_posted"]: continue
                if selected_status=="غير مرحّل فقط" and group["is_posted"]: continue
                searchable=" ".join((str(group["journal_id"]),str(group["journal_date"]),
                    str(group["transaction_type"]),str(group["description"]),
                    " ".join(f"{x['account_code']} {x['account_name']}" for x in group["debits"]+group["credits"]))).casefold()
                if term and term not in searchable: continue
                shown.append(group)
            total_debit=round(sum(x["total_debit"] for x in shown),2)
            total_credit=round(sum(x["total_credit"] for x in shown),2)
            debit_total_var.set(f"{total_debit:,.2f} جنيه")
            credit_total_var.set(f"{total_credit:,.2f} جنيه")
            difference_var.set(f"{(total_debit-total_credit):,.2f} جنيه")
            count_var.set(str(len(shown)))
            visible_index=0
            for group in shown:
                debit_lines=group["debits"]
                credit_lines=group["credits"]
                line_count=max(len(debit_lines),len(credit_lines),1)
                for index in range(line_count):
                    debit=debit_lines[index] if index<len(debit_lines) else None
                    credit=credit_lines[index] if index<len(credit_lines) else None
                    values=(group["description"],"مرحّل" if group["is_posted"] else "غير مرحّل",
                        group["journal_id"],display_user_date(group["journal_date"]),
                        (f"{credit['account_code']} - {credit['account_name']}" if credit else ""),
                        (f"{credit['amount']:,.2f}" if credit else ""),
                        (f"{debit['account_code']} - {debit['account_name']}" if debit else ""),
                        (f"{debit['amount']:,.2f}" if debit else ""))
                    iid=f"j{group['journal_id']}_l{index}"
                    tags=["row_even" if visible_index%2==0 else "row_odd"]
                    if not group["is_posted"]: tags.append("unposted")
                    if index==0: tags.append("entry_first")
                    tree.insert("","end",iid=iid,values=values,tags=tuple(tags))
                    row_to_journal[iid]=group["journal_id"]
                    visible_index+=1

        def show_selected_detail():
            selected=tree.selection()
            if not selected:
                messagebox.showwarning("اختيار قيد","اختر سطراً من القيد أولاً.",parent=parent)
                return
            jid=row_to_journal.get(selected[0])
            if jid is not None: self.show_unified_journal_detail(jid)

        actions=tk.Frame(parent,bg="#DDF0FB")
        actions.pack(fill="x",padx=10,pady=(0,8))
        def button(label,command,color="#147DB5"):
            fill="#EAF6FC" if color!="#16833D" else "#EAF8EE"
            frame=tk.Frame(actions,bg=color,highlightbackground=border,highlightthickness=1)
            frame.pack(side="right",padx=3)
            OarActionButton(frame,text=label,command=command,bg=fill,fg=navy,
                activebackground="#C7E8F8",font=("Segoe UI",9,"bold"),padx=9,pady=4,
                relief="ridge",bd=1).pack(padx=1,pady=1)
        button("عرض الفترة",load_entries)
        button("تحديث",load_entries)
        button("عرض تفاصيل القيد",show_selected_detail)
        if self.user and self.user.get("role")=="admin":
            button("قيد يومية يدوي",lambda:(self.add_manual_journal(),load_entries()),"#16833D")
        button("تصدير Excel",lambda:self.export_treeview_xlsx(tree,"دفتر اليومية الموحد"),"#16833D")
        button("طباعة / PDF",lambda:self.print_treeview(tree,"دفتر اليومية الموحد"))
        tree.bind("<Double-1>",lambda _event:show_selected_detail())
        search_var.trace_add("write",render)
        status_var.trace_add("write",render)
        load_entries()
        self.current_workspace_tree=tree
        self.current_workspace_columns=list(columns)

    def show_unified_journal_detail(self, journal_id):
        """Open a full journal voucher with its date, description and balanced sides."""
        with self.conn() as c:
            head=c.execute("SELECT journal_id,journal_date,transaction_type,description,is_posted FROM journal_entries WHERE journal_id=?",
                           (int(journal_id),)).fetchone()
            if not head:
                messagebox.showwarning("القيد غير موجود","تعذر العثور على القيد المحدد.",parent=self); return
            lines=c.execute("""SELECT l.line_id,l.account_code,a.account_name,l.debit,l.credit
                FROM journal_lines l JOIN accounts a ON a.account_code=l.account_code
                WHERE l.journal_id=? ORDER BY l.line_id""",(int(journal_id),)).fetchall()
        debits=[r for r in lines if float(r["debit"] or 0)>0]
        credits=[r for r in lines if float(r["credit"] or 0)>0]
        total_debit=round(sum(float(r["debit"] or 0) for r in debits),2)
        total_credit=round(sum(float(r["credit"] or 0) for r in credits),2)
        win=OarStandardToplevel(self); win.title(f"القيد رقم {journal_id} - دفتر اليومية الموحد")
        win.geometry("1050x560"); win.minsize(850,430); win.configure(bg="#EAF5FC")
        top=tk.Frame(win,bg="#EAF5FC"); top.pack(fill="x",padx=14,pady=12)
        tk.Label(top,text=f"قيد اليومية رقم {journal_id}",bg="#EAF5FC",fg="#073B70",font=("Segoe UI",15,"bold")).pack(anchor="e")
        tk.Label(top,text=f"التاريخ: {display_user_date(head['journal_date'])}    |    النوع: {head['transaction_type']}    |    الحالة: {'مرحّل' if head['is_posted'] else 'غير مرحّل'}",
                 bg="#EAF5FC",fg="#365D75",font=("Segoe UI",10)).pack(anchor="e",pady=3)
        tk.Label(top,text=f"البيان: {head['description']}",bg="#EAF5FC",fg="#17364D",font=("Segoe UI",10,"bold"),wraplength=950,justify="right").pack(anchor="e")
        cols=("description","credit_account","credit_amount","debit_amount","debit_account")
        hdr={"description":"ملاحظات السطر","credit_account":"الحساب الدائن","credit_amount":"مبلغ الدائن","debit_amount":"مبلغ المدين","debit_account":"الحساب المدين"}
        frame=tk.Frame(win,bg="#FFFFFF",highlightbackground="#A9CDE4",highlightthickness=1); frame.pack(fill="both",expand=True,padx=14,pady=8)
        detail=ttk.Treeview(frame,columns=cols,show="headings")
        for col in cols:
            detail.heading(col,text=hdr[col]); detail.column(col,width=200 if "account" in col else 130,anchor="e")
        vs=ttk.Scrollbar(frame,orient="vertical",command=detail.yview); detail.configure(yscrollcommand=vs.set)
        detail.grid(row=0,column=0,sticky="nsew"); vs.grid(row=0,column=1,sticky="ns")
        frame.rowconfigure(0,weight=1); frame.columnconfigure(0,weight=1)
        for index in range(max(len(debits),len(credits),1)):
            d=debits[index] if index<len(debits) else None
            cr=credits[index] if index<len(credits) else None
            detail.insert("","end",values=("",f"{cr['account_code']} - {cr['account_name']}" if cr else "",
                f"{float(cr['credit']):,.2f}" if cr else "",f"{float(d['debit']):,.2f}" if d else "",
                f"{d['account_code']} - {d['account_name']}" if d else ""))
        footer=tk.Frame(win,bg="#DDF0FB"); footer.pack(fill="x",padx=14,pady=(0,12))
        tk.Label(footer,text=f"إجمالي المدين: {total_debit:,.2f} جنيه",bg="#DDF0FB",fg="#0C6B38",font=("Segoe UI",11,"bold")).pack(side="right",padx=14)
        tk.Label(footer,text=f"إجمالي الدائن: {total_credit:,.2f} جنيه",bg="#DDF0FB",fg="#073B70",font=("Segoe UI",11,"bold")).pack(side="right",padx=14)
        diff=round(total_debit-total_credit,2)
        tk.Label(footer,text=f"الفرق: {diff:,.2f} جنيه",bg="#DDF0FB",fg="#0C6B38" if abs(diff)<0.01 else "#B51F25",font=("Segoe UI",11,"bold")).pack(side="right",padx=14)
        OarActionButton(footer,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(detail,f"قيد اليومية {journal_id}"),bg="#EAF8EE",fg="#075985").pack(side="left",padx=3)
        OarActionButton(footer,text="طباعة / PDF",command=lambda:self.print_treeview(detail,f"قيد اليومية {journal_id}"),bg="#EAF6FC",fg="#075985").pack(side="left",padx=3)
        OarActionButton(footer,text="إغلاق",command=win.destroy,bg="#075985",fg="white").pack(side="left",padx=6)

    def show_journal_lines(self,tree):
        """Open the full journal voucher with date, debit/credit sides and totals."""
        item=tree.focus() or (tree.selection()[0] if tree.selection() else None)
        if not item:
            return messagebox.showwarning("تفاصيل القيد","حدد قيداً من دفتر اليومية أولاً.",parent=self)
        values=tree.item(item,"values")
        try: journal_id=int(values[0])
        except (TypeError,ValueError,IndexError):
            return messagebox.showerror("تفاصيل القيد","تعذر قراءة رقم القيد المحدد.",parent=self)
        return self.show_unified_journal_detail(journal_id)

    def day_close_page(self,parent):
        """Operational daily close and controlled accounting-period close/reopen screen."""
        shell=ttk.Frame(parent,padding=14); shell.pack(fill="both",expand=True)
        ttk.Label(shell,text="مراجعة الإقفال اليومي والفترات المحاسبية",font=("Segoe UI",15,"bold")).pack(anchor="e",pady=(0,8))
        ttk.Label(shell,text="لن يسمح النظام بالإقفال قبل استكمال أجور الكباتن ومراجعة توازن دفتر اليومية وسلامة قاعدة البيانات.",foreground="#526B7D",wraplength=1050).pack(anchor="e",pady=(0,10))
        form=ttk.Frame(shell); form.pack(fill="x",pady=6)
        ttk.Label(form,text="من تاريخ").pack(side="right",padx=5)
        start=ttk.Entry(form,width=14,justify="right"); start.insert(0,date.today().replace(day=1).strftime("%d-%m-%Y")); start.pack(side="right",padx=4)
        ttk.Label(form,text="إلى تاريخ").pack(side="right",padx=5)
        end=ttk.Entry(form,width=14,justify="right"); end.insert(0,date.today().strftime("%d-%m-%Y")); end.pack(side="right",padx=4)
        status=tk.Text(shell,height=11,wrap="word",font=("Segoe UI",10),background="#F7FAFC",foreground="#17324D",relief="solid",borderwidth=1)
        status.pack(fill="x",pady=8)
        status.tag_configure("rtl",justify="right")
        periods=ttk.Treeview(shell,columns=("id","from","to","status","closed_at","note"),show="headings",height=7)
        for col,label,width in (("id","رقم","55"),("from","من","110"),("to","إلى","110"),("status","الحالة","90"),("closed_at","وقت الإقفال","150"),("note","ملاحظات","360")):
            periods.heading(col,text=label); periods.column(col,width=int(width),anchor="e")
        periods.pack(fill="both",expand=True,pady=8)

        def selected_range():
            d1=parse_user_date(start.get(),"تاريخ البداية"); d2=parse_user_date(end.get(),"تاريخ النهاية")
            if d1>d2: raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
            return d1.isoformat(),d2.isoformat()

        def refresh_periods():
            periods.delete(*periods.get_children())
            for row in db.list_accounting_periods():
                periods.insert("","end",iid=str(row["period_id"]),values=(row["period_id"],display_user_date(row["date_from"]),display_user_date(row["date_to"]),"مغلقة" if row["status"]=="CLOSED" else "مفتوحة",row.get("closed_at") or "",row.get("note") or ""))

        def review():
            try:
                d1,d2=selected_range()
                lines=[f"مراجعة الفترة من {display_user_date(d1)} إلى {display_user_date(d2)}"]
                cursor=__import__('datetime').datetime.strptime(d1,"%Y-%m-%d").date()
                finish=__import__('datetime').datetime.strptime(d2,"%Y-%m-%d").date()
                missing=[]
                from datetime import timedelta
                while cursor<=finish:
                    readiness=db.get_day_close_readiness(cursor.isoformat())
                    if not readiness["ready"]:
                        missing.append(f"{display_user_date(cursor.isoformat())}: عمليات كاياك بلا ريت {len(readiness['missing_kayak_rates'])} / أجور كاياك غير مصروفة نقدًا {len(readiness['missing_kayak_payments'])} / ريت التجديف تشغيلي فقط ولا يتطلب قيد أجر")
                    cursor+=timedelta(days=1)
                control=db.posted_period_control(d1,d2)
                integrity=db.accounting_integrity_review(d1,d2)
                reconciliation=db.collection_account_reconciliation(d1,d2)
                mismatches=[x for x in reconciliation if x["status"]!="مطابق"]
                lines += [f"فحص أجور الكباتن: {'سليم' if not missing else 'يتطلب استكمال'}"]
                lines += missing or ["لا توجد عمليات كاياك أو تجديف ناقصة الأجور."]
                lines += [f"عدد القيود المرحلة: {control['posted_entries']}",f"قيود غير مرحلة: {control['unposted_entries']}",f"قيود غير متوازنة: {control['unbalanced_posted_entries']}",f"فرق المدين والدائن: {control['difference']:,.2f} ج.م",f"سلامة SQLite: {integrity['sqlite_integrity']}",f"مخالفات العلاقات: {len(integrity['foreign_key_violations'])}",f"حسابات بتصنيف غير صحيح: {len(integrity['invalid_accounts'])}",f"فروق المطابقة النقدية/البنكية: {len(mismatches)}"]
                lines += [f"الحساب {x['account_code']}: فرق {x['difference']:,.2f} ج.م" for x in mismatches]
                ready=(not missing and control['unposted_entries']==0 and control['unbalanced_posted_entries']==0 and abs(control['difference'])<=0.009 and integrity['ok'] and not mismatches)
                lines.append("النتيجة: جاهز للإقفال" if ready else "النتيجة: غير جاهز للإقفال")
                status.delete("1.0","end"); status.insert("end","\n".join(lines),"rtl")
                return ready
            except Exception as exc:
                messagebox.showerror("مراجعة الإقفال",str(exc)); return False

        def close_period():
            if not self.authorize("journals","create"): return
            if not review(): return
            try:
                d1,d2=selected_range()
                note=simpledialog.askstring("ملاحظات الإقفال","اكتب ملاحظة الإقفال (اختياري):",parent=self)
                if note is None: return
                pid=db.close_accounting_period_checked(d1,d2,self.user["user_id"],note)
                messagebox.showinfo("الإقفال المحاسبي",f"تم إقفال الفترة بنجاح. رقم الإقفال: {pid}")
                refresh_periods(); review()
            except Exception as exc: messagebox.showerror("تعذر الإقفال",str(exc))

        def reopen_period():
            if not self.authorize("journals","create"): return
            selected=periods.selection()
            if not selected:
                messagebox.showwarning("إعادة فتح الفترة","حدد فترة مغلقة من القائمة أولًا."); return
            reason=simpledialog.askstring("إعادة فتح الفترة","اكتب سبب إعادة الفتح (إلزامي):",parent=self)
            if not reason or not reason.strip():
                messagebox.showwarning("سبب مطلوب","يجب كتابة سبب إعادة فتح الفترة."); return
            try:
                db.reopen_accounting_period(int(selected[0]),self.user["user_id"],reason)
                messagebox.showinfo("إعادة فتح الفترة","تمت إعادة فتح الفترة مع تسجيل السبب في سجل المراجعة.")
                refresh_periods(); review()
            except Exception as exc: messagebox.showerror("تعذر إعادة الفتح",str(exc))

        buttons=ttk.Frame(shell); buttons.pack(fill="x",pady=4)
        ttk.Button(buttons,text="فحص جاهزية الإقفال",command=review).pack(side="right",padx=4)
        ttk.Button(buttons,text="إقفال الفترة بعد المراجعة",command=close_period).pack(side="right",padx=4)
        ttk.Button(buttons,text="إعادة فتح الفترة المحددة",command=reopen_period).pack(side="right",padx=4)
        ttk.Button(buttons,text="تحديث الفترات",command=refresh_periods).pack(side="left",padx=4)
        refresh_periods(); review()

    def reports_tab(self,parent):
        # Management KPI strip: daily and month-to-date snapshots, refreshed on demand.
        kpi_shell=ttk.LabelFrame(parent,text="لوحة المؤشرات اليومية والشهرية — وفق دفتر اليومية الموحد (القيود المرحلة فقط)",padding=10)
        kpi_shell.pack(fill="x",padx=15,pady=(12,4))
        kpi_vars={}
        kpi_specs=[("daily_revenue","صافي إيرادات اليوم"),("daily_expenses","مصروفات اليوم المرحلة"),("daily_net","ربح / خسارة اليوم"),
                   ("monthly_revenue","صافي إيرادات الشهر"),("monthly_expenses","مصروفات الشهر المرحلة"),("monthly_net","ربح / خسارة الشهر")]
        for idx,(key,label) in enumerate(kpi_specs):
            card=ttk.Frame(kpi_shell,relief="ridge",padding=8)
            card.grid(row=0,column=idx,sticky="nsew",padx=3,pady=3)
            ttk.Label(card,text=label,font=("Segoe UI",9,"bold")).pack(anchor="e")
            var=tk.StringVar(value="—")
            ttk.Label(card,textvariable=var,font=("Segoe UI",11,"bold"),foreground=COLORS["blue"]).pack(anchor="e",pady=(2,0))
            kpi_vars[key]=var
        for col in range(len(kpi_specs)): kpi_shell.columnconfigure(col,weight=1,uniform="kpi")

        def refresh_kpis():
            try:
                today=date.today()
                month_start=today.replace(day=1)
                daily=db.income_statement(today.isoformat(),today.isoformat())
                monthly=db.income_statement(month_start.isoformat(),today.isoformat())
                for prefix,data in (("daily",daily),("monthly",monthly)):
                    kpi_vars[prefix+"_revenue"].set(f"{float(data['net_revenue'] or 0):,.2f} ج.م")
                    kpi_vars[prefix+"_expenses"].set(f"{float(data['total_expenses'] or 0):,.2f} ج.م")
                    kpi_vars[prefix+"_net"].set(f"{float(data['net_profit'] or 0):,.2f} ج.م")
            except Exception as exc:
                for var in kpi_vars.values(): var.set("تعذر التحديث")
                messagebox.showerror("تعذر تحديث المؤشرات",str(exc))

        bar=ttk.Frame(parent,padding=(10,6,10,6));bar.pack(fill="x")
        ttk.Label(bar,text="من تاريخ").pack(side="right",padx=5)
        report_default_start=date.today().replace(day=1).strftime("%d-%m-%Y")
        start=ttk.Entry(bar,width=15,justify="right");start.insert(0,report_default_start);start.pack(side="right")
        ttk.Label(bar,text="إلى تاريخ").pack(side="right",padx=5)
        end=ttk.Entry(bar,width=15,justify="right");end.insert(0,date.today().strftime("%d-%m-%Y"));end.pack(side="right")
        ttk.Label(bar,text="تصنيف التقارير").pack(side="right",padx=(12,5))
        report_scope=tk.StringVar(value="التقرير الشامل")
        report_category=tk.StringVar(value="المالية والقوائم")
        scope_combo=ttk.Combobox(bar,textvariable=report_category,state="readonly",width=24,height=12,justify="right",
            values=("المالية والقوائم","الصندوق والتحصيل","الأنشطة الرياضية","الكباتن والمراكب","الأطراف والرقابة","الأصول والمخزون"))
        scope_combo.pack(side="right",padx=4)
        ttk.Button(bar,text="الكاياك المسجل خلال الشهر",command=lambda:(setattr(self,"_monthly_register_start",start.get()),setattr(self,"_monthly_register_end",end.get()),self.show_monthly_activity_registry("KAYAKING")),width=21,style="ReportAction.TButton").pack(side="right",padx=3)
        ttk.Button(bar,text="التجديف المسجل خلال الشهر",command=lambda:(setattr(self,"_monthly_register_start",start.get()),setattr(self,"_monthly_register_end",end.get()),self.show_monthly_activity_registry("ROWING")),width=21,style="ReportAction.TButton").pack(side="right",padx=3)
        # Keep the dedicated Waffarha report directly accessible without relying on
        # scrolling the compact report selector. Both entry points reuse the period.
        ttk.Button(bar,text="فتح تقرير وفرها",command=lambda: self.show_waffarha_receivables_report(start.get(), end.get()),
                   width=16).pack(side="right",padx=4,ipady=1)

        # Rebuilt report center: one category selector + one dependent report selector.
        # All report names below route through the existing, tested report dispatcher.
        report_catalog = {
            "المالية والقوائم": ["التقرير الشامل", "قائمة الدخل", "قائمة المركز المالي", "ميزان المراجعة", "ميزان مراجعة تفصيلي بالأرصدة", "الأستاذ العام لكل حساب", "قائمة التدفقات النقدية", "تقرير الإيرادات والمصروفات وصافي الربح/الخسارة", "التقرير المجمع للإيرادات والمصروفات وصافي النتيجة", "تقرير التغيرات في حقوق الملكية"],
            "الصندوق والتحصيل": ["تقرير حركة الصندوق والبنوك", "تقرير صافي إيرادات الكاياك النقدية", "تقرير صافي إيرادات التجديف النقدية", "تقرير إيرادات الكاياك كاملًا", "تقرير إيرادات التجديف كاملًا", "تقرير وفرها – الخدمات والعمولات والتحصيلات", "المطابقة البنكية التفصيلية"],
            "الأنشطة الرياضية": ["تقرير الكاياك", "تقرير التجديف", "تقرير الكاياك اليومي", "تقرير التجديف اليومي", "تقرير اللنش اليومي", "تقرير الإرغوميتر اليومي", "تقرير SUP اليومي", "تقرير اليوجا اليومي", "الكاياك المسجل خلال الشهر", "التجديف المسجل خلال الشهر"],
            "الكباتن والمراكب": ["نسبة أجور الكباتن", "تقرير حصة أصحاب مراكب الكاياك", "تقرير بوردز"],
            "الأطراف والرقابة": ["أرصدة حسابات الأطراف", "مراجعة القيود وسلامة النظام"],
            "الأصول والمخزون": ["سجل وإهلاك الأصول الثابتة", "حركة وتقييم المخزون", "أعمار الدائنين حسب تاريخ الاستحقاق", "تقرير ضريبة القيمة المضافة"],
        }
        report_center=ttk.LabelFrame(parent,text="مركز استخراج التقارير — اختر التصنيف ثم التقرير المطلوب",padding=(10,8))
        report_center.pack(fill="x",padx=12,pady=(2,6))
        selector_row=ttk.Frame(report_center); selector_row.pack(fill="x")
        ttk.Label(selector_row,text="التقرير داخل التصنيف",font=("Segoe UI",10,"bold")).pack(side="right",padx=(8,4))
        report_choice=tk.StringVar(value="التقرير الشامل")
        report_combo=ttk.Combobox(selector_row,textvariable=report_choice,state="readonly",width=48,height=18,justify="right")
        report_combo.pack(side="right",fill="x",expand=True,padx=4)
        report_description=tk.StringVar(value="اختر التقرير ثم اضغط عرض / تحديث التقرير لاستخراج النتائج للفترة المحددة.")
        ttk.Label(report_center,textvariable=report_description,anchor="e",foreground="#24527A",padding=(5,6)).pack(fill="x")
        def refresh_report_choices(_event=None):
            names=report_catalog.get(report_category.get(),[])
            report_combo.configure(values=names)
            if report_choice.get() not in names:
                report_choice.set(names[0] if names else "")
            if report_choice.get():
                report_scope.set(report_choice.get())
                report_description.set(f"التصنيف: {report_category.get()}  |  التقرير: {report_choice.get()}")
        def select_report_choice(_event=None):
            report_scope.set(report_choice.get())
            report_description.set(f"التصنيف: {report_category.get()}  |  التقرير: {report_choice.get()}")
            on_report_scope_selected()
        scope_combo.bind("<<ComboboxSelected>>",refresh_report_choices)
        report_combo.bind("<<ComboboxSelected>>",select_report_choice)
        def open_catalog_report(report_name):
            report_scope.set(report_name)
            report_choice.set(report_name)
            on_report_scope_selected()
        refresh_report_choices()

        period_caption=tk.StringVar(value="الفترة المطلوبة: —")
        period_header=ttk.Label(parent,textvariable=period_caption,anchor="e",
            font=("Segoe UI",11,"bold"),foreground="#073B70",padding=(12,5))
        period_header.pack(fill="x",padx=15,pady=(2,0))
        def update_period_caption():
            try:
                d1,d2=selected_report_range()
                period_caption.set(f"الفترة المطلوبة: من {display_user_date(d1)} إلى {display_user_date(d2)}")
            except Exception:
                period_caption.set("الفترة المطلوبة: يرجى مراجعة تاريخ البداية والنهاية")
        report_wrap=ttk.Frame(parent,padding=(10,4,10,2)); report_wrap.pack(fill="both",expand=True)
        out=ttk.Treeview(report_wrap,columns=("item","value"),show="headings",height=10)
        out.heading("item",text="البيان"); out.heading("value",text="القيمة")
        out.column("item",anchor="e",width=760,stretch=True)
        out.column("value",anchor="center",width=190,stretch=False)
        out.tag_configure("odd",background="#FFFFFF",foreground="#000000")
        out.tag_configure("even",background="#F0F1F2",foreground="#000000")
        out.tag_configure("section",background="#E4EBD9",foreground="#203020",font=("Segoe UI",12,"bold"))
        out.tag_configure("total",background="#DCE8F2",foreground="#17324D",font=("Segoe UI",12,"bold"))
        out_scroll=ttk.Scrollbar(report_wrap,orient="vertical",command=out.yview)
        out.configure(yscrollcommand=out_scroll.set)
        out.grid(row=0,column=0,sticky="nsew"); out_scroll.grid(row=0,column=1,sticky="ns")
        report_wrap.rowconfigure(0,weight=1); report_wrap.columnconfigure(0,weight=1)
        total_bar=ttk.Frame(parent,padding=(10,3,10,5)); total_bar.pack(fill="x")
        total_caption=ttk.Label(total_bar,text="صافي الإيراد للفترة",font=("Segoe UI",12,"bold"))
        total_caption.pack(side="right",padx=10)
        total_value=ttk.Label(total_bar,text="—",font=("Segoe UI",12,"bold"),foreground="#9B2525")
        total_value.pack(side="right")
        start.bind("<KeyRelease>", lambda _e: update_period_caption())
        end.bind("<KeyRelease>", lambda _e: update_period_caption())
        def selected_report_range():
            date_from=parse_user_date(start.get(), "تاريخ البداية")
            date_to=parse_user_date(end.get(), "تاريخ النهاية")
            if date_from > date_to:
                raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
            return date_from.isoformat(), date_to.isoformat()
        update_period_caption()

        def export_selected_range():
            try:
                date_from, date_to = selected_report_range()
                self.export_tb(date_from, date_to)
            except Exception as e:
                messagebox.showerror("خطأ في التصدير",str(e))

        def export_full_selected_range():
            try:
                date_from, date_to = selected_report_range()
                self.export_full_report_xlsx(date_from, date_to)
            except Exception as e:
                messagebox.showerror("خطأ في التصدير",str(e))

        def render_financial_special_report(scope_name, date_from, date_to):
            """Render the selected activity P&L / posted-income report in the main report grid."""
            period_caption.set(f"الفترة المطلوبة: من {display_user_date(date_from)} إلى {display_user_date(date_to)}")
            out.delete(*out.get_children())
            title=f"{scope_name} — من {display_user_date(date_from)} إلى {display_user_date(date_to)}"
            rows=[]
            result_net=0.0
            def section(name): rows.append((name,"","section"))
            def line(name,value): rows.append((name,f"{float(value):,.2f} ج.م" if isinstance(value,(int,float)) else str(value),"row"))
            def total(name,value): rows.append((name,f"{float(value):,.2f} ج.م" if isinstance(value,(int,float)) else str(value),"total"))
            if scope_name=="التقرير المجمع للإيرادات والمصروفات وصافي النتيجة":
                # Compact management summary: operational breakdown is shown for
                # understanding; the final profit/loss is taken only from the
                # posted unified journal to prevent duplicate wage deductions.
                section("أولاً — إيرادات الكاياك حسب جهة التحصيل")
                with self.conn() as c:
                    kayak = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' ORDER BY activity_id LIMIT 1").fetchone()
                    rowing = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='ROWING' ORDER BY activity_id LIMIT 1").fetchone()
                    kaid = int(kayak["activity_id"]) if kayak else -1
                    raid = int(rowing["activity_id"]) if rowing else -1
                    k = c.execute("""SELECT COALESCE(SUM(cash_amount),0) cash,
                        COALESCE(SUM(bank_amount),0) bank, COALESCE(SUM(vodafone_amount),0) vodafone,
                        COALESCE(SUM(waffarha_amount),0) waffarha, COALESCE(SUM(total_amount),0) gross
                        FROM revenues WHERE activity_id=? AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)""",
                        (kaid,date_from,date_to)).fetchone()
                    refunds_k = float(c.execute("""SELECT COALESCE(SUM(f.amount),0) FROM refunds f
                        JOIN revenues r ON r.revenue_id=f.source_id WHERE f.source_type='REVENUE'
                        AND r.activity_id=? AND date(f.refund_date) BETWEEN date(?) AND date(?)""",
                        (kaid,date_from,date_to)).fetchone()[0] or 0)
                    kayak_wages = float(c.execute("""SELECT COALESCE(SUM(p.amount),0) FROM captain_payments p
                        WHERE p.wage_type='KAYAK_DAILY' AND date(p.payment_date) BETWEEN date(?) AND date(?)
                          AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)""",
                        (date_from,date_to)).fetchone()[0] or 0)
                    kayak_legacy = float(c.execute("""SELECT COALESCE(SUM(e.amount),0) FROM expenses e
                        WHERE e.expense_account_code='5101' AND date(e.expense_date) BETWEEN date(?) AND date(?)
                          AND NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id)""",(date_from,date_to)).fetchone()[0] or 0)
                    rowing_session = float(c.execute("""SELECT COALESCE(SUM(total_amount),0) FROM revenues
                        WHERE activity_id=? AND date(revenue_date) BETWEEN date(?) AND date(?)""",
                        (raid,date_from,date_to)).fetchone()[0] or 0)
                    rowing_subs = float(c.execute("""SELECT COALESCE(SUM(ss.amount),0) FROM subscription_sales ss
                        WHERE date(ss.sale_date) BETWEEN date(?) AND date(?)""",(date_from,date_to)).fetchone()[0] or 0)
                    rowing_wages = float(c.execute("""SELECT COALESCE(SUM(p.amount),0) FROM captain_payments p
                        WHERE p.wage_type='ROWING_MONTHLY' AND date(p.payment_date) BETWEEN date(?) AND date(?)
                          AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)""",
                        (date_from,date_to)).fetchone()[0] or 0)
                    rowing_legacy = float(c.execute("""SELECT COALESCE(SUM(e.amount),0) FROM expenses e
                        WHERE e.expense_account_code='5102' AND date(e.expense_date) BETWEEN date(?) AND date(?)
                          AND NOT EXISTS(SELECT 1 FROM captain_payments p WHERE p.expense_id=e.expense_id)""",(date_from,date_to)).fetchone()[0] or 0)
                line("عملاء الكاياك — نقدي",float(k["cash"] or 0))
                line("تحصيلات الكاياك — بنكي",float(k["bank"] or 0))
                line("تحصيلات الكاياك — فودافون كاش",float(k["vodafone"] or 0))
                line("عملاء الكاياك — وفرها",float(k["waffarha"] or 0))
                total("إجمالي إيرادات الكاياك",float(k["gross"] or 0))
                line("مردودات الكاياك",refunds_k)
                total("صافي إيراد الكاياك قبل الأجور",float(k["gross"] or 0)-refunds_k)
                section("ثانياً — تكلفة الكاياك")
                total("إجمالي أجور الكاياك المصروفة نقدًا خلال الفترة",kayak_wages+kayak_legacy)
                section("ثالثاً — إيرادات التجديف")
                line("إيرادات سيشن التجديف",rowing_session)
                line("إيرادات اشتراكات التجديف",rowing_subs)
                total("إجمالي إيرادات التجديف (سيشن + اشتراك)",rowing_session+rowing_subs)
                section("رابعاً — أجور كباتن التجديف")
                total("إجمالي أجور التجديف المصروفة نقدًا خلال الفترة",rowing_wages+rowing_legacy)
                section("كشف أجور الكباتن — تفصيلي خلال الفترة")
                with self.conn() as c:
                    kayak_captains = c.execute("""SELECT canonical.captain_name, COALESCE(SUM(kc.rate),0) amount
                        FROM kayak_operation_captains kc JOIN revenues r ON r.revenue_id=kc.revenue_id
                        JOIN captains cp ON cp.captain_id=kc.captain_id
                        LEFT JOIN captain_aliases ca ON ca.alias_captain_id=cp.captain_id
                        JOIN captains canonical ON canonical.captain_id=COALESCE(ca.canonical_captain_id,cp.captain_id)
                        WHERE r.activity_id=? AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)
                        GROUP BY canonical.captain_id,canonical.captain_name ORDER BY canonical.captain_name""",(kaid,date_from,date_to)).fetchall()
                    kayak_paid = c.execute("""SELECT canonical.captain_name, COALESCE(SUM(p.amount),0) amount
                        FROM captain_payments p JOIN captains cp ON cp.captain_id=p.captain_id
                        LEFT JOIN captain_aliases ca ON ca.alias_captain_id=cp.captain_id
                        JOIN captains canonical ON canonical.captain_id=COALESCE(ca.canonical_captain_id,cp.captain_id)
                        WHERE p.wage_type='KAYAK_DAILY' AND p.payment_date BETWEEN ? AND ?
                          AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                        GROUP BY canonical.captain_id,canonical.captain_name ORDER BY canonical.captain_name""",(date_from,date_to)).fetchall()
                    rowing_captains = c.execute("""SELECT canonical.captain_name, COALESCE(SUM(rs.captain_rate),0) amount
                        FROM rowing_sessions rs JOIN captains cp ON cp.captain_id=rs.captain_id
                        LEFT JOIN captain_aliases ca ON ca.alias_captain_id=cp.captain_id
                        JOIN captains canonical ON canonical.captain_id=COALESCE(ca.canonical_captain_id,cp.captain_id)
                        WHERE rs.status='COMPLETED' AND date(rs.session_date) BETWEEN date(?) AND date(?)
                        GROUP BY canonical.captain_id,canonical.captain_name ORDER BY canonical.captain_name""",(date_from,date_to)).fetchall()
                    rowing_paid = c.execute("""SELECT canonical.captain_name, COALESCE(SUM(p.amount),0) amount
                        FROM captain_payments p JOIN captains cp ON cp.captain_id=p.captain_id
                        LEFT JOIN captain_aliases ca ON ca.alias_captain_id=cp.captain_id
                        JOIN captains canonical ON canonical.captain_id=COALESCE(ca.canonical_captain_id,cp.captain_id)
                        WHERE p.wage_type='ROWING_MONTHLY' AND p.payment_date BETWEEN ? AND ?
                          AND NOT EXISTS(SELECT 1 FROM captain_payment_cancellations x WHERE x.payment_id=p.payment_id)
                        GROUP BY canonical.captain_id,canonical.captain_name ORDER BY canonical.captain_name""",(date_from,date_to)).fetchall()
                for item in kayak_captains:
                    line(f"كابتن كاياك — {item['captain_name']} | ريت تشغيلي",float(item['amount'] or 0))
                for item in kayak_paid:
                    line(f"كابتن كاياك — {item['captain_name']} | مصروف فعلي",float(item['amount'] or 0))
                for item in rowing_captains:
                    line(f"كابتن تجديف — {item['captain_name']} | ريت تشغيلي من الجلسات",float(item['amount'] or 0))
                for item in rowing_paid:
                    line(f"كابتن تجديف — {item['captain_name']} | مصروف فعلي",float(item['amount'] or 0))
                section("خامساً — تسويات بوردز والمستفيدين")
                settlements = db.kayak_owner_settlements_list(date_from=date_from,date_to=date_to,path=db.DB_PATH)
                if settlements:
                    for item in settlements:
                        line(f"{item['owner_name']} | {item['period_start'][:7]} | {item['status']} | أيام التشغيل المدخلة: {item.get('operating_days_snapshot',0)} | النسبة: {item['share_percent']:g}%",float(item['due_amount'] or 0))
                    pending = [x for x in settlements if x['status'] not in ('POSTED','PAID','APPROVED')]
                    if pending:
                        line("تنبيه: توجد تسويات غير معتمدة؛ لا تدخل في صافي الربح النهائي حتى ترحيلها.",sum(float(x['due_amount'] or 0) for x in pending))
                else:
                    line("لا توجد تسويات ملاك مسجلة لهذه الفترة",0)
                section("سادساً — باقي الإيرادات والمصروفات حسب الحسابات المرحلة")
                income = db.income_statement(date_from,date_to)
                line("إجمالي الإيرادات المرحلة بدفتر اليومية",income["total_revenue"])
                line("مردودات وتخفيضات الإيرادات المرحلة",income["total_contra_revenue"])
                total("صافي الإيرادات المرحلة",income["net_revenue"])
                for item in income["revenues"]:
                    line(f"إيراد — {item['account_code']} — {item['account_name']}",item["balance"])
                for item in income["expenses"]:
                    line(f"مصروف — {item['account_code']} — {item['account_name']}",item["balance"])
                total("إجمالي المصروفات المرحلة",income["total_expenses"])
                section("النتيجة النهائية")
                result_net=income["net_profit"]
                total("صافي الربح / الخسارة طبقاً لدفتر اليومية الموحد",result_net)
                line("أساس النتيجة","القيود المرحلة فقط؛ تفاصيل الأنشطة أعلاه للتوضيح ولا تخصم مرة ثانية.")
                posting=db.expense_journal_posting_status(date_from,date_to)
                if posting["count"]:
                    line("تنبيه: مصروفات غير مرحلة تحتاج مراجعة",posting["unposted_total"])
            elif scope_name=="قائمة التدفقات النقدية":
                flow=db.cash_flow_statement(date_from,date_to)
                section("التدفقات النقدية من الأنشطة التشغيلية")
                line("المتحصلات التشغيلية",flow["operating_inflows"])
                line("المدفوعات التشغيلية",flow["operating_outflows"])
                total("صافي التدفقات التشغيلية",flow["net_operating"])
                section("التدفقات النقدية من الأنشطة الاستثمارية")
                line("المتحصلات الاستثمارية",flow["investing_inflows"])
                line("المدفوعات الاستثمارية",flow["investing_outflows"])
                total("صافي التدفقات الاستثمارية",flow["net_investing"])
                section("التدفقات النقدية من الأنشطة التمويلية")
                line("المتحصلات التمويلية",flow["financing_inflows"])
                line("المدفوعات التمويلية",flow["financing_outflows"])
                total("صافي التدفقات التمويلية",flow["net_financing"])
                result_net=flow["net_change"]
                total("صافي التغير في النقدية خلال الفترة",result_net)
                section("تفاصيل الحركات النقدية المرحلة")
                for item in flow["details"]:
                    classification={"operating":"تشغيلي","investing":"استثماري","financing":"تمويلي"}.get(item["classification"],item["classification"])
                    line(f"قيد {item['journal_id']} | {display_user_date(item['date'])} | {classification} | {item['description']} | داخل: {item['inflow']:,.2f} | خارج: {item['outflow']:,.2f}","")
                line("ملاحظة التصنيف",flow["method_note"])
            elif scope_name in ("تقرير إيرادات الكاياك كاملًا", "تقرير إيرادات التجديف كاملًا", "تقرير صافي إيرادات الكاياك النقدية", "تقرير صافي إيرادات التجديف النقدية"):
                kayak = "الكاياك" in scope_name
                activity_code = "KAYAKING" if kayak else "ROWING"
                cash_net = scope_name.startswith("تقرير صافي")
                section("تفاصيل الإيرادات والتحصيلات")
                with self.conn() as c:
                    activity = c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)=? LIMIT 1", (activity_code,)).fetchone()
                    activity_id = int(activity["activity_id"]) if activity else -1
                    if kayak:
                        revenue_rows = c.execute("""SELECT date(COALESCE(operation_date,revenue_date)) report_date,
                            COALESCE(customer_name,'-') customer_name, COALESCE(description,'') description,
                            total_amount, cash_amount FROM revenues WHERE activity_id=?
                            AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)
                            ORDER BY date(COALESCE(operation_date,revenue_date)),revenue_id""",
                            (activity_id,date_from,date_to)).fetchall()
                    else:
                        revenue_rows = c.execute("""SELECT date(revenue_date) report_date,
                            COALESCE(customer_name,'-') customer_name, COALESCE(description,'') description,
                            total_amount, cash_amount FROM revenues WHERE activity_id=?
                            AND date(revenue_date) BETWEEN date(?) AND date(?)
                            ORDER BY date(revenue_date),revenue_id""",
                            (activity_id,date_from,date_to)).fetchall()
                    subscription_rows = []
                    if not kayak:
                        subscription_rows = c.execute("""SELECT date(sale_date) report_date,
                            COALESCE(customer_name,'-') customer_name,
                            'اشتراك — ' || COALESCE((SELECT plan_name FROM subscription_plans p WHERE p.plan_id=ss.plan_id), '') description,
                            amount total_amount, CASE WHEN payment_method='Cash' THEN amount ELSE 0 END cash_amount
                            FROM subscription_sales ss WHERE date(sale_date) BETWEEN date(?) AND date(?)
                            ORDER BY date(sale_date),sale_id""",(date_from,date_to)).fetchall()
                    wage_type = "KAYAK_DAILY" if kayak else "ROWING_MONTHLY"
                    wage_rows = c.execute("""SELECT date(cp.payment_date) payment_date, COALESCE(c.captain_name,'-') captain_name,
                        cp.amount FROM captain_payments cp JOIN captains c ON c.captain_id=cp.captain_id
                        WHERE cp.wage_type=? AND date(cp.payment_date) BETWEEN date(?) AND date(?)
                        ORDER BY date(cp.payment_date),cp.payment_id""",(wage_type,date_from,date_to)).fetchall() if cash_net else []
                all_revenues = list(revenue_rows) + list(subscription_rows)
                revenue_total = sum(float(r["total_amount"] or 0) for r in all_revenues)
                cash_total = sum(float(r["cash_amount"] or 0) for r in all_revenues)
                for r in all_revenues:
                    amount = float(r["cash_amount"] or 0) if cash_net else float(r["total_amount"] or 0)
                    if amount:
                        line(f"{display_user_date(r['report_date'])} | {r['customer_name']} | {r['description'] or 'إيراد'}", amount)
                if cash_net:
                    section("الأجور المدفوعة نقدًا فقط")
                    wages_total = sum(float(w["amount"] or 0) for w in wage_rows)
                    for w in wage_rows:
                        line(f"{display_user_date(w['payment_date'])} | صرف نقدي للكابتن: {w['captain_name']}", -float(w["amount"] or 0))
                    total("إجمالي التحصيل النقدي", cash_total)
                    total("إجمالي أجور الكباتن المدفوعة نقدًا", wages_total)
                    result_net = round(cash_total-wages_total,2)
                    total("صافي الإيراد النقدي بعد الأجور المدفوعة", result_net)
                else:
                    total("إجمالي الإيرادات", revenue_total)
                    result_net = revenue_total
                if not all_revenues:
                    line("لا توجد إيرادات مسجلة خلال الفترة المحددة",0)
                if cash_net and not wage_rows:
                    line("لا توجد مدفوعات أجور مسجلة نقدًا خلال الفترة المحددة",0)
            elif scope_name=="تقرير الكاياك":
                # Activity result uses all collection channels and is separate from the
                # independently approved monthly kayak-owner settlement calculation.
                with self.conn() as c:
                    activity=c.execute("SELECT activity_id FROM activities WHERE UPPER(activity_name)='KAYAKING' ORDER BY activity_id LIMIT 1").fetchone()
                    aid=int(activity["activity_id"]) if activity else -1
                    gross=float(c.execute("SELECT COALESCE(SUM(total_amount),0) FROM revenues WHERE activity_id=? AND date(COALESCE(operation_date,revenue_date)) BETWEEN date(?) AND date(?)",(aid,date_from,date_to)).fetchone()[0] or 0)
                    refunds=float(c.execute("""SELECT COALESCE(SUM(f.amount),0) FROM refunds f JOIN revenues r ON r.revenue_id=f.source_id
                        WHERE f.source_type='REVENUE' AND r.activity_id=? AND date(f.refund_date) BETWEEN date(?) AND date(?)""",(aid,date_from,date_to)).fetchone()[0] or 0)
                    accrued=float(c.execute("""SELECT COALESCE(SUM(k.rate),0) FROM kayak_operation_captains k JOIN revenues r ON r.revenue_id=k.revenue_id
                        WHERE r.activity_id=? AND date(COALESCE(r.operation_date,r.revenue_date)) BETWEEN date(?) AND date(?)""",(aid,date_from,date_to)).fetchone()[0] or 0)
                    legacy=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE expense_account_code='5101' AND expense_date BETWEEN ? AND ?",(date_from,date_to)).fetchone()[0] or 0)
                    direct=float(c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE activity_id=? AND expense_date BETWEEN ? AND ? AND COALESCE(expense_account_code,'')<>'5101'",(aid,date_from,date_to)).fetchone()[0] or 0)
                wages=round(accrued+legacy,2)
                owner_base=round(gross-refunds-wages,2)
                operating_result=round(owner_base-direct,2)
                section("إيرادات الكاياك — جميع وسائل التحصيل")
                line("إجمالي إيرادات الكاياك",gross)
                line("المردودات",refunds)
                total("صافي الإيراد قبل ريت الكباتن",gross-refunds)
                section("ريت الكباتن وتكلفة النشاط")
                line("ريت الكباتن التشغيلي للإحصاء فقط — لا يدخل كمصروف",accrued)
                line("أجور الكاياك المصروفة نقدًا (وفق تاريخ الصرف)",legacy)
                total("إجمالي ريت الكباتن التشغيلي المسجل",wages)
                total("صافي الإيراد بعد خصم ريت الكباتن — أساس تسوية الملاك",owner_base)
                line("مصروفات التشغيل المباشرة الأخرى",direct)
                total("صافي نتيجة نشاط الكاياك بعد المصروفات المباشرة",operating_result)
                line("ملاحظة", "حصة كل مالك لا تُحسب هنا؛ تُحسب من نموذج التسوية الشهرية حسب أيام تشغيل المراكب الفعلية والنسبة المحفوظة لكل شهر.")
            elif scope_name in ("تقرير الكاياك اليومي","تقرير التجديف اليومي","تقرير اللنش اليومي","تقرير الإرغوميتر اليومي","تقرير SUP اليومي","تقرير اليوجا اليومي"):
                daily_codes={"تقرير الكاياك اليومي":"KAYAKING","تقرير التجديف اليومي":"ROWING",
                             "تقرير اللنش اليومي":"LANCH","تقرير الإرغوميتر اليومي":"ERGOMETER",
                             "تقرير SUP اليومي":"SUP","تقرير اليوجا اليومي":"YOGA"}
                code=daily_codes[scope_name]
                data=db.daily_activity_net_report(code,date_from,date_to)
                section(f"التقرير اليومي — {scope_name.replace('تقرير ','').replace(' اليومي','')} — كل يوم في سطر مستقل")
                for day in data["days"]:
                    line(f"{display_user_date(day['date'])} | عدد العمليات: {day['operations_count']} | الإيراد: {day['revenue']:,.2f} | مصروفات التشغيل: {day['operating_expenses']:,.2f} | أجور الكباتن المصروفة نقدًا: {day['captain_wages']:,.2f}",day["net_revenue"])
                total("إجمالي إيراد الفترة",data["totals"]["revenue"])
                total("إجمالي مصروفات التشغيل",data["totals"]["operating_expenses"])
                total("إجمالي أجور الكباتن المحتسبة مرة واحدة",data["totals"]["captain_wages"])
                total("إجمالي عدد العمليات خلال الفترة",sum(day["operations_count"] for day in data["days"]))
                result_net=data["totals"]["net_revenue"]
                total("صافي النشاط للفترة",result_net)
                if not data["days"]:
                    line("لا توجد حركات مسجلة لهذا النشاط خلال الفترة المحددة",0)
            elif scope_name=="تقرير التجديف":
                data=db.rowing_net_revenue_report(date_from,date_to)
                section("إيرادات التجديف")
                line("إيرادات السيشن",data["session_revenue"])
                line("إيرادات الاشتراكات",data["subscription_revenue"])
                total("إجمالي إيرادات التجديف",data["gross_revenue"])
                section("مصروفات التجديف وأجور الكباتن المصروفة")
                line("مصروفات تشغيل التجديف المباشرة",data["operating_expenses"])
                line("مصروفات مشتركة غير موزعة (لا تدخل في صافي التجديف)",data["unallocated_expenses"])
                line("ريت الكباتن التشغيلي للإحصاء فقط",data["captain_wages_accrued"])
                line("مدفوعات الأجور القديمة المسجلة كمصروف",data["captain_wages_legacy_paid"])
                total("إجمالي أجور الكباتن المحتسبة مرة واحدة",data["captain_wages_separate"])
                total("إجمالي مصروفات التجديف",data["total_expenses"])
                result_net=data["net_revenue"]
                total("صافي نتيجة التجديف",result_net)
                line("عدد السيشنات المكتملة",data["sessions_count"])
            else:
                data=db.income_statement(date_from,date_to)
                section("قائمة الدخل — القيود المرحلة بدفتر اليومية الموحد")
                line("إجمالي الإيرادات المرحلة",data["total_revenue"])
                line("مردودات وتخفيضات الإيرادات",data["total_contra_revenue"])
                total("صافي الإيرادات",data["net_revenue"])
                section("تفصيل الإيرادات حسب الحساب")
                for item in data["revenues"]: line(f"{item['account_code']} — {item['account_name']}",item["balance"])
                section("تفصيل المصروفات حسب الحساب")
                for item in data["expenses"]: line(f"{item['account_code']} — {item['account_name']}",item["balance"])
                total("إجمالي المصروفات المرحلة",data["total_expenses"])
                posting=db.expense_journal_posting_status(date_from,date_to)
                total("مصروفات مسجلة لم يُعثر لها على قيد يومية مرحّل",posting["unposted_total"])
                line("عدد المصروفات التي تحتاج مراجعة ترحيل",posting["count"])
                result_net=data["net_profit"]
                total("صافي الربح / الخسارة",result_net)
                section("تفصيل المصروفات حسب البند الرئيسي والفرعي — سجل العمليات")
                with self.conn() as c:
                    category_rows=c.execute("""SELECT COALESCE(m.main_category_name,'غير مصنف') main_name,
                        COALESCE(sc.sub_category_name,ec.category_name,'غير مصنف') sub_name,
                        COALESCE(SUM(e.amount),0) amount,COUNT(*) operations
                        FROM expenses e LEFT JOIN expense_categories ec ON ec.category_id=e.category_id
                        LEFT JOIN expense_main_categories m ON m.main_category_id=COALESCE(e.main_category_id,ec.main_category_id)
                        LEFT JOIN expense_subcategories sc ON sc.sub_category_id=COALESCE(e.sub_category_id,ec.sub_category_id)
                        WHERE e.expense_date BETWEEN ? AND ? GROUP BY m.main_category_name,sc.sub_category_name,ec.category_name
                        ORDER BY m.main_category_name,sc.sub_category_name""",(date_from,date_to)).fetchall()
                for item in category_rows:
                    line(f"{item['main_name']} ← {item['sub_name']} — عدد العمليات {item['operations']}",item["amount"])
            for idx,(label,value,kind) in enumerate(rows):
                tag="section" if kind=="section" else "total" if kind=="total" else ("even" if idx%2 else "odd")
                out.insert("","end",values=(label,value),tags=(tag,))
            total_caption.configure(text="صافي الربح / الخسارة" if result_net<0 else "صافي النتيجة للفترة")
            total_value.configure(text=f"{result_net:,.2f} ج.م",foreground="#A02020" if result_net<0 else "#14733C")
            out.yview_moveto(0)

        def run():
            try:
                refresh_kpis()
                date_from_text, date_to_text = selected_report_range()
                period_caption.set(f"الفترة المطلوبة: من {display_user_date(date_from_text)} إلى {display_user_date(date_to_text)}")
                selected_name=report_scope.get()
                if selected_name=="الأستاذ العام لكل حساب":
                    self.show_general_ledger(date_from_text,date_to_text)
                    return
                if selected_name=="ميزان مراجعة تفصيلي بالأرصدة":
                    self.show_trial_balance_detailed(date_from_text,date_to_text)
                    return
                independent_statement_names={"قائمة الدخل","قائمة المركز المالي","قائمة التدفقات النقدية","تقرير التغيرات في حقوق الملكية"}
                if selected_name in independent_statement_names:
                    self.show_financial_statement_report(selected_name,date_from_text,date_to_text)
                    return
                advanced_report_names={"سجل وإهلاك الأصول الثابتة",
                    "حركة وتقييم المخزون","تقرير ضريبة القيمة المضافة",
                    "أعمار الدائنين حسب تاريخ الاستحقاق","المطابقة البنكية التفصيلية"}
                if selected_name in advanced_report_names:
                    self.show_advanced_accounting_report(selected_name,date_from_text,date_to_text)
                    return
                if selected_name=="تقرير حصة أصحاب مراكب الكاياك":
                    self.show_kayak_owner_statement(None,date_from_text,date_to_text)
                    return
                if selected_name=="تقرير بوردز":
                    self.show_kayak_owner_statement("بوردز",date_from_text,date_to_text)
                    return
                if selected_name=="تقرير حركة الصندوق والبنوك":
                    self.show_cash_bank_movement_report(date_from_text,date_to_text)
                    return
                if selected_name=="أرصدة حسابات الأطراف":
                    self.show_party_balances_report(date_from_text,date_to_text)
                    return
                if selected_name=="نسبة أجور الكباتن":
                    self.show_activity_wage_ratio_report(date_from_text,date_to_text)
                    return
                if selected_name in ("الكاياك المسجل خلال الشهر","التجديف المسجل خلال الشهر"):
                    setattr(self,"_monthly_register_start",start.get()); setattr(self,"_monthly_register_end",end.get())
                    self.show_monthly_activity_registry("KAYAKING" if selected_name.startswith("الكاياك") else "ROWING")
                    return
                if selected_name in ("تقرير الكاياك","قائمة التدفقات النقدية","تقرير التجديف","تقرير إيرادات الكاياك كاملًا","تقرير إيرادات التجديف كاملًا","تقرير صافي إيرادات الكاياك النقدية","تقرير صافي إيرادات التجديف النقدية","تقرير الكاياك اليومي","تقرير التجديف اليومي","تقرير اللنش اليومي","تقرير الإرغوميتر اليومي","تقرير SUP اليومي","تقرير اليوجا اليومي","تقرير الإيرادات والمصروفات وصافي الربح/الخسارة","التقرير المجمع للإيرادات والمصروفات وصافي النتيجة"):
                    render_financial_special_report(selected_name,date_from_text,date_to_text)
                    return
                date_from=parse_user_date(date_from_text, "تاريخ البداية")
                date_to=parse_user_date(date_to_text, "تاريخ النهاية")
                s=db.report_summary(date_from.isoformat(),date_to.isoformat())
                tb=db.trial_balance(date_from=date_from.isoformat(),date_to=date_to.isoformat())
                position=db.financial_position(date_to.isoformat())
                income=db.income_statement(date_from.isoformat(),date_to.isoformat())
                journal_control=db.posted_period_control(date_from.isoformat(),date_to.isoformat())
                reconciliation=db.collection_account_reconciliation(date_from.isoformat(),date_to.isoformat())
                transfer_reconciliation=db.account_transfer_journal_reconciliation(date_from.isoformat(),date_to.isoformat())
                integrity_review=db.accounting_integrity_review(date_from.isoformat(),date_to.isoformat())
                expense_posting=db.expense_journal_posting_status(date_from.isoformat(),date_to.isoformat())
                details=db.reporting_details(date_from.isoformat(),date_to.isoformat())
                # Owner shares are never recalculated by the general report. Each
                # owner settlement is prepared and approved independently for one
                # calendar month using that month's actual boat operating days.
                # The consolidated report only sums approved monthly settlements.
                owner_period_summary=db.kayak_owner_period_report(
                    None,date_from.isoformat(),date_to.isoformat())
                debit=sum(x["debit"] for x in tb);credit=sum(x["credit"] for x in tb)
                with self.conn() as c:
                    activity_rows=c.execute("""SELECT a.activity_name,
                        COALESCE(SUM(r.cash_amount),0) cash_amount,
                        COALESCE(SUM(r.bank_amount),0) bank_amount,
                        COALESCE(SUM(r.vodafone_amount),0) vodafone_amount,
                        COALESCE(SUM(r.waffarha_amount),0) waffarha_amount,
                        COALESCE(SUM(r.total_amount),0) gross_amount
                        FROM activities a LEFT JOIN revenues r ON r.activity_id=a.activity_id AND r.revenue_date BETWEEN ? AND ?
                        GROUP BY a.activity_id,a.activity_name ORDER BY a.activity_id""",(date_from.isoformat(),date_to.isoformat())).fetchall()
                    subscription_rows=c.execute("""SELECT payment_account_code,COALESCE(SUM(amount),0) amount
                        FROM subscription_sales WHERE sale_date BETWEEN ? AND ? GROUP BY payment_account_code""",(date_from.isoformat(),date_to.isoformat())).fetchall()
                    wage_rows=c.execute("""SELECT wage_type,COALESCE(SUM(amount),0) amount,COUNT(*) payment_count
                        FROM captain_payments WHERE payment_date BETWEEN ? AND ? GROUP BY wage_type""",(date_from.isoformat(),date_to.isoformat())).fetchall()
                    wage_total=sum(float(r['amount'] or 0) for r in wage_rows)
                    expense_rows=c.execute("""SELECT COALESCE(m.main_category_name,'غير مصنف') main_name,
                        COALESCE(sc.sub_category_name,ec.category_name,'غير مصنف') sub_name,
                        SUM(e.amount) amount,COUNT(*) operations
                        FROM expenses e LEFT JOIN expense_categories ec ON ec.category_id=e.category_id
                        LEFT JOIN expense_main_categories m ON m.main_category_id=COALESCE(e.main_category_id,ec.main_category_id)
                        LEFT JOIN expense_subcategories sc ON sc.sub_category_id=COALESCE(e.sub_category_id,ec.sub_category_id)
                        WHERE e.expense_date BETWEEN ? AND ?
                        GROUP BY m.main_category_name,sc.sub_category_name,ec.category_name
                        ORDER BY m.main_category_name,sc.sub_category_name""",(date_from.isoformat(),date_to.isoformat())).fetchall()
                    paid_subscription_rows=c.execute("""SELECT ss.sale_date,COALESCE(ss.customer_name,'-') customer_name,
                        COALESCE(sp.sessions_count,0) sessions_count,ss.payment_method,ss.amount
                        FROM subscription_sales ss LEFT JOIN subscription_plans sp USING(plan_id)
                        WHERE ss.sale_date BETWEEN ? AND ? ORDER BY ss.sale_date,ss.sale_id""",
                        (date_from.isoformat(),date_to.isoformat())).fetchall()
                lines=[f"التقرير المالي والتشغيلي للفترة من {date_from.strftime('%d-%m-%Y')} إلى {date_to.strftime('%d-%m-%Y')}","",
                    "تسويات أصحاب مراكب الكاياك الشهرية المعتمدة:",
                    f"إجمالي الاستحقاقات المعتمدة خلال الفترة: {owner_period_summary['total_due']:,.2f} ج.م",
                    f"إجمالي ما تم سداده: {owner_period_summary['total_paid']:,.2f} ج.م",
                    f"إجمالي المتبقي: {owner_period_summary['total_remaining']:,.2f} ج.م",
                    "ملاحظة: كل شهر يُحسب منفرداً من إيراده وريته وأيام تشغيله ونسبة المالك المحفوظة؛ لا يعاد احتساب الحصة من إجمالي متعدد الشهور.", "",
                    "ملخص الإيرادات والمصروفات للفترة المحددة:",
                    f"إيرادات الأنشطة المحصلة: {s['activity_collections']:,.2f} ج.م",
                    f"الاشتراكات المحصلة: {s['subscriptions']:,.2f} ج.م",
                    f"تحصيلات وفرها: {s['waffarha_collections']:,.2f} ج.م",
                    f"مردودات الإيرادات: {s['refunds']:,.2f} ج.م",
                    f"إجمالي المصروفات: {s['expenses']:,.2f} ج.م",
                    f"صافي التدفق التشغيلي للفترة: {s['net']:,.2f} ج.م", "",
                    "تفصيل الإيرادات حسب النشاط وطريقة التحصيل:"]
                lines += [f"النشاط: {r['activity_name']}\nنقدي: {r['cash_amount']:,.2f} ج.م — بنك: {r['bank_amount']:,.2f} ج.م\nفودافون كاش: {r['vodafone_amount']:,.2f} ج.م — وفرها: {r['waffarha_amount']:,.2f} ج.م\nإجمالي التسجيل: {r['gross_amount']:,.2f} ج.م" for r in activity_rows]
                cash_total=sum(float(r['cash_amount'] or 0) for r in activity_rows)
                bank_total=sum(float(r['bank_amount'] or 0) for r in activity_rows)
                vodafone_total=sum(float(r['vodafone_amount'] or 0) for r in activity_rows)
                waffarha_total=sum(float(r['waffarha_amount'] or 0) for r in activity_rows)
                lines += [f"إجمالي الأنشطة | نقدي {cash_total:,.2f} | بنك {bank_total:,.2f} | فودافون كاش {vodafone_total:,.2f} | وفرها {waffarha_total:,.2f}",
                    "", "الاشتراكات حسب حساب التحصيل:"]
                lines += [f"حساب التحصيل {r['payment_account_code']}: {r['amount']:,.2f} ج.م" for r in subscription_rows]
                lines += ["", "تقرير إيرادات الاشتراكات المدفوعة:", "التاريخ | العميل | عدد الجلسات | طريقة الدفع | المبلغ"]
                lines += [f"{display_user_date(r['sale_date'])} | {r['customer_name']} | {r['sessions_count']} | {r['payment_method']} | {float(r['amount'] or 0):,.2f} ج.م" for r in paid_subscription_rows]
                lines += [f"إجمالي الاشتراكات المدفوعة: {sum(float(r['amount'] or 0) for r in paid_subscription_rows):,.2f} ج.م"]
                lines += [f"مستحق وافرها حتى نهاية الفترة: {s['waffarha_outstanding']:,.2f} ج.م",
                    f"إجمالي ما صُرف نقدًا للكباتن خلال الفترة: {wage_total:,.2f} ج.م",
                    "تفصيل المدفوعات النقدية حسب نوع الأجر:"]
                lines += [f"  {r['wage_type']}: {r['amount']:,.2f} (عدد عمليات الصرف: {r['payment_count']})" for r in wage_rows]
                wage_summary=db.captain_wage_period_summary(date_from.isoformat(),date_to.isoformat())
                lines += ["", "ملخص الريت التشغيلي والصرف النقدي (دون أرصدة مستحقة):",
                    "النشاط | الكابتن | عدد العمليات | الريت التشغيلي | المصروف نقدًا"]
                lines += [f"{r['activity']} | {r['captain_name']} | {r['operations']} | {r['accrued_amount']:,.2f} | {r['paid_amount']:,.2f}" for r in wage_summary['rows']]
                lines += [f"إجمالي الريت التشغيلي: {wage_summary['totals']['accrued_amount']:,.2f} ج.م | إجمالي المصروف نقدًا: {wage_summary['totals']['paid_amount']:,.2f} ج.م"]
                lines += ["", "تفصيل المصروفات حسب التصنيف:"]
                lines += [f"  {r['main_name']} ← {r['sub_name']} | {r['operations']} عملية: {r['amount']:,.2f} ج.م" for r in expense_rows]
                lines += ["", "تفاصيل العملاء والاشتراكات:",
                    "العميل | عدد الاشتراكات | المبالغ المحصلة | الجلسات المستخدمة | الاشتراكات النشطة"]
                lines += [f"العميل: {r['customer_name']} — عدد الاشتراكات: {r['subscriptions']} — المحصل: {r['paid_amount']:,.2f} ج.م — الجلسات المستخدمة: {r['sessions_used']} — النشطة: {r['active_subscriptions']}" for r in details["customers"]]
                lines += ["", "كشف كباتن التجديف (التشغيل والإحصاء):",
                    "الكابتن | عدد السيشنات | عدد الأفراد | دقائق التشغيل | ريت تشغيلي"]
                lines += [f"الكابتن: {r['captain_name']} — السيشنات: {r['rowing_sessions']} — الأفراد: {r['rowing_people']} — دقائق التشغيل: {r['rowing_minutes']} — الريت التشغيلي: {r['rowing_accrued']:,.2f} ج.م" for r in details["rowing_captains"]]
                lines += ["", "كشف كباتن الكاياك (الصرف اليومي):", "الكابتن | عدد عمليات الصرف | إجمالي المصروف"]
                lines += [f"الكابتن: {r['captain_name']} — عمليات الصرف: {r['kayak_payments']} — إجمالي المصروف: {r['kayak_paid']:,.2f} ج.م" for r in details["kayak_captains"]]
                lines += ["", "قائمة الدخل (القيود المرحلة فقط):",
                    f"إجمالي الإيرادات: {income['total_revenue']:,.2f}",
                    f"مردودات/تخفيضات الإيرادات: {income['total_contra_revenue']:,.2f}",
                    f"صافي الإيرادات: {income['net_revenue']:,.2f}",
                    "تفصيل الإيرادات:"]
                lines += [f"{r['account_code']} — {r['account_name']}: {r['balance']:,.2f} ج.م" for r in income['revenues']]
                lines += ["تفصيل المصروفات:"]
                lines += [f"{r['account_code']} — {r['account_name']}: {r['balance']:,.2f} ج.م" for r in income['expenses']]
                lines += [f"إجمالي المصروفات: {income['total_expenses']:,.2f}",
                    f"صافي ربح/خسارة الفترة: {income['net_profit']:,.2f}",
                    "", "المركز المالي التراكمي حتى نهاية الفترة:",
                    f"إجمالي الأصول: {position['total_assets']:,.2f}",
                    f"إجمالي الالتزامات: {position['total_liabilities']:,.2f}",
                    f"حقوق الملكية قبل نتيجة الفترة: {position['total_equity']:,.2f}",
                    f"نتيجة الفترة منذ بداية النظام: {position['period_profit']:,.2f}",
                    f"إجمالي الالتزامات وحقوق الملكية: {position['total_liabilities_equity']:,.2f}",
                    f"فرق المركز المالي: {position['difference']:,.2f}",
                    "",f"إجمالي مدين ميزان المراجعة: {debit:,.2f}",f"إجمالي دائن ميزان المراجعة: {credit:,.2f}",
                    f"فرق الميزان: {debit-credit:,.2f}",
                    "", "مراجعة دفتر اليومية (القيود المرحلة فقط):",
                    f"عدد القيود المرحلة: {journal_control['posted_entries']}",
                    f"إجمالي مدين القيود المرحلة: {journal_control['total_debit']:,.2f}",
                    f"إجمالي دائن القيود المرحلة: {journal_control['total_credit']:,.2f}",
                    f"صافي الإيرادات المثبتة باليومية: {journal_control['net_revenue']:,.2f}",
                    f"المصروفات المثبتة باليومية: {journal_control['expenses']:,.2f}",
                    f"قيود غير مرحلة تحتاج مراجعة: {journal_control['unposted_entries']}",
                    f"قيود مرحلة غير متوازنة: {journal_control['unbalanced_posted_entries']}",
                    f"فرق مدين/دائن باليومية: {journal_control['difference']:,.2f}",
                    f"مصروفات مصدرية بلا قيد يومية مرحّل: {expense_posting['count']} عملية بقيمة {expense_posting['unposted_total']:,.2f} ج.م",
                    "", "مطابقة وسائل التحصيل مع دفتر اليومية (صافي الحركة – القيود المرحلة فقط):",
                    "الحساب | حركة السجلات التشغيلية | حركة اليومية المرحلة | الفرق | الحالة"]
                lines += [f"{r['account_code']} — {r['account_name']}: حركة السجلات {r['source_net']:,.2f} ج.م؛ حركة اليومية {r['posted_net']:,.2f} ج.م؛ الفرق {r['difference']:,.2f} ج.م؛ الحالة: {r['status']}" for r in reconciliation]
                lines += ["", "مطابقة التحويلات المالية مع دفتر اليومية:", f"عدد التحويلات: {transfer_reconciliation['total']} | مطابق: {transfer_reconciliation['matched']} | يحتاج مراجعة: {transfer_reconciliation['mismatched']}"]
                lines += [f"تحويل رقم {r['transfer_id']} بتاريخ {r['transfer_date']} بمبلغ {r['amount']:,.2f}: {r['status']} {r['issues']}" for r in transfer_reconciliation['transfers'] if r['status'] != "مطابق"]
                lines += ["", "مراجعة سلامة النظام المحاسبي (قراءة فقط):",
                    f"سلامة قاعدة SQLite: {integrity_review['sqlite_integrity']}",
                    f"حسابات بتصنيف غير معروف: {len(integrity_review['invalid_accounts'])}",
                    f"قيود مرحلة غير متوازنة/بلا تفاصيل: {len(integrity_review['unbalanced_posted_entries'])}",
                    f"قيود مرحلة قبل تاريخ البداية: {len(integrity_review['posted_entries_before_start'])}",
                    f"مخالفات العلاقات: {len(integrity_review['foreign_key_violations'])}",
                    f"الحالة العامة: {'سليم مبدئيًا' if integrity_review['ok'] else 'يتطلب مراجعة'}"]
                lines += ["ملاحظة: التقرير للقراءة فقط ولا ينشئ أو يعدل أي قيد.", "", "ميزان المراجعة:"]
                lines += [f"{x['account_code']} — {x['account_name']}: مدين {x['debit']:,.2f} ج.م؛ دائن {x['credit']:,.2f} ج.م" for x in tb]
                out.delete(*out.get_children())
                row_index=0
                section_titles={"تقرير صافي إيرادات الكاياك (الفترة المحددة):","ملخص الإيرادات والمصروفات للفترة المحددة:","تفصيل الإيرادات حسب النشاط وطريقة التحصيل:","الاشتراكات حسب حساب التحصيل:","تقرير إيرادات الاشتراكات المدفوعة:","تفصيل الأجور المسجلة حسب النوع:","تفصيل المصروفات حسب التصنيف:","تفاصيل العملاء والاشتراكات:","كشف كباتن التجديف (التشغيل والإحصاء):","كشف كباتن الكاياك (الصرف اليومي):","قائمة الدخل (القيود المرحلة فقط):","تفصيل الإيرادات:","تفصيل المصروفات:","المركز المالي التراكمي حتى نهاية الفترة:","مراجعة دفتر اليومية (القيود المرحلة فقط):","مطابقة وسائل التحصيل مع دفتر اليومية (صافي الحركة – القيود المرحلة فقط):","مراجعة سلامة النظام المحاسبي (قراءة فقط):","ميزان المراجعة:"}
                scope_categories={
                    "التقرير الشامل":"all",
                    "التقارير المالية":"finance",
                    "تقارير الأنشطة":"activities",
                    "تقارير الكباتن والمراكب":"captains",
                    "التقارير الإدارية والرقابية":"admin",
                    "قائمة الدخل":"finance",
                    "ميزان المراجعة":"finance",
                    "قائمة المركز المالي":"finance",
                    "مراجعة القيود وسلامة النظام":"admin",
                    "أرصدة حسابات الأطراف":"admin",
                    "تقرير الكاياك":"activities",
                    "تقرير التجديف":"activities",
                    "تقرير الإيرادات والمصروفات وصافي الربح/الخسارة":"finance",
                    "قائمة التدفقات النقدية":"finance",
                    "ميزان مراجعة تفصيلي بالأرصدة":"finance",
                    "الأستاذ العام لكل حساب":"finance",
                    "تقرير حركة الصندوق والبنوك":"finance",
                    "تقرير صافي إيرادات الكاياك النقدية":"activities",
                    "تقرير صافي إيرادات التجديف النقدية":"activities",
                    "تقرير إيرادات الكاياك كاملًا":"activities",
                    "تقرير إيرادات التجديف كاملًا":"activities",
                    "تقرير بوردز":"captains",
                    "تقرير حصة أصحاب مراكب الكاياك":"captains",
                    "نسبة أجور الكباتن":"captains",
                    "سجل وإهلاك الأصول الثابتة":"admin",
                    "حركة وتقييم المخزون":"admin",
                    "تقرير ضريبة القيمة المضافة":"finance",
                    "أعمار الدائنين حسب تاريخ الاستحقاق":"admin",
                    "المطابقة البنكية التفصيلية":"admin",
                    "تقرير التغيرات في حقوق الملكية":"finance",
                    "تقرير اللنش اليومي":"activities",
                    "تقرير الإرغوميتر اليومي":"activities",
                    "تقرير SUP اليومي":"activities",
                    "تقرير اليوجا اليومي":"activities",
                }
                section_categories={
                    "تقرير صافي إيرادات الكاياك (الفترة المحددة):":"activities",
                    "ملخص الإيرادات والمصروفات للفترة المحددة:":"finance",
                    "تفصيل الإيرادات حسب النشاط وطريقة التحصيل:":"activities",
                    "الاشتراكات حسب حساب التحصيل:":"finance",
                    "تقرير إيرادات الاشتراكات المدفوعة:":"finance",
                    "تفصيل الأجور المسجلة حسب النوع:":"captains",
                    "تفصيل المصروفات حسب التصنيف:":"finance",
                    "تفاصيل العملاء والاشتراكات:":"admin",
                    "كشف كباتن التجديف (التشغيل والإحصاء):":"captains",
                    "كشف كباتن الكاياك (الصرف اليومي):":"captains",
                    "قائمة الدخل (القيود المرحلة فقط):":"finance",
                    "تفصيل الإيرادات:":"finance",
                    "تفصيل المصروفات:":"finance",
                    "المركز المالي التراكمي حتى نهاية الفترة:":"finance",
                    "مراجعة دفتر اليومية (القيود المرحلة فقط):":"admin",
                    "مطابقة وسائل التحصيل مع دفتر اليومية (صافي الحركة – القيود المرحلة فقط):":"admin",
                    "مراجعة سلامة النظام المحاسبي (قراءة فقط):":"admin",
                    "ميزان المراجعة:":"finance",
                }
                selected_scope=scope_categories.get(report_scope.get(),"all")
                active_scope="finance"
                for line in lines:
                    item=str(line).strip()
                    if not item:
                        continue
                    if item in section_categories:
                        active_scope=section_categories[item]
                    if selected_scope != "all" and active_scope != selected_scope and not item.startswith("التقرير المالي والتشغيلي للفترة"):
                        continue
                    if item in section_titles or item.startswith("التقرير المالي والتشغيلي للفترة"):
                        out.insert("","end",values=(item,""),tags=("section",))
                        continue
                    if ": " in item:
                        label,value=item.split(": ",1)
                    else:
                        label,value=item,""
                    tag="even" if row_index % 2 else "odd"
                    out.insert("","end",values=(label,value),tags=(tag,))
                    row_index+=1
                total_value.configure(text=f"{float(s['net'] or 0):,.2f} ج.م")
                out.yview_moveto(0)
            except Exception as e:messagebox.showerror("خطأ في التقرير",str(e))

        # Every selector choice must dispatch to its own report route. Waffarha
        # has a dedicated detailed window; all other scopes refresh the report grid.
        def on_report_scope_selected(_event=None):
            if report_scope.get() == "تقرير وفرها – الخدمات والعمولات والتحصيلات":
                self.show_waffarha_receivables_report(start.get(), end.get())
            else:
                run()

        scope_combo.bind("<<ComboboxSelected>>", on_report_scope_selected)
        ttk.Button(bar,text="تحديث مؤشرات اليوم والشهر",command=refresh_kpis).pack(side="right",padx=8)
        # Dedicated two-row action panel prevents controls being squeezed into unreadable fragments.
        actions=ttk.LabelFrame(parent,text="أوامر التقرير المحدد",padding=(8,6))
        actions.pack(fill="x",padx=15,pady=(0,6))
        def open_selected_report_preview():
            # Always refresh the selected scope and period before opening the preview.
            if report_scope.get() == "تقرير وفرها – الخدمات والعمولات والتحصيلات":
                self.show_waffarha_receivables_report(start.get(), end.get())
                return
            run()
            if report_scope.get() in ("الأستاذ العام لكل حساب","ميزان مراجعة تفصيلي بالأرصدة",
                                      "قائمة الدخل","قائمة المركز المالي","قائمة التدفقات النقدية","تقرير التغيرات في حقوق الملكية",
                                      "الكاياك المسجل خلال الشهر","التجديف المسجل خلال الشهر",
                                      "تقرير حصة أصحاب مراكب الكاياك","تقرير بوردز","تقرير حركة الصندوق والبنوك",
                                      "تقرير وفرها – الخدمات والعمولات والتحصيلات","أرصدة حسابات الأطراف","نسبة أجور الكباتن",
                                      "تقرير التغيرات في حقوق الملكية","سجل وإهلاك الأصول الثابتة","حركة وتقييم المخزون",
                                      "تقرير ضريبة القيمة المضافة","أعمار الدائنين حسب تاريخ الاستحقاق","المطابقة البنكية التفصيلية"):
                return
            if out.get_children(""):
                title=f"{report_scope.get()} — من {start.get()} إلى {end.get()}"
                self.preview_treeview(out,title)
            else:
                messagebox.showwarning("معاينة التقرير","لا توجد بيانات لعرضها. اضغط عرض / تحديث التقرير أولًا.",parent=self)

        def print_selected_report():
            if report_scope.get() == "تقرير وفرها – الخدمات والعمولات والتحصيلات":
                self.show_waffarha_receivables_report(start.get(), end.get())
                return
            run()
            if report_scope.get() in ("الأستاذ العام لكل حساب","ميزان مراجعة تفصيلي بالأرصدة",
                                      "قائمة الدخل","قائمة المركز المالي","قائمة التدفقات النقدية","تقرير التغيرات في حقوق الملكية",
                                      "الكاياك المسجل خلال الشهر","التجديف المسجل خلال الشهر",
                                      "تقرير حصة أصحاب مراكب الكاياك","تقرير بوردز","تقرير حركة الصندوق والبنوك",
                                      "تقرير وفرها – الخدمات والعمولات والتحصيلات","أرصدة حسابات الأطراف","نسبة أجور الكباتن",
                                      "تقرير التغيرات في حقوق الملكية","سجل وإهلاك الأصول الثابتة","حركة وتقييم المخزون",
                                      "تقرير ضريبة القيمة المضافة","أعمار الدائنين حسب تاريخ الاستحقاق","المطابقة البنكية التفصيلية"):
                return
            if out.get_children(""):
                title=f"{report_scope.get()} — من {start.get()} إلى {end.get()}"
                self.print_treeview(out,title)
            else:
                messagebox.showwarning("طباعة التقرير","لا توجد بيانات للطباعة. راجع الفترة المحددة.",parent=self)

        action_specs=[
            ("عرض / تحديث التقرير",run),
            ("فتح التقرير للمراجعة",open_selected_report_preview),
            ("معاينة كاملة قبل الطباعة",open_selected_report_preview),
            ("طباعة التقرير / PDF",print_selected_report),
            ("تصدير التقرير المعروض Excel",lambda:self.export_treeview_xlsx(out,"تقرير OARSAIL حسب الاختيار والفترة")),
            ("تصدير جميع التقارير Excel",export_full_selected_range),
            ("فتح تقرير وفرها",lambda:self.show_waffarha_receivables_report(start.get(), end.get())),
            ("نسبة أجور الكباتن",lambda:self.show_activity_wage_ratio_report(start.get(),end.get())),
            ("تصدير ميزان المراجعة CSV",export_selected_range),
        ]
        # Compact, clearly captioned buttons: keep the full action names visible
        # while reducing their height and preventing the CSV button overlapping
        # the last report action.
        for idx,(caption,callback) in enumerate(action_specs):
            btn=ttk.Button(actions,text=caption,command=callback,width=18,style="ReportAction.TButton")
            btn.grid(row=idx//5,column=idx%5,sticky="ew",padx=3,pady=2,ipady=1)
        for col in range(5): actions.columnconfigure(col,weight=1,uniform="report_actions")
        # The report grid expands to fill the page; keep its command panel above it
        # so preview/print/open actions never fall below the visible window area.
        actions.pack_configure(before=report_wrap)
        refresh_kpis()

    def show_activity_wage_ratio_report(self, initial_start=None, initial_end=None):
        """Period report comparing activity income with cash-paid captain wages."""
        if not self.authorize("reports", "view"):
            return
        win=OarStandardToplevel(self)
        win.title("نسبة أجور الكباتن إلى دخل الكاياك والتجديف")
        win.geometry("1120x560")
        win.configure(bg="#DDF3FA")
        top=ttk.Frame(win,padding=10); top.pack(fill="x")
        ttk.Label(top,text="من تاريخ").pack(side="right",padx=4)
        start=ttk.Entry(top,width=14,justify="right")
        start.insert(0,initial_start or date.today().replace(day=1).strftime("%d-%m-%Y")); start.pack(side="right",padx=4)
        ttk.Label(top,text="إلى تاريخ").pack(side="right",padx=4)
        end=ttk.Entry(top,width=14,justify="right")
        end.insert(0,initial_end or date.today().strftime("%d-%m-%Y")); end.pack(side="right",padx=4)
        cols=("activity","income","captain_wages","wage_percent","net_after_wages","net_percent")
        labels={"activity":"النشاط","income":"إجمالي الدخل","captain_wages":"الأجور المصروفة نقدًا",
                "wage_percent":"نسبة الأجور من الدخل %","net_after_wages":"الدخل بعد خصم الأجور",
                "net_percent":"نسبة الدخل المتبقي %"}
        widths={"activity":150,"income":155,"captain_wages":175,"wage_percent":170,
                "net_after_wages":190,"net_percent":170}
        tree=ttk.Treeview(win,columns=cols,show="headings",height=8)
        for col in cols:
            tree.heading(col,text=labels[col]); tree.column(col,width=widths[col],anchor="center")
        tree.pack(fill="both",expand=True,padx=14,pady=12)
        tree.tag_configure("total",background="#DCEEF5",font=("Segoe UI",11,"bold"))
        formula=ttk.Label(win,text="نسبة الأجور = الأجور المصروفة نقدًا خلال الفترة ÷ إجمالي دخل النشاط × 100",
                          anchor="e",font=("Segoe UI",11,"bold"))
        formula.pack(fill="x",padx=18,pady=4)
        footer=ttk.Label(win,text="",anchor="e",font=("Segoe UI",11,"bold"))
        footer.pack(fill="x",padx=18,pady=5)
        def refresh():
            try:
                d1=parse_user_date(start.get(),"من تاريخ").isoformat()
                d2=parse_user_date(end.get(),"إلى تاريخ").isoformat()
                if d1>d2: raise ValueError("تاريخ البداية أكبر من النهاية.")
                report=db.activity_wage_ratio_report(d1,d2)
                tree.delete(*tree.get_children())
                for row in report["rows"]:
                    tree.insert("","end",values=(row["activity"],f"{row['income']:,.2f}",
                        f"{row['captain_wages']:,.2f}",f"{row['wage_percent']:.2f}%",
                        f"{row['net_after_wages']:,.2f}",f"{row['net_percent']:.2f}%"))
                t=report["totals"]
                tree.insert("","end",values=("الإجمالي",f"{t['income']:,.2f}",
                    f"{t['captain_wages']:,.2f}",f"{t['wage_percent']:.2f}%",
                    f"{t['net_after_wages']:,.2f}",f"{t['net_percent']:.2f}%"),tags=("total",))
                footer.config(text=(f"إجمالي الدخل: {t['income']:,.2f} ج.م  |  "
                    f"إجمالي الأجور: {t['captain_wages']:,.2f} ج.م  |  "
                    f"الدخل بعد الأجور: {t['net_after_wages']:,.2f} ج.م"))
            except Exception as exc:
                messagebox.showerror("تعذر إعداد تقرير نسبة الأجور",str(exc),parent=win)
        actions=ttk.Frame(win,padding=8); actions.pack(fill="x")
        ttk.Button(actions,text="عرض الفترة",command=refresh).pack(side="right",padx=4)
        ttk.Button(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"نسبة أجور الكباتن إلى الدخل")).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"نسبة أجور الكباتن إلى الدخل")).pack(side="right",padx=4)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def show_waffarha_receivables_report(self, initial_start=None, initial_end=None):
        """Detailed Waffarha statement: gross services, 10% commission, net receivable and settlements."""
        if not self.authorize("reports", "view"):
            return
        win=OarStandardToplevel(self)
        win.title("تقرير مستحقات وفرها بعد خصم عمولة 10%")
        win.geometry("1220x720")
        win.configure(bg="#EAF5FC")
        top=ttk.Frame(win,padding=10); top.pack(fill="x")
        ttk.Label(top,text="من تاريخ").pack(side="right",padx=4)
        start=ttk.Entry(top,width=13,justify="right"); start.insert(0,initial_start or date.today().replace(day=1).strftime("%d-%m-%Y")); start.pack(side="right",padx=4)
        ttk.Label(top,text="إلى تاريخ").pack(side="right",padx=4)
        end=ttk.Entry(top,width=13,justify="right"); end.insert(0,initial_end or date.today().strftime("%d-%m-%Y")); end.pack(side="right",padx=4)
        summary=ttk.LabelFrame(win,text="ملخص المستحقات بالجنيه المصري",padding=8); summary.pack(fill="x",padx=10,pady=5)
        summary_vars={}
        for key,label in (("opening_balance","رصيد أول المدة"),("gross_services","خدمات الفترة"),("commission","عمولة الفترة"),("net_receivable","صافي مستحق الفترة"),("collected","تحصيلات الفترة"),("outstanding","الرصيد المتبقي حتى النهاية")):
            cell=ttk.Frame(summary,padding=5); cell.pack(side="right",fill="x",expand=True)
            ttk.Label(cell,text=label,font=("Segoe UI",9,"bold")).pack()
            var=tk.StringVar(value="0.00")
            ttk.Label(cell,textvariable=var,font=("Segoe UI",12,"bold"),foreground="#07518C").pack()
            summary_vars[key]=var
        notebook=ttk.Notebook(win); notebook.pack(fill="both",expand=True,padx=10,pady=5)
        service_tab=ttk.Frame(notebook); collection_tab=ttk.Frame(notebook)
        notebook.add(service_tab,text="الخدمات والمستحقات")
        notebook.add(collection_tab,text="التحصيلات والتسويات")
        service_cols=("service_date","reference","description","gross_amount","commission_amount","receivable_amount","collected_amount","remaining_amount","last_collection_date")
        service_heads=("تاريخ الخدمة","المرجع","البيان / العميل","إجمالي الخدمة","عمولة 10% / المسجلة","صافي المستحق","المحصل حتى نهاية الفترة","المتبقي","آخر تحصيل")
        service_tree=ttk.Treeview(service_tab,columns=service_cols,show="headings")
        for col,heading in zip(service_cols,service_heads):
            service_tree.heading(col,text=heading); service_tree.column(col,width=125,anchor="center")
        service_tree.column("description",width=190,anchor="e")
        service_tree.pack(fill="both",expand=True)
        collection_cols=("collection_date","reference","source_type","amount","bank_account_code")
        collection_heads=("تاريخ التحصيل","مرجع العملية","نوع التحصيل","المبلغ","حساب الإيداع")
        collection_tree=ttk.Treeview(collection_tab,columns=collection_cols,show="headings")
        for col,heading in zip(collection_cols,collection_heads):
            collection_tree.heading(col,text=heading); collection_tree.column(col,width=180,anchor="center")
        collection_tree.pack(fill="both",expand=True)
        note=ttk.Label(win,text="يعرض الكشف جميع العمليات حتى نهاية الفترة، ويحسب رصيد أول المدة والتحصيلات خلال الفترة والرصيد الختامي. السجلات التاريخية تحتفظ بصافي المستحق المسجل وقتها.",foreground="#72521A")
        note.pack(anchor="e",padx=15,pady=3)
        summary_tree=ttk.Treeview(summary,columns=("metric","amount"),show="headings",height=2)
        summary_tree.heading("metric",text="بيان الملخص"); summary_tree.heading("amount",text="القيمة بالجنيه")
        summary_tree.column("metric",width=260,anchor="e"); summary_tree.column("amount",width=180,anchor="center")
        summary_tree.pack(fill="x",pady=(6,0))
        current={"report":None}
        def refresh():
            try:
                d1=parse_user_date(start.get(),"تاريخ البداية").isoformat()
                d2=parse_user_date(end.get(),"تاريخ النهاية").isoformat()
                report=db.waffarha_receivables_report(d1,d2)
                current["report"]=report
                for tree in (service_tree,collection_tree): tree.delete(*tree.get_children())
                for r in report["services"]:
                    service_tree.insert("","end",values=(r["service_date"],r["reference"],r["description"],
                        f"{r['gross_amount']:,.2f}",f"{r['commission_amount']:,.2f}",f"{r['receivable_amount']:,.2f}",
                        f"{r['collected_amount']:,.2f}",f"{r['remaining_amount']:,.2f}",r["last_collection_date"] or "—"))
                for r in report["collections"]:
                    collection_tree.insert("","end",values=(r["collection_date"],r["reference"],r["source_type"],
                        f"{r['amount']:,.2f}",r["bank_account_code"]))
                for key,var in summary_vars.items(): var.set(f"{report[key]:,.2f} ج.م")
                summary_tree.delete(*summary_tree.get_children())
                summary_labels=(("opening_balance","رصيد أول المدة"),("gross_services","إجمالي الخدمات"),("commission","إجمالي العمولة"),("net_receivable","صافي المستحق"),("collected","إجمالي التحصيلات"),("outstanding","الرصيد المتبقي"))
                for key,label in summary_labels:
                    summary_tree.insert("","end",values=(label,f"{report[key]:,.2f}"))
            except Exception as exc:
                messagebox.showerror("تعذر إعداد تقرير وفرها",str(exc),parent=win)
        def export_services(): self.export_treeview_xlsx(service_tree,"تقرير مستحقات وفرها")
        def export_collections(): self.export_treeview_xlsx(collection_tree,"تحصيلات وفرها")
        actions=ttk.Frame(win,padding=8); actions.pack(fill="x")
        ttk.Button(actions,text="عرض / تحديث الفترة",command=refresh).pack(side="right",padx=4)
        ttk.Button(actions,text="تصدير ملخص وفرها Excel",command=lambda:self.export_treeview_xlsx(summary_tree,"ملخص مستحقات وفرها")).pack(side="right",padx=4)
        ttk.Button(actions,text="تصدير الخدمات Excel",command=export_services).pack(side="right",padx=4)
        ttk.Button(actions,text="تصدير التحصيلات Excel",command=export_collections).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF للملخص",command=lambda:self.print_treeview(summary_tree,"ملخص مستحقات وفرها")).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF للخدمات",command=lambda:self.print_treeview(service_tree,"تقرير مستحقات وفرها")).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF للتحصيلات",command=lambda:self.print_treeview(collection_tree,"تحصيلات وفرها")).pack(side="right",padx=4)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def show_financial_statement_report(self, report_name, initial_start=None, initial_end=None):
        """Open one formal financial statement in its own window with its own filters and outputs.

        Income statement and equity changes use a date range. The statement of financial
        position is cumulative as of the end date. Cash flow is a selected-period report.
        Double-clicking an account opens its independent general ledger; double-clicking
        a cash-flow detail opens its source journal entry.
        """
        if not self.authorize("reports", "view"):
            return
        allowed = {"قائمة الدخل", "قائمة المركز المالي", "قائمة التدفقات النقدية", "تقرير التغيرات في حقوق الملكية"}
        if report_name not in allowed:
            raise ValueError("اسم القائمة المالية غير مدعوم.")

        is_position = report_name == "قائمة المركز المالي"
        default_start = parse_user_date(initial_start, "تاريخ البداية").strftime("%d-%m-%Y") if initial_start else date.today().replace(day=1).strftime("%d-%m-%Y")
        default_end = parse_user_date(initial_end, "تاريخ النهاية").strftime("%d-%m-%Y") if initial_end else date.today().strftime("%d-%m-%Y")

        win = OarStandardToplevel(self)
        win.title(f"{report_name} — OARSAIL PLATINUM 2026")
        win.geometry("1260x760")
        win.minsize(980, 600)
        win.configure(bg="#EAF5FC")

        header = ttk.Frame(win, padding=(12, 10, 12, 5))
        header.pack(fill="x")
        ttk.Label(header, text=report_name, font=("Segoe UI", 16, "bold")).pack(side="right")
        ttk.Label(header, text="مستند إلى القيود المرحلة في دفتر اليومية الموحد", foreground="#315A78").pack(side="left")

        filters = ttk.LabelFrame(win, text="الفترة المحاسبية", padding=(10, 7))
        filters.pack(fill="x", padx=12, pady=5)
        start_var = tk.StringVar(value=default_start)
        end_var = tk.StringVar(value=default_end)
        if not is_position:
            ttk.Label(filters, text="من تاريخ").pack(side="right", padx=(5, 2))
            ttk.Entry(filters, textvariable=start_var, width=14, justify="center").pack(side="right", padx=4)
        else:
            ttk.Label(filters, text="تاريخ إعداد المركز المالي حتى").pack(side="right", padx=(5, 2))
        ttk.Label(filters, text="إلى تاريخ" if not is_position else "تاريخ المركز").pack(side="right", padx=(10, 2))
        ttk.Entry(filters, textvariable=end_var, width=14, justify="center").pack(side="right", padx=4)

        columns_by_report = {
            "قائمة الدخل": ("section", "code", "account", "amount"),
            "قائمة المركز المالي": ("section", "code", "account", "amount"),
            "قائمة التدفقات النقدية": ("section", "date", "journal", "description", "inflow", "outflow", "net"),
            "تقرير التغيرات في حقوق الملكية": ("section", "code", "account", "opening", "credits", "debits", "closing"),
        }
        headings_by_report = {
            "قائمة الدخل": {"section": "البند", "code": "كود الحساب", "account": "الحساب", "amount": "المبلغ بالجنيه"},
            "قائمة المركز المالي": {"section": "التصنيف", "code": "كود الحساب", "account": "الحساب", "amount": "الرصيد حتى التاريخ"},
            "قائمة التدفقات النقدية": {"section": "التصنيف", "date": "التاريخ", "journal": "رقم القيد", "description": "البيان", "inflow": "داخل", "outflow": "خارج", "net": "الصافي"},
            "تقرير التغيرات في حقوق الملكية": {"section": "التصنيف", "code": "كود الحساب", "account": "حساب حقوق الملكية", "opening": "أول المدة", "credits": "إضافات / دائن", "debits": "مسحوبات / مدين", "closing": "آخر المدة"},
        }
        widths_by_report = {
            "قائمة الدخل": {"section": 180, "code": 110, "account": 570, "amount": 180},
            "قائمة المركز المالي": {"section": 180, "code": 110, "account": 570, "amount": 180},
            "قائمة التدفقات النقدية": {"section": 150, "date": 105, "journal": 90, "description": 440, "inflow": 130, "outflow": 130, "net": 130},
            "تقرير التغيرات في حقوق الملكية": {"section": 150, "code": 110, "account": 330, "opening": 145, "credits": 145, "debits": 145, "closing": 145},
        }
        columns = columns_by_report[report_name]
        table_shell = ttk.Frame(win, padding=(10, 4))
        table_shell.pack(fill="both", expand=True)
        tree = ttk.Treeview(table_shell, columns=columns, show="headings", height=20)
        for col in columns:
            tree.heading(col, text=headings_by_report[report_name][col])
            tree.column(col, width=widths_by_report[report_name][col], anchor="e" if col in ("account", "description", "section") else "center", stretch=col in ("account", "description"))
        ybar = ttk.Scrollbar(table_shell, orient="vertical", command=tree.yview)
        xbar = ttk.Scrollbar(table_shell, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        tree.grid(row=0, column=0, sticky="nsew")
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        table_shell.rowconfigure(0, weight=1)
        table_shell.columnconfigure(0, weight=1)
        tree.tag_configure("section", background="#DCEAF3", foreground="#173B55", font=("Segoe UI", 10, "bold"))
        tree.tag_configure("total", background="#E4EEDC", foreground="#24452A", font=("Segoe UI", 10, "bold"))
        tree.tag_configure("odd", background="#F3F8FB")
        tree.tag_configure("even", background="#FFFFFF")
        tree.tag_configure("warning", background="#FFF2D8", foreground="#745014")

        summary_var = tk.StringVar(value="حدد الفترة ثم اضغط عرض القائمة.")
        ttk.Label(win, textvariable=summary_var, anchor="e", justify="right", padding=(12, 8), font=("Segoe UI", 10, "bold")).pack(fill="x")
        note_var = tk.StringVar(value="")
        ttk.Label(win, textvariable=note_var, anchor="e", justify="right", padding=(12, 2), foreground="#76551B", wraplength=1180).pack(fill="x")

        current = {"data": None, "start": None, "end": None, "account_rows": {}, "journal_rows": {}}

        def add_row(values, tag="odd", account_code=None, journal_id=None):
            iid = tree.insert("", "end", values=values, tags=(tag,))
            if account_code:
                current["account_rows"][iid] = str(account_code)
            if journal_id:
                current["journal_rows"][iid] = int(journal_id)
            return iid

        def money(value):
            return f"{float(value or 0):,.2f}"

        def refresh():
            try:
                end_date = parse_user_date(end_var.get(), "تاريخ المركز" if is_position else "تاريخ النهاية").isoformat()
                if is_position:
                    start_date = db.ACCOUNTING_START_DATE
                else:
                    start_date = parse_user_date(start_var.get(), "تاريخ البداية").isoformat()
                    if start_date > end_date:
                        raise ValueError("تاريخ البداية يجب ألا يتجاوز تاريخ النهاية.")
                tree.delete(*tree.get_children())
                current["account_rows"].clear()
                current["journal_rows"].clear()
                idx = 0

                def section(label):
                    nonlocal idx
                    values = [""] * len(columns)
                    values[0] = label
                    add_row(tuple(values), "section")
                    idx += 1

                def account_line(group, row, amount):
                    nonlocal idx
                    values = (group, row["account_code"], row["account_name"], money(amount))
                    add_row(values, "even" if idx % 2 == 0 else "odd", account_code=row["account_code"])
                    idx += 1

                if report_name == "قائمة الدخل":
                    data = db.income_statement(start_date, end_date)
                    section("الإيرادات")
                    for row in data["revenues"]:
                        account_line("إيراد", row, row["balance"])
                    section("مردودات وخصومات الإيرادات")
                    for row in data["contra_revenues"]:
                        account_line("مردودات", row, row["balance"])
                    section("المصروفات")
                    for row in data["expenses"]:
                        account_line("مصروف", row, row["balance"])
                    section("ملخص قائمة الدخل")
                    for label, value in (("إجمالي الإيرادات", data["total_revenue"]),
                                         ("مردودات وخصومات الإيرادات", data["total_contra_revenue"]),
                                         ("صافي الإيرادات", data["net_revenue"]),
                                         ("إجمالي المصروفات", data["total_expenses"]),
                                         ("صافي الربح / الخسارة", data["net_profit"])):
                        add_row(("إجمالي", "", label, money(value)), "total")
                    summary_var.set(f"قائمة الدخل من {display_user_date(start_date)} إلى {display_user_date(end_date)} | صافي الإيرادات: {money(data['net_revenue'])} | المصروفات: {money(data['total_expenses'])} | النتيجة: {money(data['net_profit'])} جنيه")
                    note_var.set("تُعرض الحسابات ذات طبيعة الإيراد والمردودات والمصروفات كلٌ في سطر مستقل، اعتماداً على القيود المرحلة فقط.")
                elif report_name == "قائمة المركز المالي":
                    data = db.financial_position(end_date)
                    section("الأصول")
                    for row in data["assets"]:
                        account_line("أصل", row, row["balance"])
                    section("الالتزامات")
                    for row in data["liabilities"]:
                        account_line("التزام", row, row["balance"])
                    section("حقوق الملكية")
                    for row in data["equity"]:
                        account_line("حقوق ملكية", row, row["balance"])
                    add_row(("حقوق ملكية", "", "نتيجة الفترة منذ بداية النظام — غير مقفلة", money(data["period_profit"])), "warning")
                    section("ملخص المركز المالي")
                    for label, value in (("إجمالي الأصول", data["total_assets"]),
                                         ("إجمالي الالتزامات", data["total_liabilities"]),
                                         ("حقوق الملكية قبل نتيجة الفترة", data["total_equity"]),
                                         ("نتيجة الفترة غير المقفلة", data["period_profit"]),
                                         ("إجمالي الالتزامات وحقوق الملكية", data["total_liabilities_equity"]),
                                         ("فرق المركز المالي", data["difference"])):
                        add_row(("إجمالي", "", label, money(value)), "total" if label != "فرق المركز المالي" else ("total" if abs(data["difference"]) <= 0.009 else "warning"))
                    summary_var.set(f"المركز المالي كما في {display_user_date(end_date)} | الأصول: {money(data['total_assets'])} | الالتزامات وحقوق الملكية: {money(data['total_liabilities_equity'])} | الفرق: {money(data['difference'])} جنيه")
                    note_var.set("المركز المالي تراكمي حتى التاريخ المحدد. نتيجة الفترة معروضة منفصلة لأنها لم تُقفل تلقائياً في الأرباح المحتجزة؛ لا تعتمد القائمة قبل إدخال الأرصدة الافتتاحية والتحقق من فرق المركز.")
                elif report_name == "قائمة التدفقات النقدية":
                    data = db.cash_flow_statement(start_date, end_date)
                    for group, title, inflow_key, outflow_key, net_key in (
                        ("operating", "التدفقات النقدية من الأنشطة التشغيلية", "operating_inflows", "operating_outflows", "net_operating"),
                        ("investing", "التدفقات النقدية من الأنشطة الاستثمارية", "investing_inflows", "investing_outflows", "net_investing"),
                        ("financing", "التدفقات النقدية من الأنشطة التمويلية", "financing_inflows", "financing_outflows", "net_financing"),
                    ):
                        section(title)
                        add_row((group, "", "", "متحصلات", money(data[inflow_key]), "0.00", money(data[inflow_key])), "even" if idx % 2 == 0 else "odd")
                        add_row((group, "", "", "مدفوعات", "0.00", money(data[outflow_key]), money(-float(data[outflow_key] or 0))), "even" if idx % 2 == 0 else "odd")
                        add_row((group, "", "", "صافي التدفق", "", "", money(data[net_key])), "total")
                        idx += 3
                    section("تفاصيل الحركات النقدية المرحلة")
                    for row in data["details"]:
                        classification = {"operating": "تشغيلية", "investing": "استثمارية", "financing": "تمويلية"}.get(row["classification"], row["classification"])
                        add_row((classification, display_user_date(row["date"]), row["journal_id"], row["description"], money(row["inflow"]), money(row["outflow"]), money(row["inflow"]-row["outflow"])), "even" if idx % 2 == 0 else "odd", journal_id=row["journal_id"])
                        idx += 1
                    summary_var.set(f"التدفقات النقدية من {display_user_date(start_date)} إلى {display_user_date(end_date)} | صافي التغير في النقدية: {money(data['net_change'])} جنيه")
                    note_var.set(data["method_note"])
                else:
                    data = db.equity_changes_report(start_date, end_date)
                    section("حركة كل حساب من حسابات حقوق الملكية")
                    for row in data["rows"]:
                        add_row(("حقوق ملكية", row["account_code"], row["account_name"], money(row["opening_balance"]), money(row["contributions_and_credits"]), money(row["drawings_and_debits"]), money(row["closing_balance"])), "even" if idx % 2 == 0 else "odd", account_code=row["account_code"])
                        idx += 1
                    section("ملخص التغيرات في حقوق الملكية")
                    for label, value in (("حقوق الملكية أول المدة", data["opening_equity"]),
                                         ("إضافات وحركات دائنة خلال الفترة", data["period_credits"]),
                                         ("مسحوبات وحركات مدينة خلال الفترة", data["period_debits"]),
                                         ("ربح / خسارة الفترة", data["period_profit"]),
                                         ("حقوق الملكية مع نتيجة الفترة", data["closing_equity_with_profit"])):
                        add_row(("إجمالي", "", label, money(value), "", "", ""), "total")
                    summary_var.set(f"التغيرات في حقوق الملكية من {display_user_date(start_date)} إلى {display_user_date(end_date)} | رصيد الإقفال مع نتيجة الفترة: {money(data['closing_equity_with_profit'])} جنيه")
                    note_var.set(data["note"])
                current.update(data=data, start=start_date, end=end_date)
                apply_rtl_widget_tree(win)
            except Exception as exc:
                messagebox.showerror(f"تعذر عرض {report_name}", str(exc), parent=win)

        def open_detail(_event=None):
            selection = tree.selection()
            if not selection:
                return
            iid = selection[0]
            code = current["account_rows"].get(iid)
            journal_id = current["journal_rows"].get(iid)
            if code:
                ledger_start = db.ACCOUNTING_START_DATE if is_position else current["start"]
                self.show_general_ledger(ledger_start, current["end"], code)
            elif journal_id:
                self.show_unified_journal_detail(journal_id)

        def export_current():
            if not self.authorize("reports", "export") or current["data"] is None:
                return
            self.export_treeview_xlsx(tree, report_name)

        def print_current():
            if current["data"] is None:
                messagebox.showinfo(report_name, "اعرض القائمة أولاً قبل الطباعة.", parent=win)
                return
            self.print_treeview(tree, report_name)

        actions = ttk.Frame(win, padding=(10, 5, 10, 10))
        actions.pack(fill="x")
        ttk.Button(filters, text="عرض / تحديث القائمة", command=refresh).pack(side="right", padx=6)
        ttk.Button(actions, text="فتح الأستاذ العام للحساب المحدد", command=open_detail).pack(side="right", padx=4)
        ttk.Button(actions, text="تصدير Excel", command=export_current).pack(side="right", padx=4)
        ttk.Button(actions, text="طباعة / PDF", command=print_current).pack(side="right", padx=4)
        ttk.Button(actions, text="إغلاق", command=win.destroy).pack(side="left", padx=4)
        tree.bind("<Double-1>", open_detail)
        refresh()
        apply_rtl_widget_tree(win)

    def show_advanced_accounting_report(self, report_name, date_from, date_to):
        """Dedicated detailed viewer for advanced accounting reports."""
        if not self.authorize("reports", "view"):
            return
        win=OarStandardToplevel(self); win.title(report_name); win.geometry("1250x700"); win.configure(bg=COLORS["bg"])
        header=ttk.Frame(win,padding=10); header.pack(fill="x")
        ttk.Label(header,text=report_name,font=("Segoe UI",15,"bold")).pack(side="right")
        ttk.Label(header,text=f"الفترة: {date_from} إلى {date_to}",foreground="#315A78").pack(side="left")
        toolbar=ttk.Frame(win,padding=(8,4)); toolbar.pack(fill="x")
        tree_frame=ttk.Frame(win,padding=8); tree_frame.pack(fill="both",expand=True)
        tree=None; summary=tk.StringVar(value="")
        ttk.Label(win,textvariable=summary,font=("Segoe UI",10,"bold"),anchor="e",padding=8).pack(fill="x")
        def make_tree(columns,headings,widths):
            nonlocal tree
            for child in tree_frame.winfo_children():
                child.destroy()
            tree=ttk.Treeview(tree_frame,columns=columns,show="headings",height=20)
            for col,title,width in zip(columns,headings,widths):
                tree.heading(col,text=title); tree.column(col,width=width,anchor="center",stretch=True)
            sy=ttk.Scrollbar(tree_frame,orient="vertical",command=tree.yview); sx=ttk.Scrollbar(tree_frame,orient="horizontal",command=tree.xview)
            tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
            tree.grid(row=0,column=0,sticky="nsew"); sy.grid(row=0,column=1,sticky="ns"); sx.grid(row=1,column=0,sticky="ew")
            tree_frame.rowconfigure(0,weight=1); tree_frame.columnconfigure(0,weight=1)
        def export_current():
            if tree and tree.get_children(): self.export_treeview_xlsx(tree,report_name)
            else: messagebox.showinfo(report_name,"لا توجد بيانات للتصدير.",parent=win)
        def print_current():
            if tree and tree.get_children(): self.print_treeview(tree,report_name)
            else: messagebox.showinfo(report_name,"لا توجد بيانات للطباعة.",parent=win)
        ttk.Button(toolbar,text="تصدير Excel",command=export_current).pack(side="right",padx=4)
        ttk.Button(toolbar,text="طباعة / PDF",command=print_current).pack(side="right",padx=4)
        ttk.Button(toolbar,text="تحديث",command=lambda:refresh()).pack(side="right",padx=4)
        ttk.Button(toolbar,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        def refresh():
            if report_name=="تقرير التغيرات في حقوق الملكية":
                r=db.equity_changes_report(date_from,date_to)
                make_tree(("code","name","opening","credit","debit","closing"),
                    ("كود الحساب","حساب حقوق الملكية","رصيد أول المدة","إضافات / دائن","مسحوبات / مدين","رصيد آخر المدة"),(100,260,150,150,150,160))
                for x in r["rows"]: tree.insert("","end",values=(x["account_code"],x["account_name"],f'{x["opening_balance"]:,.2f}',f'{x["contributions_and_credits"]:,.2f}',f'{x["drawings_and_debits"]:,.2f}',f'{x["closing_balance"]:,.2f}'))
                summary.set(f'حقوق الملكية أول المدة: {r["opening_equity"]:,.2f} | حركة دائنة: {r["period_credits"]:,.2f} | حركة مدينة: {r["period_debits"]:,.2f} | ربح / خسارة الفترة: {r["period_profit"]:,.2f} | حقوق الملكية مع نتيجة الفترة: {r["closing_equity_with_profit"]:,.2f} — {r["note"]}')
            elif report_name=="سجل وإهلاك الأصول الثابتة":
                r=db.fixed_asset_depreciation_report(date_from,date_to)
                make_tree(("code","name","acq","cost","life","monthly","period","accum","nbv","status"),
                    ("الكود","الأصل","تاريخ الاقتناء","التكلفة","العمر/شهر","الإهلاك الشهري","إهلاك الفترة","مجمع الإهلاك المحسوب","صافي القيمة الدفترية","الحالة"),(90,190,110,110,90,110,110,140,140,150))
                for x in r["rows"]: tree.insert("","end",values=(x.get("asset_code") or x["asset_id"],x["asset_name"],x.get("acquisition_date") or "—",f'{float(x.get("acquisition_cost") or 0):,.2f}',x.get("useful_life_months") or "—",f'{float(x.get("monthly_depreciation",0) or 0):,.2f}',f'{x.get("period_depreciation",0):,.2f}',f'{x.get("accumulated_depreciation",0):,.2f}',f'{x.get("net_book_value",0):,.2f}',x["status"]))
                summary.set(f'إهلاك الفترة للأصول المرتبطة بقيود اقتناء: {r["total_period_depreciation"]:,.2f} | مجمع الإهلاك: {r["total_accumulated_depreciation"]:,.2f} | صافي القيمة الدفترية: {r["total_net_book_value"]:,.2f} | أصول بلا ربط اقتناء: {r.get("unlinked_asset_count",0)} بقيمة {r.get("unlinked_asset_cost",0):,.2f} | أصول ناقصة البيانات: {r["incomplete_count"]}. {r["note"]}')
            elif report_name=="حركة وتقييم المخزون":
                r=db.inventory_valuation_report(date_from,date_to)
                make_tree(("id","name","qty","unit","avg","value","count","status"),
                    ("رقم الصنف","اسم الصنف","الرصيد الكمي","الوحدة","متوسط تكلفة الوحدة","قيمة المخزون","حركات الفترة","حالة التقييم"),(90,240,120,90,150,150,120,180))
                for x in r["rows"]: tree.insert("","end",values=(x["equipment_id"],x["equipment_name"],x["quantity"],x["unit"],f'{x["average_unit_cost"]:,.2f}',f'{x["stock_value"]:,.2f}',x["movement_count"],x["status"]))
                summary.set(f'إجمالي الكميات: {r["total_quantity"]:,.2f} | قيمة المخزون المقيمة: {r["total_stock_value"]:,.2f} ج.م | أصناف بلا تكلفة افتتاحية: {len(r["items_missing_cost"])}. {r["note"]}')
            elif report_name=="تقرير ضريبة القيمة المضافة":
                r=db.vat_summary_report(date_from,date_to)
                make_tree(("date","type","source","ref","party","base","rate","tax","total","journal"),
                    ("التاريخ","نوع الضريبة","المصدر","رقم العملية","العميل / المورد","الوعاء الضريبي","النسبة %","الضريبة","الإجمالي","رقم القيد"),(100,100,100,100,180,130,90,110,130,90))
                for x in r["rows"]: tree.insert("","end",values=(x["tax_date"],"مخرجات" if x["tax_type"]=="OUTPUT" else "مدخلات",x["source_type"],x["source_id"],x["party_name"] or "—",f'{x["taxable_amount"]:,.2f}',f'{x["tax_rate"]:,.2f}',f'{x["tax_amount"]:,.2f}',f'{x["total_amount"]:,.2f}',x["journal_id"]))
                summary.set(f'ضريبة المخرجات: {r["output_tax"]:,.2f} | ضريبة المدخلات: {r["input_tax"]:,.2f} | صافي الضريبة: {r["net_tax_payable"]:,.2f}. {r["note"]}')
            elif report_name=="أعمار الدائنين حسب تاريخ الاستحقاق":
                r=db.accounts_payable_aging_report(date_to)
                make_tree(("name","code","current","d30","d60","d90","over90","total"),
                    ("اسم الدائن","كود الحساب","غير مستحق","1-30 يوم","31-60 يوم","61-90 يوم","أكثر من 90","الإجمالي"),(220,110,130,130,130,130,140,150))
                for x in r["rows"]: tree.insert("","end",values=(x["party_name"],x["account_code"],f'{x["غير مستحق"]:,.2f}',f'{x["1-30 يومًا"]:,.2f}',f'{x["31-60 يومًا"]:,.2f}',f'{x["61-90 يومًا"]:,.2f}',f'{x["أكثر من 90 يومًا"]:,.2f}',f'{x["total_due"]:,.2f}'))
                summary.set(f'إجمالي المستحقات القائمة حتى {date_to}: {r["total_due"]:,.2f} ج.م. {r["note"]}')
            elif report_name=="المطابقة البنكية التفصيلية":
                with self.conn() as c: banks=[dict(x) for x in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='ASSET' AND account_code IN ('102','103') AND is_active=1 ORDER BY account_code")]
                if not banks:
                    make_tree(("msg",),("البيان",),(900,)); tree.insert("","end",values=("لا توجد حسابات بنكية مهيأة.",)); summary.set("أضف حساب البنك ودليل الحركة أولاً."); return
                labels=[f'{x["account_code"]} - {x["account_name"]}' for x in banks]
                if not hasattr(win,"_bank_choice"):
                    win._bank_choice=tk.StringVar(value=labels[0]); ttk.Label(toolbar,text="حساب البنك:").pack(side="right"); ttk.Combobox(toolbar,textvariable=win._bank_choice,values=labels,state="readonly",width=32).pack(side="right",padx=4)
                    def import_csv():
                        fpath=filedialog.askopenfilename(parent=win,title="اختيار كشف البنك CSV",filetypes=[("CSV","*.csv"),("كل الملفات","*.*")])
                        if not fpath:return
                        try:
                            code=win._bank_choice.get().split(" - ",1)[0]
                            result=db.import_bank_statement_csv(fpath,code,self.user["user_id"])
                            messagebox.showinfo("استيراد كشف البنك",f'تم استيراد {result["inserted"]} حركة وتجاوز {result["skipped_duplicates"]} مكرر.',parent=win); refresh()
                        except Exception as exc: messagebox.showerror("تعذر استيراد كشف البنك",str(exc),parent=win)
                    ttk.Button(toolbar,text="استيراد كشف CSV",command=import_csv).pack(side="right",padx=4)
                    def manual_match():
                        sel=tree.selection()
                        if not sel: return messagebox.showwarning("مطابقة البنك","حدد حركة كشف بنك أولاً.",parent=win)
                        vals=tree.item(sel[0],"values")
                        if len(vals)<8 or not str(vals[0]).isdigit(): return messagebox.showwarning("مطابقة البنك","حدد صف كشف بنك غير مطابق.",parent=win)
                        jid=simpledialog.askinteger("ربط يدوي","أدخل رقم قيد اليومية المطابق:",parent=win,minvalue=1)
                        if not jid:return
                        try: db.match_bank_statement_line(int(vals[0]),jid); refresh()
                        except Exception as exc: messagebox.showerror("تعذر الربط",str(exc),parent=win)
                    ttk.Button(toolbar,text="ربط يدوي برقم القيد",command=manual_match).pack(side="right",padx=4)
                make_tree(("id","kind","date","description","reference","amount","status","journal"),
                    ("رقم الحركة","المصدر","التاريخ","البيان","المرجع","المبلغ (+ إيداع / - سحب)","الحالة","قيد اليومية"),(90,100,100,280,140,160,120,100))
                code=win._bank_choice.get().split(" - ",1)[0]
                r=db.bank_reconciliation_report(code,date_from,date_to)
                for x in r["statement_rows"]: tree.insert("","end",values=(x["statement_line_id"],"كشف البنك",x["statement_date"],x["description"],x["reference"] or "—",f'{x["signed_amount"]:,.2f}',x["status"],x["matched_journal_id"] or "—"))
                for x in r["unmatched_book"]: tree.insert("","end",values=("—","دفتر اليومية",x["journal_date"],x["description"],"—",f'{x["signed_amount"]:,.2f}',"غير ظاهر بكشف البنك",x["journal_id"]))
                summary.set(f'رصيد حركات كشف البنك للفترة: {r["statement_total"]:,.2f} | صافي حركة الدفاتر: {r["book_total"]:,.2f} | الفرق: {r["difference"]:,.2f} | مطابق: {r["matched_count"]} | بنود كشف غير مطابقة: {len(r["unmatched_statement"])} | قيود غير موجودة بالكشف: {len(r["unmatched_book"])}. {r["note"]}')
                return
        # Add workflow buttons for the report categories that have controlled posting / source intake.
        if report_name=="سجل وإهلاك الأصول الثابتة":
            def post_depr():
                if not self.authorize("journals","create"): return
                if not messagebox.askyesno("اعتماد الإهلاك",f"ترحيل إهلاك شهر {date_to[:7]} للأصول التي اكتملت بياناتها؟",parent=win): return
                try:
                    first=date.fromisoformat(date_to).replace(day=1).isoformat()
                    result=db.post_fixed_asset_depreciation_period(first,date_to,self.user["user_id"])
                    messagebox.showinfo("ترحيل الإهلاك",f'تم ترحيل {len(result["posted"])} أصل وتجاوز {len(result["skipped"])} أصل يحتاج بيانات أو تم ترحيله.',parent=win); refresh()
                except Exception as exc: messagebox.showerror("تعذر ترحيل الإهلاك",str(exc),parent=win)
            ttk.Button(toolbar,text="ترحيل إهلاك شهر تاريخ النهاية",command=post_depr).pack(side="right",padx=4)
        elif report_name=="حركة وتقييم المخزون":
            ttk.Button(toolbar,text="تسجيل حركة مخزون",command=lambda:self.add_inventory_movement_ui()).pack(side="right",padx=4)
            ttk.Button(toolbar,text="إضافة صنف",command=lambda:self.manage_equipment()).pack(side="right",padx=4)
        elif report_name=="تقرير ضريبة القيمة المضافة":
            ttk.Button(toolbar,text="تسجيل مستند ضريبي",command=lambda:self.add_vat_document_ui()).pack(side="right",padx=4)
        refresh()

    def export_full_report_xlsx(self, d1, d2):
        """Export the same operational and financial reporting period to a multi-sheet workbook."""
        if not self.authorize("reports", "export"):
            return
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("تعذر التصدير", "مكتبة Excel غير متاحة. يرجى تثبيت متطلبات التشغيل.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")], initialfile=f"OarSailPro_Report_{d1}_{d2}.xlsx")
        if not path:
            return
        try:
            summary = db.report_summary(d1, d2)
            details = db.reporting_details(d1, d2)
            trial = db.trial_balance(date_from=d1, date_to=d2)
            position = db.financial_position(d2)
            income = db.income_statement(d1, d2)
            control = db.posted_period_control(d1, d2)
            integrity_review = db.accounting_integrity_review(d1, d2)
            transfer_reconciliation = db.account_transfer_journal_reconciliation(d1, d2)
            with self.conn() as c:
                activities = c.execute("""SELECT a.activity_name,
                    COALESCE(SUM(r.cash_amount),0) cash_amount,
                    COALESCE(SUM(r.bank_amount),0) bank_amount,
                    COALESCE(SUM(r.vodafone_amount),0) vodafone_amount,
                    COALESCE(SUM(r.waffarha_amount),0) waffarha_amount,
                    COALESCE(SUM(r.total_amount),0) total_amount, COUNT(r.revenue_id) operations
                    FROM activities a LEFT JOIN revenues r ON r.activity_id=a.activity_id
                    AND r.revenue_date BETWEEN ? AND ? GROUP BY a.activity_id,a.activity_name
                    ORDER BY a.activity_id""", (d1,d2)).fetchall()
                expenses = c.execute("""SELECT COALESCE(m.main_category_name,'غير مصنف') main_name,
                    COALESCE(sc.sub_category_name,ec.category_name,'غير مصنف') sub_name,
                    COALESCE(SUM(e.amount),0) amount,COUNT(*) operations
                    FROM expenses e LEFT JOIN expense_categories ec ON ec.category_id=e.category_id
                    LEFT JOIN expense_main_categories m ON m.main_category_id=COALESCE(e.main_category_id,ec.main_category_id)
                    LEFT JOIN expense_subcategories sc ON sc.sub_category_id=COALESCE(e.sub_category_id,ec.sub_category_id)
                    WHERE e.expense_date BETWEEN ? AND ?
                    GROUP BY m.main_category_name,sc.sub_category_name,ec.category_name
                    ORDER BY m.main_category_name,sc.sub_category_name""", (d1,d2)).fetchall()
            wb = Workbook()
            ws = wb.active; ws.title = "ملخص الفترة"
            summary_rows = [
                ["تقرير Oar & Sail Pro", f"من {d1} إلى {d2}"],
                ["إيرادات الأنشطة المحصلة", summary["activity_collections"]],
                ["الاشتراكات المسجلة", summary["subscriptions"]],
                ["تحصيلات وفرها", summary["waffarha_collections"]],
                ["المردودات", summary["refunds"]], ["المصروفات", summary["expenses"]],
                ["صافي الفترة", summary["net"]], ["مستحق وفرها", summary["waffarha_outstanding"]],
                ["إجمالي الأصول", position["total_assets"]], ["إجمالي الالتزامات", position["total_liabilities"]],
                ["حقوق الملكية قبل نتيجة الفترة", position["total_equity"]], ["نتيجة الفترة", position["period_profit"]],
                ["فرق المركز المالي", position["difference"]], ["عدد القيود المرحلة", control["posted_entries"]],
                ["قيود غير مرحلة", control["unposted_entries"]], ["قيود مرحلة غير متوازنة", control["unbalanced_posted_entries"]],
                ["فرق مدين/دائن اليومية", control["difference"]],
                ["سلامة قاعدة SQLite", integrity_review["sqlite_integrity"]],
                ["حسابات بتصنيف غير معروف", len(integrity_review["invalid_accounts"])],
                ["قيود مرحلة غير متوازنة/بلا تفاصيل", len(integrity_review["unbalanced_posted_entries"])],
                ["قيود قبل تاريخ البداية", len(integrity_review["posted_entries_before_start"])],
                ["مخالفات العلاقات", len(integrity_review["foreign_key_violations"])],
                ["نتيجة المراجعة", "سليم مبدئيًا" if integrity_review["ok"] else "يتطلب مراجعة"]
            ]
            for row in summary_rows: ws.append(row)
            def add_sheet(title, headers, rows):
                sh = wb.create_sheet(title)
                sh.append(headers)
                materialized=[list(row) for row in rows]
                for row in materialized: sh.append(row)
                if materialized:
                    total=["الإجمالي"]+[None]*(len(headers)-1)
                    for idx in self._report_money_columns(headers):
                        values=[]
                        for row in materialized:
                            try: values.append(float(str(row[idx]).replace(",","").replace("ج.م","").strip()))
                            except (TypeError,ValueError,IndexError): values=[]; break
                        if values: total[idx]=round(sum(values),2)
                    sh.append(total)
                return sh
            add_sheet("الإيرادات حسب النشاط", ["النشاط","نقدي","بنك","فودافون كاش","وفرها","الإجمالي","عدد العمليات"],
                      [[r["activity_name"],r["cash_amount"],r["bank_amount"],r["vodafone_amount"],r["waffarha_amount"],r["total_amount"],r["operations"]] for r in activities])
            add_sheet("العملاء والاشتراكات", ["العميل","عدد الاشتراكات","المبالغ المسجلة","الجلسات المستخدمة","الاشتراكات النشطة"],
                      [[r["customer_name"],r["subscriptions"],r["paid_amount"],r["sessions_used"],r["active_subscriptions"]] for r in details["customers"]])
            add_sheet("كباتن التجديف", ["الكابتن","عدد السيشنات","عدد الأفراد","دقائق التشغيل","الريت التشغيلي المسجل"],
                      [[r["captain_name"],r["rowing_sessions"],r["rowing_people"],r["rowing_minutes"],r["rowing_accrued"]] for r in details["rowing_captains"]])
            add_sheet("كباتن الكاياك", ["الكابتن","عدد عمليات الصرف","إجمالي المصروف"],
                      [[r["captain_name"],r["kayak_payments"],r["kayak_paid"]] for r in details["kayak_captains"]])
            add_sheet("المصروفات", ["البند الرئيسي","البند الفرعي","المبلغ","عدد العمليات"], [[r["main_name"],r["sub_name"],r["amount"],r["operations"]] for r in expenses])
            income_rows = []
            income_rows.append(["الإيرادات"])
            income_rows += [[r["account_code"],r["account_name"],r["balance"]] for r in income["revenues"]]
            income_rows += [["إجمالي الإيرادات","",income["total_revenue"]], ["مردودات/تخفيضات الإيرادات","",income["total_contra_revenue"]], ["صافي الإيرادات","",income["net_revenue"]], ["المصروفات"]]
            income_rows += [[r["account_code"],r["account_name"],r["balance"]] for r in income["expenses"]]
            income_rows += [["إجمالي المصروفات","",income["total_expenses"]], ["صافي الربح/الخسارة","",income["net_profit"]]]
            add_sheet("قائمة الدخل", ["كود الحساب/البند","اسم الحساب","المبلغ"], income_rows)
            add_sheet("المركز المالي", ["التصنيف","كود الحساب","اسم الحساب","الرصيد"],
                      [[group,r["account_code"],r["account_name"],r["balance"]]
                       for group,key in (("الأصول","assets"),("الالتزامات","liabilities"),("حقوق الملكية","equity")) for r in position[key]] +
                      [["إجمالي الأصول","","",position["total_assets"]], ["إجمالي الالتزامات","","",position["total_liabilities"]],
                       ["حقوق الملكية مع نتيجة الفترة","","",position["total_equity_with_profit"]], ["فرق المركز المالي","","",position["difference"]]])
            add_sheet("مراجعة السلامة", ["نوع الملاحظة","رقم القيد/كود الحساب","التاريخ","التفاصيل","الفرق"],
                      [["حساب بتصنيف غير معروف",r["account_code"],"",r["account_name"]+" - "+r["account_type"],""] for r in integrity_review["invalid_accounts"]] +
                      [["قيد غير متوازن أو بلا تفاصيل",r["journal_id"],r["journal_date"],r["description"],r["difference"]] for r in integrity_review["unbalanced_posted_entries"]] +
                      [["قيد قبل تاريخ البداية",r["journal_id"],r["journal_date"],r["description"],""] for r in integrity_review["posted_entries_before_start"]] +
                      [["مخالفة علاقة",str(r),"","",""] for r in integrity_review["foreign_key_violations"]])
            add_sheet("مطابقة التحويلات", ["رقم التحويل","التاريخ","من حساب","إلى حساب","المبلغ","عدد القيود","الحالة","الملاحظات"],
                      [[r["transfer_id"],r["transfer_date"],r["from_account_code"],r["to_account_code"],r["amount"],r["journal_count"],r["status"],r["issues"]] for r in transfer_reconciliation["transfers"]])
            add_sheet("ميزان المراجعة", ["كود الحساب","اسم الحساب","نوع الحساب","مدين","دائن"],
                      [[r["account_code"],r["account_name"],r["account_type"],r["debit"],r["credit"]] for r in trial])
            for sh in wb.worksheets:
                sh.freeze_panes = "A2" if sh.max_row > 1 else "A1"
                sh.sheet_view.rightToLeft = True
                for cell in sh[1]:
                    cell.font = Font(name="Arial", bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="123047")
                    cell.alignment = Alignment(horizontal="right")
                for col in sh.columns:
                    letter = get_column_letter(col[0].column)
                    max_len = max((len(str(cell.value or "")) for cell in col), default=10)
                    sh.column_dimensions[letter].width = min(max(max_len + 3, 14), 38)
                for row in sh.iter_rows(min_row=2):
                    for cell in row:
                        cell.alignment = Alignment(horizontal="right")
                        if isinstance(cell.value, (int,float)):
                            cell.number_format = '#,##0.00;[Red]-#,##0.00'
            wb.save(path)
            messagebox.showinfo("تم التصدير", "تم إنشاء ملف Excel متعدد الأوراق للتقرير المحدد.")
        except Exception as exc:
            messagebox.showerror("خطأ في التصدير", str(exc))

    def export_tb(self,d1,d2):
        if not self.authorize("reports","export"): return
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile="TrialBalance.csv")
        if not path:return
        rows=db.trial_balance(date_from=d1,date_to=d2)
        import csv
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=["account_code","account_name","account_type","debit","credit"]);w.writeheader();w.writerows(rows)
        messagebox.showinfo("تم","تم تصدير ميزان المراجعة.")

    def show_user_guide(self):
        """Display the Arabic operating guide included with the application."""
        guide_path = resource_path("docs", "USER_GUIDE_AR.md")
        try:
            content = guide_path.read_text(encoding="utf-8")
        except OSError:
            content = ("دليل استخدام Oar & Sail Pro\n\n"
                       "1- ابدأ بإعداد هوية الأكاديمية والأنشطة والحسابات وطرق الدفع.\n"
                       "2- أضف الأعضاء والكباتن والقوارب والمعدات وخطط الاشتراك.\n"
                       "3- سجّل الحجوزات وأذون التشغيل ثم العمليات المالية حسب الصلاحيات.\n"
                       "4- راجع التقارير ودفتر اليومية والنسخ الاحتياطية بانتظام.\n"
                       "لا تستخدم بيانات حقيقية قبل إتمام اختبار القبول ومراجعة القيود المحاسبية.")
        win = OarStandardToplevel(self)
        win.title("دليل استخدام Oar & Sail Pro")
        win.geometry("900x680")
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        text = tk.Text(frame, wrap="word", font=("Segoe UI", 11), padx=14, pady=12,
                       bg="white", fg="#17324D")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.insert("1.0", content)
        text.configure(state="disabled")
        ttk.Button(win, text="إغلاق", command=win.destroy).pack(pady=(0, 12))

    def edit_branding(self):
        if not self.authorize("settings", "create"):
            return
        current = self.load_branding()
        win = OarStandardToplevel(self); win.title("هوية الأكاديمية"); win.geometry("620x520")
        win.grab_set()
        body = ttk.Frame(win, padding=20); body.pack(fill="both", expand=True)
        fields = [("academy_ar", "اسم الأكاديمية بالعربية"), ("academy_en", "اسم الأكاديمية بالإنجليزية"),
                  ("program_name", "اسم البرنامج"), ("address", "العنوان"), ("phone", "الهاتف"),
                  ("email", "البريد الإلكتروني")]
        widgets = {}
        for i, (key, label) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=i, column=1, sticky="e", padx=8, pady=7)
            entry = ttk.Entry(body, width=42, justify="right"); entry.insert(0, current.get(key, ""))
            entry.grid(row=i, column=0, sticky="ew", padx=8, pady=7); widgets[key] = entry
        logo_label = ttk.Label(body, text=current.get("logo_path") or "لم يتم اختيار شعار")
        logo_label.grid(row=len(fields), column=0, sticky="e", padx=8, pady=8)
        ttk.Label(body, text="ملف الشعار").grid(row=len(fields), column=1, sticky="e", padx=8, pady=8)
        def choose_logo():
            selected = filedialog.askopenfilename(title="اختيار شعار الأكاديمية",
                filetypes=[("صور", "*.png *.gif *.jpg *.jpeg *.bmp"), ("كل الملفات", "*.*")])
            if selected:
                logo_label.configure(text=selected); current["logo_path"] = selected
        ttk.Button(body, text="اختيار صورة الشعار", command=choose_logo).grid(row=len(fields)+1, column=0, sticky="e", padx=8, pady=8)
        def save():
            values = {key: widget.get().strip() for key, widget in widgets.items()}
            values["logo_path"] = current.get("logo_path", "")
            if not values["academy_ar"] or not values["program_name"]:
                messagebox.showerror("بيانات ناقصة", "اسم الأكاديمية واسم البرنامج مطلوبان.", parent=win); return
            self.save_branding(values); win.destroy(); self.dashboard()
        ttk.Button(body, text="حفظ الهوية", command=save).grid(row=len(fields)+2, column=0, sticky="e", padx=8, pady=18)
        ttk.Button(body, text="إغلاق", command=win.destroy).grid(row=len(fields)+2, column=1, sticky="w", padx=8, pady=18)
        body.columnconfigure(0, weight=1)

    def settings_tab(self,parent):
        wrap=ttk.Frame(parent,padding=20);wrap.pack(fill="both",expand=True)
        buttons=[
            ("قائمة الكباتن المسجلين",lambda:self.open_workspace_page("سجل الكباتن","captains")),
            ("مدير بنود الإيرادات",self.manage_revenue_items),
            ("إضافة كابتن جديد",self.manage_captains),("إدارة العملاء",self.manage_customers),
            ("المعدات",self.manage_equipment),("إدارة المستخدمين",self.manage_users),
            ("دليل الحسابات",self.manage_accounts),("الأنشطة",self.manage_activities),
            ("تصنيفات المصروفات",self.manage_categories),("إدارة القوائم والبنود",self.manage_configurable_options),("خطط الاشتراكات",self.manage_plans),
            ("مركز استيراد Access وExcel",self.import_center),("نسخة احتياطية الآن",self.backup),
            ("مركز مراقبة التعديلات",self.audit_center),("مركز مراقبة النظام",self.system_monitor),("إدارة النسخ الاحتياطية",self.backup_manager),
            ("تصدير جميع الجداول CSV",self.export_all),("هوية الأكاديمية والشعار",self.edit_branding)
        ]
        for i,(label,fn) in enumerate(buttons):
            required={"إدارة المستخدمين":("users","view"),"دليل الحسابات":("settings","create"),"الأنشطة":("settings","create"),"تصنيفات المصروفات":("settings","create"),"خطط الاشتراكات":("settings","create"),"مركز استيراد Access وExcel":("settings","create"),"نسخة احتياطية الآن":("backup","create"),"تصدير جميع الجداول CSV":("settings","export")}.get(label)
            if required and not self.authorize(required[0],required[1],show_message=False):
                continue
            ttk.Button(wrap,text=label,command=fn).grid(row=i//3,column=i%3,sticky="ew",padx=8,pady=8,ipadx=10,ipady=12)
        for i in range(3):wrap.columnconfigure(i,weight=1)
        # Import safety guidance is shown only inside the Access/Excel import workflow,
        # not as a label visually attached to the ordinary data-entry buttons.

    def system_monitor(self):
        """Read-only operational health dashboard; never changes financial data."""
        if not (self.authorize("users", "view", show_message=False) or
                self.authorize("journals", "view", show_message=False)):
            messagebox.showwarning("الصلاحيات", "ليست لديك صلاحية لعرض مركز مراقبة النظام.")
            return
        win=OarStandardToplevel(self); win.title("مركز مراقبة النظام والتقارير"); win.geometry("900x610")
        wrap=ttk.Frame(win,padding=14); wrap.pack(fill="both",expand=True)
        ttk.Label(wrap,text="مركز مراقبة النظام",font=("Segoe UI",15,"bold")).pack(anchor="e",pady=(0,10))
        tree=ttk.Treeview(wrap,columns=("area","status","details"),show="headings",height=16)
        for col,label,width in (("area","المجال",190),("status","الحالة",130),("details","التفاصيل",520)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True)
        footer=ttk.Label(wrap,text="الفحص للقراءة فقط؛ لا ينشئ قيودًا ولا يعدل بيانات التشغيل.",foreground="#617585")
        footer.pack(anchor="e",pady=8)
        def refresh():
            tree.delete(*tree.get_children())
            checks=[]
            try:
                with self.conn() as c:
                    integrity=c.execute("PRAGMA integrity_check").fetchone()[0]
                    checks.append(("قاعدة البيانات","سليم" if integrity=="ok" else "تحذير",str(integrity)))
                    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    for table,label in (("audit_log","سجل المراجعة"),("whatsapp_messages","مراسلات واتساب"),("accounting_periods","الفترات المحاسبية"),("journal_entries","دفتر اليومية")):
                        if table in tables:
                            count=c.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                            checks.append((label,"متاح",f"عدد السجلات: {count}"))
                        else:
                            checks.append((label,"غير متاح","الجدول غير موجود في قاعدة البيانات الحالية"))
                    if "whatsapp_messages" in tables:
                        pending=c.execute("SELECT COUNT(*) FROM whatsapp_messages WHERE status IN ('PREPARED','PENDING')").fetchone()[0]
                        failed=c.execute("SELECT COUNT(*) FROM whatsapp_messages WHERE status IN ('FAILED','ERROR')").fetchone()[0]
                        checks.append(("رسائل واتساب المعلقة","مراجعة" if pending else "لا يوجد",f"مجهزة/معلقة: {pending}; فاشلة: {failed}"))
            except Exception as exc:
                checks.append(("قاعدة البيانات","تعذر الفحص",str(exc)))
            try:
                backups=db.list_backups()
                if backups:
                    latest=backups[0]
                    checks.append(("النسخ الاحتياطية","متاحة",f"آخر نسخة: {latest.name}"))
                else:
                    checks.append(("النسخ الاحتياطية","تنبيه","لا توجد نسخ احتياطية؛ أنشئ نسخة الآن"))
            except Exception as exc:
                checks.append(("النسخ الاحتياطية","تعذر الفحص",str(exc)))
            try:
                periods=db.list_accounting_periods()
                checks.append(("الفترات المحاسبية","متاحة",f"عدد الفترات: {len(periods)}"))
            except Exception as exc:
                checks.append(("الفترات المحاسبية","تعذر الفحص",str(exc)))
            for row in checks: tree.insert("","end",values=row)
        actions=ttk.Frame(wrap); actions.pack(fill="x",pady=5)
        ttk.Button(actions,text="تحديث الفحص",command=refresh).pack(side="right",padx=4)
        ttk.Button(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"مركز مراقبة النظام")).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"مركز مراقبة النظام")).pack(side="right",padx=4)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        win.bind("<F5>",lambda _e:refresh())
        refresh()

    def audit_center(self):
        """Read-only audit trail viewer; only administrators and finance users may inspect it."""
        if not (self.authorize("users", "view", show_message=False) or
                self.authorize("journals", "view", show_message=False)):
            messagebox.showwarning("الصلاحيات", "ليست لديك صلاحية لعرض سجل المراجعة.")
            return
        win=OarStandardToplevel(self); win.title("مركز مراقبة التعديلات والعمليات"); win.geometry("1080x620")
        bar=ttk.Frame(win,padding=10); bar.pack(fill="x")
        ttk.Label(bar,text="بحث في سجل التعديلات",font=("Segoe UI",10,"bold")).pack(side="right")
        query=tk.StringVar(); ent=ttk.Entry(bar,textvariable=query,width=36,justify="right"); ent.pack(side="right",padx=8)
        cols=("audit_id","event_time","user","action","object_type","object_id","details")
        tree=ttk.Treeview(win,columns=cols,show="headings")
        labels=[("audit_id","رقم"),("event_time","التاريخ والوقت"),("user","المستخدم"),("action","العملية"),("object_type","نوع السجل"),("object_id","رقم السجل"),("details","التفاصيل")]
        for col,label in labels:
            tree.heading(col,text=label); tree.column(col,width={"audit_id":65,"event_time":150,"user":130,"action":110,"object_type":120,"object_id":80,"details":390}[col],anchor="e")
        tree.pack(fill="both",expand=True,padx=10,pady=(0,8))
        def refresh():
            tree.delete(*tree.get_children())
            term=f"%{query.get().strip()}%"
            with self.conn() as c:
                rows=c.execute("""SELECT a.audit_id,a.event_time,COALESCE(u.full_name,'النظام'),a.action,
                    COALESCE(a.object_type,''),COALESCE(a.object_id,''),COALESCE(a.details,'')
                    FROM audit_log a LEFT JOIN users u ON u.user_id=a.user_id
                    WHERE ?='%%' OR CAST(a.audit_id AS TEXT) LIKE ? OR COALESCE(u.full_name,'') LIKE ?
                    OR a.action LIKE ? OR COALESCE(a.object_type,'') LIKE ? OR COALESCE(a.details,'') LIKE ?
                    ORDER BY a.audit_id DESC LIMIT 1000""",(term,term,term,term,term,term)).fetchall()
            for row in rows: tree.insert("","end",values=tuple(row))
        ttk.Button(bar,text="بحث / تحديث",command=refresh).pack(side="right",padx=5)
        ttk.Label(win,text="عرض للقراءة فقط – لا يمكن حذف أو تعديل سجل المراجعة.",foreground="#9b3c2e").pack(anchor="e",padx=14,pady=8)
        output=ttk.Frame(win,padding=(12,0,12,10)); output.pack(fill="x")
        ttk.Button(output,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"سجل المراجعة")).pack(side="right",padx=4)
        ttk.Button(output,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"سجل المراجعة")).pack(side="right",padx=4)
        ttk.Button(output,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def manage_suppliers(self):
        if not self.can_write(): return
        fields=[("name","اسم المورد / الجهة","text",None,""),("phone","رقم الهاتف","text",None,""),
                ("email","البريد الإلكتروني","text",None,""),("tax","الرقم الضريبي","text",None,""),
                ("address","العنوان","text",None,""),("notes","ملاحظات","memo",None,"")]
        def fn(v):
            db.add_supplier({"supplier_name":v["name"],"phone":v["phone"],"email":v["email"],
                "tax_number":v["tax"],"address":v["address"],"notes":v["notes"]},self.user["user_id"])
        self.dialog("إضافة مورد جديد",fields,fn)

    def add_platform_service(self):
        if not self.can_write(): return
        platforms={"وفرها":"WAFFARHA","طلبات":"TALABAT","Tribs":"TRIBS"}
        fields=[("platform","منصة التحصيل","combo",list(platforms),"طلبات"),
                ("date","تاريخ تقديم الخدمة","text",None,date.today().isoformat()),
                ("reference","رقم المرجع الخارجي","text",None,""),
                ("description","وصف الخدمة","text",None,"خدمة الأكاديمية"),
                ("gross","إجمالي الخدمة","text",None,""),("commission","عمولة المنصة","text",None,"0")]
        def fn(v):
            db.add_institutional_service({"platform_code":platforms[v["platform"]],"service_date":parse_user_date(v["date"],"تاريخ الخدمة").isoformat(),
                "external_reference":v["reference"],"description":v["description"],"gross_amount":v["gross"],"commission_amount":v["commission"]},self.user["user_id"])
        self.dialog("إثبات خدمة ومستحق منصة",fields,fn)

    def add_platform_collection(self):
        if not self.can_write(): return
        with self.conn() as c:
            services=c.execute("""SELECT s.service_id,s.platform_code,s.external_reference,s.receivable_amount,
              COALESCE((SELECT SUM(x.amount) FROM institutional_collections x WHERE x.service_id=s.service_id),0) collected
              FROM institutional_services s ORDER BY s.service_id DESC""").fetchall()
            banks=c.execute("SELECT account_code,account_name FROM accounts WHERE account_code IN ('101','102','103','104') AND is_active=1 ORDER BY account_code").fetchall()
        names={"WAFFARHA":"وفرها","TALABAT":"طلبات","TRIBS":"Tribs"}
        opts={f'{r["service_id"]} | {names[r["platform_code"]]} | {r["external_reference"] or "بدون مرجع"} | متبقي {r["receivable_amount"]-r["collected"]:.2f}':(r["service_id"],r["receivable_amount"]-r["collected"]) for r in services if r["receivable_amount"]-r["collected"]>0.009}
        if not opts: return messagebox.showinfo("لا توجد مستحقات","لا توجد مستحقات منصات غير محصلة.")
        bankopts={account_display_label(r["account_code"], r["account_name"]):r["account_code"] for r in banks}
        fields=[("service","الخدمة المستحقة","combo",list(opts),None),("date","تاريخ التحصيل","text",None,date.today().isoformat()),
                ("amount","مبلغ التحصيل","text",None,""),("bank","حساب الإيداع","combo",list(bankopts),next(iter(bankopts),None)),
                ("reference","مرجع التحويل","text",None,""),("notes","ملاحظات","text",None,"")]
        def fn(v):
            sid,remaining=opts[v["service"]]
            if float(v["amount"])>remaining+0.009: raise ValueError(f"مبلغ التحصيل أكبر من المتبقي {remaining:.2f} ج.م.")
            db.add_institutional_collection({"service_id":sid,"collection_date":parse_user_date(v["date"],"تاريخ التحصيل").isoformat(),
                "amount":v["amount"],"bank_account_code":bankopts[v["bank"]],"transfer_reference":v["reference"],"notes":v["notes"]},self.user["user_id"])
        self.dialog("تحصيل مستحقات منصة",fields,fn)

    def _inventory_item_choices(self):
        with self.conn() as c:
            items=[dict(r) for r in c.execute("SELECT equipment_id,equipment_name,unit FROM equipment_inventory ORDER BY equipment_name COLLATE NOCASE")]
        labels=[f'{r["equipment_id"]} - {r["equipment_name"]} ({r["unit"] or "قطعة"})' for r in items]
        return labels,{label:r for label,r in zip(labels,items)}

    def manage_equipment(self):
        """Simple item master: no direct quantity edits; all stock changes use journalled movements."""
        if not self.authorize("settings","create"): return
        fields=[("name","اسم الصنف (إلزامي)","text",None,""),
                ("unit","وحدة القياس","combo",["قطعة","عبوة","علبة","كرتونة","طقم","كيلو","جرام","لتر","متر","متر طولي","زوج","رول","أخرى"],"قطعة"),
                ("minimum","حد التنبيه عند انخفاض الرصيد","text",None,"0"),
                ("condition","حالة الصنف","combo",["جيد","يحتاج صيانة","تالف"],"جيد"),
                ("notes","ملاحظات / مواصفات الصنف","memo",None,"")]
        condition_map={"جيد":"GOOD","يحتاج صيانة":"NEEDS_REPAIR","تالف":"DAMAGED"}
        def save(v):
            new_id=db.add_inventory_item({"equipment_name":v["name"],"unit":v["unit"],
                "minimum_quantity":v["minimum"],"condition_status":condition_map[v["condition"]],
                "notes":v["notes"],"created_date":date.today().isoformat()},self.user["user_id"])
            messagebox.showinfo("إضافة صنف",f"تم إنشاء الصنف بنجاح. رقم الصنف: {new_id}\nأضف الرصيد الافتتاحي أو سجل أول عملية وارد من زر إضافة كمية.",parent=self)
        self.dialog("إضافة صنف جديد للمخزون",fields,save)

    def post_inventory_opening_ui(self):
        if not self.authorize("settings","create"): return
        labels,item_map=self._inventory_item_choices()
        if not labels: return messagebox.showinfo("المخزون","أضف الصنف أولاً.",parent=self)
        with self.conn() as c:
            eligible=[]
            for label,item in item_map.items():
                row=c.execute("SELECT opening_journal_id FROM equipment_inventory WHERE equipment_id=?",(item["equipment_id"],)).fetchone()
                has_moves=c.execute("SELECT 1 FROM inventory_movements WHERE equipment_id=? LIMIT 1",(item["equipment_id"],)).fetchone()
                if not row["opening_journal_id"] and not has_moves: eligible.append(label)
        if not eligible: return messagebox.showinfo("الرصيد الافتتاحي","كل الأصناف المسجلة لها رصيد افتتاحي مرحّل أو حركات بالفعل.",parent=self)
        fields=[("item","الصنف","combo",eligible,eligible[0]),
                ("date","تاريخ الجرد الافتتاحي","text",None,date.today().isoformat()),
                ("quantity","الكمية الفعلية الموجودة","text",None,""),
                ("unit_cost","تكلفة الوحدة الافتتاحية","text",None,""),
                ("notes","ملاحظات الجرد / مرجع المستند","memo",None,"")]
        def save(v):
            item=item_map[v["item"]]
            result=db.post_inventory_opening_balance(item["equipment_id"],parse_user_date(v["date"],"تاريخ الجرد").isoformat(),
                v["quantity"],v["unit_cost"],self.user["user_id"])
            messagebox.showinfo("تم ترحيل الرصيد الافتتاحي",f"الكمية: {result['quantity']:,.2f}\nقيمة الرصيد: {result['total_cost']:,.2f} جنيه\nرقم القيد: {result['journal_id']}",parent=self)
        self.dialog("تسجيل رصيد مخزون افتتاحي",fields,save)

    def receive_inventory_stock_ui(self):
        if not self.authorize("settings","create"): return
        labels,item_map=self._inventory_item_choices()
        if not labels: return messagebox.showinfo("المخزون","أضف صنفاً جديداً أولاً.",parent=self)
        with self.conn() as c:
            accounts=[dict(r) for r in c.execute("""SELECT account_code,account_name FROM accounts WHERE is_active=1 AND
                (account_code IN ('101','102','103','104') OR account_code IN
                  (SELECT account_code FROM party_accounts WHERE party_type='SUPPLIER'))
                ORDER BY account_code""")]
        if not accounts: return messagebox.showerror("حسابات الشراء","لم يتم إعداد حسابات الصندوق والبنوك والموردين.",parent=self)
        account_labels=[account_display_label(r["account_code"],r["account_name"]) for r in accounts]
        account_map={label:r["account_code"] for label,r in zip(account_labels,accounts)}
        default=next((x for x in account_labels if x.startswith("101 -")),account_labels[0])
        fields=[("item","الصنف","combo",labels,labels[0]),
                ("date","تاريخ الإضافة / فاتورة الشراء","text",None,date.today().isoformat()),
                ("quantity","الكمية المضافة","text",None,""),
                ("unit_cost","تكلفة الوحدة بالجنيه","text",None,""),
                ("source","تم الشراء على حساب","combo",account_labels,default),
                ("invoice","رقم الفاتورة / الإيصال","text",None,""),
                ("notes","بيان مختصر / ملاحظات","memo",None,"")]
        def save(v):
            item=item_map[v["item"]]
            result=db.add_inventory_movement({"equipment_id":item["equipment_id"],"movement_type":"IN",
                "movement_date":parse_user_date(v["date"],"تاريخ الإضافة").isoformat(),"quantity":v["quantity"],
                "unit_cost":v["unit_cost"],"source_account_code":account_map[v["source"]],
                "reference":v["invoice"],"notes":v["notes"]},self.user["user_id"])
            messagebox.showinfo("تمت إضافة المخزون",f"الصنف: {item['equipment_name']}\nالكمية المضافة: {float(v['quantity']):,.2f}\nقيمة الإضافة: {result['total_cost']:,.2f} جنيه\nالرصيد الحالي: {result['quantity_after']:,.2f}\nرقم القيد: {result['journal_id']}",parent=self)
        self.dialog("إضافة كمية جديدة للمخزون",fields,save)

    def issue_inventory_stock_ui(self):
        if not self.authorize("settings","create"): return
        labels,item_map=self._inventory_item_choices()
        if not labels: return messagebox.showinfo("المخزون","لا توجد أصناف مسجلة.",parent=self)
        with self.conn() as c:
            expenses=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 AND account_type='EXPENSE' ORDER BY account_code")]
        expense_labels=[account_display_label(r["account_code"],r["account_name"]) for r in expenses]
        expense_map={label:r["account_code"] for label,r in zip(expense_labels,expenses)}
        if not expense_labels: return messagebox.showerror("حسابات المصروفات","لا توجد حسابات مصروفات مفعلة.",parent=self)
        default=next((x for x in expense_labels if x.startswith("5200 -")),expense_labels[0])
        fields=[("item","الصنف","combo",labels,labels[0]),
                ("date","تاريخ الصرف","text",None,date.today().isoformat()),
                ("quantity","الكمية المنصرفة","text",None,""),
                ("expense","يحمل الصرف على حساب مصروف","combo",expense_labels,default),
                ("reference","رقم إذن الصرف / الجهة المستفيدة","text",None,""),
                ("notes","سبب الصرف / ملاحظات","memo",None,"")]
        def save(v):
            item=item_map[v["item"]]
            result=db.add_inventory_movement({"equipment_id":item["equipment_id"],"movement_type":"OUT",
                "movement_date":parse_user_date(v["date"],"تاريخ الصرف").isoformat(),"quantity":v["quantity"],
                "expense_account_code":expense_map[v["expense"]],"reference":v["reference"],"notes":v["notes"]},self.user["user_id"])
            messagebox.showinfo("تم صرف المخزون",f"الصنف: {item['equipment_name']}\nالكمية المنصرفة: {float(v['quantity']):,.2f}\nتكلفة الصرف: {result['total_cost']:,.2f} جنيه\nالرصيد المتبقي: {result['quantity_after']:,.2f}\nرقم القيد: {result['journal_id']}",parent=self)
        self.dialog("صرف كمية من المخزون",fields,save)

    def add_inventory_movement_ui(self):
        """Compatibility route for older buttons; opens the receipt form."""
        return self.receive_inventory_stock_ui()

    def show_inventory_movement_register(self):
        if not self.authorize("reports","view"): return
        win=OarStandardToplevel(self); win.title("سجل حركات المخزون"); win.geometry("1120x650"); win.configure(bg="#F4F7FA")
        top=ttk.Frame(win,padding=8); top.pack(fill="x")
        ttk.Label(top,text="من تاريخ YYYY-MM-DD").pack(side="right",padx=4)
        start_var=tk.StringVar(value=date.today().replace(day=1).isoformat())
        end_var=tk.StringVar(value=date.today().isoformat())
        ttk.Entry(top,textvariable=start_var,width=14).pack(side="right",padx=4)
        ttk.Label(top,text="إلى تاريخ").pack(side="right",padx=4)
        ttk.Entry(top,textvariable=end_var,width=14).pack(side="right",padx=4)
        columns=("id","date","item","kind","qty","unit_cost","total","reference","journal")
        labels=("رقم","التاريخ","الصنف","نوع الحركة","الكمية","تكلفة الوحدة","القيمة","المرجع","رقم القيد")
        tree=ttk.Treeview(win,columns=columns,show="headings",height=22)
        for col,label,width in zip(columns,labels,(55,100,230,100,90,115,120,140,90)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="center")
        tree.pack(fill="both",expand=True,padx=8,pady=5)
        summary=tk.StringVar(value="")
        ttk.Label(win,textvariable=summary,anchor="e",padding=8).pack(fill="x")
        def refresh():
            try:
                d1=parse_user_date(start_var.get(),"تاريخ البداية").isoformat(); d2=parse_user_date(end_var.get(),"تاريخ النهاية").isoformat()
                if d1>d2: raise ValueError("تاريخ البداية أكبر من النهاية.")
                r=db.inventory_valuation_report(d1,d2)
                tree.delete(*tree.get_children())
                for m in r["movements"]:
                    kind_label={"IN":"وارد","OUT":"صرف","OPENING":"رصيد افتتاحي"}.get(m["movement_type"],m["movement_type"])
                    tree.insert("","end",values=(m["movement_id"],m["movement_date"],m["equipment_name"],
                        kind_label,f'{m["quantity"]:,.2f}',f'{m["unit_cost"]:,.2f}',
                        f'{m["total_cost"]:,.2f}',m["reference"] or "—",m["journal_id"]))
                summary.set(f'عدد الحركات: {len(r["movements"])} | إجمالي الكميات في التقرير: {r["total_quantity"]:,.2f} | قيمة الرصيد الحالي/حتى التاريخ: {r["total_stock_value"]:,.2f} جنيه')
            except Exception as exc: messagebox.showerror("سجل المخزون",str(exc),parent=win)
        ttk.Button(top,text="تحديث",command=refresh).pack(side="right",padx=4)
        ttk.Button(top,text="إضافة كمية",command=self.receive_inventory_stock_ui).pack(side="left",padx=4)
        ttk.Button(top,text="صرف كمية",command=self.issue_inventory_stock_ui).pack(side="left",padx=4)
        ttk.Button(top,text="رصيد افتتاحي",command=self.post_inventory_opening_ui).pack(side="left",padx=4)
        ttk.Button(top,text="إضافة صنف",command=self.manage_equipment).pack(side="left",padx=4)
        ttk.Button(top,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"سجل حركات المخزون")).pack(side="left",padx=4)
        ttk.Button(top,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"سجل حركات المخزون")).pack(side="left",padx=4)
        ttk.Button(top,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        win.bind("<F5>",lambda _e:refresh())
        refresh()


    def add_vat_document_ui(self):
        if not self.authorize("journals", "create"):
            return
        sources={}
        with self.conn() as c:
            revenue_rows=c.execute("""SELECT r.revenue_id,r.revenue_date,r.description,r.customer_name,r.total_amount,a.activity_name
                FROM revenues r JOIN activities a USING(activity_id)
                WHERE EXISTS(SELECT 1 FROM journal_entries j WHERE j.transaction_type='REVENUE' AND j.reference_id=r.revenue_id AND j.is_posted=1)
                  AND NOT EXISTS(SELECT 1 FROM vat_documents v WHERE v.source_type='REVENUE' AND v.source_id=r.revenue_id)
                ORDER BY r.revenue_date DESC,r.revenue_id DESC LIMIT 500""").fetchall()
            expense_rows=c.execute("""SELECT e.expense_id,e.expense_date,e.description,e.amount,COALESCE(s.supplier_name,'') supplier_name
                FROM expenses e LEFT JOIN suppliers s USING(supplier_id)
                WHERE EXISTS(SELECT 1 FROM journal_entries j WHERE j.transaction_type='EXPENSE' AND j.reference_id=e.expense_id AND j.is_posted=1)
                  AND NOT EXISTS(SELECT 1 FROM vat_documents v WHERE v.source_type='EXPENSE' AND v.source_id=e.expense_id)
                ORDER BY e.expense_date DESC,e.expense_id DESC LIMIT 500""").fetchall()
        for r in revenue_rows:
            label=f'إيراد #{r["revenue_id"]} | {r["revenue_date"]} | {r["customer_name"] or r["activity_name"]} | {float(r["total_amount"]):,.2f} ج.م'
            sources[label]={"source_type":"REVENUE","source_id":int(r["revenue_id"]),"party_name":r["customer_name"] or ""}
        for r in expense_rows:
            label=f'مصروف #{r["expense_id"]} | {r["expense_date"]} | {r["supplier_name"] or r["description"]} | {float(r["amount"]):,.2f} ج.م'
            sources[label]={"source_type":"EXPENSE","source_id":int(r["expense_id"]),"party_name":r["supplier_name"] or ""}
        if not sources:
            return messagebox.showinfo("المستندات الضريبية","لا توجد إيرادات أو مصروفات غير مرتبطة بمستند ضريبي. سجل العملية الأصلية أولاً.",parent=self)
        fields=[("source","العملية الأصلية المسجلة (إيراد أو مصروف)","combo",list(sources),list(sources)[0]),
                ("tax_date","تاريخ الفاتورة الضريبية","text",None,date.today().isoformat()),
                ("invoice_number","رقم الفاتورة","text",None,""),
                ("party_name","اسم العميل / المورد","text",None,""),
                ("tax_number","الرقم الضريبي","text",None,""),
                ("taxable_amount","القيمة قبل الضريبة","text",None,""),
                ("tax_rate","نسبة الضريبة % (حسب المستند) ","text",None,"")]
        def save(v):
            source=sources.get(v.get("source"))
            if not source: raise ValueError("اختر عملية أصلية صحيحة من القائمة.")
            taxable=round(float(v["taxable_amount"] or 0),2)
            rate=round(float(v["tax_rate"] or 0),4)
            tax=round(taxable*rate/100,2)
            total=round(taxable+tax,2)
            db.register_vat_document({**source,
                "tax_date":parse_user_date(v["tax_date"],"تاريخ الفاتورة الضريبية").isoformat(),
                "invoice_number":v["invoice_number"],
                "party_name":v["party_name"].strip() or source.get("party_name"),
                "tax_number":v["tax_number"],"taxable_amount":taxable,"tax_rate":rate,
                "tax_amount":tax,"total_amount":total},self.user["user_id"])
            messagebox.showinfo("تم تسجيل المستند الضريبي",f"قيمة الضريبة المحسوبة: {tax:,.2f} جنيه\nإجمالي المستند: {total:,.2f} جنيه",parent=self)
        self.dialog("تسجيل مستند ضريبي مرتبط بعملية مسجلة — الضريبة تحسب تلقائياً",fields,save)

    def manage_customers(self):
        if not self.can_write():return
        return self._manage_customers_form(None)

    def manage_customers_for_segment(self, segment_code):
        if not self.can_write():return
        if segment_code not in {"KAYAK","ROWING"}:
            raise ValueError("تصنيف العميل غير صحيح.")
        return self._manage_customers_form(segment_code)

    def _manage_customers_form(self, segment_code=None):
        fields=[("name","اسم العميل","text",None,""),("phone","رقم الموبايل","text",None,""),("email","البريد الإلكتروني","text",None,""),("address","العنوان","text",None,""),("tax_number","الرقم الضريبي (إن وجد)","text",None,""),("whatsapp","موافقة استقبال رسائل واتساب","combo",["لا","نعم"],"لا"),("notes","ملاحظات","memo",None,""),
                ("visit_date","تاريخ أول زيارة (اختياري)","text",None,""),("party_size","عدد الأفراد في الزيارة","text",None,"1")]
        if segment_code is None:
            fields.append(("segment","التصنيف","combo",["غير مصنف","عميل كاياك","متدرب تجديف"],"غير مصنف"))
        activity_labels={"كاياك":"KAYAKING","تجديف":"ROWING","ستاند أب بادل":"SUP","إرجوميتر":"ERGOMETER","لنش":"LANCH","يوجا":"YOGA","أخرى":"OTHER"}
        fields.append(("visit_activity","نشاط الزيارة","combo",list(activity_labels),"تجديف" if segment_code=="ROWING" else "كاياك"))
        def fn(v):
            chosen=segment_code or {"عميل كاياك":"KAYAK","متدرب تجديف":"ROWING"}.get(v.get("segment",""),"")
            visit_date=parse_user_date(v["visit_date"],"تاريخ الزيارة").isoformat() if v["visit_date"].strip() else None
            db.add_customer({"customer_name":v["name"],"phone":v["phone"],"email":v["email"],"address":v["address"],"tax_number":v["tax_number"],"whatsapp_opt_in":v["whatsapp"]=="نعم","notes":v["notes"],"segment_code":chosen,
                "visit_date":visit_date,"visit_activity":activity_labels[v["visit_activity"]],"party_size":v["party_size"] or 1},user_id=self.user["user_id"])
        return self.dialog("إضافة عميل / متدرب",fields,fn)

    def show_customer_activity_history(self):
        tree=getattr(self,"current_customers_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("سجل العميل","افتح سجل العملاء وحدد العميل أولاً."); return
        customer_id=int(tree.item(tree.selection()[0],"values")[0])
        try: history=db.customer_activity_history(customer_id)
        except Exception as exc: return messagebox.showerror("سجل العميل",str(exc))
        win=OarStandardToplevel(self); win.title("متابعة زيارات العميل والتجديف"); win.geometry("900x540"); win.configure(bg="#DDF3FA")
        customer=history["customer"]; rowing=history["last_rowing"]
        ttk.Label(win,text=f"{customer['customer_name']}   |   الموبايل: {customer['phone'] or 'غير مسجل'}",font=("Segoe UI",14,"bold")).pack(anchor="e",padx=14,pady=10)
        if rowing:
            summary=f"آخر سيشن تجديف: {display_user_date(rowing['session_date'])}   |   عدد أفراد السيشن: {rowing['participant_count']}   |   الكابتن: {rowing['captain_name'] or '-'}"
        else:
            summary="لا توجد سيشنات تجديف مسجلة لهذا العميل حتى الآن."
        ttk.Label(win,text=summary,font=("Segoe UI",11,"bold"),foreground="#164B70").pack(anchor="e",padx=14,pady=5)
        cols=("visit_date","activity_code","party_size","notes")
        view=ttk.Treeview(win,columns=cols,show="headings",height=14)
        for col,label,width in [("visit_date","تاريخ الزيارة",150),("activity_code","النشاط",180),("party_size","عدد الأفراد",120),("notes","ملاحظات",350)]:
            view.heading(col,text=label); view.column(col,width=width,anchor="center")
        view.pack(fill="both",expand=True,padx=14,pady=10)
        for item in history["visits"]:
            view.insert("","end",values=(display_user_date(item["visit_date"]),item["activity_code"],item["party_size"],item["notes"] or ""))
        actions=ttk.Frame(win,padding=(12,0,12,10)); actions.pack(fill="x")
        ttk.Button(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(view,"سجل زيارات العميل")).pack(side="right",padx=4)
        ttk.Button(actions,text="طباعة / PDF",command=lambda:self.print_treeview(view,"سجل زيارات العميل")).pack(side="right",padx=4)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=4)

    def delete_selected_customer(self):
        """Delete a selected duplicate customer after confirmation and backup."""
        if not self.authorize("customers", "edit"):
            return
        tree = getattr(self, "current_customers_tree", None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("حذف العميل", "اختر العميل المكرر من القائمة أولاً.")
            return
        values = tree.item(tree.selection()[0], "values")
        try:
            customer_id = int(values[0])
        except (TypeError, ValueError, IndexError):
            messagebox.showerror("حذف العميل", "تعذر تحديد رقم العميل المحدد.")
            return
        customer_name = str(values[1]) if len(values) > 1 else str(customer_id)
        confirmed = messagebox.askyesno(
            "تأكيد حذف العميل",
            f"هل تريد حذف ملف العميل التالي نهائياً؟\n\n{customer_name}\nرقم العميل: {customer_id}\n\n"
            "سيتم إنشاء نسخة احتياطية أولاً. إذا كان للعميل حجوزات أو اشتراكات أو حضور أو سجلات تشغيلية مرتبطة، "
            "سيُمنع الحذف حفاظاً على البيانات."
        )
        if not confirmed:
            return
        try:
            result = db.delete_customer(customer_id, self.user["user_id"])
        except ValueError as exc:
            messagebox.showwarning("تعذر حذف العميل", str(exc))
            return
        except Exception as exc:
            messagebox.showerror("تعذر حذف العميل", f"لم يتم تأكيد الحذف.\n{exc}")
            return
        messagebox.showinfo(
            "تم حذف العميل",
            f"تم حذف ملف العميل: {result['customer_name']}\n"
            f"رقم العميل: {result['customer_id']}\n"
            "تم إنشاء نسخة احتياطية قبل الحذف."
        )
        self.refresh_current()

    def edit_selected_customer(self):
        if not self.require_admin_correction():
            return
        if not self.can_write():return
        tree=getattr(self,"current_customers_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            messagebox.showwarning("العملاء","افتح سجل العملاء وحدد العميل المطلوب تعديله."); return
        customer_id=int(tree.item(tree.selection()[0],"values")[0])
        with self.conn() as c: row=c.execute("SELECT * FROM customers WHERE customer_id=?",(customer_id,)).fetchone()
        if row is None: messagebox.showwarning("العملاء","العميل غير موجود."); return
        with self.conn() as c:
            manual_segments={r[0] for r in c.execute("SELECT segment_code FROM customer_segments WHERE customer_id=? AND source='MANUAL'",(customer_id,))}
        segment_labels={"غير مصنف":[],"عميل كاياك":["KAYAK"],"متدرب تجديف":["ROWING"],"كاياك وتجديف":["KAYAK","ROWING"]}
        current_segment=next((label for label,codes in segment_labels.items() if set(codes)==manual_segments),"غير مصنف")
        fields=[("name","اسم العميل","text",None,row["customer_name"]),("phone","الهاتف","text",None,row["phone"] or ""),
                ("email","البريد الإلكتروني","text",None,row["email"] or ""),("address","العنوان","text",None,row["address"] or ""),("tax_number","الرقم الضريبي","text",None,row["tax_number"] or ""),("whatsapp","موافقة استقبال رسائل واتساب","combo",["لا","نعم"],"نعم" if row["whatsapp_opt_in"] else "لا"),
                ("segment","التصنيف اليدوي","combo",list(segment_labels),current_segment),("notes","ملاحظات","memo",None,row["notes"] or "")]
        def save(v):
            db.update_customer_profile(customer_id,{"customer_name":v["name"],"phone":v["phone"],"email":v["email"],"address":v["address"],"tax_number":v["tax_number"],
                "whatsapp_opt_in":v["whatsapp"]=="نعم","notes":v["notes"],"manual_segments":segment_labels[v["segment"]]},self.user["user_id"])
        self.dialog("تعديل ملف العميل",fields,save)

    def manage_captains(self):
        if not self.can_write():return
        fields=[("name","اسم الكابتن","text",None,""),("phone","رقم الهاتف","text",None,""),("email","البريد الإلكتروني","text",None,""),("whatsapp","موافقة استقبال رسائل واتساب","combo",["لا","نعم"],"لا")]
        def handler(v):
            if not v["name"].strip():
                raise ValueError("اسم الكابتن مطلوب.")
            with self.conn() as c:
                c.execute("INSERT INTO captains(captain_name,phone,email,whatsapp_opt_in,whatsapp_opt_in_at,is_active) VALUES(?,?,?,?,CASE WHEN ?=1 THEN CURRENT_TIMESTAMP ELSE NULL END,1)",
                          (v["name"].strip(),v["phone"].strip(),v["email"].strip(),int(v["whatsapp"]=="نعم"),int(v["whatsapp"]=="نعم")))
                security.audit(c,self.user["user_id"],"CREATE","captains",c.execute("SELECT last_insert_rowid()").fetchone()[0],
                              "إضافة كابتن جديد")
        self.dialog("إضافة كابتن جديد",fields,handler)

    def edit_selected_captain(self):
        if not self.require_admin_correction():
            return
        if not self.can_write():return
        tree=getattr(self,"current_captains_tree",None)
        if tree is None or not tree.winfo_exists():
            messagebox.showwarning("الكباتن","افتح سجل الكباتن وحدد الكابتن المطلوب تعديله.")
            return
        selected=tree.selection()
        if not selected:
            messagebox.showwarning("الكباتن","حدد كابتناً من القائمة أولاً.")
            return
        values=tree.item(selected[0],"values")
        captain_id=int(values[0])
        with self.conn() as c:
            row=c.execute("SELECT * FROM captains WHERE captain_id=?",(captain_id,)).fetchone()
        if row is None:
            messagebox.showwarning("الكباتن","الكابتن المحدد لم يعد موجوداً.")
            return
        fields=[("name","اسم الكابتن","text",None,row["captain_name"]),
                ("phone","رقم الهاتف","text",None,row["phone"] or ""),("email","البريد الإلكتروني","text",None,row["email"] or ""),
                ("whatsapp","موافقة استقبال رسائل واتساب","combo",["لا","نعم"],"نعم" if row["whatsapp_opt_in"] else "لا")]
        def handler(v):
            if not v["name"].strip():
                raise ValueError("اسم الكابتن مطلوب.")
            db.update_contact_profile("captains",captain_id,{"captain_name":v["name"].strip(),"phone":v["phone"].strip(),"email":v["email"].strip(),"whatsapp_opt_in":v["whatsapp"]=="نعم"},self.user["user_id"])
        self.dialog("تعديل بيانات الكابتن",fields,handler)

    def open_whatsapp_center(self):
        if not self.can_write(): return
        win=OarStandardToplevel(self); win.title("مركز مراسلات واتساب"); win.geometry("900x650");         top=ttk.Frame(win,padding=12); top.pack(fill="both",expand=True)
        ttk.Label(top,text="مركز مراسلات WhatsApp للعملاء والكباتن",font=("Segoe UI",14,"bold")).pack(anchor="e",pady=6)
        form=ttk.Frame(top); form.pack(fill="x",pady=8)
        ttk.Label(form,text="نوع المستلم").grid(row=0,column=3,padx=6,pady=5,sticky="e")
        kind=ttk.Combobox(form,values=["عميل","كابتن"],state="readonly",width=18,justify="right"); kind.grid(row=0,column=2,padx=6); kind.current(0)
        ttk.Label(form,text="المستلم").grid(row=0,column=1,padx=6,sticky="e")
        recipient=ttk.Combobox(form,state="normal",width=34,justify="right"); recipient.grid(row=0,column=0,padx=6)
        ttk.Label(form,text="قالب الرسالة").grid(row=1,column=3,padx=6,pady=5,sticky="e")
        template=ttk.Combobox(form,values=list(wa.TEMPLATES),state="readonly",width=25,justify="right"); template.grid(row=1,column=2,padx=6); template.current(0)
        ttk.Label(form,text="تاريخ / تفاصيل").grid(row=1,column=1,padx=6,sticky="e")
        extra=ttk.Entry(form,width=36,justify="right"); extra.grid(row=1,column=0,padx=6)
        ttk.Label(top,text="نص الرسالة (يمكن تعديله قبل الإرسال)").pack(anchor="e")
        body=tk.Text(top,height=7,wrap="word",font=("Segoe UI",11)); body.pack(fill="x",pady=5)
        status=ttk.Label(top,text="الإرسال اليدوي متاح. الإرسال الآلي يتطلب إعداد Cloud API وقوالب معتمدة."); status.pack(anchor="e",pady=4)
        cache=[]
        def load_recipients(*_):
            typ="customers" if kind.get()=="عميل" else "captains"
            pk="customer_id" if typ=="customers" else "captain_id"
            nm="customer_name" if typ=="customers" else "captain_name"
            with self.conn() as c:
                if typ=="captains":
                    rows=[dict(r) for r in c.execute("""SELECT captain_id AS id,captain_name AS name,phone,whatsapp_opt_in
                        FROM captains WHERE is_active=1 AND captain_id NOT IN (SELECT alias_captain_id FROM captain_aliases)
                        ORDER BY captain_name""")]
                else:
                    rows=[dict(r) for r in c.execute(f"SELECT {pk} AS id,{nm} AS name,phone,whatsapp_opt_in FROM {typ} WHERE is_active=1 ORDER BY {nm}")]
            cache.clear(); cache.extend(rows)
            recipient["values"]=[r['name'] for r in rows] if typ=="captains" else [f"{r['id']} - {r['name']} ({r['phone'] or 'بدون هاتف'})" for r in rows]
            if rows:
                recipient.current(0)
                if typ=="captains": self.attach_captain_name_picker(recipient,[r['name'] for r in rows])
            else: recipient.set("")
            update_message()
        def update_message(*_):
            if not recipient.get(): return
            r=(next((x for x in cache if x['name']==recipient.get()),None) if kind.get()=="كابتن"
               else (cache[recipient.current()] if 0<=recipient.current()<len(cache) else None))
            if r is None: return
            tmpl=wa.TEMPLATES.get(template.get(),"")
            msg=tmpl.format(name=r['name'],date=extra.get() or "________",period=extra.get() or "________",body=extra.get() or "________")
            body.delete("1.0","end"); body.insert("1.0",msg)
            consent="لديه موافقة واتساب" if r['whatsapp_opt_in'] else "لم يسجل موافقة واتساب"
            status.configure(text=f"{consent}. الإرسال اليدوي فقط لا يتجاوز متطلبات الموافقة؛ اطلب الموافقة قبل التواصل التسويقي.")
        kind.bind("<<ComboboxSelected>>",load_recipients); recipient.bind("<<ComboboxSelected>>",update_message); template.bind("<<ComboboxSelected>>",update_message)
        def selected():
            if not recipient.get(): raise ValueError("اختر مستلمًا لديه رقم هاتف.")
            r=(next((x for x in cache if x['name']==recipient.get()),None) if kind.get()=="كابتن"
               else (cache[recipient.current()] if 0<=recipient.current()<len(cache) else None))
            if r is None: raise ValueError("اختر اسم المستلم من الاقتراحات.")
            if not r['phone']: raise ValueError("رقم هاتف المستلم غير مسجل.")
            return r
        def prepare_manual():
            try:
                r=selected()
                if not r['whatsapp_opt_in']: raise ValueError("لا توجد موافقة واتساب مسجلة لهذا المستلم؛ تم منع تجهيز الرسالة.")
                msg=body.get("1.0","end").strip(); url=wa.manual_url(r['phone'],msg)
                db.log_whatsapp_message("CUSTOMER" if kind.get()=="عميل" else "CAPTAIN",r['id'],wa.normalize_phone(r['phone']),msg,"MANUAL",self.user['user_id'],"PREPARED")
                webbrowser.open(url); messagebox.showinfo("واتساب","تم فتح محادثة واتساب بالرسالة المجهزة. اضغط إرسال داخل واتساب بنفسك.",parent=win)
            except Exception as exc: messagebox.showerror("واتساب",str(exc),parent=win)
        def send_cloud():
            try:
                r=selected()
                if not r['whatsapp_opt_in']: raise ValueError("لا توجد موافقة مسجلة لهذا المستلم؛ تم منع الإرسال الآلي.")
                if not wa.cloud_configured(): raise ValueError("لم يتم إعداد WhatsApp Cloud API. يلزم إعداد WHATSAPP_ACCESS_TOKEN وWHATSAPP_PHONE_NUMBER_ID على Windows.")
                raise ValueError("تم تجهيز موصل Cloud API. يلزم اعتماد اسم قالب الرسالة ولغته ومكوناته في حساب WhatsApp Business قبل تفعيل الإرسال المباشر.")
            except Exception as exc: messagebox.showwarning("الإرسال الآلي غير متاح",str(exc),parent=win)
        buttons=ttk.Frame(top); buttons.pack(fill="x",pady=10)
        ttk.Button(buttons,text="فتح واتساب وإرسال يدويًا",command=prepare_manual).pack(side="right",padx=5)
        ttk.Button(buttons,text="إرسال آلي عبر Cloud API",command=send_cloud).pack(side="right",padx=5)
        ttk.Button(buttons,text="إغلاق",command=win.destroy).pack(side="left",padx=5)
        ttk.Label(top,text="سجل آخر الرسائل",font=("Segoe UI",11,"bold")).pack(anchor="e",pady=(12,4))
        cols=("message_id","recipient_type","phone","send_mode","status","created_at")
        tree=ttk.Treeview(top,columns=cols,show="headings",height=8)
        for col,label,width in [("message_id","رقم",55),("recipient_type","المستلم",90),("phone","الهاتف",130),("send_mode","الطريقة",90),("status","الحالة",100),("created_at","التاريخ والوقت",180)]: tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True)
        for row in db.whatsapp_message_history(100): tree.insert("","end",values=(row['message_id'],"عميل" if row['recipient_type']=="CUSTOMER" else "كابتن",row['phone'],"يدوي" if row['send_mode']=="MANUAL" else "آلي",row['status'],row['created_at']))
        load_recipients()

    def manage_users(self):
        if not self.authorize("users","view"): return
        if self.user.get("role_code") != "ADMIN":
            messagebox.showwarning("الصلاحيات","إدارة المستخدمين وإيقافهم وتغيير كلمات مرورهم متاحة لمدير النظام فقط.")
            return
        win=OarStandardToplevel(self);win.title("إدارة المستخدمين والصلاحيات");win.geometry("850x600")
        cols=("user_id","username","full_name","role_code","is_active")
        tree=ttk.Treeview(win,columns=cols,show="headings",height=12)
        for col,label,width in [("user_id","ID",60),("username","اسم الدخول",140),("full_name","الاسم",200),("role_code","الصلاحية",150),("is_active","نشط",80)]:
            tree.heading(col,text=label);tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True,padx=12,pady=12)
        def refresh():
            tree.delete(*tree.get_children())
            with self.conn() as c: rows=c.execute("SELECT user_id,username,full_name,COALESCE(role_code,role),is_active FROM users ORDER BY user_id").fetchall()
            for r in rows:tree.insert("","end",values=tuple(r))
        def selected():
            item=tree.focus()
            if not item: raise ValueError("اختر مستخدمًا أولًا.")
            return tree.item(item,"values")
        def deactivate():
            try:
                row=selected(); uid=int(row[0])
                if uid==self.user["user_id"]: raise ValueError("لا يمكن إيقاف المستخدم المسجل حاليًا.")
                if not messagebox.askyesno("تأكيد","إيقاف هذا المستخدم؟"):return
                with self.conn() as c:
                    c.execute("UPDATE users SET is_active=0 WHERE user_id=?",(uid,))
                    security.audit(c,self.user["user_id"],"DEACTIVATE_USER","users",uid,"User deactivated")
                refresh()
            except Exception as e:messagebox.showerror("خطأ",str(e))
        def reset_password():
            try:
                row=selected(); uid=int(row[0])
                from tkinter.simpledialog import askstring
                pw=askstring("تغيير كلمة المرور","أدخل كلمة مرور جديدة (12 حرفًا على الأقل):",show="*")
                if not pw:return
                salt,digest=security.hash_password(pw)
                with self.conn() as c:
                    c.execute("UPDATE users SET salt=?,password_hash=? WHERE user_id=?",(salt,digest,uid))
                    security.audit(c,self.user["user_id"],"RESET_USER_PASSWORD","users",uid,"Password reset by administrator")
                messagebox.showinfo("تم","تم تغيير كلمة المرور.")
            except Exception as e:messagebox.showerror("خطأ",str(e))
        btn=ttk.Frame(win);btn.pack(fill="x",padx=12,pady=6)
        ttk.Button(btn,text="إيقاف المستخدم المحدد",command=deactivate).pack(side="right",padx=4)
        ttk.Button(btn,text="تغيير كلمة مرور المحدد",command=reset_password).pack(side="right",padx=4)
        ttk.Button(btn,text="إضافة مستخدم",command=lambda:self.new_user_dialog(win,refresh)).pack(side="right",padx=4)
        ttk.Button(btn,text="تغيير كلمة مروري",command=self.change_own_password).pack(side="left",padx=4)
        ttk.Button(btn,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def new_user_dialog(self,parent,refresh):
        role_labels={"مدير النظام":"ADMIN","مستخدم مالي":"FINANCE","تسجيل الإيرادات":"REVENUE","المصروفات":"EXPENSES","العملاء والاشتراكات":"CUSTOMERS"}
        fields=[("username","اسم المستخدم","text",None,""),("full","الاسم الظاهر","text",None,""),
                ("password","كلمة المرور (12 حرفًا على الأقل)","text",None,""),("role","الصلاحية","combo",list(role_labels),"تسجيل الإيرادات")]
        def fn(v):
            salt,digest=security.hash_password(v["password"])
            role_code=role_labels[v["role"]]
            with self.conn() as c:
                cur=c.execute("INSERT INTO users(username,full_name,salt,password_hash,role,role_code) VALUES(?,?,?,?,?,?)",
                    (v["username"].strip(),v["full"].strip(),salt,digest,security.LEGACY[role_code],role_code))
                security.audit(c,self.user["user_id"],"CREATE_USER","users",cur.lastrowid,"Role="+role_code)
            refresh()
        FormDialog(parent,"إنشاء مستخدم",fields,lambda v,w:self._handle_dialog(v,w,fn))

    def change_own_password(self):
        from tkinter.simpledialog import askstring
        pw=askstring("تغيير كلمة المرور","أدخل كلمة المرور الجديدة (12 حرفًا على الأقل):",show="*")
        if not pw:return
        try: salt,digest=security.hash_password(pw)
        except Exception as e:return messagebox.showerror("خطأ",str(e))
        with self.conn() as c:
            c.execute("UPDATE users SET salt=?,password_hash=? WHERE user_id=?",(salt,digest,self.user["user_id"]))
            security.audit(c,self.user["user_id"],"CHANGE_OWN_PASSWORD","users",self.user["user_id"],"Password changed")
        messagebox.showinfo("تم","تم تغيير كلمة المرور.")

    def _handle_dialog(self,v,w,fn):
        try:fn(v);w.destroy();messagebox.showinfo("تم","تم الحفظ.")
        except Exception as e:messagebox.showerror("خطأ",str(e))

    def edit_selected_account_metadata(self):
        """Edit an account display name only; protect account codes and posted history."""
        if not self.require_admin_correction() or not self.authorize("settings", "edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("تعديل الحساب","حدد حساباً من دليل الحسابات أولاً.",parent=self)
        values=dict(zip(getattr(self,"current_workspace_columns",[]),tree.item(tree.selection()[0],"values")))
        code=str(values.get("account_code") or "").strip()
        if not code:
            return messagebox.showerror("تعديل الحساب","تعذر قراءة كود الحساب المحدد.",parent=self)
        with self.conn() as c:
            row=c.execute("SELECT account_name FROM accounts WHERE account_code=?",(code,)).fetchone()
        if row is None:
            return messagebox.showwarning("تعديل الحساب","الحساب المحدد غير موجود.",parent=self)
        fields=[("name","اسم الحساب","text",None,row["account_name"])]
        def save(v):
            name=str(v.get("name") or "").strip()
            if not name: raise ValueError("اسم الحساب مطلوب.")
            with self.conn() as c:
                c.execute("UPDATE accounts SET account_name=? WHERE account_code=?",(name,code))
                security.audit(c,self.user["user_id"],"EDIT_ACCOUNT_NAME","accounts",None,
                               f"account_code={code}; account_name={name}")
                c.commit()
            self.refresh_current()
        self.dialog(f"تعديل اسم الحساب {code} — دون تغيير الكود أو الحركات",fields,save)

    def manage_accounts(self):
        if not self.authorize("settings","create"): return
        with self.conn() as c:
            parents=[account_display_label(r["account_code"], r["account_name"]) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 ORDER BY account_code")]
            balance_accounts=[account_display_label(r["account_code"], r["account_name"]) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type IN ('EQUITY','LIABILITY') AND is_active=1 ORDER BY account_code")]
        account_types={"أصول":"ASSET","التزامات":"LIABILITY","حقوق ملكية":"EQUITY","إيرادات":"REVENUE","تخفيض الإيرادات":"CONTRA_REVENUE","مصروفات":"EXPENSE"}
        fields=[("code","كود الحساب","text",None,""),("name","اسم الحساب / العميل / الجهة","text",None,""),
                ("type","نوع الحساب","combo",list(account_types),"التزامات"),
                ("parent","الحساب الرئيسي (اختياري)","combo",["- بدون -"]+parents,"- بدون -"),
                ("opening","الرصيد الافتتاحي (اختياري)","text",None,"0"),
                ("nature","طبيعة الرصيد الافتتاحي","combo",["مدين","دائن"],"دائن"),
                ("counter","حساب مقابل للرصيد الافتتاحي","combo",balance_accounts,(balance_accounts[0] if balance_accounts else None))]
        def fn(v):
            code=v["code"].strip(); name=v["name"].strip(); opening=round(float(v["opening"] or 0),2)
            if not code or not name: raise ValueError("أدخل كود الحساب واسمه.")
            parent=v["parent"].split(" - ")[0] if v["parent"]!="- بدون -" else None
            with self.conn() as c:
                c.execute("INSERT INTO accounts(account_code,account_name,account_type,parent_code) VALUES(?,?,?,?)",(code,name,account_types[v["type"]],parent))
                if opening>0:
                    counter=v["counter"].split(" - ")[0]
                    lines=[(code,opening,0),(counter,0,opening)] if v["nature"]=="مدين" else [(counter,opening,0),(code,0,opening)]
                    db.post_journal(c,date.today().isoformat(),"ACCOUNT_OPENING",None,"رصيد افتتاحي: "+name,lines,self.user["user_id"])
                    db.audit(c,self.user["user_id"],"CREATE","accounts",None,details=f"{code}; opening={opening}; nature={v['nature']}")
        FormDialog(self,"إضافة حساب جديد",fields,lambda v,w:self._handle_dialog(v,w,fn))

    def show_legacy_wage_reconciliation(self):
        """Interactive, read-only review of historical captain wage liability entries."""
        if not self.authorize("reports", "view"):
            return
        win=OarStandardToplevel(self)
        win.title("مطابقة قيود أجور الكباتن القديمة - الحسابان 205 و206")
        win.geometry("1320x700")
        win.minsize(1050,560)
        win.configure(bg=COLORS["bg"])
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="من تاريخ").pack(side="right",padx=4)
        date_from=tk.StringVar(value=date.today().replace(month=1,day=1).isoformat())
        ttk.Entry(filters,textvariable=date_from,width=14,justify="right").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ").pack(side="right",padx=4)
        date_to=tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filters,textvariable=date_to,width=14,justify="right").pack(side="right",padx=4)
        summary=ttk.Label(win,text="التقرير للقراءة فقط",anchor="e",padding=8)
        summary.pack(fill="x")
        columns=("journal_id","journal_date","account_code","account_name","transaction_type","reference_id","captain_name","payment_id","payment_date","debit","credit","status")
        tree=ttk.Treeview(win,columns=columns,show="headings")
        headings=(("journal_id","رقم القيد",75),("journal_date","تاريخ القيد",95),("account_code","الحساب",70),("account_name","اسم الحساب",150),("transaction_type","نوع العملية",145),("reference_id","مرجع العملية",90),("captain_name","الكابتن",125),("payment_id","سند الصرف",85),("payment_date","تاريخ الصرف",95),("debit","مدين",95),("credit","دائن",95),("status","حالة المطابقة",150))
        for key,label,width in headings:
            tree.heading(key,text=label); tree.column(key,width=width,anchor="e",stretch=True)
        tree.pack(fill="both",expand=True,padx=10,pady=6)
        totals=ttk.Label(win,text="",anchor="e",padding=8); totals.pack(fill="x")
        note=ttk.Label(win,text="لا تتم المطابقة بالمبلغ وحده. لا حذف ولا عكس ولا تعديل تلقائي لأي قيد تاريخي.",anchor="e",padding=8,foreground="#8A4B08")
        note.pack(fill="x")
        state={"report":None}
        def refresh():
            try:
                d1=date_from.get().strip() or None; d2=date_to.get().strip() or None
                report=db.captain_wage_legacy_account_reconciliation(d1,d2)
                tree.delete(*tree.get_children())
                for r in report["lines"]:
                    if r.get("payment_cancelled"):
                        status="سند الصرف ملغى"
                    elif r.get("payment_id") is not None:
                        status="مرتبط بسند صرف"
                    else:
                        status="غير مرتبط بسند صرف واضح"
                    tree.insert("","end",values=(r["journal_id"],r["journal_date"],r["account_code"],r["account_name"],r["transaction_type"],r["reference_id"],r.get("captain_name") or "—",r.get("payment_id") or "—",r.get("payment_date") or "—",f'{r["debit"]:,.2f}',f'{r["credit"]:,.2f}',status))
                summary.config(text=f'عدد السطور: {report["line_count"]} | غير المرتبط بسند صرف: {report["unmatched_line_count"]} | سندات ملغاة: {report["cancelled_payment_line_count"]}')
                totals.config(text=" | ".join(f'{r["account_code"]}: مدين {r["debit"]:,.2f} | دائن {r["credit"]:,.2f} | صافي مدين {r["net_debit"]:,.2f}' for r in report["totals"]) or "لا توجد قيود في الفترة المحددة")
                state["report"]=report
            except Exception as exc:
                messagebox.showerror("مطابقة قيود الأجور",str(exc),parent=win)
        def export():
            if not self.authorize("reports","export"):
                return
            report=state["report"]
            if report is None:
                return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font,PatternFill,Alignment
                target=filedialog.asksaveasfilename(parent=win,defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="مطابقة_أجور_205_206.xlsx")
                if not target: return
                wb=Workbook(); ws=wb.active; ws.title="مطابقة أجور 205-206"; ws.sheet_view.rightToLeft=True
                ws.append(["رقم القيد","تاريخ القيد","نوع العملية","مرجع العملية","كود الحساب","اسم الحساب","الكابتن","رقم سند الصرف","تاريخ الصرف","مدين","دائن","حالة المطابقة"])
                for r in report["lines"]:
                    status="سند الصرف ملغى" if r.get("payment_cancelled") else ("مرتبط بسند صرف" if r.get("payment_id") else "غير مرتبط بسند صرف واضح")
                    ws.append([r["journal_id"],r["journal_date"],r["transaction_type"],r["reference_id"],r["account_code"],r["account_name"],r.get("captain_name"),r.get("payment_id"),r.get("payment_date"),r["debit"],r["credit"],status])
                ws.append([]); ws.append(["الحساب","إجمالي مدين","إجمالي دائن","صافي مدين"])
                for r in report["totals"]: ws.append([r["account_code"],r["debit"],r["credit"],r["net_debit"]])
                for row in ws.iter_rows(min_row=1,max_row=1):
                    for cell in row: cell.font=Font(name="Arial",bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123047")
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=min(max(max(len(str(c.value or "")) for c in col)+2,12),38)
                    for cell in col: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A2"; wb.save(target)
                messagebox.showinfo("تصدير المطابقة","تم تصدير تقرير المطابقة للقراءة فقط.",parent=win)
            except Exception as exc:
                messagebox.showerror("تعذر التصدير",str(exc),parent=win)
        ttk.Button(filters,text="عرض المطابقة",command=refresh).pack(side="right",padx=6)
        ttk.Button(filters,text="تصدير Excel",command=export).pack(side="right",padx=6)
        ttk.Button(filters,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"مطابقة قيود أجور الكباتن 205 و206")).pack(side="right",padx=6)
        ttk.Button(filters,text="إغلاق",command=win.destroy).pack(side="left",padx=6)
        refresh()

    def show_supplier_expense_reconciliation(self):
        if not self.authorize("reports","view"): return
        source_tree=getattr(self,"current_workspace_tree",None)
        if source_tree is None or not source_tree.winfo_exists() or not source_tree.selection():
            return messagebox.showinfo("مطابقة المورد","حدد موردًا من سجل الموردين أولًا.")
        values=source_tree.item(source_tree.selection()[0],"values")
        try: supplier_id=int(values[0])
        except Exception: return messagebox.showerror("مطابقة المورد","تعذر تحديد المورد المحدد.")
        supplier_name=str(values[1]) if len(values)>1 else "المورد"
        win=OarStandardToplevel(self); win.title("مطابقة فواتير المورد - "+supplier_name); win.geometry("1180x650"); win.configure(bg=COLORS["bg"])
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="من تاريخ").pack(side="right",padx=4)
        date_from=tk.StringVar(value=date.today().replace(day=1).isoformat())
        ttk.Entry(filters,textvariable=date_from,width=14,justify="right").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ").pack(side="right",padx=4)
        date_to=tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filters,textvariable=date_to,width=14,justify="right").pack(side="right",padx=4)
        summary=ttk.Label(win,text="",anchor="e",padding=8); summary.pack(fill="x")
        cols=("expense_id","date","description","invoice","discount","net","paid","journal_count","status","issues")
        tree=ttk.Treeview(win,columns=cols,show="headings")
        for col,label,width in (("expense_id","رقم المصروف",80),("date","التاريخ",95),("description","البيان / الفاتورة",180),("invoice","إجمالي الفاتورة",110),("discount","الخصم",90),("net","الصافي",100),("paid","المدفوع",100),("journal_count","عدد القيود",85),("status","الحالة",100),("issues","ملاحظات المراجعة",260)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True,padx=12,pady=8)
        footer=ttk.Label(win,text="",anchor="e",padding=8); footer.pack(fill="x")
        last_report={"value":None}
        def refresh():
            try:
                d1=date_from.get().strip() or None; d2=date_to.get().strip() or None
                report=db.supplier_expense_journal_reconciliation(d1,d2,supplier_id)
                tree.delete(*tree.get_children())
                for r in report["rows"]:
                    tree.insert("","end",values=(r["expense_id"],r["expense_date"],r["description"],f'{r["invoice_amount"]:,.2f}',f'{r["discount_amount"]:,.2f}',f'{r["net_amount"]:,.2f}',f'{r["paid_amount"]:,.2f}',r["journal_count"],r["status"],r["issues"]))
                summary.config(text=f'{supplier_name} | الفواتير: {report["total"]} | مطابق: {report["matched"]} | يحتاج مراجعة: {report["mismatched"]}')
                footer.config(text=f'إجمالي الفواتير: {report["invoice_total"]:,.2f} | الخصومات: {report["discount_total"]:,.2f} | صافي الفواتير: {report["net_total"]:,.2f} | المدفوع: {report["paid_total"]:,.2f}')
                last_report["value"]=report
            except Exception as exc: messagebox.showerror("مطابقة المورد",str(exc),parent=win)
        def export():
            if not self.authorize("reports","export"): return
            report=last_report["value"]
            if not report: return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font,PatternFill,Alignment
                path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="مطابقة_فواتير_"+str(supplier_id)+".xlsx")
                if not path: return
                wb=Workbook(); ws=wb.active; ws.title="مطابقة المورد"; ws.sheet_view.rightToLeft=True
                ws.append(["رقم المصروف","التاريخ","البيان","إجمالي الفاتورة","الخصم","الصافي","المدفوع","عدد القيود","الحالة","ملاحظات"])
                for r in report["rows"]: ws.append([r["expense_id"],r["expense_date"],r["description"],r["invoice_amount"],r["discount_amount"],r["net_amount"],r["paid_amount"],r["journal_count"],r["status"],r["issues"]])
                ws.append(["الإجمالي","","",report["invoice_total"],report["discount_total"],report["net_total"],report["paid_total"],"","",""])
                for cell in ws[1]: cell.font=Font(name="Arial",bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123047")
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=min(max(max(len(str(x.value or "")) for x in col)+2,12),42)
                    for cell in col: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A2"; wb.save(path)
                messagebox.showinfo("تم التصدير","تم تصدير مطابقة فواتير المورد.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc),parent=win)
        ttk.Button(filters,text="عرض المطابقة",command=refresh).pack(side="right",padx=8)
        ttk.Button(filters,text="تصدير Excel",command=export).pack(side="right",padx=4)
        ttk.Button(filters,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"مطابقة فواتير المورد - "+supplier_name)).pack(side="right",padx=4)
        ttk.Button(filters,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def manage_party_account(self):
        if not self.authorize("settings","create"): return
        with self.conn() as c:
            offsets=[account_display_label(r["account_code"], r["account_name"]) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 AND account_type IN ('ASSET','LIABILITY','EQUITY') ORDER BY account_code")]
        party_types={"مورد":"SUPPLIER","عميل":"CUSTOMER","عضو مجلس إدارة":"BOARD_MEMBER","جهة أخرى":"OTHER"}
        account_types={"أصل":"ASSET","التزام":"LIABILITY","حقوق ملكية":"EQUITY"}
        fields=[("party_type","نوع الطرف","combo",list(party_types),"مورد"),
                ("party_name","اسم الطرف / الشركة","text",None,""),("party_id","رقم المورد / العميل (اختياري)","text",None,""),
                ("account_code","كود الحساب المساعد","text",None,""),("account_name","اسم الحساب في دليل الحسابات","text",None,""),
                ("account_type","طبيعة الحساب","combo",list(account_types),"التزام"),
                ("opening_balance","الرصيد الافتتاحي (اتركه صفراً إن لم يوجد)","text",None,"0"),("opening_side","طبيعة الرصيد","combo",["مدين","دائن"],"دائن"),
                ("offset_account_code","الحساب المقابل للرصيد الافتتاحي","combo",offsets,(offsets[0] if offsets else None)),
                ("opening_date","تاريخ الرصيد الافتتاحي","text",None,date.today().isoformat())]
        def save(v):
            data=dict(v)
            data["party_type"]=party_types.get(data["party_type"],data["party_type"])
            data["account_type"]=account_types.get(data["account_type"],data["account_type"])
            data["party_id"]=int(data["party_id"]) if str(data.get("party_id","")).strip() else None
            db.create_party_account(data,self.user["user_id"])
        FormDialog(self,"إنشاء حساب طرف مستقل",fields,lambda v,w:self._handle_dialog(v,w,save))

    def record_party_transaction_ui(self):
        if not self.authorize("journals","create"): return
        with self.conn() as c:
            parties=[dict(r) for r in c.execute("""SELECT p.party_account_id,p.party_name,p.account_code,p.party_type
                FROM party_accounts p JOIN accounts a ON a.account_code=p.account_code
                WHERE a.is_active=1 ORDER BY p.party_name""")]
            accounts=[dict(r) for r in c.execute("SELECT account_code,account_name,account_type FROM accounts WHERE is_active=1 ORDER BY account_code")]
        if not parties: return messagebox.showinfo("حسابات الأطراف","لا توجد حسابات أطراف مسجلة.",parent=self)
        party_options=[f"{r['party_account_id']} - {r['party_name']} - {r['account_code']}" for r in parties]
        account_options=[account_display_label(r["account_code"], r["account_name"]) for r in accounts]
        party_map={x:r for x,r in zip(party_options,parties)}
        account_map={x:r for x,r in zip(account_options,accounts)}
        kind_labels={"مبلغ مستحق على الطرف (مدين)":"CHARGE",
                     "مبلغ مستحق للطرف (دائن)":"PARTY_CREDIT",
                     "تحصيل من الطرف":"RECEIPT",
                     "سداد للطرف":"PAYMENT"}
        fields=[("party","الطرف / الشركة","combo",party_options,party_options[0]),
                ("transaction_date","تاريخ المعاملة (يوم-شهر-سنة)","text",None,date.today().isoformat()),
                ("due_date","تاريخ الاستحقاق (يوم-شهر-سنة)","text",None,date.today().isoformat()),
                ("transaction_kind","نوع الحركة","combo",list(kind_labels),"مبلغ مستحق للطرف (دائن)"),
                ("amount","المبلغ بالجنيه","text",None,""),
                ("offset_account","الحساب المقابل (الصندوق / البنك / المصروف / الإيراد)","combo",account_options,(account_options[0] if account_options else None)),
                ("description","البيان","text",None,""),("notes","ملاحظات","text",None,"")]
        def save(v):
            party=party_map.get(v.get("party")); offset=account_map.get(v.get("offset_account"))
            if not party or not offset: raise ValueError("حدد الطرف والحساب المقابل.")
            db.record_party_transaction({"party_account_id":party["party_account_id"],
                "transaction_date":parse_user_date(v["transaction_date"]).isoformat(),
                "due_date":parse_user_date(v["due_date"] or v["transaction_date"],"تاريخ الاستحقاق").isoformat(),
                "transaction_kind":kind_labels.get(v["transaction_kind"]),
                "amount":float(v["amount"]),"offset_account_code":offset["account_code"],
                "description":v.get("description"),"notes":v.get("notes")},self.user["user_id"])
        FormDialog(self,"تسجيل معاملة على حساب طرف",fields,lambda v,w:self._handle_dialog(v,w,save))

    def show_party_account_statement(self):
        """Dedicated customer/party statement with dated posted movements."""
        if not self.authorize("reports", "view"):
            return
        with self.conn() as c:
            parties=[dict(r) for r in c.execute("""SELECT p.party_account_id,p.party_name,p.party_type,p.account_code,a.account_name
                FROM party_accounts p JOIN accounts a ON a.account_code=p.account_code
                WHERE a.is_active=1 ORDER BY p.party_name""")]
        if not parties:
            return messagebox.showinfo("كشف حساب الطرف", "لا توجد حسابات أطراف مستقلة.", parent=self)
        options=[f"{r['party_account_id']} - {r['party_name']} - {r['account_code']}" for r in parties]
        by_option={label:r for label,r in zip(options,parties)}
        win=OarStandardToplevel(self); win.title("كشف حساب العميل / الطرف"); win.geometry("1120x680"); win.configure(bg=COLORS["bg"])
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="العميل / الطرف").pack(side="right",padx=4)
        selected=tk.StringVar(value=options[0])
        ttk.Combobox(filters,textvariable=selected,state="readonly",values=options,width=42).pack(side="right",padx=4)
        ttk.Label(filters,text="من تاريخ").pack(side="right",padx=4)
        d1=tk.StringVar(value=date.today().replace(day=1).isoformat())
        ttk.Entry(filters,textvariable=d1,width=13,justify="right").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ").pack(side="right",padx=4)
        d2=tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filters,textvariable=d2,width=13,justify="right").pack(side="right",padx=4)
        info=ttk.Label(win,text="",anchor="e",padding=8); info.pack(fill="x")
        cols=("date","description","debit","credit","balance")
        tree=ttk.Treeview(win,columns=cols,show="headings")
        for col,label,width in (("date","التاريخ",115),("description","البيان",490),("debit","مدين",125),("credit","دائن",125),("balance","الرصيد الجاري",170)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True,padx=12,pady=8)
        footer=ttk.Label(win,text="",anchor="e",padding=9); footer.pack(fill="x")
        current={"report":None,"party":None}
        def refresh():
            try:
                party=by_option.get(selected.get())
                if not party: raise ValueError("حدد العميل أو الطرف.")
                start=parse_user_date(d1.get()).isoformat() if d1.get().strip() else None
                end=parse_user_date(d2.get()).isoformat() if d2.get().strip() else None
                report=db.account_statement_report(party["account_code"],start,end)
                tree.delete(*tree.get_children())
                tree.insert("","end",values=("","رصيد أول المدة",f'{report["opening_debit"]:,.2f}',f'{report["opening_credit"]:,.2f}',f'{report["opening_side_actual"]} {report["opening_balance_abs"]:,.2f}'))
                for row in report["rows"]:
                    tree.insert("","end",values=(row["journal_date"],row["description"],f'{row["debit"]:,.2f}',f'{row["credit"]:,.2f}',f'{row["running_side"]} {row["running_balance_abs"]:,.2f}'))
                info.config(text=f'{party["party_name"]} | الحساب: {party["account_code"]} - {party["account_name"]} | الفترة: {start or "من البداية"} إلى {end or "حتى اليوم"}')
                footer.config(text=f'إجمالي المدين: {report["total_debit"]:,.2f} | إجمالي الدائن: {report["total_credit"]:,.2f} | الرصيد الختامي: {report["closing_side_actual"]} {report["closing_balance_abs"]:,.2f}')
                current.update(report=report,party=party)
            except Exception as exc:
                messagebox.showerror("كشف حساب الطرف",str(exc),parent=win)
        def export_excel():
            if not self.authorize("reports","export"): return
            if not current["report"]: return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font,PatternFill,Alignment
                party=current["party"]
                path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="كشف_حساب_"+party["account_code"]+".xlsx")
                if not path: return
                wb=Workbook(); ws=wb.active; ws.title="كشف حساب الطرف"; ws.sheet_view.rightToLeft=True
                ws.append(["التاريخ","البيان","مدين","دائن","الرصيد الجاري"])
                for item in tree.get_children(""): ws.append(list(tree.item(item,"values")))
                ws.append(["","الإجمالي",current["report"]["total_debit"],current["report"]["total_credit"],footer.cget("text")])
                for cell in ws[1]: cell.font=Font(name="Arial",bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123047")
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=min(max(max(len(str(x.value or "")) for x in col)+3,12),50)
                    for cell in col: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A2"; wb.save(path)
                messagebox.showinfo("تم التصدير","تم تصدير كشف حساب الطرف.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc),parent=win)
        ttk.Button(filters,text="عرض الكشف",command=refresh).pack(side="right",padx=6)
        ttk.Button(filters,text="تصدير Excel",command=export_excel).pack(side="right",padx=4)
        ttk.Button(filters,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"كشف حساب - "+(current["party"]["party_name"] if current["party"] else "الطرف"))).pack(side="right",padx=4)
        ttk.Button(filters,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def show_party_balances_report(self, initial_start=None, initial_end=None):
        if not self.authorize("reports","view"): return
        win=OarStandardToplevel(self); win.title("أرصدة حسابات الأطراف المستقلة"); win.geometry("1120x650"); win.configure(bg=COLORS["bg"])
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="من تاريخ").pack(side="right",padx=4)
        d1_value=parse_user_date(initial_start,"تاريخ البداية").isoformat() if initial_start else date.today().replace(day=1).isoformat()
        d2_value=parse_user_date(initial_end,"تاريخ النهاية").isoformat() if initial_end else date.today().isoformat()
        d1=tk.StringVar(value=d1_value); ttk.Entry(filters,textvariable=d1,width=13,justify="right").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ").pack(side="right",padx=4)
        d2=tk.StringVar(value=d2_value); ttk.Entry(filters,textvariable=d2,width=13,justify="right").pack(side="right",padx=4)
        kind=tk.StringVar(value="الكل")
        ttk.Label(filters,text="نوع الطرف").pack(side="right",padx=4)
        ttk.Combobox(filters,textvariable=kind,state="readonly",values=["الكل","مورد","عميل","عضو مجلس إدارة","جهة أخرى"],width=17).pack(side="right",padx=4)
        cols=("type","name","code","side","opening","debit","credit","closing")
        tree=ttk.Treeview(win,columns=cols,show="headings")
        for col,label,width in (("type","نوع الطرف",125),("name","اسم الطرف",230),("code","كود الحساب",100),("side","طبيعة الرصيد",100),("opening","أول المدة",125),("debit","مدين الفترة",125),("credit","دائن الفترة",125),("closing","آخر المدة",135)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True,padx=12,pady=8)
        summary=ttk.Label(win,text="",anchor="e",padding=8); summary.pack(fill="x")
        mapping={"مورد":"SUPPLIER","عميل":"CUSTOMER","عضو مجلس إدارة":"BOARD_MEMBER","جهة أخرى":"OTHER"}
        current_report={"value":None}
        def export_excel():
            if not self.authorize("reports","export"): return
            report=current_report["value"]
            if not report: return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font,PatternFill,Alignment
                path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="أرصدة_الأطراف.xlsx")
                if not path: return
                wb=Workbook(); ws=wb.active; ws.title="أرصدة الأطراف"; ws.sheet_view.rightToLeft=True
                ws.append(["نوع الطرف","اسم الطرف","كود الحساب","طبيعة الرصيد","رصيد أول المدة","مدين الفترة","دائن الفترة","رصيد آخر المدة"])
                labels={"SUPPLIER":"مورد","CUSTOMER":"عميل","BOARD_MEMBER":"عضو مجلس إدارة","OTHER":"جهة أخرى"}
                for r in report["rows"]: ws.append([labels[r["party_type"]],r["party_name"],r["account_code"],r["normal_side"],r["opening_balance"],r["period_debit"],r["period_credit"],r["closing_balance"]])
                ws.append(["إجمالي حركة الفترة","","","","",report["total_period_debit"],report["total_period_credit"],""])
                ws.append(["أرصدة أول المدة المدينة","","","",report["total_opening_debit_balance"],"","",""])
                ws.append(["أرصدة أول المدة الدائنة","","","",report["total_opening_credit_balance"],"","",""])
                ws.append(["أرصدة آخر المدة المدينة","","","","","","",report["total_closing_debit_balance"]])
                ws.append(["أرصدة آخر المدة الدائنة","","","","","","",report["total_closing_credit_balance"]])
                for cell in ws[1]: cell.font=Font(name="Arial",bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123047")
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=min(max(max(len(str(x.value or "")) for x in col)+2,12),38)
                    for cell in col: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A2"; wb.save(path); messagebox.showinfo("تم التصدير","تم تصدير أرصدة الأطراف إلى Excel.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc),parent=win)
        def refresh():
            try:
                report=db.party_account_balances_report(d1.get().strip() or None,d2.get().strip() or None,mapping.get(kind.get()))
                current_report["value"]=report
                tree.delete(*tree.get_children())
                labels={"SUPPLIER":"مورد","CUSTOMER":"عميل","BOARD_MEMBER":"عضو مجلس إدارة","OTHER":"جهة أخرى"}
                for r in report["rows"]:
                    tree.insert("","end",values=(labels[r["party_type"]],r["party_name"],r["account_code"],r["normal_side"],f'{r["opening_balance"]:,.2f}',f'{r["period_debit"]:,.2f}',f'{r["period_credit"]:,.2f}',f'{r["closing_balance"]:,.2f}'))
                summary.config(text=f'عدد الأطراف: {report["total_parties"]} | حركة مدينة: {report["total_period_debit"]:,.2f} | حركة دائنة: {report["total_period_credit"]:,.2f} | أرصدة مدينة: {report["total_closing_debit_balance"]:,.2f} | أرصدة دائنة: {report["total_closing_credit_balance"]:,.2f}')
            except Exception as exc: messagebox.showerror("أرصدة الأطراف",str(exc),parent=win)
        ttk.Button(filters,text="عرض",command=refresh).pack(side="right",padx=8)
        ttk.Button(filters,text="تصدير Excel",command=export_excel).pack(side="right",padx=4)
        ttk.Button(filters,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"أرصدة حسابات الأطراف")).pack(side="right",padx=4)
        ttk.Button(filters,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()


    def show_general_ledger(self, initial_start=None, initial_end=None, initial_account_code=None):
        """Open an independent general-ledger statement for any chart account."""
        if not self.authorize("journals", "view"):
            return
        with self.conn() as c:
            accounts=[dict(r) for r in c.execute("""SELECT account_code,account_name,account_type,is_active
                FROM accounts ORDER BY account_code""")]
        if not accounts:
            return messagebox.showinfo("الأستاذ العام", "دليل الحسابات فارغ.", parent=self)
        options=[]; account_by_label={}
        for item in accounts:
            state="" if item["is_active"] else " — موقوف"
            label=f'{item["account_code"]} — {item["account_name"]}{state}'
            options.append(label); account_by_label[label]=item
        default_item=next((x for x in accounts if str(x["account_code"])==str(initial_account_code)), accounts[0])
        default_label=next(label for label,item in account_by_label.items() if item["account_code"]==default_item["account_code"])

        win=OarStandardToplevel(self); win.title("الأستاذ العام — كشف مستقل لكل حساب")
        win.geometry("1240x760"); win.minsize(980,600); win.configure(bg="#EAF5FC")
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="الحساب المحاسبي").pack(side="right",padx=4)
        selected=tk.StringVar(value=default_label)
        account_combo=ttk.Combobox(filters,textvariable=selected,state="readonly",values=options,width=44,justify="right")
        account_combo.pack(side="right",padx=4)
        ttk.Label(filters,text="من تاريخ").pack(side="right",padx=4)
        start_value=parse_user_date(initial_start,"تاريخ البداية").strftime("%d-%m-%Y") if initial_start else date.today().replace(day=1).strftime("%d-%m-%Y")
        d1=tk.StringVar(value=start_value); ttk.Entry(filters,textvariable=d1,width=13,justify="center").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ").pack(side="right",padx=4)
        end_value=parse_user_date(initial_end,"تاريخ النهاية").strftime("%d-%m-%Y") if initial_end else date.today().strftime("%d-%m-%Y")
        d2=tk.StringVar(value=end_value); ttk.Entry(filters,textvariable=d2,width=13,justify="center").pack(side="right",padx=4)

        info=ttk.Label(win,text="",anchor="e",padding=(10,5),font=("Segoe UI",10,"bold")); info.pack(fill="x")
        totals_frame=ttk.Frame(win,padding=(10,4)); totals_frame.pack(fill="x")
        total_vars={}
        for index,(key,label) in enumerate((("opening","رصيد أول المدة"),("debit","إجمالي المدين"),("credit","إجمالي الدائن"),("closing","رصيد آخر المدة"))):
            block=ttk.LabelFrame(totals_frame,text=label,padding=7); block.grid(row=0,column=index,sticky="ew",padx=3)
            var=tk.StringVar(value="0.00 ج.م"); ttk.Label(block,textvariable=var,font=("Segoe UI",11,"bold"),foreground="#073B70").pack()
            total_vars[key]=var; totals_frame.columnconfigure(index,weight=1)

        shell=ttk.Frame(win,padding=(10,4)); shell.pack(fill="both",expand=True)
        columns=("date","journal_id","description","debit","credit","balance")
        tree=ttk.Treeview(shell,columns=columns,show="headings")
        headers={"date":"التاريخ","journal_id":"رقم القيد","description":"البيان","debit":"مدين","credit":"دائن","balance":"الرصيد الجاري"}
        widths={"date":110,"journal_id":90,"description":470,"debit":135,"credit":135,"balance":170}
        for col in columns:
            tree.heading(col,text=headers[col]); tree.column(col,width=widths[col],anchor="e",stretch=col=="description")
        vs=ttk.Scrollbar(shell,orient="vertical",command=tree.yview); hs=ttk.Scrollbar(shell,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        tree.grid(row=0,column=0,sticky="nsew"); vs.grid(row=0,column=1,sticky="ns"); hs.grid(row=1,column=0,sticky="ew")
        shell.rowconfigure(0,weight=1); shell.columnconfigure(0,weight=1)
        tree.tag_configure("opening",background="#DDF0FB",font=("Segoe UI",9,"bold"))
        tree.tag_configure("even",background="#FFFFFF"); tree.tag_configure("odd",background="#F0F6FA")
        current={"report":None,"account":None}

        def refresh():
            try:
                account=account_by_label.get(selected.get())
                if not account: raise ValueError("اختر حساباً من دليل الحسابات.")
                start=parse_user_date(d1.get(),"تاريخ البداية").isoformat() if d1.get().strip() else None
                end=parse_user_date(d2.get(),"تاريخ النهاية").isoformat() if d2.get().strip() else None
                report=db.account_statement_report(account["account_code"],start,end)
                tree.delete(*tree.get_children())
                tree.insert("","end",values=("","","رصيد أول المدة",f'{report["opening_debit"]:,.2f}',
                    f'{report["opening_credit"]:,.2f}',f'{report["opening_side_actual"]} {report["opening_balance_abs"]:,.2f}'),tags=("opening",))
                for idx,row in enumerate(report["rows"]):
                    tree.insert("","end",values=(display_user_date(row["journal_date"]),row["journal_id"],row["description"],
                        f'{float(row["debit"] or 0):,.2f}',f'{float(row["credit"] or 0):,.2f}',
                        f'{row["running_side"]} {row["running_balance_abs"]:,.2f}'),tags=(("even" if idx%2==0 else "odd"),))
                info.config(text=f'{account["account_code"]} — {account["account_name"]} | طبيعة الحساب: {report["normal_side"]} | الفترة: {start or "من أول حركة"} إلى {end or "حتى آخر حركة"}')
                total_vars["opening"].set(f'{report["opening_side_actual"]} {report["opening_balance_abs"]:,.2f} ج.م')
                total_vars["debit"].set(f'{report["total_debit"]:,.2f} ج.م')
                total_vars["credit"].set(f'{report["total_credit"]:,.2f} ج.م')
                total_vars["closing"].set(f'{report["closing_side_actual"]} {report["closing_balance_abs"]:,.2f} ج.م')
                current.update(report=report,account=account)
            except Exception as exc:
                messagebox.showerror("الأستاذ العام",str(exc),parent=win)

        def export_excel():
            if not self.authorize("reports","export") or not current["report"]: return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font,PatternFill,Alignment
                account=current["account"]; report=current["report"]
                path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],
                    initialfile=f'الأستاذ_العام_{account["account_code"]}.xlsx')
                if not path: return
                wb=Workbook(); ws=wb.active; ws.title="الأستاذ العام"; ws.sheet_view.rightToLeft=True
                ws.append(["كود الحساب",account["account_code"],"اسم الحساب",account["account_name"]])
                ws.append(["التاريخ","رقم القيد","البيان","مدين","دائن","الرصيد الجاري"])
                ws.append(["","","رصيد أول المدة",report["opening_debit"],report["opening_credit"],report["opening_balance_abs"]])
                for row in report["rows"]:
                    ws.append([row["journal_date"],row["journal_id"],row["description"],row["debit"],row["credit"],
                               f'{row["running_side"]} {row["running_balance_abs"]:.2f}'])
                ws.append(["","","إجمالي الفترة",report["total_debit"],report["total_credit"],report["closing_balance_abs"]])
                for row in (2,):
                    for cell in ws[row]: cell.font=Font(bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123B5A")
                for col in ws.columns:
                    letter=col[0].column_letter; ws.column_dimensions[letter].width=min(max(max(len(str(x.value or "")) for x in col)+3,12),54)
                    for cell in col: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A3"; wb.save(path)
                messagebox.showinfo("تم التصدير","تم تصدير كشف الأستاذ العام للحساب المحدد.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc),parent=win)

        def open_journal(_event=None):
            selection=tree.selection()
            if not selection: return
            values=tree.item(selection[0],"values")
            try: journal_id=int(values[1])
            except (ValueError,TypeError,IndexError): return
            self.show_unified_journal_detail(journal_id)

        ttk.Button(filters,text="عرض الحساب",command=refresh).pack(side="right",padx=5)
        ttk.Button(filters,text="تصدير Excel",command=export_excel).pack(side="right",padx=4)
        ttk.Button(filters,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"الأستاذ العام - "+(current["account"]["account_name"] if current["account"] else "الحساب"))).pack(side="right",padx=4)
        def reload_accounts():
            try:
                old=account_by_label.get(selected.get())
                old_code=old["account_code"] if old else None
                with self.conn() as c:
                    refreshed=[dict(r) for r in c.execute("""SELECT account_code,account_name,account_type,is_active
                        FROM accounts ORDER BY account_code""")]
                account_by_label.clear(); options.clear()
                for item in refreshed:
                    state="" if item["is_active"] else " — موقوف"
                    label=f'{item["account_code"]} — {item["account_name"]}{state}'
                    options.append(label); account_by_label[label]=item
                account_combo.configure(values=options)
                new_label=next((label for label,item in account_by_label.items() if item["account_code"]==old_code), options[0] if options else "")
                selected.set(new_label)
                if not new_label: raise ValueError("لا توجد حسابات في دليل الحسابات.")
                refresh()
            except Exception as exc:
                messagebox.showerror("تحديث الحسابات",str(exc),parent=win)
        ttk.Button(filters,text="تحديث قائمة الحسابات",command=reload_accounts).pack(side="left",padx=4)
        ttk.Button(filters,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        tree.bind("<Double-1>",open_journal)
        account_combo.bind("<<ComboboxSelected>>",lambda _e:refresh())
        refresh()

    def show_trial_balance_detailed(self, initial_start=None, initial_end=None):
        """Show every chart account independently with opening, movements and closing balance."""
        if not self.authorize("journals", "view"):
            return
        win=OarStandardToplevel(self); win.title("ميزان المراجعة التفصيلي — كل حساب مستقل")
        win.geometry("1320x740"); win.minsize(1050,600); win.configure(bg="#EAF5FC")
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="من تاريخ").pack(side="right",padx=4)
        start_value=parse_user_date(initial_start,"تاريخ البداية").strftime("%d-%m-%Y") if initial_start else date.today().replace(day=1).strftime("%d-%m-%Y")
        d1=tk.StringVar(value=start_value); ttk.Entry(filters,textvariable=d1,width=13,justify="center").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ").pack(side="right",padx=4)
        end_value=parse_user_date(initial_end,"تاريخ النهاية").strftime("%d-%m-%Y") if initial_end else date.today().strftime("%d-%m-%Y")
        d2=tk.StringVar(value=end_value); ttk.Entry(filters,textvariable=d2,width=13,justify="center").pack(side="right",padx=4)
        info=ttk.Label(win,text="كل حساب يظهر في سطر مستقل، بما في ذلك الحسابات التي لا حركة عليها خلال الفترة.",anchor="e",padding=8)
        info.pack(fill="x")
        cols=("code","name","type","opening","debit","credit","closing_debit","closing_credit")
        shell=ttk.Frame(win,padding=(10,4)); shell.pack(fill="both",expand=True)
        tree=ttk.Treeview(shell,columns=cols,show="headings")
        heads={"code":"كود الحساب","name":"اسم الحساب","type":"نوع الحساب","opening":"رصيد أول المدة","debit":"مدين الفترة",
               "credit":"دائن الفترة","closing_debit":"رصيد مدين آخر المدة","closing_credit":"رصيد دائن آخر المدة"}
        widths={"code":100,"name":270,"type":130,"opening":155,"debit":145,"credit":145,"closing_debit":165,"closing_credit":165}
        for col in cols: tree.heading(col,text=heads[col]); tree.column(col,width=widths[col],anchor="e",stretch=col=="name")
        vs=ttk.Scrollbar(shell,orient="vertical",command=tree.yview); hs=ttk.Scrollbar(shell,orient="horizontal",command=tree.xview)
        tree.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        tree.grid(row=0,column=0,sticky="nsew"); vs.grid(row=0,column=1,sticky="ns"); hs.grid(row=1,column=0,sticky="ew")
        shell.rowconfigure(0,weight=1); shell.columnconfigure(0,weight=1)
        tree.tag_configure("zero",foreground="#788895"); tree.tag_configure("even",background="#FFFFFF"); tree.tag_configure("odd",background="#F0F6FA")
        summary=ttk.Label(win,text="",anchor="e",padding=9,font=("Segoe UI",10,"bold")); summary.pack(fill="x")
        current={"report":None}
        type_labels={"ASSET":"أصول","LIABILITY":"التزامات","EQUITY":"حقوق ملكية","REVENUE":"إيرادات","CONTRA_REVENUE":"مردودات وخصومات إيرادات","EXPENSE":"مصروفات"}
        def refresh():
            try:
                start=parse_user_date(d1.get(),"تاريخ البداية").isoformat() if d1.get().strip() else None
                end=parse_user_date(d2.get(),"تاريخ النهاية").isoformat() if d2.get().strip() else None
                report=db.trial_balance_detailed(date_from=start,date_to=end)
                tree.delete(*tree.get_children())
                for idx,row in enumerate(report["rows"]):
                    opening=(f'{row["opening_side"]} {row["opening_balance"]:,.2f}' if row["opening_balance"] else "0.00")
                    tag="zero" if row["period_debit"]==0 and row["period_credit"]==0 and row["closing_balance"]==0 else ("even" if idx%2==0 else "odd")
                    tree.insert("","end",values=(row["account_code"],row["account_name"],type_labels.get(row["account_type"],row["account_type"]),
                        opening,f'{row["period_debit"]:,.2f}',f'{row["period_credit"]:,.2f}',
                        f'{row["closing_debit_balance"]:,.2f}',f'{row["closing_credit_balance"]:,.2f}'),tags=(tag,))
                t=report["totals"]
                summary.config(text=(f'عدد الحسابات: {report["account_count"]} | إجمالي مدين الفترة: {t["period_debit"]:,.2f} | '
                    f'إجمالي دائن الفترة: {t["period_credit"]:,.2f} | أرصدة مدينة ختامية: {t["closing_debit"]:,.2f} | '
                    f'أرصدة دائنة ختامية: {t["closing_credit"]:,.2f} | فرق ميزان الإقفال: {t["closing_difference"]:,.2f}'))
                current["report"]=report
            except Exception as exc: messagebox.showerror("ميزان المراجعة التفصيلي",str(exc),parent=win)

        def open_account(_event=None):
            selection=tree.selection()
            if not selection: return
            code=str(tree.item(selection[0],"values")[0])
            self.show_general_ledger(d1.get(),d2.get(),code)

        def export_excel():
            if not self.authorize("reports","export") or not current["report"]: return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font,PatternFill,Alignment
                path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="ميزان_المراجعة_التفصيلي.xlsx")
                if not path:return
                report=current["report"]; wb=Workbook(); ws=wb.active; ws.title="ميزان المراجعة"; ws.sheet_view.rightToLeft=True
                ws.append(["كود الحساب","اسم الحساب","نوع الحساب","رصيد أول المدة","مدين الفترة","دائن الفترة","رصيد مدين آخر المدة","رصيد دائن آخر المدة"])
                for row in report["rows"]:
                    opening=f'{row["opening_side"]} {row["opening_balance"]:.2f}' if row["opening_balance"] else "0.00"
                    ws.append([row["account_code"],row["account_name"],type_labels.get(row["account_type"],row["account_type"]),opening,
                        row["period_debit"],row["period_credit"],row["closing_debit_balance"],row["closing_credit_balance"]])
                t=report["totals"]; ws.append(["","الإجمالي","",t["opening_debit"]-t["opening_credit"],t["period_debit"],t["period_credit"],t["closing_debit"],t["closing_credit"]])
                for cell in ws[1]: cell.font=Font(bold=True,color="FFFFFF"); cell.fill=PatternFill("solid",fgColor="123B5A")
                for col in ws.columns:
                    ws.column_dimensions[col[0].column_letter].width=min(max(max(len(str(x.value or "")) for x in col)+3,12),48)
                    for cell in col: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A2"; wb.save(path); messagebox.showinfo("تم التصدير","تم تصدير ميزان المراجعة التفصيلي.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc),parent=win)

        buttons=ttk.Frame(win,padding=(10,0,10,10)); buttons.pack(fill="x")
        ttk.Button(filters,text="عرض الميزان",command=refresh).pack(side="right",padx=6)
        ttk.Button(buttons,text="فتح الأستاذ للحساب المحدد",command=open_account).pack(side="right",padx=4)
        ttk.Button(buttons,text="تصدير Excel",command=export_excel).pack(side="right",padx=4)
        ttk.Button(buttons,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"ميزان المراجعة التفصيلي")).pack(side="right",padx=4)
        ttk.Button(buttons,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        tree.bind("<Double-1>",open_account)
        refresh()

    def show_account_statement(self):
        if not self.authorize("journals","view"): return
        source_tree=getattr(self,"current_workspace_tree",None)
        if source_tree is None or not source_tree.winfo_exists() or not source_tree.selection():
            return messagebox.showinfo("كشف الحساب","حدد حسابًا من القائمة أولًا.")
        values=source_tree.item(source_tree.selection()[0],"values")
        code=str(values[0] if values else "")
        if not code: return
        with self.conn() as c:
            acc=c.execute("SELECT account_name FROM accounts WHERE account_code=?",(code,)).fetchone()
        if not acc: return
        win=OarStandardToplevel(self); win.title("كشف حساب - "+acc[0]); win.geometry("1080x650"); win.configure(bg=COLORS["bg"])
        filters=ttk.Frame(win,padding=10); filters.pack(fill="x")
        ttk.Label(filters,text="من تاريخ (YYYY-MM-DD)").pack(side="right",padx=4)
        date_from=tk.StringVar(value=date.today().replace(day=1).isoformat())
        ttk.Entry(filters,textvariable=date_from,width=14,justify="right").pack(side="right",padx=4)
        ttk.Label(filters,text="إلى تاريخ (YYYY-MM-DD)").pack(side="right",padx=4)
        date_to=tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filters,textvariable=date_to,width=14,justify="right").pack(side="right",padx=4)
        info=ttk.Label(win,text="",anchor="e",padding=8); info.pack(fill="x")
        cols=("date","description","debit","credit","balance")
        statement_tree=ttk.Treeview(win,columns=cols,show="headings")
        for col,label,width in (("date","التاريخ",110),("description","البيان",440),("debit","مدين",130),("credit","دائن",130),("balance","الرصيد الجاري",150)):
            statement_tree.heading(col,text=label); statement_tree.column(col,width=width,anchor="e")
        statement_tree.pack(fill="both",expand=True,padx=12,pady=8)
        footer=ttk.Label(win,text="",anchor="e",padding=10); footer.pack(fill="x")
        output_bar=ttk.Frame(win,padding=(10,0,10,10)); output_bar.pack(fill="x")
        def export_statement():
            if not self.authorize("reports","export"): return
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font, PatternFill, Alignment
                path=filedialog.asksaveasfilename(defaultextension=".xlsx",filetypes=[("Excel","*.xlsx")],initialfile="كشف_حساب_"+code+".xlsx")
                if not path: return
                wb=Workbook(); ws=wb.active; ws.title="كشف الحساب"; ws.sheet_view.rightToLeft=True
                headers=[statement_tree.heading(k,"text") for k in cols]; ws.append(headers)
                for item in statement_tree.get_children(""):
                    ws.append(list(statement_tree.item(item,"values")))
                ws.append(["",footer.cget("text"),"","",""])
                for cell in ws[1]:
                    cell.font=Font(name="Arial",bold=True,color="FFFFFF")
                    cell.fill=PatternFill("solid",fgColor="123047")
                for column in ws.columns:
                    letter=column[0].column_letter
                    ws.column_dimensions[letter].width=min(max(max(len(str(cell.value or "")) for cell in column)+3,12),48)
                    for cell in column: cell.alignment=Alignment(horizontal="right")
                ws.freeze_panes="A2"; wb.save(path)
                messagebox.showinfo("تم التصدير","تم تصدير كشف الحساب إلى Excel.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر التصدير",str(exc),parent=win)
        ttk.Button(output_bar,text="تصدير Excel",command=export_statement).pack(side="right",padx=4)
        ttk.Button(output_bar,text="طباعة / PDF",command=lambda:self.print_treeview(statement_tree,"كشف حساب - "+acc[0])).pack(side="right",padx=4)
        ttk.Button(output_bar,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        def refresh():
            try:
                d1=date_from.get().strip() or None; d2=date_to.get().strip() or None
                report=db.account_statement_report(code,d1,d2)
                statement_tree.delete(*statement_tree.get_children())
                side=report["normal_side"]
                statement_tree.insert("","end",values=("", "رصيد أول المدة ("+side+")", "", "", f'{report["opening_balance"]:,.2f}'))
                for r in report["rows"]:
                    balance_text=f'{r["running_side"]} {r["running_balance_abs"]:,.2f}'
                    statement_tree.insert("","end",values=(r["journal_date"],r["description"],f'{r["debit"]:,.2f}',f'{r["credit"]:,.2f}',balance_text))
                info.config(text=f'{code} - {report["account"]["account_name"]} | الطبيعة الأصلية: {side} | الفترة: {d1 or "من البداية"} إلى {d2 or "حتى اليوم"}')
                footer.config(text=f'إجمالي المدين: {report["total_debit"]:,.2f}    |    إجمالي الدائن: {report["total_credit"]:,.2f}    |    رصيد آخر المدة ({report["closing_side_actual"]}): {report["closing_balance_abs"]:,.2f}')
            except Exception as exc:
                messagebox.showerror("كشف الحساب",str(exc),parent=win)
        ttk.Button(filters,text="عرض الكشف",command=refresh).pack(side="right",padx=8)
        refresh()

    def manage_activities(self):
        if not self.authorize("settings","create"): return
        with self.conn() as c:acc=[r[0] for r in c.execute("SELECT account_code FROM accounts WHERE account_type IN ('REVENUE','CONTRA_REVENUE')")]
        fields=[("name","اسم النشاط","text",None,""),("account","حساب الإيراد","combo",acc,None)]
        def fn(v):
            with self.conn() as c:c.execute("INSERT INTO activities(activity_name,revenue_account_code) VALUES(?,?)",(v["name"],v["account"]))
        FormDialog(self,"إضافة نشاط",fields,lambda v,w:self._handle_dialog(v,w,fn))

    def edit_selected_expense_category(self):
        """Edit expense-category master data safely from its register."""
        if not self.require_admin_correction() or not self.authorize("settings","edit"):
            return
        tree=getattr(self,"current_workspace_tree",None)
        if tree is None or not tree.winfo_exists() or not tree.selection():
            return messagebox.showwarning("تعديل التصنيف","حدد تصنيفاً من القائمة أولاً.",parent=self)
        values=dict(zip(getattr(self,"current_workspace_columns",[]),tree.item(tree.selection()[0],"values")))
        try: category_id=int(values.get("category_id"))
        except (TypeError,ValueError):
            return messagebox.showerror("تعديل التصنيف","تعذر تحديد رقم التصنيف.",parent=self)
        with self.conn() as c:
            row=c.execute("SELECT * FROM expense_categories WHERE category_id=?",(category_id,)).fetchone()
            accounts=[dict(r) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE account_type='EXPENSE' AND is_active=1 ORDER BY account_code")]
        if row is None:
            return messagebox.showwarning("تعديل التصنيف","التصنيف غير موجود.",parent=self)
        account_map={account_display_label(a["account_code"],a["account_name"]):a["account_code"] for a in accounts}
        selected=next((k for k,v in account_map.items() if v==str(row["expense_account_code"])),None)
        fields=[("name","اسم التصنيف","text",None,row["category_name"]),
                ("account","حساب المصروف","combo",list(account_map),selected),
                ("is_transfer","هل هو تحويل؟","combo",["لا","نعم"],"نعم" if row["is_transfer"] else "لا")]
        def save(v):
            name=str(v["name"] or "").strip()
            if not name: raise ValueError("اسم التصنيف مطلوب.")
            account=account_map.get(v["account"])
            if not account: raise ValueError("اختر حساب مصروف صحيحاً.")
            with self.conn() as c:
                c.execute("UPDATE expense_categories SET category_name=?,expense_account_code=?,is_transfer=? WHERE category_id=?",
                          (name,account,1 if v["is_transfer"]=="نعم" else 0,category_id))
                security.audit(c,self.user["user_id"],"EDIT","expense_categories",category_id,
                               f"category_name={name}; expense_account_code={account}; is_transfer={v['is_transfer']}")
                c.commit()
            self.refresh_current()
        self.dialog("تعديل تصنيف المصروف رقم "+str(category_id),fields,save)

    def manage_categories(self):
        if not self.authorize("settings","create"): return
        with self.conn() as c:acc=[r[0] for r in c.execute("SELECT account_code FROM accounts WHERE account_type='EXPENSE'")]
        fields=[("name","اسم التصنيف","text",None,""),("account","حساب المصروف","combo",acc,None)]
        def fn(v):
            with self.conn() as c:c.execute("INSERT INTO expense_categories(category_name,expense_account_code) VALUES(?,?)",(v["name"],v["account"]))
        FormDialog(self,"إضافة تصنيف مصروف",fields,lambda v,w:self._handle_dialog(v,w,fn))

    def manage_expense_taxonomy(self):
        """Manage numbered main/sub expense categories without deleting historical references."""
        if not self.authorize("settings", "create"):
            return
        win=OarStandardToplevel(self)
        win.title("إدارة دليل المصروفات")
        win.geometry("980x650")
        win.minsize(820,520)
        win.configure(bg="#DDF3FA")
        wrap=ttk.Frame(win,padding=12); wrap.pack(fill="both",expand=True)
        ttk.Label(wrap,text="دليل المصروفات – البنود الرئيسية والفرعية والأكواد التلقائية",
                  font=("Segoe UI",15,"bold")).pack(anchor="e",pady=(0,6))
        ttk.Label(wrap,text="يُنشئ البرنامج رقمًا جديدًا تلقائيًا. إيقاف البند يمنع استخدامه في العمليات الجديدة ولا يحذف الحركات السابقة.",
                  wraplength=920).pack(anchor="e",pady=(0,8))
        cols=("main_id","main_name","sub_id","sub_name","account","classification","status")
        tree=ttk.Treeview(wrap,columns=cols,show="headings",height=18)
        heads=(("main_id","كود رئيسي",85),("main_name","البند الرئيسي",190),
               ("sub_id","كود فرعي",85),("sub_name","البند الفرعي",230),
               ("account","الحساب",130),("classification","التصنيف",110),("status","الحالة",75))
        for col,label,width in heads:
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True,pady=8)
        def refresh():
            tree.delete(*tree.get_children())
            for r in db.list_expense_taxonomy():
                if r["sub_category_id"] is None:
                    values=(r["main_category_id"],r["main_category_name"],"","","","رئيسي",
                            "نشط" if r["main_active"] else "موقوف")
                    iid=f'M{r["main_category_id"]}'
                else:
                    values=(r["main_category_id"],r["main_category_name"],r["sub_category_id"],
                            r["sub_category_name"],(r.get("account_code") or "") + ((" - "+r["account_name"]) if r.get("account_name") else ""),
                            r["classification"],"نشط" if r["sub_active"] else "موقوف")
                    iid=f'S{r["sub_category_id"]}'
                tree.insert("","end",iid=iid,values=values)
        def add_main():
            def save(v):
                db.save_expense_main_category(v["name"])
                refresh()
            self.dialog("إضافة بند رئيسي",[
                ("name","اسم البند الرئيسي","text",None,"")],save)
        def add_sub():
            mains=[]
            accounts=[]
            with self.conn() as c:
                mains=[dict(r) for r in c.execute("SELECT main_category_id,main_category_name FROM expense_main_categories WHERE is_active=1 ORDER BY main_category_id")]
                accounts=[dict(r) for r in c.execute("SELECT account_code,account_name,account_type FROM accounts WHERE is_active=1 AND account_type IN ('EXPENSE','ASSET') ORDER BY account_code")]
            if not mains:
                return messagebox.showwarning("دليل المصروفات","أضف بندًا رئيسيًا أولًا.",parent=win)
            main_map={f'{r["main_category_id"]} - {r["main_category_name"]}':r["main_category_id"] for r in mains}
            account_labels=[""]+[account_display_label(r["account_code"], r["account_name"]) + " (" + str(r["account_type"]) + ")" for r in accounts]
            account_map={account_display_label(r["account_code"], r["account_name"]) + " (" + str(r["account_type"]) + ")":r for r in accounts}
            def save(v):
                account=account_map.get(v["account"])
                cls=v["classification"]
                code=account["account_code"] if account else None
                db.save_expense_subcategory(main_map[v["main"]],v["name"],code,cls)
                refresh()
            self.dialog("إضافة بند فرعي",[
                ("main","البند الرئيسي","combo",list(main_map),next(iter(main_map))),
                ("name","اسم البند الفرعي","text",None,""),
                ("classification","المعالجة المحاسبية","combo",["EXPENSE","CAPTAIN_WAGE","ASSET","ADVANCE","TRANSFER"],"EXPENSE"),
                ("account","الحساب المرتبط","combo",account_labels,"")],save)
        def toggle():
            sel=tree.selection()
            if not sel:
                return messagebox.showwarning("اختيار مطلوب","حدد بندًا أولًا.",parent=win)
            iid=sel[0]; vals=tree.item(iid,"values")
            is_main=iid.startswith("M")
            active=vals[6]=="نشط"
            if active and not messagebox.askyesno("إيقاف البند","سيتم إيقافه عن الاستخدام الجديد مع الاحتفاظ بالحركات السابقة.",parent=win):
                return
            db.set_expense_taxonomy_active("MAIN" if is_main else "SUB",int(iid[1:]),not active)
            refresh()
        bar=ttk.Frame(wrap); bar.pack(fill="x",pady=4)
        ttk.Button(bar,text="إضافة بند رئيسي",command=add_main).pack(side="right",padx=4)
        ttk.Button(bar,text="إضافة بند فرعي",command=add_sub).pack(side="right",padx=4)
        ttk.Button(bar,text="إيقاف / إعادة تفعيل المحدد",command=toggle).pack(side="right",padx=4)
        ttk.Button(bar,text="تحديث",command=refresh).pack(side="left",padx=4)
        ttk.Button(bar,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def manage_configurable_options(self):
        if not self.authorize("settings","create"): return
        win=OarStandardToplevel(self); win.title("إدارة القوائم والبنود"); win.geometry("900x580"); win.configure(bg="#DDF3FA")
        wrap=ttk.Frame(win,padding=14); wrap.pack(fill="both",expand=True)
        ttk.Label(wrap,text="إدارة القوائم والبنود القابلة للتخصيص",font=("Segoe UI",15,"bold")).pack(anchor="e",pady=(0,8))
        ttk.Label(wrap,text="أضف بندًا جديدًا أو عدّل اسمه واربطه بحساب عند الحاجة. إيقاف البند لا يحذف السجلات التاريخية.",wraplength=850).pack(anchor="e",pady=5)
        cols=("id","group","value","account","active")
        tree=ttk.Treeview(wrap,columns=cols,show="headings",height=14)
        for col,label,width in (("id","رقم",60),("group","مجموعة القائمة",180),("value","اسم البند",260),("account","الحساب المرتبط",180),("active","الحالة",90)):
            tree.heading(col,text=label); tree.column(col,width=width,anchor="e")
        tree.pack(fill="both",expand=True,pady=8)
        def refresh():
            tree.delete(*tree.get_children())
            for r in db.list_configurable_options():
                tree.insert("","end",iid=str(r["option_id"]),values=(r["option_id"],r["option_group"],r["option_value"],(r.get("linked_account_code") or "") + (" - "+r["account_name"] if r.get("account_name") else ""),"نشط" if r["is_active"] else "موقوف"))
        def edit(existing=None):
            accounts=[]
            with self.conn() as c: accounts=[account_display_label(r[0], r[1]) for r in c.execute("SELECT account_code,account_name FROM accounts WHERE is_active=1 ORDER BY account_code")]
            def code(x): return x.split(" - ")[0] if x else None
            fields=[("group","مجموعة القائمة","text",None,(existing or {}).get("option_group","")),("value","اسم البند","text",None,(existing or {}).get("option_value","")),("account","الحساب المرتبط (اختياري)","combo",[""]+accounts,(existing or {}).get("linked_account_code") or "")]
            def save(v):
                db.save_configurable_option(v["group"],v["value"],code(v["account"]), (existing or {}).get("option_id"), user_id=self.user["user_id"])
                refresh()
            self.dialog("إضافة / تعديل بند",fields,save)
        def selected():
            ids=tree.selection()
            if not ids: messagebox.showwarning("اختيار مطلوب","حدد بندًا من الجدول.",parent=win); return None
            return next((r for r in db.list_configurable_options() if str(r["option_id"])==ids[0]),None)
        bar=ttk.Frame(wrap); bar.pack(fill="x",pady=6)
        ttk.Button(bar,text="إضافة بند",command=lambda:edit()).pack(side="right",padx=4)
        ttk.Button(bar,text="تعديل المحدد",command=lambda:(lambda r:edit(r) if r else None)(selected())).pack(side="right",padx=4)
        def deactivate():
            r=selected()
            if not r:return
            if r["is_active"] and messagebox.askyesno("تأكيد الإيقاف","سيتم إيقاف البند عن الاستخدام الجديد مع الاحتفاظ به في السجلات السابقة.",parent=win):
                db.deactivate_configurable_option(r["option_id"], user_id=self.user["user_id"]); refresh()
        ttk.Button(bar,text="إيقاف المحدد",command=deactivate).pack(side="right",padx=4)
        def reactivate():
            r=selected()
            if not r:return
            if not r["is_active"]:
                try:
                    db.reactivate_configurable_option(r["option_id"], user_id=self.user["user_id"])
                    refresh()
                except Exception as exc:
                    messagebox.showerror("استعادة البند",str(exc),parent=win)
        ttk.Button(bar,text="استعادة المحدد",command=reactivate).pack(side="right",padx=4)
        ttk.Button(bar,text="تحديث",command=refresh).pack(side="left",padx=4)
        ttk.Button(bar,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def manage_plans(self):
        """Subscription plan register: list, add, edit and safely deactivate/reactivate."""
        # This management entry point includes creation; require create permission
        # before opening it. Edit/deactivate/reactivate actions retain their own
        # per-action permission checks below.
        if not self.authorize("settings", "create"):
            return
        win=OarStandardToplevel(self); win.title("إدارة خطط الاشتراكات والأسعار"); win.geometry("900x560")
        win.configure(bg="#DDF3FA")
        tk.Label(win,text="خطط الاشتراكات – الأسعار وعدد السيشنات وفترة الصلاحية",
                 bg="#DDF3FA",fg="#000000",font=("Segoe UI",15,"bold")).pack(fill="x",padx=12,pady=12)
        frame=ttk.Frame(win,padding=10); frame.pack(fill="both",expand=True)
        cols=("plan_id","plan_name","sessions_count","price","validity_days","is_active")
        tree=ttk.Treeview(frame,columns=cols,show="headings",height=14)
        heads=("كود الخطة","اسم الاشتراك","عدد السيشنات","السعر بالجنيه","الصلاحية بالأيام","الحالة")
        widths=(85,240,110,120,130,90)
        for col,head,width in zip(cols,heads,widths):
            tree.heading(col,text=head); tree.column(col,width=width,anchor="center")
        tree.pack(fill="both",expand=True)
        def refresh():
            tree.delete(*tree.get_children())
            with self.conn() as c: rows=c.execute("SELECT plan_id,plan_name,sessions_count,price,validity_days,is_active FROM subscription_plans ORDER BY plan_id").fetchall()
            for r in rows: tree.insert("","end",iid=str(r["plan_id"]),values=(r["plan_id"],r["plan_name"],r["sessions_count"],f'{float(r["price"]):,.2f}',r["validity_days"],"نشطة" if r["is_active"] else "موقوفة"))
        def edit(row=None):
            if row is None and not self.authorize("settings","create"): return
            if row is not None and not self.authorize("settings","edit"): return
            fields=[("id","كود الخطة","text",None,str(row["plan_id"]) if row else ""),
                    ("name","اسم الخطة","text",None,str(row["plan_name"]) if row else ""),
                    ("sessions","عدد السيشنات","text",None,str(row["sessions_count"]) if row else ""),
                    ("price","السعر بالجنيه","text",None,str(row["price"]) if row else ""),
                    ("validity","الصلاحية بالأيام","text",None,str(row["validity_days"]) if row else "30")]
            def save(v):
                pid=int(v["id"]); name=v["name"].strip(); sessions=int(v["sessions"]); price=float(v["price"]); validity=int(v["validity"])
                if not name or sessions<1 or price<=0 or validity<1: raise ValueError("أدخل اسمًا صحيحًا وعدد حصص وسعرًا وصلاحية موجبة.")
                with self.conn() as c:
                    if row:
                        c.execute("UPDATE subscription_plans SET plan_name=?,sessions_count=?,price=?,validity_days=? WHERE plan_id=?",(name,sessions,price,validity,int(row["plan_id"])))
                    else:
                        c.execute("INSERT INTO subscription_plans(plan_id,plan_name,sessions_count,price,validity_days,is_active) VALUES(?,?,?,?,?,1)",(pid,name,sessions,price,validity))
                refresh()
            FormDialog(self,"تعديل خطة اشتراك" if row else "إضافة خطة اشتراك",fields,lambda v,w:self._handle_dialog(v,w,save))
        def selected():
            ids=tree.selection()
            if not ids: messagebox.showwarning("خطط الاشتراكات","حدد خطة من القائمة.",parent=win); return None
            with self.conn() as c: return c.execute("SELECT * FROM subscription_plans WHERE plan_id=?",(int(ids[0]),)).fetchone()
        def toggle(active):
            row=selected()
            if row is None:return
            if not self.authorize("settings","edit"):return
            if not messagebox.askyesno("تأكيد",("إعادة تفعيل" if active else "إيقاف")+" الخطة للاشتراكات الجديدة؟ ستظل الاشتراكات السابقة محفوظة.",parent=win):return
            with self.conn() as c:c.execute("UPDATE subscription_plans SET is_active=? WHERE plan_id=?",(1 if active else 0,int(row["plan_id"])))
            refresh()
        bar=ttk.Frame(win,padding=8); bar.pack(fill="x")
        ttk.Button(bar,text="إضافة خطة",command=lambda:edit()).pack(side="right",padx=4)
        ttk.Button(bar,text="تعديل المحددة",command=lambda:(lambda r:edit(r) if r else None)(selected())).pack(side="right",padx=4)
        ttk.Button(bar,text="إيقاف المحددة",command=lambda:toggle(False)).pack(side="right",padx=4)
        ttk.Button(bar,text="إعادة تفعيل المحددة",command=lambda:toggle(True)).pack(side="right",padx=4)
        ttk.Button(bar,text="تحديث القائمة",command=refresh).pack(side="left",padx=4)
        ttk.Button(bar,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def import_center(self):
        if not self.authorize("settings", "create"): return
        win=OarStandardToplevel(self); win.title("مركز استيراد البيانات"); win.geometry("760x520");         body=ttk.Frame(win,padding=18); body.pack(fill="both",expand=True)
        ttk.Label(body,text="مركز استيراد البيانات",font=("Tahoma",16,"bold")).pack(anchor="e",pady=(0,8))
        ttk.Label(body,text="اختر ملف Access أو Excel. ستتم معاينة الجداول/الأوراق واختيار المطلوب، ثم النسخ إلى قاعدة مراجعة منفصلة دون تعديل قاعدة التشغيل أو دفتر اليومية.",wraplength=700,justify="right").pack(anchor="e",pady=8)
        ttk.Label(body,text="تنبيه محاسبي: راجع البيانات والمطابقة والتكرارات واعتمدها قبل أي ترحيل.",wraplength=700,justify="right",foreground="#9b3c2e").pack(anchor="e",pady=(2,8))
        source_var=tk.StringVar(value="لم يتم اختيار ملف")
        ttk.Label(body,textvariable=source_var,foreground="#1f5878",wraplength=700).pack(anchor="e",pady=6)
        area=ttk.Frame(body); area.pack(fill="both",expand=True,pady=8)
        status=ttk.Label(body,text="يدعم Access: ACCDB / MDB     |     Excel: XLSX / XLSM",foreground="#1f5878")
        status.pack(anchor="e",pady=5)
        selected_source={"path":None,"kind":None,"items":[]}
        def new_target(prefix):
            from datetime import datetime
            return db.DB_DIR/(prefix+datetime.now().strftime("_%Y%m%d_%H%M%S_%f")+".sqlite")
        def clear_area():
            for child in area.winfo_children(): child.destroy()
        def show_choices(kind,source,items):
            clear_area(); selected_source.update(path=source,kind=kind,items=items)
            source_var.set(source)
            ttk.Label(area,text="حدد الجداول أو الأوراق المطلوب استيرادها:",font=("Tahoma",10,"bold")).pack(anchor="e")
            canvas=tk.Canvas(area,highlightthickness=0,height=220); sb=ttk.Scrollbar(area,orient="vertical",command=canvas.yview)
            inner=ttk.Frame(canvas); inner.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.create_window((0,0),window=inner,anchor="nw"); canvas.configure(yscrollcommand=sb.set)
            canvas.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y")
            vars_=[]
            for item in items:
                label=item.get("table") or item.get("sheet")
                detail=f"{label}  |  {item.get('rows',0)} سجل  |  {item.get('columns',0)} عمود"
                v=tk.BooleanVar(value=True); vars_.append((v,item))
                ttk.Checkbutton(inner,text=detail,variable=v).pack(anchor="e",fill="x",pady=2)
            def run_import():
                chosen=[it for v,it in vars_ if v.get()]
                if not chosen:return messagebox.showwarning("اختيار مطلوب","حدد جدولًا أو ورقة واحدة على الأقل.",parent=win)
                if not messagebox.askyesno("تأكيد الاستيراد",f"سيتم نسخ {len(chosen)} عنصرًا إلى قاعدة مراجعة منفصلة فقط. لا يتم تعديل قاعدة التشغيل أو ترحيل قيود. متابعة؟",parent=win):return
                try:
                    target=new_target("OarSailPro_Access_Review" if kind=="access" else "OarSailPro_Excel_Review")
                    names=[x.get("table") or x.get("sheet") for x in chosen]
                    report=(db.import_access_raw(source,target,table_names=names) if kind=="access" else db.import_excel_raw(source,target,sheet_names=names))
                    count=report.get("table_count",report.get("sheet_count",0)); rows=report.get("row_count",0)
                    messagebox.showinfo("اكتمل الاستيراد",f"تم نسخ {count} جدول/ورقة و{rows} سجلًا.\nملف المراجعة: {target}\nلم يتم ترحيل أي قيد مالي.",parent=win)
                    status.configure(text=f"اكتمل: {count} جدول/ورقة، {rows} سجلًا. ملف المراجعة محفوظ في مجلد بيانات المستخدم OarSailPro.")
                except Exception as e: messagebox.showerror("فشل الاستيراد",str(e),parent=win)
            ttk.Button(area,text="استيراد العناصر المحددة إلى ملف مراجعة",command=run_import).pack(side="bottom",fill="x",pady=8)
        def choose_access():
            source=filedialog.askopenfilename(parent=win,title="اختر قاعدة Access",filetypes=[("Access Database","*.accdb *.mdb")])
            if not source:return
            try:
                items=db.inspect_access_tables(source)
                if not items:return messagebox.showwarning("لا توجد جداول","لم يتم العثور على جداول مستخدم قابلة للاستيراد.",parent=win)
                show_choices("access",source,items)
            except Exception as e: messagebox.showerror("تعذر قراءة Access",str(e)+"\n\nتأكد من تثبيت Microsoft Access Database Engine بنفس معمارية Python (64-bit).",parent=win)
        def choose_excel():
            source=filedialog.askopenfilename(parent=win,title="اختر ملف Excel",filetypes=[("Excel Workbook","*.xlsx *.xlsm")])
            if not source:return
            try:
                summary=db.inspect_excel_workbook(source)
                if not summary["sheets"]:return messagebox.showwarning("ملف فارغ","لم يتم العثور على أوراق تحتوي بيانات.",parent=win)
                preflight=db.analyze_historical_excel(source)
                reviewed=sum(x.get("valid_rows",0) for x in preflight["sheets"])
                flagged=sum(1 for x in preflight["sheets"] if x.get("status")!="READY_FOR_MANUAL_MAPPING")
                show_choices("excel",source,summary["sheets"])
                ttk.Label(area,text=f"فحص تاريخي أولي: {reviewed} صفًا بتاريخ ومبلغ صالحين مبدئيًا | {flagged} ورقة تحتاج مراجعة. لا يتم ترحيل أي بيانات تلقائيًا.",wraplength=680,foreground="#9b3c2e",justify="right").pack(anchor="e",pady=5)
            except Exception as e: messagebox.showerror("تعذر قراءة Excel",str(e),parent=win)
        buttons=ttk.Frame(body); buttons.pack(fill="x",pady=6)
        ttk.Button(buttons,text="اختيار قاعدة Access وعرض جداولها",command=choose_access).pack(side="right",padx=5)
        ttk.Button(buttons,text="اختيار ملف Excel وعرض أوراقه",command=choose_excel).pack(side="right",padx=5)
        ttk.Label(body,text="مهم: هذا استيراد خام إلى ملف منفصل. مطابقة الحقول والتكرارات واعتماد النقل التشغيلي تتم لاحقًا بعد مراجعة البيانات.",wraplength=700,foreground="#9b3c2e",justify="right").pack(anchor="e",pady=8)
        ttk.Button(body,text="إغلاق",command=win.destroy).pack(anchor="w")

    def import_access(self):
        if not self.authorize("settings","create"): return
        source=filedialog.askopenfilename(title="اختر قاعدة Access",filetypes=[("Access Database","*.accdb *.mdb")])
        if not source:return
        target=db.DB_DIR/"OarSailPro_LegacyRaw.sqlite"
        if target.exists():
            if not messagebox.askyesno("ملف موجود","سيتم الاحتفاظ بالملف الحالي. هل تريد اختيار اسم جديد؟"):return
            from tkinter.simpledialog import askstring
            nm=askstring("اسم ملف","اكتب اسم ملف SQLite الجديد:")
            if not nm:return
            target=db.DB_DIR/(nm+".sqlite")
        try:
            report=db.import_access_raw(source,target)
            messagebox.showinfo("اكتمل النسخ الخام",f"عدد الجداول: {report['table_count']}\nعدد السجلات: {report['row_count']}\n\nهذا نسخ خام يحتاج ربطًا ومطابقة.")
        except Exception as e:messagebox.showerror("فشل استيراد Access",str(e))

    def backup(self):
        if not self.authorize("backup","create"): return
        try:
            path=db.create_backup()
            messagebox.showinfo("نسخة احتياطية",f"تم إنشاء نسخة والتحقق من سلامتها بنجاح:\n{path}")
        except Exception as e:
            messagebox.showerror("فشل النسخ الاحتياطي",f"لم تكتمل النسخة الاحتياطية، ولم يتم اعتماد ملف غير مكتمل.\n{e}")

    def backup_manager(self):
        if not self.authorize("backup","create"): return
        win=OarStandardToplevel(self); win.title("إدارة النسخ الاحتياطية والاستعادة"); win.geometry("980x600")
        frame=ttk.Frame(win,padding=14); frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="النسخ الاحتياطية المتاحة",font=("Tahoma",12,"bold")).pack(anchor="e",pady=6)
        listing=tk.Listbox(frame,height=14); listing.pack(fill="both",expand=True,pady=8)
        details=ttk.Label(frame,text="حدد نسخة لعرض تفاصيلها والتحقق منها.",foreground="#526B7D")
        details.pack(anchor="e",fill="x",pady=5)
        paths=[]
        def refresh():
            listing.delete(0,"end"); paths.clear()
            for item in db.list_backups():
                paths.append(item)
                stamp=datetime.fromtimestamp(item.stat().st_mtime).strftime("%d-%m-%Y %H:%M:%S")
                listing.insert("end",f"{item.name}   |   {item.stat().st_size:,} بايت   |   {stamp}")
            details.configure(text=f"عدد النسخ المتاحة: {len(paths)}")
        def selected_path():
            sel=listing.curselection()
            if not sel:
                messagebox.showwarning("اختيار نسخة","اختر نسخة احتياطية أولًا.",parent=win); return None
            return paths[sel[0]]
        def create_now():
            try:
                path=db.create_backup(); refresh()
                messagebox.showinfo("نسخة احتياطية",f"تم إنشاء النسخة وفحص سلامتها بنجاح:\n{path}",parent=win)
            except Exception as e: messagebox.showerror("فشل النسخ الاحتياطي",str(e),parent=win)
        def verify_selected():
            source=selected_path()
            if source is None:return
            try:
                info=db.verify_backup(source); digest=__import__("hashlib").sha256(source.read_bytes()).hexdigest()
                details.configure(text=f"سليمة | الجداول: {info['table_count']} | الحجم: {info['size_bytes']:,} بايت | SHA256: {digest}")
                messagebox.showinfo("فحص النسخة",f"النسخة سليمة.\nعدد الجداول: {info['table_count']}\nالحجم: {info['size_bytes']:,} بايت\nSHA256:\n{digest}",parent=win)
            except Exception as e: messagebox.showerror("فشل الفحص",str(e),parent=win)
        def export_selected():
            source=selected_path()
            if source is None:return
            target=filedialog.asksaveasfilename(parent=win,title="حفظ نسخة احتياطية خارجية",defaultextension=".sqlite",filetypes=[("SQLite Backup","*.sqlite")],initialfile=source.name)
            if not target:return
            try:
                result=db.export_verified_backup(source,target)
                messagebox.showinfo("حفظ نسخة خارجية",f"تم حفظ النسخة الخارجية والتحقق من تطابقها.\n{result['path']}\nSHA256: {result['sha256']}",parent=win)
            except Exception as e: messagebox.showerror("تعذر حفظ النسخة الخارجية",str(e),parent=win)
        def prepare_restore():
            source=selected_path()
            if source is None:return
            if not messagebox.askyesno("تأكيد تجهيز الاستعادة","سيتم إنشاء ملف استعادة منفصل للمراجعة، ولن يتم استبدال قاعدة البيانات الحالية. هل تريد المتابعة؟",parent=win): return
            try:
                candidate,info=db.create_restore_candidate(source)
                messagebox.showinfo("تم تجهيز الاستعادة",f"تم إنشاء نسخة استعادة منفصلة وسليمة:\n{candidate}\n\nقاعدة البيانات الحالية لم تتغير. أغلق البرنامج واطلب اعتماد الاستبدال بعد التأكد من الملف.",parent=win)
            except Exception as e: messagebox.showerror("فشل تجهيز الاستعادة",str(e),parent=win)
        buttons=ttk.Frame(frame); buttons.pack(fill="x")
        ttk.Button(buttons,text="إنشاء نسخة الآن",command=create_now).pack(side="right",padx=4)
        ttk.Button(buttons,text="تحديث القائمة",command=refresh).pack(side="right",padx=4)
        ttk.Button(buttons,text="فحص النسخة والبصمة",command=verify_selected).pack(side="right",padx=4)
        ttk.Button(buttons,text="حفظ نسخة خارجية",command=export_selected).pack(side="right",padx=4)
        ttk.Button(buttons,text="تجهيز الاستعادة للمراجعة",command=prepare_restore).pack(side="right",padx=4)
        ttk.Button(buttons,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh()

    def show_kayak_owner_management(self):
        """Dedicated kayak owners, fleet-day, settlement and posting workspace."""
        if not self.authorize("reports", "view"):
            return
        win=OarStandardToplevel(self)
        win.title("أصحاب مراكب الكاياك والتسويات الشهرية")
        screen_w,screen_h=win.winfo_screenwidth(),win.winfo_screenheight()
        ww=min(1180,max(900,screen_w-80)); wh=min(740,max(560,screen_h-140))
        restore_geometry=f"{ww}x{wh}+{max(0,(screen_w-ww)//2)}+{max(0,(screen_h-80-wh)//2)}"
        win.geometry(restore_geometry)
        win.minsize(min(900,screen_w-80),min(560,screen_h-140))
        win.configure(bg="#EAF5FC")
        win.resizable(True,True)
        win.overrideredirect(False)
        try: win.wm_attributes("-toolwindow",False)
        except tk.TclError: pass
        header=ttk.Frame(win,padding=(12,8)); header.pack(fill="x")
        ttk.Label(header,text="إدارة أصحاب مراكب الكاياك والتسويات الشهرية",font=("Segoe UI",14,"bold")).pack(side="right")
        ttk.Label(header,text="كل مستحقات الملاك ومدفوعاتهم تُرحّل إلى دفتر اليومية الموحد",foreground="#45657B").pack(side="left",padx=8)
        window_controls=tk.Frame(header,bg="#EAF5FC")
        window_controls.pack(side="left",padx=4)
        def minimize_owner_window():
            try: win.iconify()
            except tk.TclError: pass
        def maximize_owner_window():
            try: win.state("zoomed")
            except tk.TclError: win.geometry(f"{screen_w}x{screen_h-48}+0+0")
        def restore_owner_window():
            try: win.deiconify(); win.state("normal"); win.geometry(restore_geometry); win.lift()
            except tk.TclError: pass
        for label,callback in (("تصغير",minimize_owner_window),("تكبير",maximize_owner_window),("استعادة",restore_owner_window)):
            OarActionButton(window_controls,text=label,command=callback,bg="#D7EAF7",fg="#073B70",
                font=("Segoe UI",8,"bold"),padx=7,pady=3).pack(side="left",padx=2)
        notebook=ttk.Notebook(win); notebook.pack(fill="both",expand=True,padx=10,pady=8)
        owners_tab=ttk.Frame(notebook,padding=10); operations_tab=ttk.Frame(notebook,padding=10); settlements_tab=ttk.Frame(notebook,padding=10)
        notebook.add(owners_tab,text="الأطراف والمراكب")
        notebook.add(operations_tab,text="أيام التشغيل الفعلية")
        notebook.add(settlements_tab,text="التسويات الشهرية")

        def make_scrollable_tree(parent, columns, height=8):
            """Create a grid-backed Treeview with always-visible vertical and horizontal scrollbars."""
            holder=ttk.Frame(parent)
            tree=ttk.Treeview(holder,columns=columns,show="headings",height=height)
            ybar=ttk.Scrollbar(holder,orient="vertical",command=tree.yview)
            xbar=ttk.Scrollbar(holder,orient="horizontal",command=tree.xview)
            tree.configure(yscrollcommand=ybar.set,xscrollcommand=xbar.set)
            tree.grid(row=0,column=0,sticky="nsew")
            ybar.grid(row=0,column=1,sticky="ns")
            xbar.grid(row=1,column=0,sticky="ew")
            holder.grid_rowconfigure(0,weight=1); holder.grid_columnconfigure(0,weight=1)
            return holder,tree

        owners_cache=[]
        owner_var=tk.StringVar(); owner_type_var=tk.StringVar(value="شركة / فرد / مالك خارجي")
        share_var=tk.StringVar(value="17"); phone_var=tk.StringVar(); email_var=tk.StringVar(); owner_notes_var=tk.StringVar()
        selected_owner_id=[None]
        owner_label_to_id={}
        owner_month_var=tk.StringVar(value=date.today().strftime("%Y-%m"))
        owner_month_summary_var=tk.StringVar(value="اختر الشهر لعرض أيام التشغيل الشهرية لكل مركب.")
        operation_month_var=tk.StringVar(value=date.today().strftime("%Y-%m"))
        operation_filter_owner_var=tk.StringVar(value="كل الملاك")
        operation_filter_owner_map={"كل الملاك":None}
        operation_filter_owner_combo=None

        def month_period_bounds(value):
            raw=str(value or "").strip()
            try:
                first=datetime.strptime(raw+"-01","%Y-%m-%d").date()
            except ValueError:
                raise ValueError("أدخل الشهر بالصيغة YYYY-MM، مثال 2026-11.")
            import calendar as _calendar
            last=first.replace(day=_calendar.monthrange(first.year,first.month)[1])
            return first.isoformat(),last.isoformat()

        def refresh_owners(select_id=None):
            nonlocal owners_cache
            owners_cache=db.kayak_owners_list(path=db.DB_PATH,include_inactive=True)
            owner_label_to_id.clear()
            labels=[]
            for item in owners_cache:
                label=f"{item['owner_id']} - {item['owner_name']}"
                owner_label_to_id[label]=item['owner_id']; labels.append(label)
            for combo in (owner_combo,operation_owner_combo,settlement_owner_combo):
                combo.configure(values=labels)
            operation_filter_owner_map.clear(); operation_filter_owner_map["كل الملاك"]=None
            for label,item_id in owner_label_to_id.items():
                operation_filter_owner_map[label]=item_id
            if operation_filter_owner_combo is not None:
                filter_values=["كل الملاك"]+labels
                operation_filter_owner_combo.configure(values=filter_values)
                if operation_filter_owner_var.get() not in filter_values:
                    operation_filter_owner_var.set("كل الملاك")
            if select_id is None and selected_owner_id[0] is not None:
                select_id=selected_owner_id[0]
            item=next((x for x in owners_cache if x['owner_id']==select_id),None)
            if item:
                label=next((k for k,v in owner_label_to_id.items() if v==item['owner_id']),item['owner_name'])
                owner_var.set(label); operation_owner_var.set(label); settlement_owner_var.set(label)
                share_var.set(f"{float(item['default_share_percent']):g}")
                phone_var.set(item.get('phone') or ""); email_var.set(item.get('email') or "")
                owner_notes_var.set(item.get('notes') or "")
                owner_type_var.set("الأكاديمية") if item['owner_type']=="ACADEMY" else owner_type_var.set("شركة / فرد / مالك خارجي")
                selected_owner_id[0]=item['owner_id']
                settlement_owner_boats_var.set(str(item.get("boat_count",0) or 0))
            refresh_owner_tree()
            refresh_boats()

        ttk.Label(owners_tab,text="اسم الشركة / الفرد / صاحب المراكب (اختر أو أضف اسماً جديداً)").grid(row=0,column=0,sticky="e",padx=5,pady=4)
        owner_combo=ttk.Combobox(owners_tab,textvariable=owner_var,state="normal",justify="right",width=38)
        owner_combo.grid(row=0,column=1,sticky="ew",padx=5,pady=4)
        ttk.Label(owners_tab,text="نوع المالك").grid(row=0,column=2,sticky="e",padx=5,pady=4)
        owner_type_combo=ttk.Combobox(owners_tab,textvariable=owner_type_var,state="readonly",values=("شركة / فرد / مالك خارجي","الأكاديمية"),width=20,justify="right")
        owner_type_combo.grid(row=0,column=3,sticky="ew",padx=5,pady=4)
        ttk.Label(owners_tab,text="نسبة الاستحقاق %").grid(row=1,column=0,sticky="e",padx=5,pady=4)
        ttk.Entry(owners_tab,textvariable=share_var,justify="right",width=15).grid(row=1,column=1,sticky="w",padx=5,pady=4)
        ttk.Label(owners_tab,text="الهاتف").grid(row=1,column=2,sticky="e",padx=5,pady=4)
        ttk.Entry(owners_tab,textvariable=phone_var,justify="right").grid(row=1, column=3, sticky="ew", padx=5, pady=4)
        ttk.Label(owners_tab,text="البريد الإلكتروني").grid(row=2,column=0,sticky="e",padx=5,pady=4)
        ttk.Entry(owners_tab,textvariable=email_var,justify="right").grid(row=2,column=1,sticky="ew",padx=5,pady=4)
        ttk.Label(owners_tab,text="ملاحظات").grid(row=2,column=2,sticky="e",padx=5,pady=4)
        ttk.Entry(owners_tab,textvariable=owner_notes_var,justify="right").grid(row=2,column=3,sticky="ew",padx=5,pady=4)
        owners_tab.columnconfigure(1,weight=1); owners_tab.columnconfigure(3,weight=1)

        owner_tree_frame,owner_tree=make_scrollable_tree(owners_tab,("id","name","type","rate","boats","account","status"),height=7)
        owner_headers=(("id","الكود",65),("name","اسم الشركة / المالك",230),("type","النوع",105),("rate","النسبة %",90),("boats","عدد المراكب",85),("account","كود واسم الحساب المساعد",280),("status","الحالة",80))
        for col,title,width in owner_headers:
            owner_tree.heading(col,text=title); owner_tree.column(col,width=width,anchor="e" if col in ("name","account") else "center")
        owner_tree_frame.grid(row=4,column=0,columnspan=4,sticky="nsew",pady=6)
        owners_tab.rowconfigure(4,weight=1)

        owner_month_bar=ttk.Frame(owners_tab)
        owner_month_bar.grid(row=5,column=0,columnspan=4,sticky="ew",pady=(2,4))
        ttk.Label(owner_month_bar,text="شهر عرض أيام التشغيل YYYY-MM").pack(side="right",padx=5)
        owner_month_entry=ttk.Entry(owner_month_bar,textvariable=owner_month_var,width=12,justify="center")
        owner_month_entry.pack(side="right",padx=4)
        def refresh_owner_month():
            try:
                month_period_bounds(owner_month_var.get())
                refresh_boats()
            except Exception as exc: messagebox.showwarning("شهر التشغيل",str(exc),parent=win)
        ttk.Button(owner_month_bar,text="عرض أيام الشهر",command=refresh_owner_month).pack(side="right",padx=4)
        owner_month_entry.bind("<Return>",lambda _e:refresh_owner_month())
        ttk.Label(owner_month_bar,textvariable=owner_month_summary_var,foreground="#07518C").pack(side="right",padx=12)

        boat_tree_frame,boat_tree=make_scrollable_tree(owners_tab,("code","boat","days","active"),height=7)
        for col,title,width in (("code","كود المركب",120),("boat","اسم المركب",250),("days","أيام التشغيل بالشهر المختار",190),("active","الحالة",90)):
            boat_tree.heading(col,text=title); boat_tree.column(col,width=width,anchor="e" if col=="boat" else "center")
        boat_tree_frame.grid(row=6,column=0,columnspan=4,sticky="nsew",pady=6)
        owners_tab.rowconfigure(6,weight=1)
        ttk.Label(owners_tab,text="ملاحظة: جميع الأرقام هنا للشهر المختار فقط. لا تدخل أيام أو إيرادات أي شهر سابق في تسوية الشهر الحالي.",
                  foreground="#31566E",justify="right",wraplength=1000).grid(row=7,column=0,columnspan=4,sticky="ew",padx=5,pady=(0,4))

        def refresh_owner_tree():
            owner_tree.delete(*owner_tree.get_children())
            for item in owners_cache:
                account_code=item.get("account_code")
                account_name=item.get("ledger_account_name")
                account_label=(f"{account_code} - {account_name}" if account_code and account_name else (str(account_code) if account_code else "حساب داخلي للأكاديمية"))
                owner_tree.insert("","end",iid=str(item['owner_id']),values=(item['owner_id'],item['owner_name'],"الأكاديمية" if item['owner_type']=="ACADEMY" else "خارجي",f"{item['default_share_percent']:g}",item['boat_count'],account_label,"نشط" if item['is_active'] else "موقوف"))

        def current_owner_id():
            raw=owner_var.get().strip()
            if raw in owner_label_to_id: return int(owner_label_to_id[raw])
            try:
                raw_id=int(raw.split(" - ",1)[0]);
                if any(x['owner_id']==raw_id for x in owners_cache): return raw_id
            except Exception: pass
            return None

        def refresh_boats():
            boat_tree.delete(*boat_tree.get_children())
            oid=selected_owner_id[0]
            if not oid:
                owner_month_summary_var.set("اختر مالكاً لعرض مراكبه وأيام تشغيلها في الشهر المحدد.")
                return
            try:
                monthly=db.kayak_fleet_monthly_days(owner_month_var.get(),None,include_inactive=True,path=db.DB_PATH)
            except Exception as exc:
                owner_month_summary_var.set(str(exc))
                return
            rows=[item for item in monthly['boats'] if int(item['owner_id'])==int(oid)]
            owner_days=sum(int(item['operating_days'] or 0) for item in rows)
            owner_month_summary_var.set(
                f"{monthly['month']} | أيام مراكب المالك: {owner_days} | إجمالي أيام جميع المراكب: {monthly['total_operating_boat_days']}"
            )
            for item in rows:
                boat_tree.insert("","end",iid=str(item['kayak_boat_id']),values=(item['boat_code'],item['boat_name'],int(item['operating_days'] or 0),"نشط" if item['is_active'] else "موقوف"))

        def select_owner(_event=None):
            item=owner_tree.focus()
            if not item: return
            oid=int(item); selected_owner_id[0]=oid
            row=next((x for x in owners_cache if x['owner_id']==oid),None)
            if row:
                label=next(k for k,v in owner_label_to_id.items() if v==oid)
                owner_var.set(label); share_var.set(f"{float(row['default_share_percent']):g}")
                phone_var.set(row.get('phone') or ""); email_var.set(row.get('email') or ""); owner_notes_var.set(row.get('notes') or "")
                owner_type_var.set("الأكاديمية" if row['owner_type']=="ACADEMY" else "شركة / مالك خارجي")
                operation_owner_var.set(label); settlement_owner_var.set(label)
                refresh_boats(); refresh_operation_boats()
        owner_tree.bind("<<TreeviewSelect>>",select_owner)

        def save_owner():
            if not self.authorize("settings","create"): return
            try:
                pct=float(share_var.get().strip())
                name=owner_var.get().strip()
                oid=current_owner_id()
                data={"owner_name":name,"share_percent":pct,"phone":phone_var.get().strip(),"email":email_var.get().strip(),"notes":owner_notes_var.get().strip()}
                if oid:
                    if not self.require_admin_correction(win): return
                    db.update_kayak_owner(oid,data,self.user["user_id"])
                else:
                    typ="ACADEMY" if owner_type_var.get()=="الأكاديمية" else "EXTERNAL"
                    result=db.add_kayak_owner({**data,"owner_type":typ},self.user["user_id"])
                    oid=result["owner_id"]
                selected_owner_id[0]=oid; refresh_owners(oid)
                messagebox.showinfo("تم الحفظ","تم حفظ بيانات صاحب المراكب وحسابه المحاسبي.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر الحفظ",str(exc),parent=win)

        def add_boat():
            oid=current_owner_id() or selected_owner_id[0]
            if not oid:
                messagebox.showwarning("اختيار المالك","اختر أو أضف صاحب المراكب أولاً.",parent=win); return
            if not self.authorize("settings","create"): return
            fields=[("boat_name","اسم المركب","text",None,""),
                    ("boat_code","كود المركب (اتركه فارغاً للترقيم التلقائي)","text",None,""),
                    ("active_from","تاريخ بداية الملكية (اختياري)","text",None,""),
                    ("active_to","تاريخ نهاية الملكية (اختياري)","text",None,""),
                    ("notes","ملاحظات","memo",None,"")]
            def save(v):
                data={"boat_name":v.get("boat_name"),"boat_code":v.get("boat_code"),"owner_id":oid,
                      "active_from":parse_user_date(v["active_from"],"تاريخ بداية الملكية").isoformat() if v.get("active_from") else None,
                      "active_to":parse_user_date(v["active_to"],"تاريخ نهاية الملكية").isoformat() if v.get("active_to") else None,
                      "notes":v.get("notes")}
                db.add_kayak_fleet_boat(data,self.user["user_id"])
                refresh_owners(oid)
            FormDialog(win,"إضافة مركب إلى المالك",fields,lambda v,w:self._handle_dialog(v,w,save),width=820)

        def edit_boat():
            if not self.require_admin_correction(win): return
            item=boat_tree.focus()
            if not item: return messagebox.showwarning("تعديل مركب","اختر مركباً من القائمة.",parent=win)
            rows=db.kayak_fleet_boats_list(selected_owner_id[0],include_inactive=True)
            row=next((x for x in rows if str(x['kayak_boat_id'])==item),None)
            if not row: return
            fields=[("boat_name","اسم المركب","text",None,row["boat_name"]),
                    ("boat_code","كود المركب","text",None,row["boat_code"]),
                    ("active_from","تاريخ بداية الملكية (اختياري)","text",None,row.get("active_from") or ""),
                    ("active_to","تاريخ نهاية الملكية (اختياري)","text",None,row.get("active_to") or ""),
                    ("notes","ملاحظات","memo",None,row.get("notes") or "")]
            def save(v):
                data={"boat_name":v.get("boat_name"),"boat_code":v.get("boat_code"),"owner_id":row["owner_id"],
                      "active_from":parse_user_date(v["active_from"],"تاريخ بداية الملكية").isoformat() if v.get("active_from") else None,
                      "active_to":parse_user_date(v["active_to"],"تاريخ نهاية الملكية").isoformat() if v.get("active_to") else None,
                      "notes":v.get("notes"),"is_active":row["is_active"]}
                db.update_kayak_fleet_boat(row["kayak_boat_id"],data,self.user["user_id"])
                refresh_owners(selected_owner_id[0])
            FormDialog(win,"تعديل بيانات المركب",fields,lambda v,w:self._handle_dialog(v,w,save),width=820)

        def disable_boat():
            if not self.require_admin_correction(win): return
            item=boat_tree.focus()
            if not item: return messagebox.showwarning("إيقاف مركب","اختر مركباً من القائمة.",parent=win)
            if not messagebox.askyesno("تأكيد","إيقاف المركب؟ ستظل سجلاته التاريخية محفوظة.",parent=win): return
            rows=db.kayak_fleet_boats_list(selected_owner_id[0],include_inactive=True)
            row=next((x for x in rows if str(x['kayak_boat_id'])==item),None)
            if row:
                db.update_kayak_fleet_boat(row['kayak_boat_id'],{"boat_name":row['boat_name'],"boat_code":row['boat_code'],"owner_id":row['owner_id'],"is_active":0},self.user["user_id"])
                refresh_owners(selected_owner_id[0])

        def new_owner():
            if not self.authorize("settings","create"):
                return
            fields=[("owner_name","اسم الشركة / صاحب المراكب","text",None,""),
                    ("owner_type","نوع المالك","combo",["شركة / فرد / مالك خارجي","الأكاديمية"],"شركة / فرد / مالك خارجي"),
                    ("share_percent","نسبة الاستحقاق %","text",None,"17"),
                    ("phone","الهاتف","text",None,""),
                    ("email","البريد الإلكتروني (اختياري)","text",None,""),
                    ("notes","ملاحظات مختصرة (اختياري)","memo",None,""),
                    ("first_boat_name","اسم أول مركب (اختياري)","text",None,""),
                    ("first_boat_code","كود أول مركب (اختياري)","text",None,"")]
            def save_new_owner(values, dialog):
                try:
                    result=db.add_kayak_owner({
                        "owner_name":values.get("owner_name"),
                        "owner_type":"ACADEMY" if values.get("owner_type")=="الأكاديمية" else "EXTERNAL",
                        "share_percent":float(values.get("share_percent") or 0),
                        "phone":values.get("phone"),"email":values.get("email"),"notes":values.get("notes")
                    },self.user["user_id"])
                    selected_owner_id[0]=int(result["owner_id"])
                    first_boat=(values.get("first_boat_name") or "").strip()
                    if first_boat:
                        db.add_kayak_fleet_boat({
                            "owner_id":selected_owner_id[0],"boat_name":first_boat,
                            "boat_code":(values.get("first_boat_code") or "").strip(),
                            "notes":"تم التسجيل مع بيانات المالك"
                        },self.user["user_id"])
                    refresh_owners(selected_owner_id[0])
                    dialog.destroy()
                    messagebox.showinfo("تم التسجيل","تم تسجيل صاحب المراكب وإنشاء حسابه المحاسبي المرتبط.",parent=win)
                except Exception as exc:
                    messagebox.showerror("تعذر تسجيل المالك",str(exc),parent=dialog)
            try:
                form=FormDialog(win,"تسجيل صاحب مراكب كاياك جديد",fields,save_new_owner,width=760)
                form.transient(win); form.lift(); form.focus_force()
                return form
            except Exception as exc:
                messagebox.showerror("تعذر فتح نموذج تسجيل المالك",str(exc),parent=win)
                return None

        owner_buttons=ttk.Frame(owners_tab); owner_buttons.grid(row=3,column=0,columnspan=4,sticky="ew",pady=4)
        ttk.Button(owner_buttons,text="تسجيل مالك جديد",command=new_owner).pack(side="right",padx=4)
        ttk.Button(owner_buttons,text="حفظ / إضافة الشركة أو المالك",command=save_owner).pack(side="right",padx=4)
        ttk.Button(owner_buttons,text="إضافة مركب",command=add_boat).pack(side="right",padx=4)
        ttk.Button(owner_buttons,text="تعديل المركب المحدد",command=edit_boat).pack(side="right",padx=4)
        ttk.Button(owner_buttons,text="إيقاف المركب المحدد",command=disable_boat).pack(side="right",padx=4)
        ttk.Button(owner_buttons,text="تصدير الملاك Excel",command=lambda:self.export_treeview_xlsx(owner_tree,"أصحاب مراكب الكاياك")).pack(side="left",padx=3)
        ttk.Button(owner_buttons,text="طباعة / PDF",command=lambda:self.print_treeview(owner_tree,"أصحاب مراكب الكاياك")).pack(side="left",padx=3)

        # Operating-days tab: one row per boat per actual operating day.
        operation_owner_var=tk.StringVar(); operation_boat_var=tk.StringVar(); operation_date_var=tk.StringVar(value=date.today().isoformat()); operation_notes_var=tk.StringVar()
        operation_boat_map={}; operation_id_selected=[None]
        ttk.Label(operations_tab,text="الشركة / المالك").grid(row=0,column=0,sticky="e",padx=5,pady=4)
        operation_owner_combo=ttk.Combobox(operations_tab,textvariable=operation_owner_var,state="readonly",width=36,justify="right")
        operation_owner_combo.grid(row=0,column=1,sticky="ew",padx=5,pady=4)
        ttk.Label(operations_tab,text="المركب").grid(row=0,column=2,sticky="e",padx=5,pady=4)
        operation_boat_combo=ttk.Combobox(operations_tab,textvariable=operation_boat_var,state="readonly",width=34,justify="right")
        operation_boat_combo.grid(row=0,column=3,sticky="ew",padx=5,pady=4)
        ttk.Label(operations_tab,text="تاريخ التشغيل YYYY-MM-DD").grid(row=1,column=0,sticky="e",padx=5,pady=4)
        ttk.Entry(operations_tab,textvariable=operation_date_var,justify="right").grid(row=1,column=1,sticky="ew",padx=5,pady=4)
        ttk.Label(operations_tab,text="ملاحظات").grid(row=1,column=2,sticky="e",padx=5,pady=4)
        ttk.Entry(operations_tab,textvariable=operation_notes_var,justify="right").grid(row=1, column=3, sticky="ew", padx=5, pady=4)
        operations_filter_bar=ttk.Frame(operations_tab)
        operations_filter_bar.grid(row=2,column=0,columnspan=4,sticky="ew",pady=4)
        ttk.Label(operations_filter_bar,text="الشهر YYYY-MM").pack(side="right",padx=4)
        operation_month_entry=ttk.Entry(operations_filter_bar,textvariable=operation_month_var,width=12,justify="center")
        operation_month_entry.pack(side="right",padx=4)
        ttk.Label(operations_filter_bar,text="تصفية المالك").pack(side="right",padx=4)
        operation_filter_owner_combo=ttk.Combobox(operations_filter_bar,textvariable=operation_filter_owner_var,state="readonly",width=30,justify="right",values=["كل الملاك"])
        operation_filter_owner_combo.pack(side="right",padx=4)
        operation_summary_var=tk.StringVar(value="سجلات الشهر المحدد")
        ttk.Label(operations_filter_bar,textvariable=operation_summary_var,foreground="#07518C").pack(side="right",padx=10)
        operation_month_entry.bind("<Return>",lambda _e:refresh_operations())
        operation_filter_owner_combo.bind("<<ComboboxSelected>>",lambda _e:refresh_operations(),add="+")

        operations_tree_frame,operations_tree=make_scrollable_tree(operations_tab,("date","owner","code","boat","notes"),height=16)
        for col,title,width in (("date","تاريخ التشغيل",120),("owner","المالك",210),("code","الكود",110),("boat","المركب",220),("notes","ملاحظات",300)):
            operations_tree.heading(col,text=title); operations_tree.column(col,width=width,anchor="e")
        operations_tree_frame.grid(row=4,column=0,columnspan=4,sticky="nsew",pady=6)
        operations_tab.columnconfigure(1,weight=1); operations_tab.columnconfigure(3,weight=1); operations_tab.rowconfigure(4,weight=1)

        def refresh_operation_boats():
            oid=current_owner_id() or selected_owner_id[0]
            rows=db.kayak_fleet_boats_list(oid,include_inactive=False) if oid else db.kayak_fleet_boats_list(include_inactive=False)
            operation_boat_map.clear(); values=[]
            for row in rows:
                label=f"{row['kayak_boat_id']} - {row['boat_code']} - {row['boat_name']}"
                operation_boat_map[label]=row['kayak_boat_id']; values.append(label)
            operation_boat_combo.configure(values=values)
            if values and operation_boat_var.get() not in values: operation_boat_var.set(values[0])

        def refresh_operations():
            operations_tree.delete(*operations_tree.get_children())
            try:
                start_date,end_date=month_period_bounds(operation_month_var.get())
                filter_owner_id=operation_filter_owner_map.get(operation_filter_owner_var.get())
                rows=db.kayak_boat_operations_list(start_date,end_date,filter_owner_id,path=db.DB_PATH)
                for row in rows:
                    operations_tree.insert("","end",iid=str(row['operation_id']),values=(row['operation_date'],row['owner_name'],row['boat_code'],row['boat_name'],row['notes'] or ""))
                operation_summary_var.set(f"{start_date} إلى {end_date} | عدد سجلات التشغيل: {len(rows)}")
            except Exception as exc:
                operation_summary_var.set(str(exc))

        def select_operation(_event=None):
            item=operations_tree.focus()
            if not item: return
            row=next((x for x in db.kayak_boat_operations_list() if str(x['operation_id'])==item),None)
            if not row: return
            operation_id_selected[0]=int(item); operation_date_var.set(row['operation_date']); operation_notes_var.set(row['notes'] or "")
            label=next((k for k,v in operation_boat_map.items() if v==row['kayak_boat_id']),None)
            if label: operation_boat_var.set(label)
        operations_tree.bind("<<TreeviewSelect>>",select_operation)

        def save_operation():
            if not self.authorize("kayak_revenue","create"): return
            try:
                boat_id=operation_boat_map.get(operation_boat_var.get())
                if not boat_id: raise ValueError("اختر المركب.")
                data={"kayak_boat_id":boat_id,"operation_date":parse_user_date(operation_date_var.get(),"تاريخ التشغيل").isoformat(),"notes":operation_notes_var.get()}
                if operation_id_selected[0]:
                    if not self.require_admin_correction(win): return
                    db.update_kayak_boat_operation(operation_id_selected[0],data,self.user["user_id"])
                else: db.record_kayak_boat_operation(data,self.user["user_id"])
                operation_month_var.set(data["operation_date"][:7])
                operation_id_selected[0]=None; refresh_operations(); refresh_owners(selected_owner_id[0])
                messagebox.showinfo("تم الحفظ","تم حفظ يوم التشغيل الفعلي.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر حفظ التشغيل",str(exc),parent=win)

        def delete_operation():
            if not self.require_admin_correction(win): return
            item=operations_tree.focus()
            if not item: return messagebox.showwarning("حذف التشغيل","اختر سجل التشغيل.",parent=win)
            if not messagebox.askyesno("تأكيد الحذف","حذف سجل يوم التشغيل؟ التسويات المعتمدة تحتفظ بلقطتها التاريخية.",parent=win): return
            try:
                db.delete_kayak_boat_operation(int(item),self.user["user_id"]); operation_id_selected[0]=None; refresh_operations(); refresh_owners(selected_owner_id[0])
            except Exception as exc: messagebox.showerror("تعذر الحذف",str(exc),parent=win)

        def new_operation():
            """Open a dedicated registration dialog instead of only clearing inline fields."""
            if not self.authorize("kayak_revenue","create"):
                return
            owners_now=db.kayak_owners_list(include_inactive=False)
            owner_choices=[]
            owner_ids={}
            for owner in owners_now:
                label=f"{owner['owner_id']} - {owner['owner_name']}"
                owner_choices.append(label); owner_ids[label]=int(owner['owner_id'])
            boat_choices=[]; boat_ids={}
            for boat in db.kayak_fleet_boats_list(include_inactive=False):
                owner=next((x for x in owners_now if int(x['owner_id'])==int(boat['owner_id'])),None)
                owner_name=owner['owner_name'] if owner else str(boat['owner_id'])
                label=f"{boat['boat_code']} - {boat['boat_name']} ({owner_name})"
                boat_choices.append(label); boat_ids[label]=int(boat['kayak_boat_id'])
            if not owner_choices or not boat_choices:
                messagebox.showwarning("تسجيل يوم تشغيل","سجّل مالكاً ومركباً نشطاً أولاً من تبويب الأطراف والمراكب.",parent=win)
                return
            preferred_owner=operation_owner_var.get().strip()
            preferred_boat=operation_boat_var.get().strip()
            initial_boat=next((k for k in boat_choices if k.startswith(preferred_boat.split(" - ",1)[0]+" - ") and preferred_boat),"")
            if not initial_boat: initial_boat=boat_choices[0]
            fields=[("boat","المركب والمالك","combo",boat_choices,initial_boat),
                    ("date","تاريخ التشغيل","text",None,date.today().isoformat()),
                    ("notes","ملاحظات","memo",None,"")]
            def save_new_operation(values, dialog):
                try:
                    selected=boat_ids.get(values.get("boat"))
                    if not selected: raise ValueError("اختر مركباً نشطاً.")
                    op_date=parse_user_date(values.get("date"),"تاريخ التشغيل").isoformat()
                    db.record_kayak_boat_operation({"kayak_boat_id":selected,"operation_date":op_date,
                        "notes":values.get("notes") or ""},self.user["user_id"])
                    operation_month_var.set(op_date[:7])
                    refresh_operation_boats(); refresh_operations(); refresh_owners(selected_owner_id[0])
                    dialog.destroy()
                    messagebox.showinfo("تم التسجيل","تم تسجيل يوم التشغيل وربطه بالمركب والمالك.",parent=win)
                except Exception as exc:
                    messagebox.showerror("تعذر تسجيل يوم التشغيل",str(exc),parent=dialog)
            FormDialog(win,"تسجيل يوم تشغيل مركب جديد",fields,save_new_operation,width=900)

        operation_buttons=ttk.Frame(operations_tab); operation_buttons.grid(row=3,column=0,columnspan=4,sticky="ew",pady=4)
        ttk.Button(operation_buttons,text="تسجيل يوم تشغيل جديد",command=new_operation).pack(side="right",padx=4)
        ttk.Button(operation_buttons,text="إضافة / حفظ يوم التشغيل",command=save_operation).pack(side="right",padx=4)
        ttk.Button(operation_buttons,text="حذف السجل المحدد",command=delete_operation).pack(side="right",padx=4)
        ttk.Button(operation_buttons,text="تحديث السجلات",command=lambda:(refresh_operation_boats(),refresh_operations())).pack(side="right",padx=4)
        ttk.Button(operation_buttons,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(operations_tree,"أيام تشغيل المراكب")).pack(side="left",padx=3)
        ttk.Button(operation_buttons,text="طباعة / PDF",command=lambda:self.print_treeview(operations_tree,"أيام تشغيل المراكب")).pack(side="left",padx=3)

        # Monthly owner settlement tab.
        settlement_owner_var=tk.StringVar(); settlement_month_var=tk.StringVar(value=date.today().strftime("%Y-%m")); settlement_share_var=tk.StringVar(value="17")
        settlement_total_boats_var=tk.StringVar(value="30")
        settlement_owner_boats_var=tk.StringVar(value="17")
        settlement_operating_days_var=tk.StringVar(value="0")
        settlement_revenue_var=tk.StringVar(value="0.00 جنيه")
        settlement_wages_var=tk.StringVar(value="0.00 جنيه")
        settlement_net_var=tk.StringVar(value="0.00 جنيه")
        settlement_due_preview_var=tk.StringVar(value="0.00 جنيه")
        settlement_fleet_days_var=tk.StringVar(value="0")
        settlement_selected=[None]
        ttk.Label(settlements_tab,text="الشركة / المالك").grid(row=0,column=0,sticky="e",padx=5,pady=4)
        settlement_owner_combo=ttk.Combobox(settlements_tab,textvariable=settlement_owner_var,state="readonly",width=35,justify="right")
        settlement_owner_combo.grid(row=0,column=1,sticky="ew",padx=5,pady=4)
        def load_owner_default_share(_event=None):
            oid=owner_label_to_id.get(settlement_owner_var.get())
            selected=next((x for x in owners_cache if x["owner_id"]==oid),None)
            if selected:
                settlement_share_var.set(str(selected["default_share_percent"]))
                settlement_owner_boats_var.set(str(selected.get("boat_count",0) or 0))
                try:
                    fleet=db.kayak_fleet_boats_list(include_inactive=False,path=db.DB_PATH)
                    settlement_total_boats_var.set(str(len(fleet) or 30))
                except Exception:
                    settlement_total_boats_var.set("30")
                refresh_settlement_month_summary()
        settlement_owner_combo.bind("<<ComboboxSelected>>",load_owner_default_share,add="+")
        ttk.Label(settlements_tab,text="شهر التسوية YYYY-MM").grid(row=0,column=2,sticky="e",padx=5,pady=4)
        settlement_month_entry=ttk.Entry(settlements_tab,textvariable=settlement_month_var,justify="right",width=14)
        settlement_month_entry.grid(row=0,column=3,sticky="w",padx=5,pady=4)
        ttk.Label(settlements_tab,text="نسبة الاتفاق %").grid(row=1,column=0,sticky="e",padx=5,pady=4)
        ttk.Entry(settlements_tab,textvariable=settlement_share_var,justify="right",width=14).grid(row=1,column=1,sticky="w",padx=5,pady=4)
        context_var=tk.StringVar(value="يتم تحميل إيراد الكاياك وأيام النشاط تلقائيًا عند اختيار الشهر.")
        ttk.Label(settlements_tab,textvariable=context_var,foreground="#07518C",wraplength=1000,justify="right").grid(row=1,column=2,columnspan=2,sticky="ew",padx=5,pady=4)
        auto_summary=ttk.LabelFrame(settlements_tab,text="بيانات الشهر المحسوبة تلقائيًا من حركة الكاياك",padding=6)
        auto_summary.grid(row=2,column=0,columnspan=4,sticky="ew",padx=4,pady=4)
        for col,(label,var) in enumerate((("إيراد الكاياك",settlement_revenue_var),("أجور الكباتن",settlement_wages_var),("صافي الكاياك",settlement_net_var),("أيام النشاط الفعلية",settlement_operating_days_var),("أيام تشغيل الأسطول",settlement_fleet_days_var),("المستحق التقديري فورًا",settlement_due_preview_var))):
            cell=ttk.Frame(auto_summary); cell.grid(row=0,column=col,sticky="ew",padx=8)
            ttk.Label(cell,text=label).pack(anchor="e")
            ttk.Label(cell,textvariable=var,font=("Segoe UI",10,"bold"),foreground="#07518C").pack(anchor="e",pady=(2,0))
            auto_summary.columnconfigure(col,weight=1)
        formula_inputs=ttk.LabelFrame(settlements_tab,text="أدخل هذه البيانات فقط (والباقي يُحسب تلقائيًا)",padding=6)
        formula_inputs.grid(row=3,column=0,columnspan=4,sticky="ew",padx=4,pady=4)
        for col,(label,var,width) in enumerate((
            ("إجمالي عدد المراكب",settlement_total_boats_var,10),
            ("عدد مراكب المستفيد",settlement_owner_boats_var,10))):
            cell=ttk.Frame(formula_inputs); cell.grid(row=0,column=col,sticky="ew",padx=8)
            ttk.Label(cell,text=label).pack(anchor="e")
            ttk.Entry(cell,textvariable=var,width=width,justify="center").pack(fill="x",pady=(2,0))
        ttk.Label(formula_inputs,text="الحساب: صافي الكاياك ÷ إجمالي أيام تشغيل الأسطول × أيام مراكب المستفيد × نسبة الاتفاق. عند عدم تسجيل أيام المراكب يُستخدم إجمالي المراكب × أيام التشغيل المدخلة.",
                  foreground="#07518C",wraplength=950,justify="right").grid(row=1,column=0,columnspan=3,sticky="ew",padx=6,pady=4)
        settlements_tree_frame,settlements_tree=make_scrollable_tree(settlements_tab,("id","period","owner","net","direct_costs","all_days","owner_days","rate","share","due","paid","remaining","status"),height=13)
        settlement_headers=(("id","رقم",55),("period","الشهر",90),("owner","المستفيد",165),("net","صافي التشغيل",115),("direct_costs","التكاليف المباشرة",115),("all_days","إجمالي أيام المراكب",105),("owner_days","أيام المستفيد",90),("rate","قيمة يوم التشغيل",115),("share","النسبة %",75),("due","المستحق",105),("paid","المورد",100),("remaining","المتبقي",100),("status","الحالة",85))
        for col,title,width in settlement_headers:
            settlements_tree.heading(col,text=title); settlements_tree.column(col,width=width,anchor="e" if col=="owner" else "center")
        settlements_tree_frame.grid(row=5,column=0,columnspan=4,sticky="nsew",pady=6)
        detail_tree_frame,detail_tree=make_scrollable_tree(settlements_tab,("code","boat","days","share","due"),height=5)
        for col,title,width in (("code","كود المركب",110),("boat","المركب",230),("days","أيام التشغيل",100),("share","النسبة %",80),("due","حصة المركب",120)):
            detail_tree.heading(col,text=title); detail_tree.column(col,width=width,anchor="e" if col=="boat" else "center")
        detail_tree_frame.grid(row=7,column=0,columnspan=4,sticky="nsew",pady=5)
        settlements_tab.columnconfigure(1,weight=1); settlements_tab.columnconfigure(3,weight=1); settlements_tab.rowconfigure(5,weight=1)

        def settlement_owner_id():
            label=settlement_owner_var.get()
            return owner_label_to_id.get(label)

        def refresh_settlement_month_summary(_event=None):
            try:
                start_text,end_text=month_period_bounds(settlement_month_var.get())
                summary=db.kayak_owner_month_summary(start_text,end_text,path=db.DB_PATH)
                settlement_revenue_var.set(f"{summary['total_kayak_revenue']:,.2f} جنيه")
                settlement_wages_var.set(f"{summary['captain_wages_amount']:,.2f} جنيه")
                settlement_net_var.set(f"{summary['net_revenue']:,.2f} جنيه")
                settlement_operating_days_var.set(str(summary['kayak_operating_days']))
                settlement_fleet_days_var.set(str(summary['total_operating_boat_days']))
                refresh_settlement_preview()
                context_var.set(f"المردودات: {summary['refunds_amount']:,.2f} | التكاليف المباشرة: {summary['direct_operating_costs_amount']:,.2f} | الأيام تُحسب تلقائيًا من تواريخ إيراد الكاياك.")
            except Exception as exc:
                settlement_revenue_var.set("—"); settlement_wages_var.set("—"); settlement_net_var.set("—"); settlement_operating_days_var.set("—"); settlement_fleet_days_var.set("—"); settlement_due_preview_var.set("—")
                context_var.set(str(exc))

        def refresh_settlement_preview(*_args):
            try:
                net=float(str(settlement_net_var.get()).replace(",", "").replace(" جنيه", ""))
                total=int(settlement_total_boats_var.get().strip())
                owned=int(settlement_owner_boats_var.get().strip())
                pct=float(settlement_share_var.get().strip())
                if total<=0 or owned<0 or owned>total or pct<0 or pct>100:
                    settlement_due_preview_var.set("أدخل أعدادًا ونسبة صحيحة")
                    return
                days=int(settlement_operating_days_var.get().strip())
                fleet_days=int(settlement_fleet_days_var.get().strip())
                denominator=fleet_days if fleet_days>0 else total*days
                if days<=0 or denominator<=0:
                    settlement_due_preview_var.set("سجل أيام التشغيل أولاً")
                    return
                due=round(max(0.0,net)*(owned*days)/denominator*pct/100,2)
                settlement_due_preview_var.set(f"{due:,.2f} جنيه")
            except Exception:
                settlement_due_preview_var.set("أدخل البيانات")

        for _var in (settlement_share_var, settlement_total_boats_var, settlement_owner_boats_var, settlement_operating_days_var, settlement_fleet_days_var):
            _var.trace_add("write", refresh_settlement_preview)

        settlement_month_entry.bind("<Return>",refresh_settlement_month_summary,add="+")
        settlement_month_entry.bind("<FocusOut>",refresh_settlement_month_summary,add="+")
        settlement_month_entry.bind("<KeyRelease>",refresh_settlement_month_summary,add="+")

        def refresh_settlements():
            settlements_tree.delete(*settlements_tree.get_children()); detail_tree.delete(*detail_tree.get_children())
            rows=db.kayak_owner_settlements_list(path=db.DB_PATH)
            for row in rows:
                settlements_tree.insert("","end",iid=str(row['settlement_id']),values=(row['settlement_id'],row['period_start'][:7],row['owner_name'],f"{row['net_revenue']:,.2f}",f"{float(row.get('direct_operating_costs_amount') or 0):,.2f}",row['total_operating_boat_days'],row['owner_operating_boat_days'],f"{row['boat_day_rate']:,.2f}",f"{row['share_percent']:g}",f"{row['due_amount']:,.2f}",f"{row['paid_amount']:,.2f}",f"{row['remaining_amount']:,.2f}",{"DRAFT":"مسودة","APPROVED":"معتمد","REVERSED":"معكوس"}.get(row['status'],row['status'])))

        def select_settlement(_event=None):
            item=settlements_tree.focus()
            if not item: return
            settlement_selected[0]=int(item); detail_tree.delete(*detail_tree.get_children())
            try:
                full=db.kayak_owner_settlement_report(int(item))
                for row in full['details']:
                    detail_tree.insert("","end",values=(row['boat_code_snapshot'],row['boat_name_snapshot'],row['operating_days'],f"{row['share_percent']:g}",f"{row['due_amount']:,.2f}"))
                context_var.set(f"{full['owner_name_snapshot']} | {full['period_start']} إلى {full['period_end']} | الإيراد {full['total_kayak_revenue']:,.2f} | المردودات {full['refunds_amount']:,.2f} | أجور الكباتن {full['captain_wages_amount']:,.2f} | التكاليف المباشرة {float(full.get('direct_operating_costs_amount') or 0):,.2f} | صافي التشغيل {full['net_revenue']:,.2f} | أيام التشغيل {full['total_operating_boat_days']} | النسبة {full['share_percent']:g}%")
                settlement_share_var.set(str(full['share_percent']))
                if full.get("manual_formula_snapshot"):
                    settlement_total_boats_var.set(str(full.get("total_boat_count_snapshot") or 30))
                    settlement_owner_boats_var.set(str(full.get("owner_boat_count_snapshot") or 0))
                    settlement_operating_days_var.set(str(full.get("operating_days_snapshot") or 0))
                settlement_fleet_days_var.set(str(full.get("total_operating_boat_days") or 0))
                refresh_settlement_preview()
            except Exception as exc: messagebox.showerror("تعذر عرض تفاصيل التسوية",str(exc),parent=win)
        settlements_tree.bind("<<TreeviewSelect>>",select_settlement)

        def calculate_settlement():
            if not self.authorize("journals","create"): return
            try:
                oid=settlement_owner_id()
                if not oid: raise ValueError("اختر الشركة / المالك.")
                month=settlement_month_var.get().strip()
                month_date=datetime.strptime(month+"-01","%Y-%m-%d").date()
                import calendar as _calendar
                start_date=month_date.replace(day=1); end_date=month_date.replace(day=_calendar.monthrange(month_date.year,month_date.month)[1])
                pct=float(settlement_share_var.get().strip())
                total_boats=int(settlement_total_boats_var.get().strip())
                owner_boats=int(settlement_owner_boats_var.get().strip())
                refresh_settlement_month_summary()
                operating_days=int(settlement_operating_days_var.get().strip())
                data=db.create_kayak_owner_settlement(oid,start_date.isoformat(),end_date.isoformat(),pct,
                    self.user["user_id"],total_boat_count=total_boats,owner_boat_count=owner_boats,
                    operating_days=operating_days)
                settlement_selected[0]=data['settlement_id']; refresh_settlements()
                settlements_tree.selection_set(str(data['settlement_id'])); settlements_tree.focus(str(data['settlement_id'])); select_settlement()
                context_var.set(f"الإيرادات {data['total_kayak_revenue']:,.2f} - المردودات {data['refunds_amount']:,.2f} - أجور الكباتن {data['captain_wages_amount']:,.2f} - التكاليف المباشرة {float(data.get('direct_operating_costs_amount') or 0):,.2f} - صافي الإيراد {data['net_revenue']:,.2f} - المراكب {total_boats} - مراكب المستفيد {owner_boats} - أيام التشغيل {operating_days} - قيمة يوم المركب {data['boat_day_rate']:,.2f} - النسبة {data['share_percent']:g}% - المستحق {data['due_amount']:,.2f} جنيه")
                messagebox.showinfo("تم الاحتساب","تم إنشاء / تحديث مسودة التسوية. لم يتم ترحيل أي قيد حتى اعتمادها.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر احتساب التسوية",str(exc),parent=win)

        def approve_settlement():
            if not settlement_selected[0]: return messagebox.showwarning("اعتماد التسوية","اختر مسودة من القائمة.",parent=win)
            if not messagebox.askyesno("اعتماد وترحيل","سيُرحّل قيد الاستحقاق إلى دفتر اليومية الموحد. هل تعتمد التسوية؟",parent=win): return
            try:
                result=db.approve_and_pay_kayak_owner_settlement(settlement_selected[0],date.today().isoformat(),self.user["user_id"])
                refresh_settlements(); messagebox.showinfo("تم الاعتماد والصرف النقدي",f"تم ترحيل قيد التسوية رقم {result['journal_id']} وصرف كامل المبلغ {result['paid_amount']:,.2f} جنيه نقدًا من الصندوق 101. المتبقي: صفر.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر الاعتماد",str(exc),parent=win)

        def pay_settlement():
            if not settlement_selected[0]: return messagebox.showwarning("سداد مستحق", "اختر تسوية معتمدة.",parent=win)
            try:
                full=db.kayak_owner_settlement_report(settlement_selected[0])
                if full['status']!="APPROVED": raise ValueError("لا يمكن السداد إلا لتسوية معتمدة.")
                payment_accounts={"الصندوق نقدًا (101)":"101"}
                fields=[("payment_date","تاريخ السداد","text",None,date.today().isoformat()),
                        ("amount","مبلغ السداد (المتبقي: %.2f جنيه)"%full['remaining_amount'],"text",None,f"{full['remaining_amount']:.2f}"),
                        ("payment_account","وسيلة السداد","combo",list(payment_accounts),"الصندوق (101)"),
                        ("notes","ملاحظات","memo",None,"")]
                def save_payment(v):
                    result=db.pay_kayak_owner_settlement({"settlement_id":settlement_selected[0],
                        "payment_date":parse_user_date(v["payment_date"],"تاريخ السداد").isoformat(),
                        "amount":float(v["amount"]),"payment_account_code":payment_accounts.get(v["payment_account"]),
                        "notes":v.get("notes")},self.user["user_id"])
                    refresh_settlements(); messagebox.showinfo("تم السداد",f"تم تسجيل السداد. المتبقي {result['remaining_amount']:,.2f} جنيه.",parent=win)
                FormDialog(win,"تسجيل سداد حصة صاحب المركب",fields,lambda v,w:self._handle_dialog(v,w,save_payment),width=820)
            except Exception as exc: messagebox.showerror("تعذر السداد",str(exc),parent=win)

        def delete_draft():
            if not settlement_selected[0]: return messagebox.showwarning("حذف مسودة","اختر مسودة.",parent=win)
            if not self.require_admin_correction(win): return
            if not messagebox.askyesno("تأكيد الحذف","حذف المسودة المحددة؟ لا يمكن حذف تسوية معتمدة.",parent=win): return
            try:
                db.delete_kayak_owner_settlement_draft(settlement_selected[0],self.user["user_id"]); settlement_selected[0]=None; refresh_settlements()
            except Exception as exc: messagebox.showerror("تعذر الحذف",str(exc),parent=win)

        def reverse_settlement():
            if not settlement_selected[0]: return messagebox.showwarning("عكس التسوية","اختر تسوية معتمدة.",parent=win)
            if not self.require_admin_correction(win): return
            reason=simpledialog.askstring("سبب عكس القيد","أدخل سبب عكس قيد الاستحقاق:",parent=win)
            if not reason: return
            try:
                result=db.reverse_kayak_owner_settlement(settlement_selected[0],date.today().isoformat(),reason,self.user["user_id"])
                refresh_settlements(); messagebox.showinfo("تم العكس",f"تم إنشاء قيد عكسي رقم {result['reversal_journal_id']}.",parent=win)
            except Exception as exc: messagebox.showerror("تعذر عكس التسوية",str(exc),parent=win)

        settlement_buttons=ttk.Frame(settlements_tab); settlement_buttons.grid(row=4,column=0,columnspan=4,sticky="ew",pady=5)
        ttk.Button(settlement_buttons,text="فتح نموذج التسوية المختصر",command=self.open_kayak_owner_settlement_form).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="احتساب / تحديث المسودة",command=calculate_settlement).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="اعتماد وترحيل القيد",command=approve_settlement).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="سداد كلي / جزئي",command=pay_settlement).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="حذف المسودة",command=delete_draft).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="عكس قيد التسوية",command=reverse_settlement).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="تقرير المالك / بوردز",command=lambda:self.show_kayak_owner_statement()).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="تحديث التسويات",command=refresh_settlements).pack(side="right",padx=4)
        ttk.Button(settlement_buttons,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(settlements_tree,"التسويات الشهرية لأصحاب المراكب")).pack(side="left",padx=3)
        ttk.Button(settlement_buttons,text="طباعة / PDF",command=lambda:self.print_treeview(settlements_tree,"التسويات الشهرية لأصحاب المراكب")).pack(side="left",padx=3)

        footer=ttk.Frame(win,padding=8); footer.pack(fill="x")
        ttk.Button(footer,text="تحديث جميع البيانات",command=lambda:(refresh_owners(selected_owner_id[0]),refresh_operation_boats(),refresh_operations(),refresh_settlements())).pack(side="right",padx=4)
        ttk.Button(footer,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        refresh_owners()
        load_owner_default_share()
        refresh_settlement_preview()
        refresh_operation_boats(); refresh_operations(); refresh_settlements(); refresh_settlement_month_summary()
        apply_rtl_widget_tree(win)

    def open_kayak_owner_settlement_form(self, settlement_id=None):
        """Compact single-window owner settlement with live calculation and journal posting."""
        if not self.authorize("kayak_revenue", "create"):
            return
        owners = [x for x in db.kayak_owners_list(include_inactive=False) if x.get("owner_type") == "EXTERNAL"]
        if not owners:
            messagebox.showwarning("تسوية مستحقات الكاياك", "أضف شركة أو مستفيدًا خارجيًا أولاً.")
            return
        owner_by_name = {x["owner_name"]: x for x in owners}
        fleet = db.kayak_fleet_boats_list(include_inactive=False)
        total_boats_default = max(1, len(fleet))
        win = OarStandardToplevel(self)
        win.title("تسوية مستحقات شركات وأصحاب مراكب الكاياك")
        win.geometry("760x600")
        win.minsize(700, 540)
        win.grab_set()
        win.configure(bg="#DDF3FA")
        tk.Label(win, text="تسوية مستحقات الكاياك", bg="#0B4778", fg="white",
                 font=("Segoe UI", 15, "bold"), pady=9).pack(fill="x")
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.columnconfigure(3, weight=1)

        owner_var = tk.StringVar(value=owners[0]["owner_name"])
        month_var = tk.StringVar(value=date.today().strftime("%Y-%m"))
        total_boats_var = tk.StringVar(value=str(total_boats_default))
        owner_boats_var = tk.StringVar(value=str(owner_by_name[owner_var.get()].get("boat_count") or 0))
        pct_var = tk.StringVar(value=str(owner_by_name[owner_var.get()].get("default_share_percent") or 17))
        days_var = tk.StringVar(value="0")
        revenue_var = tk.StringVar(value="0.00")
        refunds_var = tk.StringVar(value="0.00")
        wages_var = tk.StringVar(value="0.00")
        direct_costs_var = tk.StringVar(value="0.00")
        net_var = tk.StringVar(value="0.00")
        due_var = tk.StringVar(value="0.00")
        status_var = tk.StringVar(value="تُحمّل بيانات الشهر تلقائيًا عند اختيار الشركة أو الشهر.")
        payment_method_var = tk.StringVar(value="نقدي")
        payment_account_by_method = {"نقدي":"101", "تحويل بنكي – كريدي أجريكول":"102",
                                     "تحويل بنكي – بنك آخر":"103", "فودافون كاش":"104"}
        selected_id = [None]
        editing_status = [None]
        cached_summary = [None]
        counts_edited = [False]

        def month_period_bounds(value):
            import calendar as _calendar
            raw = str(value or "").strip()
            try:
                first = datetime.strptime(raw + "-01", "%Y-%m-%d").date()
            except ValueError:
                raise ValueError("أدخل شهر التسوية بالصيغة YYYY-MM، مثال 2026-11.")
            last = first.replace(day=_calendar.monthrange(first.year, first.month)[1])
            return first.isoformat(), last.isoformat()

        def field(row, col, label, variable, width=24, values=None):
            ttk.Label(body, text=label, anchor="e").grid(row=row, column=col+1, sticky="e", padx=5, pady=5)
            if values is None:
                widget = ttk.Entry(body, textvariable=variable, width=width, justify="right")
            else:
                widget = ttk.Combobox(body, textvariable=variable, values=values, width=width, justify="right", state="readonly")
            widget.grid(row=row, column=col, sticky="ew", padx=5, pady=5)
            return widget

        owner_box = field(0, 2, "الشركة / المستفيد", owner_var, values=list(owner_by_name))
        month_entry = field(0, 0, "شهر التسوية YYYY-MM", month_var, width=14)
        owner_boats_entry = field(1, 2, "المراكب المستخدمة فعليًا للمستفيد", owner_boats_var, width=12)
        total_boats_entry = field(1, 0, "إجمالي المراكب المستخدمة فعليًا", total_boats_var, width=12)
        pct_entry = field(2, 2, "نسبة الاستحقاق %", pct_var, width=12)
        days_entry = field(2, 0, "أيام وجود إيراد كاياك", days_var, width=12)
        # These are editable snapshots in the form. The database still validates
        # them against the actual monthly boat-operation records before posting.
        for widget in (owner_boats_entry,total_boats_entry,days_entry):
            widget.configure(state="normal")
            widget.bind("<KeyRelease>",lambda _e: counts_edited.__setitem__(0,True),add="+")

        summary = ttk.LabelFrame(body, text="صافي إيراد الكاياك وبيانات التشغيل الفعلية للشهر", padding=8)
        summary.grid(row=3, column=0, columnspan=4, sticky="ew", padx=4, pady=8)
        summary_values=(("إجمالي إيراد الكاياك",revenue_var),("المردودات",refunds_var),("أجور الكباتن",wages_var),
                        ("التكاليف المباشرة",direct_costs_var),("صافي الإيراد",net_var))
        for col, (label, var) in enumerate(summary_values):
            cell = ttk.Frame(summary)
            cell.grid(row=0, column=col, sticky="ew", padx=10)
            ttk.Label(cell, text=label).pack(anchor="e")
            ttk.Label(cell, textvariable=var, font=("Segoe UI", 10, "bold"), foreground="#07518C").pack(anchor="e")
            summary.columnconfigure(col, weight=1)
        due_box = tk.Frame(body, bg="#E5F4FC", padx=12, pady=8)
        due_box.grid(row=4, column=0, columnspan=4, sticky="ew", padx=4, pady=6)
        tk.Label(due_box, text="صافي مستحق الشركة بالجنيه", bg="#E5F4FC", fg="#003E68", font=("Segoe UI", 10, "bold")).pack(anchor="e")
        tk.Label(due_box, textvariable=due_var, bg="#E5F4FC", fg="#003E68", font=("Segoe UI", 19, "bold")).pack(anchor="e")
        payment_box = ttk.LabelFrame(body, text="طريقة سداد مستحق المستفيد", padding=7)
        payment_box.grid(row=5, column=0, columnspan=4, sticky="ew", padx=4, pady=5)
        ttk.Label(payment_box,text="وسيلة السداد").pack(side="right",padx=8)
        payment_combo=ttk.Combobox(payment_box,textvariable=payment_method_var,state="readonly",width=34,justify="right",
            values=list(payment_account_by_method))
        payment_combo.pack(side="right",padx=6)
        ttk.Label(payment_box,text="النقدي افتراضيًا؛ اختر البنك أو فودافون عند التحويل.",foreground="#48657A").pack(side="right",padx=8)
        ttk.Label(body, textvariable=status_var, foreground="#07518C", wraplength=700, justify="right").grid(row=6, column=0, columnspan=4, sticky="ew", padx=5, pady=4)

        def owner_selected(_event=None):
            owner = owner_by_name.get(owner_var.get())
            if not owner:
                return
            counts_edited[0] = False
            owner_boats_var.set(str(owner.get("boat_count") or 0))
            pct_var.set(str(owner.get("default_share_percent") or 0))
            refresh_calculation()

        def refresh_calculation(*_):
            try:
                raw_month = month_var.get().strip()
                start, end = month_period_bounds(raw_month)
                summary_data = db.kayak_owner_month_summary(start, end, path=db.DB_PATH)
                owner = owner_by_name.get(owner_var.get())
                if not owner:
                    raise ValueError("اختر الشركة أو المستفيد.")
                owner_id = int(owner["owner_id"])
                owner_boats = [b for b in summary_data["boats"]
                               if int(b["owner_id"]) == owner_id and int(b["operating_days"] or 0) > 0]
                used_boats = [b for b in summary_data["boats"] if int(b["operating_days"] or 0) > 0]
                fleet_boats_used = len(used_boats)
                owner_boats_used = len(owner_boats)
                revenue_days = int(summary_data.get("kayak_operating_days") or 0)
                total_boat_days = int(summary_data.get("total_operating_boat_days") or 0)
                owner_boat_days = sum(int(b["operating_days"] or 0) for b in owner_boats)
                revenue_var.set(f"{summary_data['total_kayak_revenue']:,.2f}")
                refunds_var.set(f"{summary_data['refunds_amount']:,.2f}")
                wages_var.set(f"{summary_data['captain_wages_amount']:,.2f}")
                direct_costs_var.set(f"{summary_data['direct_operating_costs_amount']:,.2f}")
                net_var.set(f"{summary_data['net_revenue']:,.2f}")
                if not counts_edited[0]:
                    total_boats_var.set(str(fleet_boats_used))
                    owner_boats_var.set(str(owner_boats_used))
                    days_var.set(str(revenue_days))
                else:
                    # Preserve operator input for validation and visible correction.
                    if int(total_boats_var.get() or 0) != fleet_boats_used:
                        raise ValueError(f"عدد المراكب الفعلي وفق سجل التشغيل هو {fleet_boats_used}. راجع سجل تشغيل المراكب قبل اعتماد التسوية.")
                    if int(owner_boats_var.get() or 0) != owner_boats_used:
                        raise ValueError(f"عدد مراكب المستفيد الفعلي وفق سجل التشغيل هو {owner_boats_used}. راجع تسجيل تشغيل مراكبه قبل اعتماد التسوية.")
                    if int(days_var.get() or 0) != revenue_days:
                        raise ValueError(f"عدد أيام إيراد الكاياك الفعلي هو {revenue_days}. لا يمكن اعتماد رقم مخالف لسجل الإيرادات.")
                pct = float(pct_var.get())
                if not 0 <= pct <= 100:
                    raise ValueError("نسبة الاستحقاق يجب أن تكون بين صفر و100.")
                if revenue_days <= 0:
                    raise ValueError("لا توجد أيام حققت إيراد كاياك موجبًا في هذا الشهر.")
                if total_boat_days <= 0:
                    raise ValueError("لا توجد سجلات للمراكب المستخدمة في أيام إيراد الكاياك. سجّل المراكب الفعلية أولاً.")
                if owner_boats_used <= 0 or owner_boat_days <= 0:
                    raise ValueError("لا توجد مراكب لهذا المستفيد مسجلة كمستخدمة في أيام إيراد الكاياك.")
                if float(summary_data["net_revenue"]) <= 0:
                    raise ValueError("صافي إيراد الكاياك غير موجب؛ راجع الإيرادات والمردودات والأجور والتكاليف.")
                day_rate = float(summary_data["net_revenue"]) / total_boat_days
                due = round(day_rate * owner_boat_days * pct / 100, 2)
                due_var.set(f"{due:,.2f}")
                cached_summary[0] = summary_data
                status_var.set(
                    f"أيام الإيراد: {revenue_days} | المراكب المستخدمة فعليًا: {fleet_boats_used} | "
                    f"مراكب المستفيد المستخدمة: {owner_boats_used} | أيام تشغيل مراكب الأسطول: {total_boat_days} "
                    f"| أيام تشغيل مراكب المستفيد: {owner_boat_days} | نصيب يوم المركب: {day_rate:,.2f} جنيه."
                )
            except Exception as exc:
                due_var.set("—")
                status_var.set(str(exc))
                cached_summary[0] = None

        for var in (month_var, pct_var):
            var.trace_add("write", refresh_calculation)
        owner_box.bind("<<ComboboxSelected>>", owner_selected)
        def refresh_month_snapshot(_event=None):
            counts_edited[0] = False
            refresh_calculation()
        month_entry.bind("<FocusOut>", refresh_month_snapshot, add="+")


        def selected_saved_settlement():
            return selected_id[0]

        def calculate_and_post():
            if not self.authorize("kayak_revenue", "create"):
                return
            try:
                refresh_calculation()
                if cached_summary[0] is None:
                    raise ValueError(status_var.get())
                owner = owner_by_name[owner_var.get()]
                start, end = month_period_bounds(month_var.get().strip())
                total = int(total_boats_var.get()); owned = int(owner_boats_var.get()); days = int(days_var.get())
                pct = float(pct_var.get())
                if selected_id[0] and editing_status[0] == "APPROVED":
                    if not self.require_admin_correction(win):
                        return
                    reason = simpledialog.askstring("تعديل تسوية مرحّلة", "سبب تعديل التسوية وعكس قيدها القديم:", parent=win)
                    if not reason:
                        return
                    db.reverse_kayak_owner_settlement(selected_id[0], date.today().isoformat(), reason,
                        self.user["user_id"], path=db.DB_PATH)
                    editing_status[0] = "REVERSED"
                data = db.create_kayak_owner_settlement(int(owner["owner_id"]), start, end, pct,
                    self.user["user_id"], path=db.DB_PATH,
                    total_boat_count=total, owner_boat_count=owned, operating_days=days)
                if data["status"] == "DRAFT":
                    payment_account_code = payment_account_by_method.get(payment_method_var.get(), "101")
                    result = db.approve_and_pay_kayak_owner_settlement(int(data["settlement_id"]), date.today().isoformat(),
                        self.user["user_id"], path=db.DB_PATH, payment_account_code=payment_account_code)
                else:
                    result = {"journal_id": data.get("journal_id"), "due_amount": data["due_amount"],
                              "remaining_amount": data.get("remaining_amount",0)}
                selected_id[0] = int(data["settlement_id"])
                editing_status[0] = "APPROVED"
                due_var.set(f"{float(data['due_amount']):,.2f}")
                paid_method = next((label for label,code in payment_account_by_method.items() if code==result.get("payment_account_code","101")), "نقدي")
                status_var.set(f"تم اعتماد التسوية وصرف {result.get('paid_amount',0):,.2f} جنيه بواسطة {paid_method}. رقم قيد الاستحقاق {result['journal_id']} ورقم قيد السداد {result.get('payment_journal_id','—')}.")
                messagebox.showinfo("تم الحفظ والترحيل", status_var.get(), parent=win)
            except Exception as exc:
                messagebox.showerror("تعذر حفظ وترحيل التسوية", str(exc), parent=win)

        def load_existing_for_edit():
            try:
                owner = owner_by_name[owner_var.get()]
                start, end = month_period_bounds(month_var.get().strip())
                rows = db.kayak_owner_settlements_list(owner_id=int(owner["owner_id"]), date_from=start, date_to=end, path=db.DB_PATH)
                if not rows:
                    raise ValueError("لا توجد تسوية لهذا المستفيد في الشهر المحدد.")
                row = rows[0]
                full = db.kayak_owner_settlement_report(int(row["settlement_id"]), path=db.DB_PATH)
                selected_id[0] = int(full["settlement_id"])
                editing_status[0] = full["status"]
                owner_var.set(full["owner_name_snapshot"])
                month_var.set(full["period_start"][:7])
                total_boats_var.set(str(full.get("total_boat_count_snapshot") or total_boats_default))
                owner_boats_var.set(str(full.get("owner_boat_count_snapshot") or owner.get("boat_count") or 0))
                pct_var.set(str(full["share_percent"]))
                days_var.set(str(full.get("operating_days_snapshot") or full.get("owner_operating_boat_days") or 0))
                refresh_calculation()
                status_var.set(f"تم تحميل التسوية رقم {selected_id[0]} للتعديل. اضغط حفظ وترحيل لتسجيل التعديل والقيد الجديد.")
            except Exception as exc:
                messagebox.showerror("تعذر تحميل التسوية", str(exc), parent=win)

        def delete_selected_draft():
            sid = selected_saved_settlement()
            if not sid:
                return messagebox.showwarning("حذف التسوية", "حمّل تسوية سابقة أولاً.", parent=win)
            if not self.require_admin_correction(win):
                return
            try:
                full = db.kayak_owner_settlement_report(sid, path=db.DB_PATH)
                if full["status"] == "APPROVED":
                    raise ValueError("التسوية مرحلة؛ استخدم تعديل التسوية لعكس القيد ثم أعد حفظها، ولا تحذف القيد مباشرة.")
                db.delete_kayak_owner_settlement_draft(sid, self.user["user_id"], path=db.DB_PATH)
                selected_id[0] = None
                status_var.set("تم حذف مسودة التسوية.")
            except Exception as exc:
                messagebox.showerror("تعذر حذف التسوية", str(exc), parent=win)

        def print_settlement():
            sid = selected_saved_settlement()
            if not sid:
                return messagebox.showwarning("طباعة التسوية", "احفظ التسوية أولاً.", parent=win)
            full = db.kayak_owner_settlement_report(sid, path=db.DB_PATH)
            payment_dates = ", ".join(x.get("payment_date", "") for x in full.get("payments", [])) or "—"
            payment_methods = ", ".join(next((label for label,code in payment_account_by_method.items() if code==x.get("payment_account_code")),str(x.get("payment_account_code") or "—")) for x in full.get("payments",[])) or "—"
            lines = [f"تسوية {full['owner_name_snapshot']} - {full['period_start'][:7]}",
                     f"صافي الإيراد: {float(full['net_revenue']):,.2f} جنيه",
                     f"المبلغ المسدد: {float(full.get('paid_amount') or 0):,.2f} جنيه | وسيلة السداد: {payment_methods} | تاريخ السداد: {payment_dates}",
                     f"النسبة: {full['share_percent']:g}%"]
            preview = ttk.Treeview(win, columns=("statement",), show="headings", height=1)
            preview.heading("statement", text="بيان التسوية")
            for line in lines:
                preview.insert("", "end", values=(line,))
            self.preview_treeview(preview, "تسوية مستحقات الكاياك")
            preview.destroy()

        actions = ttk.Frame(win, padding=(10, 2, 10, 10))
        actions.pack(fill="x")
        def new_settlement():
            selected_id[0] = None
            editing_status[0] = None
            owner_var.set(owners[0]["owner_name"])
            month_var.set(date.today().strftime("%Y-%m"))
            payment_method_var.set("نقدي")
            counts_edited[0] = False
            owner_selected()
            status_var.set("نموذج جديد؛ اختر المستفيد والشهر ووسيلة السداد ثم احسب واحفظ.")

        for text, command in (("جديد", new_settlement),
                              ("احسب", refresh_calculation), ("اعتماد وصرف", calculate_and_post),
                              ("تعديل", load_existing_for_edit), ("حذف", delete_selected_draft), ("طباعة", print_settlement)):
            OarActionButton(actions, text=text, command=command, bg="#279ACF" if text in {"احسب", "تعديل"} else ("#16833D" if text == "اعتماد وصرف نقدي" else "#FFFFFF"),
                            fg="white" if text in {"احسب", "اعتماد وصرف نقدي", "تعديل"} else "#111111",
                            font=("Segoe UI", 9, "bold"), padx=10, pady=7).pack(side="right", padx=3)
        OarActionButton(actions, text="إغلاق", command=win.destroy, bg="#FFFFFF", fg="#111111",
                        font=("Segoe UI", 9, "bold"), padx=10, pady=7).pack(side="left", padx=3)
        win.protocol("WM_DELETE_WINDOW", win.destroy)
        refresh_calculation()
        apply_rtl_widget_tree(win)

    def show_kayak_owner_statement(self, initial_owner_name=None, initial_start=None, initial_end=None):
        """Monthly owner/Boards statement with settlement and boat-by-boat details."""
        if not self.authorize("reports","view"):
            return
        win=OarStandardToplevel(self); win.title("تقرير أصحاب مراكب الكاياك - تقرير بوردز"); win.geometry("1180x720"); win.minsize(940,600)
        bar=ttk.Frame(win,padding=10); bar.pack(fill="x")
        owners=db.kayak_owners_list(path=db.DB_PATH,include_inactive=True)
        owner_labels={"كل الملاك":None}
        for row in owners:
            owner_labels[f"{row['owner_id']} - {row['owner_name']}"]=row['owner_id']
        default_label="كل الملاك"
        if initial_owner_name:
            for label,row in ((k,v) for k,v in owner_labels.items()):
                own=next((x for x in owners if x['owner_id']==row),None)
                if own and initial_owner_name.lower() in own['owner_name'].lower(): default_label=label; break
        owner_var=tk.StringVar(value=default_label)
        from_var=tk.StringVar(value=(parse_user_date(initial_start,"تاريخ البداية").isoformat() if initial_start else date.today().replace(day=1).isoformat()))
        to_var=tk.StringVar(value=(parse_user_date(initial_end,"تاريخ النهاية").isoformat() if initial_end else date.today().isoformat()))
        ttk.Label(bar,text="الشركة / المالك").pack(side="right",padx=4)
        combo=ttk.Combobox(bar,textvariable=owner_var,state="readonly",values=list(owner_labels),width=34,justify="right"); combo.pack(side="right",padx=4)
        ttk.Label(bar,text="من تاريخ").pack(side="right",padx=4); ttk.Entry(bar,textvariable=from_var,width=13,justify="center").pack(side="right",padx=3)
        ttk.Label(bar,text="إلى تاريخ").pack(side="right",padx=4); ttk.Entry(bar,textvariable=to_var,width=13,justify="center").pack(side="right",padx=3)
        summary_var=tk.StringVar(value="اختر المالك والفترة ثم اعرض التقرير.")
        ttk.Label(win,textvariable=summary_var,justify="right",anchor="e",wraplength=1100,font=("Segoe UI",10,"bold"),padding=8).pack(fill="x")
        upper=ttk.LabelFrame(win,text="التسويات الشهرية",padding=8); upper.pack(fill="both",expand=True,padx=10,pady=5)
        tree=ttk.Treeview(upper,columns=("period","owner","net","days_all","days_owner","rate","pct","due","paid","remain","status"),show="headings",height=10)
        for col,title,width in (("period","الشهر",85),("owner","المالك",170),("net","صافي التشغيل",110),("days_all","إجمالي أيام التشغيل",105),("days_owner","أيام المالك",90),("rate","نصيب اليوم",100),("pct","النسبة %",70),("due","المستحق",100),("paid","المدفوع",100),("remain","المتبقي",100),("status","الحالة",85)):
            tree.heading(col,text=title); tree.column(col,width=width,anchor="e" if col=="owner" else "center")
        tree.pack(fill="both",expand=True)
        lower=ttk.LabelFrame(win,text="تفصيل حصة المالك حسب المركب",padding=8); lower.pack(fill="both",expand=True,padx=10,pady=5)
        details=ttk.Treeview(lower,columns=("code","name","days","pct","due"),show="headings",height=6)
        for col,title,width in (("code","كود المركب",130),("name","اسم المركب",260),("days","أيام التشغيل",120),("pct","النسبة %",90),("due","حصة المركب",140)):
            details.heading(col,text=title); details.column(col,width=width,anchor="e" if col=="name" else "center")
        details.pack(fill="both",expand=True)
        def refresh():
            try:
                owner_id=owner_labels.get(owner_var.get())
                d1=parse_user_date(from_var.get(),"تاريخ البداية").isoformat(); d2=parse_user_date(to_var.get(),"تاريخ النهاية").isoformat()
                data=db.kayak_owner_period_report(owner_id,d1,d2)
                tree.delete(*tree.get_children()); details.delete(*details.get_children())
                for row in data['settlements']:
                    tree.insert("","end",iid=str(row['settlement_id']),values=(row['period_start'][:7],row['owner_name'],f"{row['net_revenue']:,.2f}",row['total_operating_boat_days'],row['owner_operating_boat_days'],f"{row['boat_day_rate']:,.2f}",f"{row['share_percent']:g}",f"{row['due_amount']:,.2f}",f"{row['paid_amount']:,.2f}",f"{row['remaining_amount']:,.2f}",{"DRAFT":"مسودة","APPROVED":"معتمد","REVERSED":"معكوس"}.get(row['status'],row['status'])))
                # Always show a live period calculation, even before a settlement is saved.
                # This lets the operator change dates and immediately see the kayak revenue,
                # captain wages, net amount and indicative beneficiary share.
                period_summary=db.kayak_owner_month_summary(d1,d2,path=db.DB_PATH)
                live_text=(f"الفترة {d1} إلى {d2} | إيراد الكاياك: {period_summary['total_kayak_revenue']:,.2f} جنيه"
                           f" | أجور الكباتن: {period_summary['captain_wages_amount']:,.2f} جنيه"
                           f" | صافي الكاياك: {period_summary['net_revenue']:,.2f} جنيه"
                           f" | أيام الإيراد: {period_summary['kayak_operating_days']}"
                           f" | عدد المراكب المستخدمة فعليًا: {period_summary.get('fleet_boats_used_count',0)}")
                if owner_id:
                    selected_owner=next((x for x in owners if int(x['owner_id'])==int(owner_id)),None)
                    if selected_owner:
                        owner_boats_used=[b for b in period_summary.get('boats',[]) if int(b.get('owner_id') or 0)==int(owner_id) and int(b.get('operating_days') or 0)>0]
                        owner_boat_days=sum(int(b.get('operating_days') or 0) for b in owner_boats_used)
                        fleet_boat_days=int(period_summary.get('total_operating_boat_days') or 0)
                        if fleet_boat_days>0:
                            live_due=round(max(0,float(period_summary['net_revenue']))*owner_boat_days/fleet_boat_days*float(selected_owner.get('default_share_percent') or 0)/100,2)
                            live_text += f" | مراكب المالك المستخدمة: {len(owner_boats_used)} | أيام تشغيل مراكبه: {owner_boat_days} من {fleet_boat_days} | نسبة {selected_owner.get('default_share_percent') or 0:g}% | المستحق التقديري غير المعتمد: {live_due:,.2f} جنيه"
                        else:
                            live_text += " | لا يمكن تقدير حصة المالك قبل تسجيل أيام تشغيل المراكب"
                summary_var.set(live_text + f" || التسويات المحفوظة: مستحق {data['total_due']:,.2f} | مدفوع {data['total_paid']:,.2f} | متبقي {data['total_remaining']:,.2f} جنيه")
                if data['settlements']:
                    row=data['settlements'][0]; tree.selection_set(str(row['settlement_id'])); tree.focus(str(row['settlement_id']))
                    for d in row['details']:
                        details.insert("","end",values=(d['boat_code_snapshot'],d['boat_name_snapshot'],d['operating_days'],f"{d['share_percent']:g}",f"{d['due_amount']:,.2f}"))
            except Exception as exc: messagebox.showerror("تعذر عرض تقرير المالك",str(exc),parent=win)
        def select_row(_event=None):
            item=tree.focus()
            if not item: return
            details.delete(*details.get_children())
            full=db.kayak_owner_settlement_report(int(item))
            for d in full['details']:
                details.insert("","end",values=(d['boat_code_snapshot'],d['boat_name_snapshot'],d['operating_days'],f"{d['share_percent']:g}",f"{d['due_amount']:,.2f}"))
        tree.bind("<<TreeviewSelect>>",select_row)
        actions=ttk.Frame(bar); actions.pack(side="left",padx=8)
        ttk.Button(actions,text="عرض التقرير",command=refresh).pack(side="left",padx=3)
        ttk.Button(actions,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"تقرير أصحاب مراكب الكاياك")).pack(side="left",padx=3)
        ttk.Button(actions,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"تقرير أصحاب مراكب الكاياك")).pack(side="left",padx=3)
        ttk.Button(actions,text="إغلاق",command=win.destroy).pack(side="left",padx=3)
        refresh(); apply_rtl_widget_tree(win)

    def show_cash_bank_movement_report(self, date_from, date_to):
        """Posted journal movement for cash and bank ledgers; not presented as a formal IAS cash-flow statement."""
        if not self.authorize("reports","view"):
            return
        data=db.cash_flow_statement(date_from,date_to)
        win=OarStandardToplevel(self); win.title("تقرير حركة الصندوق والبنوك - القيود المرحلة"); win.geometry("1000x650")
        summary=ttk.Frame(win,padding=10); summary.pack(fill="x")
        ttk.Label(summary,text=f"الفترة من {date_from} إلى {date_to} | صافي حركة النقدية والبنوك: {data['net_change']:,.2f} جنيه",font=("Segoe UI",12,"bold")).pack(anchor="e")
        ttk.Label(summary,text=data['method_note'],wraplength=950,justify="right",foreground="#8A5A00").pack(anchor="e",pady=4)
        tree=ttk.Treeview(win,columns=("date","id","desc","in","out","class"),show="headings")
        for col,title,width in (("date","التاريخ",110),("id","رقم القيد",80),("desc","البيان",400),("in","داخل",120),("out","خارج",120),("class","التصنيف",110)):
            tree.heading(col,text=title); tree.column(col,width=width,anchor="e" if col=="desc" else "center")
        for row in data['details']:
            tree.insert("","end",values=(row['date'],row['journal_id'],row['description'],f"{row['inflow']:,.2f}",f"{row['outflow']:,.2f}",{"operating":"تشغيلية","investing":"استثمارية","financing":"تمويلية"}.get(row['classification'],row['classification'])))
        tree.pack(fill="both",expand=True,padx=10,pady=8)
        buttons=ttk.Frame(win,padding=8); buttons.pack(fill="x")
        ttk.Button(buttons,text="تصدير Excel",command=lambda:self.export_treeview_xlsx(tree,"حركة الصندوق والبنوك")).pack(side="right",padx=4)
        ttk.Button(buttons,text="طباعة / PDF",command=lambda:self.print_treeview(tree,"حركة الصندوق والبنوك")).pack(side="right",padx=4)
        ttk.Button(buttons,text="إغلاق",command=win.destroy).pack(side="left",padx=4)
        apply_rtl_widget_tree(win)

    def export_all(self):
        if not self.authorize("settings","export"): return
        folder=filedialog.askdirectory(title="اختر مجلد التصدير")
        if not folder:return
        import csv
        with self.conn() as c:
            tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for t in tables:
                rows=c.execute(f'SELECT * FROM "{t}"').fetchall()
                cols=[x[1] for x in c.execute(f'PRAGMA table_info("{t}")')]
                with open(Path(folder)/(t+".csv"),"w",newline="",encoding="utf-8-sig") as f:
                    w=csv.writer(f);w.writerow(cols);w.writerows([tuple(r) for r in rows])
        messagebox.showinfo("تم","تم تصدير جميع الجداول.")

if __name__=="__main__":
    app=AcademyWindow()
    app.mainloop()
