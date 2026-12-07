"""Security adapter for the AcademyOSL desktop database.

This adapter preserves the desktop application's existing business schema while
adding role-based permissions, login sessions and an append-only security audit.
"""
from __future__ import annotations
import hashlib, hmac, secrets, sqlite3, uuid
from datetime import datetime, timezone

ROLES = {
    "ADMIN": "مدير النظام",
    "FINANCE": "مستخدم مالي",
    "REVENUE": "تسجيل الإيرادات",
    "EXPENSES": "المصروفات",
    "CUSTOMERS": "العملاء والاشتراكات",
}
MODULES = ["dashboard", "customers", "subscriptions", "kayak_revenue", "other_revenue", "expenses", "suppliers", "advances", "captains", "wages", "waffarha", "fixed_assets", "journals", "reports", "users", "settings", "backup"]
MODULE_ALIASES = {"staff": "advances", "staff_advances": "advances", "captain_payments": "wages", "journal": "journals"}
ACTIONS = ["view", "create", "edit", "approve", "print", "export"]
RULES = {
 "ADMIN": {m:set(ACTIONS) for m in MODULES},
 "FINANCE": {"dashboard":{"view"},"customers":{"view"},"subscriptions":{"view"},"kayak_revenue":{"view"},"other_revenue":{"view"},"expenses":{"view"},"suppliers":{"view"},"advances":{"view"},"captains":{"view"},"wages":{"view"},"waffarha":{"view","create"},"fixed_assets":{"view"},"journals":{"view","create","edit","approve"},"reports":{"view","print","export"},"backup":{"view","create"},"settings":{"view"}},
 "REVENUE": {"dashboard":{"view"},"customers":{"view"},"subscriptions":{"view","create","edit"},"kayak_revenue":{"view","create","edit"},"other_revenue":{"view","create","edit"},"waffarha":{"view"},"captains":{"view"},"reports":{"view"}},
 "EXPENSES": {"dashboard":{"view"},"expenses":{"view","create","edit"},"suppliers":{"view","create","edit"},"advances":{"view","create","edit"},"captains":{"view"},"wages":{"view","create","edit"},"reports":{"view"}},
 "CUSTOMERS": {"dashboard":{"view"},"customers":{"view","create","edit"},"subscriptions":{"view","create","edit"},"reports":{"view"}},
}
LEGACY = {"ADMIN":"admin", "FINANCE":"operator", "REVENUE":"operator", "EXPENSES":"operator", "CUSTOMERS":"operator"}

# Explicit aliases retained for databases created by older Arabic/English builds.
# Only known role labels/codes are mapped; usernames and display names are never
# used to infer privileges.
LEGACY_ROLE_CODES = {
    "admin": "ADMIN", "administrator": "ADMIN", "مدير النظام": "ADMIN",
    "operator": "REVENUE", "مسؤول الإيرادات": "REVENUE",
    "viewer": "CUSTOMERS", "مسؤول العملاء والاشتراكات": "CUSTOMERS",
    "مدير مالي": "FINANCE", "مستخدم مالي": "FINANCE",
    "مسؤول المصروفات": "EXPENSES",
}
ROLE_CODE_ALIASES = {
    "ADMINISTRATOR": "ADMIN", "SYSTEM_ADMIN": "ADMIN",
    "FINANCIAL_MANAGER": "FINANCE", "FINANCIAL_USER": "FINANCE",
    "REVENUE_OPERATOR": "REVENUE", "EXPENSE_OPERATOR": "EXPENSES",
    "CUSTOMER_OPERATOR": "CUSTOMERS",
}

def resolve_role_code(role_code, legacy_role=""):
    """Resolve only canonical roles and explicit legacy aliases."""
    raw_code = str(role_code or "").strip()
    normalized_code = raw_code.upper()
    if normalized_code in ROLES:
        return normalized_code
    if normalized_code in ROLE_CODE_ALIASES:
        return ROLE_CODE_ALIASES[normalized_code]
    legacy = str(legacy_role or "").strip().casefold()
    return LEGACY_ROLE_CODES.get(legacy, "")

def hash_password(password: str):
    if not isinstance(password,str) or len(password)<12:
        raise ValueError("كلمة المرور يجب ألا تقل عن 12 حرفًا.")
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,310000)
    return salt.hex(),digest.hex()

def verify_password(password: str, salt_hex: str, digest_hex: str):
    try:
        salt=bytes.fromhex(salt_hex)
        actual=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,310000).hex()
        if hmac.compare_digest(actual,digest_hex): return True
        # Accept legacy desktop hashes during the transition; all new hashes use 310,000 rounds.
        legacy=hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,300000).hex()
        return hmac.compare_digest(legacy,digest_hex)
    except (ValueError,TypeError): return False

def initialize(conn: sqlite3.Connection):
    cols={r[1] for r in conn.execute("PRAGMA table_info(users)")}
    if "role_code" not in cols: conn.execute("ALTER TABLE users ADD COLUMN role_code TEXT")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS app_role_permissions(
      role_code TEXT NOT NULL,module_code TEXT NOT NULL,action_code TEXT NOT NULL,
      is_allowed INTEGER NOT NULL CHECK(is_allowed IN (0,1)),
      PRIMARY KEY(role_code,module_code,action_code));
    CREATE TABLE IF NOT EXISTS app_sessions(
      session_id TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(user_id),
      started_at TEXT NOT NULL,ended_at TEXT,is_active INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS security_audit(
      audit_id INTEGER PRIMARY KEY AUTOINCREMENT,event_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      user_id INTEGER,action_code TEXT NOT NULL,object_type TEXT,object_id INTEGER,details TEXT);
    CREATE TRIGGER IF NOT EXISTS trg_security_audit_no_update BEFORE UPDATE ON security_audit
      BEGIN SELECT RAISE(ABORT,'Security audit is append-only'); END;
    CREATE TRIGGER IF NOT EXISTS trg_security_audit_no_delete BEFORE DELETE ON security_audit
      BEGIN SELECT RAISE(ABORT,'Security audit cannot be deleted'); END;
    """)
    # Upgrade legacy users without silently granting administrator privileges.
    # Retire the published beta credential if it exists in an older local database.
    legacy_rows=conn.execute("SELECT user_id,salt,password_hash FROM users WHERE username='admin' COLLATE NOCASE AND is_active=1").fetchall()
    for legacy in legacy_rows:
        old_digest=hashlib.pbkdf2_hmac("sha256",b"ChangeMe!2026",bytes.fromhex(legacy[1]),300000).hex()
        if hmac.compare_digest(old_digest,legacy[2]):
            conn.execute("UPDATE users SET is_active=0 WHERE user_id=?",(legacy[0],))
            conn.execute("INSERT INTO security_audit(user_id,action_code,object_type,object_id,details) VALUES(?,?,?,?,?)",(legacy[0],"RETIRE_DEFAULT_CREDENTIAL","users",legacy[0],"Published beta default credential retired during security upgrade"))
    # Normalize legacy role text case-insensitively. Older Windows databases may
    # contain mixed-case values (for example ADMIN/Admin/admin) and a NULL or
    # blank role_code; such users must retain their intended existing role.
    for legacy_name, canonical_code in LEGACY_ROLE_CODES.items():
        conn.execute(
            """UPDATE users SET role_code=?
               WHERE lower(trim(COALESCE(role,'')))=?
                 AND (role_code IS NULL OR trim(role_code)='')""",
            (canonical_code, legacy_name),
        )
    # Canonicalize role_code aliases first, then canonical codes.
    for alias, canonical_code in ROLE_CODE_ALIASES.items():
        conn.execute(
            "UPDATE users SET role_code=? WHERE upper(trim(COALESCE(role_code,'')))=?",
            (canonical_code, alias),
        )
    for canonical_code in ROLES:
        conn.execute(
            "UPDATE users SET role_code=? WHERE upper(trim(COALESCE(role_code,'')))=?",
            (canonical_code, canonical_code),
        )
    # Some early local databases stored a placeholder role_code while keeping
    # the original explicit role label. Repair only labels in the allow-list.
    for row in conn.execute("SELECT user_id,role_code,role FROM users").fetchall():
        resolved = resolve_role_code(row[1], row[2])
        if resolved and resolved in ROLES and str(row[1] or '').strip().upper() != resolved:
            conn.execute("UPDATE users SET role_code=? WHERE user_id=?", (resolved, row[0]))
    for role in ROLES:
      for module in MODULES:
       for action in ACTIONS:
        allowed=int(action in RULES.get(role,{}).get(module,set()))
        conn.execute("INSERT INTO app_role_permissions VALUES(?,?,?,?) ON CONFLICT(role_code,module_code,action_code) DO UPDATE SET is_allowed=excluded.is_allowed",(role,module,action,allowed))
    conn.commit()

def audit(conn,user_id,action,obj_type=None,obj_id=None,details=""):
    conn.execute("INSERT INTO security_audit(user_id,action_code,object_type,object_id,details) VALUES(?,?,?,?,?)",(user_id,action,obj_type,obj_id,details))

def create_first_admin(conn,username,full_name,password):
    if conn.execute("SELECT COUNT(*) FROM users WHERE is_active=1").fetchone()[0]:
        raise PermissionError("يوجد مستخدم نشط بالفعل؛ لا يمكن إعادة إعداد المدير الأول.")
    if not username.strip() or not full_name.strip(): raise ValueError("اسم المستخدم والاسم الكامل مطلوبان.")
    salt,digest=hash_password(password)
    cur=conn.execute("INSERT INTO users(username,full_name,salt,password_hash,role,role_code,is_active) VALUES(?,?,?,?,?,?,1)",(username.strip(),full_name.strip(),salt,digest,"admin","ADMIN"))
    audit(conn,cur.lastrowid,"CREATE_FIRST_ADMIN","users",cur.lastrowid,"Initial administrator created")
    conn.commit(); return cur.lastrowid

def login(conn,username,password):
    row=conn.execute("SELECT user_id,username,full_name,salt,password_hash,role_code,role,is_active FROM users WHERE username=? COLLATE NOCASE",(username.strip(),)).fetchone()
    if not row or not row[7] or not verify_password(password,row[3],row[4]): return None
    resolved_role = resolve_role_code(row[5], row[6])
    sid=uuid.uuid4().hex
    conn.execute("INSERT INTO app_sessions(session_id,user_id,started_at,is_active) VALUES(?,?,?,1)",(sid,row[0],datetime.now(timezone.utc).isoformat()))
    audit(conn,row[0],"LOGIN","app_sessions",None,"Session created")
    conn.commit()
    return {"user_id":row[0],"username":row[1],"full_name":row[2],"role_code":resolved_role or str(row[5] or ""),"session_id":sid}

def logout(conn,session_id,user_id):
    conn.execute("UPDATE app_sessions SET is_active=0,ended_at=? WHERE session_id=? AND is_active=1",(datetime.now(timezone.utc).isoformat(),session_id))
    audit(conn,user_id,"LOGOUT","app_sessions",None,"Session ended"); conn.commit()

def allowed(conn,user_id,module,action):
    # Resolve legacy route names before checking the permission matrix.
    module = MODULE_ALIASES.get(str(module or "").strip(), str(module or "").strip())
    action = "view" if action == "read" else action
    if module not in MODULES or action not in ACTIONS:
        return False
    user=conn.execute(
        "SELECT role_code,role FROM users WHERE user_id=? AND is_active=1",
        (user_id,),
    ).fetchone()
    if not user:
        return False
    role_code = resolve_role_code(user[0], user[1])
    # The authenticated system administrator has every registered permission.
    if role_code == "ADMIN":
        return True
    if role_code not in ROLES:
        return False
    row=conn.execute("SELECT is_allowed FROM app_role_permissions WHERE role_code=? AND module_code=? AND action_code=?",(role_code,module,action)).fetchone()
    return bool(row and row[0])

def require(conn,user_id,module,action):
    if not allowed(conn,user_id,module,action): raise PermissionError(f"لا توجد صلاحية: {module}.{action}")
