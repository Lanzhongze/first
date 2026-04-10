# -*- coding: utf-8 -*-
"""采购管理系统 Web 应用（Flask + SQLite + Jinja2）"""
from __future__ import annotations

import json
import os
import re
from datetime import date
from functools import wraps
from uuid import uuid4

from flask import (
    Flask,
    Response,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    send_from_directory,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from docx import Document

from database import (
    ensure_supplier_by_name,
    get_db,
    init_db,
    json_dumps,
    json_loads,
    refresh_hanging_statuses,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-me-in-production")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_FILES_DIR = os.path.join(BASE_DIR, "template_files")
GENERATED_FILES_DIR = os.path.join(BASE_DIR, "generated_files")
VUE_DIST_DIR = os.path.join(BASE_DIR, "frontend", "dist")
os.makedirs(TEMPLATE_FILES_DIR, exist_ok=True)
os.makedirs(GENERATED_FILES_DIR, exist_ok=True)

# 带出项目库中的「项目名称」（projects 表无此列，避免与 p.* 列名冲突）
SQL_PROJECT_BY_ID_WITH_LIB_NAME = """
SELECT p.*, pl.project_name AS project_name
FROM projects p
LEFT JOIN project_library pl ON pl.project_code = p.project_code
WHERE p.id = ?
"""


def _ctx_purchase_items(items: list[dict]) -> dict[str, str]:
    """采购品多组：pname[i]/mSpec[i]/unit[i]/sl[i]/jfrq[i]。超出组数返回空字符串。"""
    ctx: dict[str, str] = {}
    n = len(items or [])
    max_idx = max(n, 2)  # 至少支持到 [2]
    for i in range(max_idx):
        idx1 = i + 1
        it = items[i] if i < n else {}
        name = (it.get("purchase_item_name") or "").strip()
        ms = (it.get("model_spec") or "").strip()
        unit = (it.get("unit") or "").strip()
        qty = it.get("quantity")
        dd = (it.get("delivery_date") or "").strip()

        ctx[f"pname[{idx1}]"] = name if name is not None else ""
        ctx[f"mSpec[{idx1}]"] = ms if ms is not None else ""
        ctx[f"unit[{idx1}]"] = unit if unit is not None else ""
        ctx[f"sl[{idx1}]"] = "" if qty is None else str(qty)
        ctx[f"jfrq[{idx1}]"] = dd if dd is not None else ""

    return ctx


RISK_OPTIONS = ("进度风险", "技术风险", "质量风险", "成本风险")


def parse_risk_selected(raw) -> list[str]:
    """兼容：risk_text 可能是 JSON 数组或旧字符串。"""
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip() in RISK_OPTIONS]
    s = str(raw).strip()
    if not s:
        return []
    j = json_loads(s, None)
    if isinstance(j, list):
        return [str(x).strip() for x in j if str(x).strip() in RISK_OPTIONS]
    # 旧格式：单个或用分隔符拼接
    parts = [p.strip() for p in s.replace("，", ",").replace("、", ",").split(",")]
    out = [p for p in parts if p in RISK_OPTIONS]
    if out:
        return out
    return [s] if s in RISK_OPTIONS else []


def risk_marks_text(selected: list[str]) -> str:
    """占位符 {riskText}：进度风险□技术风险□质量风险□成本风险□（选中为☑）。"""
    sel = set(selected or [])
    return "".join([f"{lab}{'☑' if lab in sel else '□'}" for lab in RISK_OPTIONS])


QC_QUALITY_LEVELS = ("关键", "重要", "一般")
QC_CONTROL_MODES = ("H", "W", "R")

# 挂网管理「文件」区块：各类型详情页（占位，后续补充字段）
PROJECT_FILE_KIND_META: dict[str, dict[str, str]] = {
    "tech": {"title": "技术协议", "save_label": "保存技术协议"},
    "warranty": {"title": "质保协议", "save_label": "保存质保协议"},
    "safety": {"title": "安全协议", "save_label": "保存安全协议"},
    "security": {"title": "保密协议", "save_label": "保存保密协议"},
    "criteria": {"title": "验收准则", "save_label": "保存验收准则"},
}


def default_qc_row() -> dict:
    return {
        "drawing_no": "",
        "part_name": "",
        "quantity": "",
        "quality_level": "一般",
        "control_content": "",
        "control_mode": "R",
    }


QC_WITNESS_MAX_ROWS = 200  # 质量控制点 / 生产过程见证行数上限（防异常提交）


def _purchase_items_list_from_project(proj: dict) -> list[dict]:
    """多采购品 JSON 与旧单组字段兼容（与详情页一致）。"""
    purchase_items_list = json_loads(proj.get("purchase_items"), None) or []
    if not purchase_items_list:
        purchase_items_list = [
            {
                "purchase_item_name": proj.get("purchase_item_name") or "",
                "model_spec": proj.get("model_spec") or "",
                "unit": proj.get("unit") or "",
                "quantity": proj.get("quantity"),
                "delivery_date": proj.get("delivery_date") or "",
            }
        ]
    return purchase_items_list


def _qc_points_list_from_project(proj: dict) -> list[dict]:
    qc_points_list = json_loads(proj.get("quality_control_points"), None) or []
    if not qc_points_list:
        qc_points_list = [default_qc_row()]
    else:
        qc_points_list = [dict(x) for x in qc_points_list[:QC_WITNESS_MAX_ROWS]]
        for row in qc_points_list:
            if row.get("quality_level") not in QC_QUALITY_LEVELS:
                row["quality_level"] = "一般"
            cm = str(row.get("control_mode") or "R").strip().upper()
            row["control_mode"] = cm if cm in QC_CONTROL_MODES else "R"
    return qc_points_list


def collect_qc_points_from_form(f) -> list[dict]:
    """质量控制点明细表（与生产过程见证行逐行对应）。"""
    drawings = f.getlist("qc_drawing_no")
    part_names = f.getlist("qc_part_name")
    qtys = f.getlist("qc_quantity")
    qls = f.getlist("qc_quality_level")
    ctrls = f.getlist("qc_control_content")
    modes = f.getlist("qc_control_mode")
    n = max(
        len(drawings),
        len(part_names),
        len(qtys),
        len(qls),
        len(ctrls),
        len(modes),
        1,
    )
    n = min(n, QC_WITNESS_MAX_ROWS)
    rows: list[dict] = []
    for i in range(n):
        ql = (qls[i] if i < len(qls) else "") or "一般"
        ql = str(ql).strip() if ql is not None else "一般"
        if ql not in QC_QUALITY_LEVELS:
            ql = "一般"
        mode = (modes[i] if i < len(modes) else "") or "R"
        mode = str(mode).strip().upper()
        if mode not in QC_CONTROL_MODES:
            mode = "R"
        rows.append(
            {
                "drawing_no": (drawings[i] if i < len(drawings) else "") or "",
                "part_name": (part_names[i] if i < len(part_names) else "") or "",
                "quantity": (qtys[i] if i < len(qtys) else "") or "",
                "quality_level": ql,
                "control_content": (ctrls[i] if i < len(ctrls) else "") or "",
                "control_mode": mode,
            }
        )
    return rows if rows else [default_qc_row()]


def sync_witness_points_from_qc(proj: dict, qc_list: list[dict]) -> list[dict]:
    """保存质保协议时：将控制内容、控制方式写入对应见证点的名称与类型（保留其余见证字段）。"""
    raw = json_loads(proj.get("witness_points"), None) or []
    qc_list = qc_list[:QC_WITNESS_MAX_ROWS]
    n = max(len(qc_list), len(raw), 1)
    n = min(n, QC_WITNESS_MAX_ROWS)
    out: list[dict] = []
    for i in range(n):
        base = dict(raw[i]) if i < len(raw) and isinstance(raw[i], dict) else {}
        if i < len(qc_list):
            qc = qc_list[i]
            base["name"] = (qc.get("control_content") or "").strip()
            cm = (qc.get("control_mode") or "R").strip().upper()
            base["category"] = cm if cm in QC_CONTROL_MODES else "R"
        out.append(base)
    return out


def merge_witness_display_with_qc(raw: list, qc: list) -> list[dict]:
    """详情展示：名称优先已保存值，否则用控制内容；类型优先已保存，否则用控制方式。"""
    n = max(1, len(raw or []), len(qc or []))
    n = min(n, QC_WITNESS_MAX_ROWS)
    out: list[dict] = []
    for i in range(n):
        w = dict(raw[i]) if i < len(raw) and isinstance(raw[i], dict) else {}
        q = qc[i] if i < len(qc) else {}
        name = (w.get("name") or "").strip() or (q.get("control_content") or "").strip()
        cat = (w.get("category") or "").strip() or (q.get("control_mode") or "R")
        cat = str(cat).strip().upper()
        if cat not in QC_CONTROL_MODES:
            cat = "R"
        out.append({**w, "name": name, "category": cat})
    return out


def ecom_paren_inner(ecom_supplier_name: str | None) -> str:
    """网超供方文案中「（）」内主体，如 中国船舶采购电子商务平台电子商城（深圳齐心集团股份有限公司）。"""
    s = (ecom_supplier_name or "").strip()
    if not s:
        return ""
    m = re.search(r"（([^）]*)）", s)
    if m:
        return m.group(1).strip()
    m = re.search(r"\(([^)]*)\)", s)
    if m:
        return m.group(1).strip()
    return ""


def get_purchase_apply_defaults(raw: dict | None = None) -> dict:
    d = {
        "fixed_asset": "0",
        "plan_table_no": "",
        "procure_mode": "询价",
        "single_source": "0",
        "publish_channel": "中国船舶采购电子商务平台",
        "build_impl_plan": "0",
        "third_party_agent": "0",
        "classified_procure": "0",
        "risk_text": "",
        "mitigation_text": "",
        "pack_req": "合同",
        "accept_req": "合同",
    }
    if raw:
        for k in d.keys():
            if k in raw and raw[k] is not None:
                d[k] = str(raw[k])
    return d


def wants_ajax() -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def ajax_jsonify(ok: bool, message: str, status: int = 200, **extra):
    payload = {"ok": ok, "message": message}
    payload.update(extra)
    return jsonify(payload), status


def skip_login() -> bool:
    """开发阶段默认跳过登录；生产环境请设置环境变量 SKIP_LOGIN=false"""
    return os.environ.get("SKIP_LOGIN", "true").lower() in ("1", "true", "yes")


@app.context_processor
def inject_roles():
    uid = session.get("user_id")
    if not uid:
        return {"user_roles": [], "dev_skip_login": skip_login()}
    return {"user_roles": list(get_roles(uid)), "dev_skip_login": skip_login()}


@app.before_request
def _dev_auto_login():
    if not skip_login() or session.get("user_id"):
        return
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, username FROM users WHERE username = ?", ("admin",))
    row = cur.fetchone()
    conn.close()
    if row:
        session["user_id"] = row[0]
        session["username"] = row[1]


@app.before_request
def _before():
    refresh_hanging_statuses()


def get_roles(uid: int) -> set:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT role FROM user_roles WHERE user_id = ?", (uid,))
    roles = {r[0] for r in cur.fetchall()}
    conn.close()
    return roles


def get_scoped_codes(uid: int) -> set:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT project_code FROM user_project_scopes WHERE user_id = ?", (uid,))
    codes = {r[0] for r in cur.fetchall()}
    conn.close()
    return codes


def get_project_library_codes() -> list[str]:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT project_code FROM project_library ORDER BY project_code")
    codes = [r[0] for r in cur.fetchall()]
    conn.close()
    return codes


def get_project_library_items() -> list[dict]:
    """用于详情页/新建页联想：同时返回代号与名称。"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT project_code, project_name FROM project_library ORDER BY project_code"
    )
    items = [dict(r) for r in cur.fetchall()]
    conn.close()
    return items


def user_can_view_project(uid: int, roles: set, proj: dict) -> bool:
    if "admin" in roles:
        return True
    if proj.get("purchaser_user_id") == uid:
        return True
    if "project_lead" in roles and proj.get("project_code") in get_scoped_codes(uid):
        return True
    return False


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        g.user_id = session["user_id"]
        g.username = session.get("username", "")
        g.roles = get_roles(g.user_id)
        return f(*args, **kwargs)

    return decorated


def admin_required(f):
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if "admin" not in g.roles:
            flash("需要管理员权限", "error")
            return redirect(url_for("index"))
        return f(*args, **kwargs)

    return decorated


def api_login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            return ajax_jsonify(False, "未登录", 401)
        g.user_id = session["user_id"]
        g.username = session.get("username", "")
        g.roles = get_roles(g.user_id)
        return f(*args, **kwargs)

    return decorated


@app.route("/login", methods=["GET", "POST"])
def login():
    if skip_login():
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id, password_hash FROM users WHERE username = ?", (username,))
        row = cur.fetchone()
        conn.close()
        if row and check_password_hash(row[1], password):
            session["user_id"] = row[0]
            session["username"] = username
            next_url = request.args.get("next") or url_for("index")
            return redirect(next_url)
        flash("用户名或密码错误", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def _vue_project_from_row(conn, proj: dict) -> dict:
    pid = proj["id"]
    cur = conn.cursor()
    purchase_items_list = _purchase_items_list_from_project(proj)
    qc_points_list = _qc_points_list_from_project(proj)
    witness_raw = json_loads(proj.get("witness_points"), []) or []
    witness_points = merge_witness_display_with_qc(witness_raw, qc_points_list)
    ecom_unit_prices = json_loads(proj.get("ecom_unit_prices"), None) or []
    quote_mode = (proj.get("quote_mode") or "询价").strip() or "询价"
    if quote_mode not in ("网超", "询价", "暂定价", "招标"):
        quote_mode = "询价"

    cur.execute(
        """
        SELECT q.quote, q.contact, q.phone, q.qualified_no, s.name
        FROM tender_quotes q
        JOIN suppliers s ON s.id = q.supplier_id
        WHERE q.project_id = ?
        ORDER BY q.sort_order, q.id
        """,
        (pid,),
    )
    quote_rows = [dict(r) for r in cur.fetchall()]
    quotes = [
        {
            "supplier_name": r.get("name") or "",
            "qualified_no": r.get("qualified_no") or "",
            "price_wan": r.get("quote"),
            "contact": r.get("contact") or "",
            "phone": r.get("phone") or "",
        }
        for r in quote_rows
    ]
    if not quotes:
        quotes = [
            {"supplier_name": "", "qualified_no": "", "price_wan": None, "contact": "", "phone": ""},
            {"supplier_name": "", "qualified_no": "", "price_wan": None, "contact": "", "phone": ""},
            {"supplier_name": "", "qualified_no": "", "price_wan": None, "contact": "", "phone": ""},
        ]

    cur.execute(
        "SELECT node_label, ratio, amount FROM payment_nodes WHERE project_id = ? ORDER BY sort_order, id",
        (pid,),
    )
    payment_nodes = [dict(r) for r in cur.fetchall()]
    if not payment_nodes:
        payment_nodes = [{"node_label": "预付款", "ratio": 30.0, "amount": None}]

    rec_name = ""
    final_name = ""
    if proj.get("recommended_supplier_id"):
        cur.execute("SELECT name FROM suppliers WHERE id = ?", (proj["recommended_supplier_id"],))
        rr = cur.fetchone()
        rec_name = (rr[0] if rr else "") or ""
    if proj.get("final_supplier_id"):
        cur.execute("SELECT name FROM suppliers WHERE id = ?", (proj["final_supplier_id"],))
        rr = cur.fetchone()
        final_name = (rr[0] if rr else "") or ""

    return {
        "id": str(pid),
        "created_at": proj.get("created_at") or date.today().isoformat(),
        "status": proj.get("status") or "挂网中",
        "project_code": proj.get("project_code") or "",
        "project_name": proj.get("project_name") or proj.get("project_code") or "",
        "purchaser_user": "",
        "purchase_items": [
            {
                "name": it.get("purchase_item_name") or "",
                "modelSpec": it.get("model_spec") or "",
                "unit": it.get("unit") or "",
                "quantity": it.get("quantity"),
                "deliveryText": it.get("delivery_date") or "",
            }
            for it in purchase_items_list
        ],
        "tender": {
            "plan_table_no": proj.get("plan_table_no") or "",
            "plan_amount_wan": proj.get("plan_amount_wan"),
            "tender_no": proj.get("tender_no") or "",
            "tender_end_date": proj.get("tender_end_date") or "",
            "category": proj.get("category") or "外购",
            "exec_mode": proj.get("exec_mode") or "合同",
            "risks": parse_risk_selected(proj.get("risk_text")),
            "mitigation": proj.get("mitigation_text") or "提前采购",
            "accept_methods": {
                "source": bool(proj.get("flag_pre_site")),
                "arrival": bool(proj.get("flag_arrival")),
                "inhouse": bool(proj.get("flag_inbound")),
                "install": bool(proj.get("flag_install")),
                "warranty": bool(proj.get("flag_warranty")),
            },
            "files": {
                "tech": bool(proj.get("tech_agreement")),
                "warranty": bool(proj.get("warranty_agreement")),
                "safety": bool(proj.get("safety_agreement")),
                "security": bool(proj.get("security_agreement")),
                "criteria": bool(proj.get("criteria_agreement")),
            },
            "purchase_method": quote_mode,
            "quotes": quotes,
            "recommended_supplier_name": rec_name,
            "final_supplier_name": final_name,
            "ecom": {
                "supplier_text": proj.get("ecom_supplier_name") or "中国船舶采购电子商务平台电子商城（）",
                "rows": [{"unitPrice": ecom_unit_prices[i] if i < len(ecom_unit_prices) else None} for i in range(len(purchase_items_list))],
            },
        },
        "contract": {
            "contract_amount": proj.get("contract_amount"),
            "approved_amount": proj.get("assessed_price"),
            "sign_date": proj.get("contract_sign_date") or "",
            "payment_mode": proj.get("payment_method") or "按比例支付",
            "payment_nodes": [
                {
                    "label": x.get("node_label") or "",
                    "ratio": x.get("ratio"),
                    "amount": x.get("amount"),
                }
                for x in payment_nodes
            ],
        },
        "acceptance": {
            "source": json_loads(proj.get("accept_source"), {}) or {"done": False, "date": "", "place": "", "no": ""},
            "arrival": json_loads(proj.get("accept_arrival"), {}) or {"done": False, "date": ""},
            "inhouse": json_loads(proj.get("accept_inbound"), {}) or {"done": False, "date": "", "place": "", "record": "", "files": "", "conclusion": "", "no": ""},
            "install": json_loads(proj.get("accept_install"), {}) or {"done": False, "date": "", "place": "", "dept": "", "device_status": "", "basis": "", "record": "", "conclusion": "", "no": ""},
            "warranty": json_loads(proj.get("accept_warranty"), {}) or {"done": False, "dept": "", "no": ""},
        },
        "witness": witness_points if witness_points else [{"name": "", "time": "", "place": "", "type": "R", "status_desc": "", "result": "", "record": "", "issue": ""}],
        "payment": {"nodes": [], "bank_name": proj.get("pay_bank") or "", "bank_account": proj.get("pay_account") or "", "bank_no": proj.get("pay_cnaps") or ""},
        "warranty_file": {
            "start_node": proj.get("warranty_start_node") or "入所验收",
            "years": proj.get("warranty_years") if proj.get("warranty_years") is not None else 1,
            "points": [
                {
                    "part_no": q.get("drawing_no") or "",
                    "part_name": q.get("part_name") or "",
                    "qty": q.get("quantity") if q.get("quantity") not in (None, "") else 1,
                    "feature": q.get("quality_level") or "一般",
                    "content": q.get("control_content") or "",
                    "method": q.get("control_mode") or "R",
                }
                for q in qc_points_list
            ],
        },
    }


def _vue_upsert_project(conn, pid: int, data: dict):
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        raise ValueError("项目不存在")
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        raise PermissionError("无权操作")

    purchase_items = data.get("purchase_items") or []
    if not isinstance(purchase_items, list):
        purchase_items = []
    first_item = purchase_items[0] if purchase_items else {}
    tender = data.get("tender") or {}
    contract = data.get("contract") or {}
    acceptance = data.get("acceptance") or {}
    warranty_file = data.get("warranty_file") or {}

    method = (tender.get("purchase_method") or "询价").strip() or "询价"
    if method not in ("网超", "询价", "暂定价", "招标"):
        method = "询价"
    risks = tender.get("risks") or []
    if not isinstance(risks, list):
        risks = []
    risk_selected = [str(x).strip() for x in risks if str(x).strip() in RISK_OPTIONS]

    purchase_items_db = []
    for it in purchase_items:
        if not isinstance(it, dict):
            continue
        purchase_items_db.append(
            {
                "purchase_item_name": (it.get("name") or "").strip(),
                "model_spec": (it.get("modelSpec") or "").strip(),
                "unit": (it.get("unit") or "").strip(),
                "quantity": it.get("quantity"),
                "delivery_date": (it.get("deliveryText") or "").strip(),
            }
        )
    if not purchase_items_db:
        purchase_items_db = [
            {
                "purchase_item_name": "",
                "model_spec": "",
                "unit": "",
                "quantity": None,
                "delivery_date": "",
            }
        ]

    accept_methods = tender.get("accept_methods") or {}
    files = tender.get("files") or {}
    ecom = tender.get("ecom") or {}
    ecom_rows = ecom.get("rows") or []
    ecom_unit_prices = []
    for x in ecom_rows:
        if isinstance(x, dict):
            ecom_unit_prices.append(x.get("unitPrice"))

    qc_points = []
    for x in (warranty_file.get("points") or []):
        if not isinstance(x, dict):
            continue
        ql = (x.get("feature") or "一般").strip()
        cm = (x.get("method") or "R").strip().upper()
        qc_points.append(
            {
                "drawing_no": x.get("part_no") or "",
                "part_name": x.get("part_name") or "",
                "quantity": x.get("qty") if x.get("qty") not in (None, "") else "",
                "quality_level": ql if ql in QC_QUALITY_LEVELS else "一般",
                "control_content": x.get("content") or "",
                "control_mode": cm if cm in QC_CONTROL_MODES else "R",
            }
        )
    if not qc_points:
        qc_points = [default_qc_row()]

    witness_points = []
    for x in (data.get("witness") or []):
        if not isinstance(x, dict):
            continue
        witness_points.append(
            {
                "name": x.get("name") or "",
                "time": x.get("time") or "",
                "place": x.get("place") or "",
                "category": (x.get("type") or x.get("category") or "R"),
                "status_desc": x.get("status_desc") or "",
                "result": x.get("result") or "",
                "record": x.get("record") or "",
                "issue": x.get("issue") or "",
            }
        )

    rec_name = (tender.get("recommended_supplier_name") or "").strip()
    final_name = (tender.get("final_supplier_name") or "").strip()
    rec_id = ensure_supplier_by_name(rec_name) if rec_name else None
    final_id = ensure_supplier_by_name(final_name) if final_name else None

    cur.execute(
        """UPDATE projects SET
            project_code=?, purchase_item_name=?, model_spec=?, unit=?, quantity=?, delivery_date=?,
            purchase_items=?, quote_mode=?, ecom_supplier_name=?, ecom_unit_prices=?,
            category=?, exec_mode=?, tech_agreement=?, warranty_agreement=?, safety_agreement=?, security_agreement=?, criteria_agreement=?,
            plan_table_no=?, plan_amount_wan=?, flag_pre_site=?, flag_arrival=?, flag_inbound=?, flag_install=?, flag_warranty=?,
            tender_no=?, tender_end_date=?, risk_text=?, mitigation_text=?,
            recommended_supplier_id=?, final_supplier_id=?, status=?,
            contract_amount=?, assessed_price=?, contract_sign_date=?, payment_method=?,
            accept_source=?, accept_arrival=?, accept_inbound=?, accept_install=?, accept_warranty=?,
            witness_points=?, quality_control_points=?,
            warranty_start_node=?, warranty_years=?,
            pay_bank=?, pay_account=?, pay_cnaps=?
        WHERE id = ?""",
        (
            data.get("project_code") or proj.get("project_code") or "",
            first_item.get("name") or "",
            first_item.get("modelSpec") or "",
            first_item.get("unit") or "",
            first_item.get("quantity"),
            first_item.get("deliveryText") or "",
            json_dumps(purchase_items_db),
            method,
            (ecom.get("supplier_text") or "").strip(),
            json_dumps(ecom_unit_prices),
            tender.get("category") or "外购",
            tender.get("exec_mode") or "合同",
            1 if files.get("tech") else 0,
            1 if files.get("warranty") else 0,
            1 if files.get("safety") else 0,
            1 if files.get("security") else 0,
            1 if files.get("criteria") else 0,
            tender.get("plan_table_no") or "",
            tender.get("plan_amount_wan"),
            1 if accept_methods.get("source") else 0,
            1 if accept_methods.get("arrival") else 0,
            1 if accept_methods.get("inhouse") else 0,
            1 if accept_methods.get("install") else 0,
            1 if accept_methods.get("warranty") else 0,
            tender.get("tender_no") or "",
            tender.get("tender_end_date") or "",
            json_dumps(risk_selected),
            tender.get("mitigation") or "提前采购",
            rec_id,
            final_id,
            data.get("status") or proj.get("status") or "挂网中",
            contract.get("contract_amount"),
            contract.get("approved_amount"),
            contract.get("sign_date") or "",
            contract.get("payment_mode") or "按比例支付",
            json_dumps(acceptance.get("source") or {}),
            json_dumps(acceptance.get("arrival") or {}),
            json_dumps(acceptance.get("inhouse") or {}),
            json_dumps(acceptance.get("install") or {}),
            json_dumps(acceptance.get("warranty") or {}),
            json_dumps(witness_points),
            json_dumps(qc_points),
            warranty_file.get("start_node") or "入所验收",
            warranty_file.get("years") if warranty_file.get("years") not in (None, "") else 1,
            (data.get("payment") or {}).get("bank_name") or proj.get("pay_bank"),
            (data.get("payment") or {}).get("bank_account") or proj.get("pay_account"),
            (data.get("payment") or {}).get("bank_no") or proj.get("pay_cnaps"),
            pid,
        ),
    )

    cur.execute("DELETE FROM payment_nodes WHERE project_id = ?", (pid,))
    rows = contract.get("payment_nodes") or []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            continue
        label = (r.get("label") or "").strip()
        if not label and r.get("ratio") in (None, "") and r.get("amount") in (None, ""):
            continue
        cur.execute(
            "INSERT INTO payment_nodes (project_id, sort_order, node_label, ratio, amount) VALUES (?,?,?,?,?)",
            (pid, i, label, r.get("ratio"), r.get("amount")),
        )

    cur.execute("DELETE FROM tender_quotes WHERE project_id = ?", (pid,))
    quote_rows = tender.get("quotes") or []
    for i, q in enumerate(quote_rows):
        if not isinstance(q, dict):
            continue
        sname = (q.get("supplier_name") or "").strip()
        quote = q.get("price_wan")
        if not sname and quote in (None, ""):
            continue
        sid = ensure_supplier_by_name(sname) if sname else None
        if sid is None:
            continue
        cur.execute(
            """
            INSERT INTO tender_quotes (project_id, supplier_id, quote, contact, phone, qualified_no, sort_order)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                pid,
                sid,
                quote,
                (q.get("contact") or "").strip(),
                (q.get("phone") or "").strip(),
                (q.get("qualified_no") or "").strip(),
                i,
            ),
        )


@app.route("/vue")
def vue_index():
    return redirect("/vue/")


@app.route("/vue/")
def vue_index_slash():
    idx = os.path.join(VUE_DIST_DIR, "index.html")
    if not os.path.exists(idx):
        return "Vue 前端未构建，请先在 frontend 目录执行 npm run build", 404
    return send_from_directory(VUE_DIST_DIR, "index.html")


@app.route("/vue/<path:subpath>")
def vue_assets(subpath: str):
    idx = os.path.join(VUE_DIST_DIR, "index.html")
    target = os.path.join(VUE_DIST_DIR, subpath)
    if os.path.exists(target) and os.path.isfile(target):
        return send_from_directory(VUE_DIST_DIR, subpath)
    if os.path.exists(idx):
        return send_from_directory(VUE_DIST_DIR, "index.html")
    return "Vue 前端未构建，请先在 frontend 目录执行 npm run build", 404


def fetch_projects_for_user(
    uid: int,
    roles: set,
    search: str | None,
    sort: str,
    order: str,
    project_code: str | None = None,
    status: str | None = None,
):
    conn = get_db()
    cur = conn.cursor()
    where = []
    params: list = []

    if "admin" not in roles:
        parts = []
        if "purchaser" in roles:
            parts.append("purchaser_user_id = ?")
            params.append(uid)
        if "project_lead" in roles:
            codes = get_scoped_codes(uid)
            if codes:
                placeholders = ",".join("?" * len(codes))
                parts.append(f"project_code IN ({placeholders})")
                params.extend(codes)
        if not parts:
            cur.close()
            conn.close()
            return []
        where.append("(" + " OR ".join(parts) + ")")

    if search:
        where.append("purchase_item_name LIKE ?")
        params.append(f"%{search}%")
    if project_code:
        where.append("project_code = ?")
        params.append(project_code)
    if status:
        where.append("status = ?")
        params.append(status)

    sql = "SELECT * FROM projects"
    if where:
        sql += " WHERE " + " AND ".join(where)

    order_col = "created_at"
    if sort == "contract_date":
        order_col = "contract_sign_date"
    elif sort == "seq":
        order_col = "created_at"
    ord_sql = "ASC" if order == "asc" else "DESC"
    sql += f" ORDER BY {order_col} {ord_sql}, id ASC"

    cur.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def fetch_projects_for_user_paged(
    uid: int,
    roles: set,
    search: str | None,
    sort: str,
    order: str,
    project_code: str | None = None,
    status: str | None = None,
    limit: int = 10,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """首页列表分页：返回 (rows, total_count)。"""
    conn = get_db()
    cur = conn.cursor()
    where = []
    params: list = []

    if "admin" not in roles:
        parts = []
        if "purchaser" in roles:
            parts.append("purchaser_user_id = ?")
            params.append(uid)
        if "project_lead" in roles:
            codes = get_scoped_codes(uid)
            if codes:
                placeholders = ",".join("?" * len(codes))
                parts.append(f"project_code IN ({placeholders})")
                params.extend(codes)
        if not parts:
            cur.close()
            conn.close()
            return ([], 0)
        where.append("(" + " OR ".join(parts) + ")")

    if search:
        where.append("purchase_item_name LIKE ?")
        params.append(f"%{search}%")
    if project_code:
        where.append("project_code = ?")
        params.append(project_code)
    if status:
        where.append("status = ?")
        params.append(status)

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    # total
    cur.execute("SELECT COUNT(1) FROM projects" + where_sql, params)
    total = int(cur.fetchone()[0] or 0)

    order_col = "created_at"
    if sort == "contract_date":
        order_col = "contract_sign_date"
    elif sort == "seq":
        order_col = "created_at"
    ord_sql = "ASC" if order == "asc" else "DESC"

    cur.execute(
        f"SELECT * FROM projects{where_sql} ORDER BY {order_col} {ord_sql}, id ASC LIMIT ? OFFSET ?",
        (*params, int(limit), int(offset)),
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return (rows, total)


@app.route("/")
@login_required
def index():
    search = request.args.get("q", "").strip()
    project_code = request.args.get("project_code", "").strip()
    status = request.args.get("status", "").strip()
    sort = request.args.get("sort", "seq")
    order = request.args.get("order", "asc")
    try:
        page = int(request.args.get("page", "1") or 1)
    except Exception:
        page = 1
    page = max(1, page)
    per_page = 10
    offset = (page - 1) * per_page

    projects, total = fetch_projects_for_user_paged(
        g.user_id,
        g.roles,
        search or None,
        sort,
        order,
        project_code or None,
        status or None,
        limit=per_page,
        offset=offset,
    )
    total_pages = max(1, (total + per_page - 1) // per_page)
    if page > total_pages:
        page = total_pages
    # 补充展示：最终供方名称
    conn = get_db()
    cur = conn.cursor()
    for p in projects:
        p["final_supplier_name"] = ""
        qm = (p.get("quote_mode") or "询价").strip() or "询价"
        if qm == "网超":
            inner = ecom_paren_inner(p.get("ecom_supplier_name"))
            p["final_supplier_name"] = f"网超（{inner}）"
        elif p.get("final_supplier_id"):
            cur.execute("SELECT name FROM suppliers WHERE id = ?", (p["final_supplier_id"],))
            r = cur.fetchone()
            if r:
                p["final_supplier_name"] = r[0]
    conn.close()
    return render_template(
        "index.html",
        projects=projects,
        q=search,
        project_code=project_code,
        status=status,
        sort=sort,
        order=order,
        page=page,
        per_page=per_page,
        total=total,
        total_pages=total_pages,
    )


@app.route("/project/new", methods=["GET", "POST"])
@login_required
def project_new():
    def _new_form_items(data) -> list[dict]:
        names = data.getlist("purchase_item_name") if hasattr(data, "getlist") else []
        model_specs = data.getlist("model_spec") if hasattr(data, "getlist") else []
        units = data.getlist("unit") if hasattr(data, "getlist") else []
        quantities = data.getlist("quantity") if hasattr(data, "getlist") else []
        delivery_dates = data.getlist("delivery_date") if hasattr(data, "getlist") else []
        max_len = max(
            len(names), len(model_specs), len(units), len(quantities), len(delivery_dates), 1
        )
        out: list[dict] = []
        for i in range(max_len):
            out.append(
                {
                    "purchase_item_name": (names[i] if i < len(names) else "") or "",
                    "model_spec": (model_specs[i] if i < len(model_specs) else "") or "",
                    "unit": (units[i] if i < len(units) else "") or "",
                    "quantity": (quantities[i] if i < len(quantities) else "") or "",
                    "delivery_date": (delivery_dates[i] if i < len(delivery_dates) else "")
                    or "",
                }
            )
        return out

    if request.method == "POST":
        data = request.form
        purchase_items_form = _new_form_items(data)
        risk_selected_form = data.getlist("risk_text") if hasattr(data, "getlist") else []
        purchase_apply_payload = get_purchase_apply_defaults(
            {
                "fixed_asset": data.get("fixed_asset") or "0",
                "plan_table_no": data.get("plan_table_no") or "",
                "procure_mode": data.get("procure_mode") or "询价",
                "single_source": data.get("single_source") or "0",
                "publish_channel": data.get("publish_channel") or "中国船舶采购电子商务平台",
                "build_impl_plan": data.get("build_impl_plan") or "0",
                "third_party_agent": data.get("third_party_agent") or "0",
                "classified_procure": data.get("classified_procure") or "0",
                "pack_req": data.get("pack_req") or "合同",
                "accept_req": data.get("accept_req") or "合同",
            }
        )
        code = data.get("project_code", "").strip()
        names = data.getlist("purchase_item_name")
        model_specs = data.getlist("model_spec")
        units = data.getlist("unit")
        quantities = data.getlist("quantity")
        delivery_dates = data.getlist("delivery_date")
        max_len = max(len(names), len(model_specs), len(units), len(quantities), len(delivery_dates))
        purchase_items: list[dict] = []
        for i in range(max_len):
            n = ((names[i] if i < len(names) else "") or "").strip()
            if not n:
                continue
            qty_raw = (quantities[i] if i < len(quantities) else "") or ""
            qty = None
            if str(qty_raw).strip() != "":
                try:
                    qty = float(qty_raw)
                except ValueError:
                    qty = None
            purchase_items.append(
                {
                    "purchase_item_name": n,
                    "model_spec": ((model_specs[i] if i < len(model_specs) else "") or "").strip(),
                    "unit": ((units[i] if i < len(units) else "") or "").strip(),
                    "quantity": qty,
                    "delivery_date": ((delivery_dates[i] if i < len(delivery_dates) else "") or "").strip(),
                }
            )
        first_item = purchase_items[0] if purchase_items else None
        name = (first_item.get("purchase_item_name") if first_item else "").strip()
        end_date = data.get("tender_end_date", "").strip()
        if not code or not name or not end_date:
            flash("项目代号、采购品名称、挂网结束日期为必填", "error")
            return render_template(
                "project_new.html",
                form=data,
                project_codes=get_project_library_items(),
                purchase_items_form=purchase_items_form,
                risk_selected_form=risk_selected_form,
            )

        # 项目代号必须来自项目库
        if code not in {x["project_code"] for x in get_project_library_items()}:
            flash("项目代号必须从项目库中选择", "error")
            return render_template(
                "project_new.html",
                form=data,
                project_codes=get_project_library_items(),
                purchase_items_form=purchase_items_form,
                risk_selected_form=risk_selected_form,
            )
        conn = get_db()
        cur = conn.cursor()
        risk_selected = request.form.getlist("risk_text") or ["进度风险"]
        try:
            cur.execute(
                """INSERT INTO projects (
                    project_code, purchase_item_name, model_spec, unit, quantity, delivery_date,
                    category, exec_mode, tender_end_date, risk_text, mitigation_text,
                    flag_inbound, flag_warranty,
                    status, purchaser_user_id, created_at, purchase_items, quote_mode, purchase_apply_form
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    code,
                    name,
                    first_item.get("model_spec") if first_item else "",
                    first_item.get("unit") if first_item else "",
                    (first_item.get("quantity") if first_item else None),
                    (first_item.get("delivery_date") if first_item else "") or None,
                    data.get("category") or "外购",
                    data.get("exec_mode") or "合同",
                    end_date,
                    json_dumps(risk_selected),
                    data.get("mitigation_text") or "规避措施",
                    1,
                    1,
                    "挂网中",
                    g.user_id,
                    date.today().isoformat(),
                    json_dumps(purchase_items if purchase_items else purchase_items_form),
                    "询价",
                    json_dumps(purchase_apply_payload),
                ),
            )
            pid = cur.lastrowid
            conn.commit()
        except Exception as e:
            conn.rollback()
            flash(f"保存失败：{e}", "error")
            conn.close()
            return render_template(
                "project_new.html",
                form=data,
                project_codes=get_project_library_items(),
                purchase_items_form=purchase_items_form,
                risk_selected_form=risk_selected_form,
            )
        conn.close()
        flash("已创建挂网管理", "ok")
        return redirect(url_for("project_detail", pid=pid, tab="tender"))
    return render_template(
        "project_new.html",
        form={},
        project_codes=get_project_library_items(),
        purchase_items_form=[
            {
                "purchase_item_name": "",
                "model_spec": "",
                "unit": "",
                "quantity": "",
                "delivery_date": "",
            }
        ],
        risk_selected_form=["进度风险"],
    )


def _render_project_detail(pid: int, tab: str, readonly: bool):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("项目不存在", "error")
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        flash("无权访问该项目", "error")
        return redirect(url_for("index"))

    purchase_items_list = _purchase_items_list_from_project(proj)
    quote_mode = (proj.get("quote_mode") or "询价").strip() or "询价"
    if quote_mode not in ("网超", "询价", "暂定价", "招标"):
        quote_mode = "询价"
    ecom_supplier_name = (
        proj.get("ecom_supplier_name")
        or "中国船舶采购电子商务平台电子商城（）"
    )
    ecom_unit_prices = json_loads(proj.get("ecom_unit_prices"), None) or []
    ecom_rows = []
    ecom_total = 0.0
    ecom_has_total = False
    for i, it in enumerate(purchase_items_list):
        qty = it.get("quantity")
        try:
            qty_f = float(qty) if qty is not None and str(qty).strip() != "" else 0.0
        except Exception:
            qty_f = 0.0
        up = ecom_unit_prices[i] if i < len(ecom_unit_prices) else None
        try:
            up_f = float(up) if up is not None and str(up).strip() != "" else None
        except Exception:
            up_f = None
        subtotal = (up_f * qty_f) if up_f is not None else None
        if subtotal is not None:
            ecom_total += subtotal
            ecom_has_total = True
        ecom_rows.append(
            {
                "purchase_item_name": it.get("purchase_item_name") or "",
                "quantity": qty_f,
                "unit_price": up_f,
                "subtotal": subtotal,
            }
        )
    risk_selected = parse_risk_selected(proj.get("risk_text"))
    if not risk_selected:
        risk_selected = ["进度风险"]

    cur.execute(
        """SELECT t.*, s.name AS supplier_name FROM tender_quotes t
           JOIN suppliers s ON s.id = t.supplier_id WHERE t.project_id = ? ORDER BY t.sort_order, t.id""",
        (pid,),
    )
    quotes = [dict(r) for r in cur.fetchall()]
    cur.execute(
        "SELECT * FROM payment_nodes WHERE project_id = ? ORDER BY sort_order, id",
        (pid,),
    )
    pay_schedule = [dict(r) for r in cur.fetchall()]
    # 合同页默认一行：按比例支付为预付款+30%；按金额支付为预付款+空金额
    pm_row = (proj.get("payment_method") or "").strip()
    pay_by_amount_default = pm_row == "按金额支付"
    if pay_schedule:
        pay_schedule_contract = pay_schedule
    elif pay_by_amount_default:
        pay_schedule_contract = [{"id": None, "node_label": "预付款", "ratio": None, "amount": None}]
    else:
        pay_schedule_contract = [{"id": None, "node_label": "预付款", "ratio": 30.0, "amount": None}]

    final_supplier = None
    if proj.get("final_supplier_id"):
        cur.execute(
            "SELECT id, name, bank, account, cnaps FROM suppliers WHERE id = ?",
            (proj["final_supplier_id"],),
        )
        srow = cur.fetchone()
        if srow:
            final_supplier = dict(srow)
    conn.close()

    accept_source = json_loads(proj.get("accept_source"), {})
    accept_arrival = json_loads(proj.get("accept_arrival"), {})
    accept_inbound = json_loads(proj.get("accept_inbound"), {})
    accept_install = json_loads(proj.get("accept_install"), {})
    accept_warranty = json_loads(proj.get("accept_warranty"), {})
    qc_points_list = _qc_points_list_from_project(proj)

    witness_raw = json_loads(proj.get("witness_points"), []) or []
    witness_points = merge_witness_display_with_qc(witness_raw, qc_points_list)
    accept_basis_list = json_loads(proj.get("accept_basis"), []) or []
    project_codes = get_project_library_items()

    return render_template(
        "project_detail.html",
        proj=proj,
        tab=tab,
        quote_mode=quote_mode,
        ecom_supplier_name=ecom_supplier_name,
        ecom_rows=ecom_rows,
        ecom_total=(ecom_total if ecom_has_total else None),
        purchase_items_list=purchase_items_list,
        risk_selected=risk_selected,
        quotes=quotes,
        pay_schedule=pay_schedule,
        pay_schedule_contract=pay_schedule_contract,
        final_supplier=final_supplier,
        accept_source=accept_source,
        accept_arrival=accept_arrival,
        accept_inbound=accept_inbound,
        accept_install=accept_install,
        accept_warranty=accept_warranty,
        witness_points=witness_points,
        qc_points_list=qc_points_list,
        accept_basis_list=accept_basis_list,
        project_codes=project_codes,
        is_admin="admin" in g.roles,
        readonly=readonly,
    )


@app.route("/project/<int:pid>/view")
@login_required
def project_view(pid: int):
    tab = request.args.get("tab", "tender")
    return _render_project_detail(pid, tab, readonly=True)


@app.route("/project/<int:pid>")
@login_required
def project_detail(pid: int):
    tab = request.args.get("tab", "tender")
    return _render_project_detail(pid, tab, readonly=False)


@app.route("/project/<int:pid>/purchase-apply", methods=["GET", "POST"])
@login_required
def purchase_apply_form(pid: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        flash("无权操作", "error")
        return redirect(url_for("index"))

    purchase_items_list = json_loads(proj.get("purchase_items"), None) or []
    if not purchase_items_list:
        purchase_items_list = [
            {
                "purchase_item_name": proj.get("purchase_item_name") or "",
                "model_spec": proj.get("model_spec") or "",
                "unit": proj.get("unit") or "",
                "quantity": proj.get("quantity"),
                "delivery_date": proj.get("delivery_date") or "",
            }
        ]

    if request.method == "POST":
        f = request.form
        data = get_purchase_apply_defaults(
            {
                "fixed_asset": f.get("fixed_asset") or "0",
                "plan_table_no": f.get("plan_table_no") or "",
                "procure_mode": f.get("procure_mode") or "询价",
                "single_source": f.get("single_source") or "0",
                "publish_channel": f.get("publish_channel") or "中国船舶采购电子商务平台",
                "build_impl_plan": f.get("build_impl_plan") or "0",
                "third_party_agent": f.get("third_party_agent") or "0",
                "classified_procure": f.get("classified_procure") or "0",
                "risk_text": f.get("risk_text") or "",
                "mitigation_text": f.get("mitigation_text") or "",
                "pack_req": f.get("pack_req") or "合同",
                "accept_req": f.get("accept_req") or "合同",
            }
        )
        cur.execute(
            "UPDATE projects SET purchase_apply_form=? WHERE id=?",
            (json_dumps(data), pid),
        )
        conn.commit()
        conn.close()
        flash("采购申请表已保存", "ok")
        return redirect(url_for("purchase_apply_form", pid=pid))

    apply_data = get_purchase_apply_defaults(json_loads(proj.get("purchase_apply_form"), {}))
    conn.close()
    return render_template(
        "purchase_apply_form.html",
        proj=proj,
        purchase_items_list=purchase_items_list,
        apply_data=apply_data,
    )


@app.route("/project/<int:pid>/file/<kind>", methods=["GET", "POST"])
@login_required
def project_file_detail(pid: int, kind: str):
    """各「文件」类型详情占位页（技术/质保/安全/保密/验收准则），后续补充正文与持久化。"""
    if kind not in PROJECT_FILE_KIND_META:
        flash("未知的文件类型", "error")
        return redirect(url_for("index"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("项目不存在", "error")
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        flash("无权操作", "error")
        return redirect(url_for("index"))
    conn.close()

    meta = PROJECT_FILE_KIND_META[kind]
    file_readonly = request.args.get("ro") == "1"
    from_tab = (request.args.get("from") or "tender").strip().lower()
    if from_tab not in ("tender", "contract"):
        from_tab = "tender"
    file_return_tab = "contract" if from_tab == "contract" else "tender"
    file_return_label = "返回合同管理" if from_tab == "contract" else "返回挂网管理"

    def _file_detail_redirect():
        qs: dict[str, str] = {}
        nav_from = request.args.get("from") or request.form.get("file_nav_from")
        if nav_from in ("contract", "tender"):
            qs["from"] = nav_from
        if request.args.get("ro") == "1" or request.form.get("ro") == "1":
            qs["ro"] = "1"
        return redirect(url_for("project_file_detail", pid=pid, kind=kind, **qs))

    if request.method == "POST":
        if file_readonly:
            flash("只读模式下无法保存", "error")
            return redirect(request.url)
        if kind == "warranty":
            flash("质保协议请使用本页表单提交至「保存质保协议」", "error")
            return _file_detail_redirect()
        flash(f"{meta['title']}已保存（占位，后续可补充具体字段）", "ok")
        return _file_detail_redirect()

    if kind == "warranty":
        purchase_items_list = _purchase_items_list_from_project(proj)
        qc_points_list = _qc_points_list_from_project(proj)
        return render_template(
            "project_warranty_file.html",
            proj=proj,
            meta=meta,
            purchase_items_list=purchase_items_list,
            qc_points_list=qc_points_list,
            file_readonly=file_readonly,
            detail_ep="project_view" if file_readonly else "project_detail",
            file_return_tab=file_return_tab,
            file_return_label=file_return_label,
            file_nav_from=from_tab,
        )

    return render_template(
        "project_file_stub.html",
        proj=proj,
        kind=kind,
        meta=meta,
        file_readonly=file_readonly,
        detail_ep="project_view" if file_readonly else "project_detail",
        file_return_tab=file_return_tab,
        file_return_label=file_return_label,
        file_nav_from=from_tab,
    )


def _has_any_nonempty_value(d: dict) -> bool:
    if not isinstance(d, dict):
        return False
    for v in d.values():
        if v is None:
            continue
        if isinstance(v, str):
            if v.strip():
                return True
            continue
        if str(v).strip():
            return True
    return False


def recompute_project_status(conn: sqlite3.Connection, pid: int, proj: dict | None = None) -> str:
    cur = conn.cursor()
    if proj is None:
        cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
        row = cur.fetchone()
        if not row:
            return "挂网中"
        proj = dict(row)

    today = date.today().isoformat()
    tender_end = (proj.get("tender_end_date") or "").strip()

    cur.execute("SELECT COUNT(1) FROM tender_quotes WHERE project_id = ?", (pid,))
    quote_cnt = int(cur.fetchone()[0] or 0)
    ecom_prices = json_loads(proj.get("ecom_unit_prices"), []) or []
    has_ecom = any(v not in (None, "") for v in ecom_prices)
    has_proc_apply = (
        quote_cnt > 0
        or bool(proj.get("final_supplier_id"))
        or bool(proj.get("recommended_supplier_id"))
        or has_ecom
    )

    status = "挂网中"
    if tender_end and tender_end <= today:
        status = "挂网结束"
    if has_proc_apply:
        status = "采购申请中"

    contract_signed = bool(proj.get("contract_sign_date")) or bool(proj.get("contract_amount"))
    if contract_signed:
        status = "合同已签"
        acc = {
            "source": json_loads(proj.get("accept_source"), {}) or {},
            "arrival": json_loads(proj.get("accept_arrival"), {}) or {},
            "inbound": json_loads(proj.get("accept_inbound"), {}) or {},
            "install": json_loads(proj.get("accept_install"), {}) or {},
            "warranty": json_loads(proj.get("accept_warranty"), {}) or {},
        }
        flags = {
            "source": bool(proj.get("flag_pre_site")),
            "arrival": bool(proj.get("flag_arrival")),
            "inbound": bool(proj.get("flag_inbound")),
            "install": bool(proj.get("flag_install")),
            "warranty": bool(proj.get("flag_warranty")),
        }

        if flags["source"] and _has_any_nonempty_value(acc["source"]):
            status = "完成源地验收"
        if flags["arrival"] and _has_any_nonempty_value(acc["arrival"]):
            status = "完成到货验收"
        if bool(proj.get("engineering_settlement")) and proj.get("assessed_price") is not None:
            status = "完成工程结算"
        if flags["inbound"] and _has_any_nonempty_value(acc["inbound"]):
            status = "完成入所验收"
        if flags["install"] and _has_any_nonempty_value(acc["install"]):
            status = "完成安装调试验收"
        if flags["warranty"] and _has_any_nonempty_value(acc["warranty"]):
            status = "完成质保验收"

        cur.execute("SELECT pay_date, reimburse_date FROM payment_nodes WHERE project_id = ?", (pid,))
        pn_rows = cur.fetchall()
        if pn_rows:
            all_pay_done = True
            all_reim_done = True
            for pay_date_raw, reim_date_raw in pn_rows:
                pay_date = (pay_date_raw or "").strip() if pay_date_raw else ""
                reim_date = (reim_date_raw or "").strip() if reim_date_raw else ""
                if not pay_date or pay_date > today:
                    all_pay_done = False
                if not reim_date:
                    all_reim_done = False
            if all_pay_done:
                status = "完成支付"
            if all_reim_done:
                status = "完成"

    cur.execute("UPDATE projects SET status=? WHERE id=?", (status, pid))
    return status


@app.route("/project/<int:pid>/save-tender", methods=["POST"])
@login_required
def save_tender(pid: int):
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))

    f = request.form
    new_end = f.get("tender_end_date") or None
    new_code = (f.get("project_code") or "").strip()
    quote_mode = (f.get("quote_mode") or "询价").strip() or "询价"
    if quote_mode not in ("网超", "询价", "暂定价", "招标"):
        quote_mode = "询价"
    # 多采购品：每个采购品组包含 5 个字段
    names = request.form.getlist("purchase_item_name")
    model_specs = request.form.getlist("model_spec")
    units = request.form.getlist("unit")
    quantities = request.form.getlist("quantity")
    delivery_dates = request.form.getlist("delivery_date")

    max_len = max(len(names), len(model_specs), len(units), len(quantities), len(delivery_dates))
    purchase_items: list[dict] = []
    for i in range(max_len):
        n = (names[i] if i < len(names) else "") or ""
        n = n.strip()
        if not n:
            continue

        ms = (model_specs[i] if i < len(model_specs) else "") or ""
        un = (units[i] if i < len(units) else "") or ""

        qty_raw = quantities[i] if i < len(quantities) else ""
        qty = None
        if qty_raw is not None:
            qty_s = str(qty_raw).strip()
            if qty_s != "":
                try:
                    qty = float(qty_s)
                except ValueError:
                    qty = None

        dd = (delivery_dates[i] if i < len(delivery_dates) else "") or ""
        dd = dd.strip() or None

        purchase_items.append(
            {
                "purchase_item_name": n,
                "model_spec": ms,
                "unit": un,
                "quantity": qty,
                "delivery_date": dd,
            }
        )

    first_item = purchase_items[0] if purchase_items else None
    new_name = (first_item.get("purchase_item_name") if first_item else "").strip()

    if not new_code or not new_name:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目代号与采购品名称不能为空", 400)
        flash("项目代号与采购品名称不能为空", "error")
        return redirect(url_for("project_detail", pid=pid, tab="tender"))

    # 保底：若仍出现空数组，兜底为旧逻辑的不可达状态
    if not purchase_items:
        conn.close()
        if wa:
            return ajax_jsonify(False, "未提交有效采购品", 400)
        flash("未提交有效采购品", "error")
        return redirect(url_for("project_detail", pid=pid, tab="tender"))

    # 项目代号必须来自项目库
    cur.execute("SELECT 1 FROM project_library WHERE project_code = ?", (new_code,))
    if not cur.fetchone():
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目代号必须从项目库中选择", 400)
        flash("项目代号必须从项目库中选择", "error")
        return redirect(url_for("project_detail", pid=pid, tab="tender"))
    cur.execute(
        """UPDATE projects SET
            project_code=?, purchase_item_name=?,
            model_spec=?, unit=?, quantity=?, delivery_date=?,
            purchase_items=?,
            quote_mode=?,
            category=?, exec_mode=?,
            tech_agreement=?, warranty_agreement=?, safety_agreement=?, security_agreement=?, criteria_agreement=?,
            plan_table_no=?, plan_amount_wan=?,
            flag_pre_site=?, flag_arrival=?, flag_inbound=?, flag_install=?, flag_warranty=?,
            tender_no=?, tender_end_date=?, risk_text=?, mitigation_text=?
        WHERE id=?""",
        (
            new_code,
            new_name,
            first_item.get("model_spec"),
            first_item.get("unit"),
            first_item.get("quantity"),
            first_item.get("delivery_date") or None,
            json_dumps(purchase_items),
            quote_mode,
            f.get("category") or "外购",
            f.get("exec_mode") or "合同",
            1 if f.get("tech_agreement") == "1" else 0,
            1 if f.get("warranty_agreement") == "1" else 0,
            1 if f.get("safety_agreement") == "1" else 0,
            1 if f.get("security_agreement") == "1" else 0,
            1 if f.get("criteria_agreement") == "1" else 0,
            f.get("plan_table_no"),
            float(f.get("plan_amount_wan") or 0) or None,
            1 if f.get("flag_pre_site") else 0,
            1 if f.get("flag_arrival") else 0,
            1 if f.get("flag_inbound") else 0,
            1 if f.get("flag_install") else 0,
            1 if f.get("flag_warranty") else 0,
            f.get("tender_no"),
            new_end,
            json_dumps(request.form.getlist("risk_text") or ["进度风险"]),
            f.get("mitigation_text") or "规避措施",
            pid,
        ),
    )

    recompute_project_status(conn, pid)

    conn.commit()
    conn.close()
    if wa:
        return ajax_jsonify(True, "保存成功")
    flash("挂网管理已保存", "ok")
    return redirect(url_for("project_detail", pid=pid, tab="tender"))


@app.route("/project/<int:pid>/save-quotes", methods=["POST"])
@login_required
def save_quotes(pid: int):
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))

    names = request.form.getlist("supplier_name")
    quotes_val = request.form.getlist("quote")
    contacts = request.form.getlist("contact")
    phones = request.form.getlist("phone")
    qualified_nos = request.form.getlist("qualified_no")

    cur.execute("DELETE FROM tender_quotes WHERE project_id = ?", (pid,))
    best_sid = None
    best_q = None
    for i, name in enumerate(names):
        name = (name or "").strip()
        if not name:
            continue
        sid = ensure_supplier_by_name(conn, name)
        qv = float(quotes_val[i] or 0) if i < len(quotes_val) else None
        ct = contacts[i] if i < len(contacts) else None
        ph = phones[i] if i < len(phones) else None
        qn = qualified_nos[i] if i < len(qualified_nos) else None
        cur.execute(
            """INSERT INTO tender_quotes (project_id, supplier_id, quote, contact, phone, qualified_no, sort_order)
               VALUES (?,?,?,?,?,?,?)""",
            (pid, sid, qv, ct, ph, qn, i),
        )
        if qv is not None and (best_q is None or qv < best_q):
            best_q = qv
            best_sid = sid

    rec_id = request.form.get("recommended_supplier_id", type=int)
    final_id = request.form.get("final_supplier_id", type=int)
    if rec_id:
        cur.execute("UPDATE projects SET recommended_supplier_id = ? WHERE id = ?", (rec_id, pid))
    elif best_sid:
        cur.execute("UPDATE projects SET recommended_supplier_id = ? WHERE id = ?", (best_sid, pid))
    if final_id:
        cur.execute("UPDATE projects SET final_supplier_id = ? WHERE id = ?", (final_id, pid))
    elif best_sid:
        cur.execute("UPDATE projects SET final_supplier_id = ? WHERE id = ?", (best_sid, pid))

    recompute_project_status(conn, pid)
    conn.commit()

    if wa:
        cur.execute(
            """SELECT t.supplier_id, t.quote, s.name AS supplier_name FROM tender_quotes t
               JOIN suppliers s ON s.id = t.supplier_id WHERE t.project_id = ? ORDER BY t.sort_order, t.id""",
            (pid,),
        )
        qrows = [{"supplier_id": r[0], "quote": r[1], "supplier_name": r[2]} for r in cur.fetchall()]
        cur.execute(
            "SELECT recommended_supplier_id, final_supplier_id FROM projects WHERE id = ?",
            (pid,),
        )
        pr = cur.fetchone()
        conn.close()
        return ajax_jsonify(
            True,
            "保存成功：挂网结果（报价）已保存；推荐/最终供方已更新（默认识别最低价）",
            quotes=qrows,
            recommended_supplier_id=pr[0] if pr else None,
            final_supplier_id=pr[1] if pr else None,
        )

    conn.close()
    flash("挂网结果（报价）已保存；推荐/最终供方已更新（默认识别最低价）", "ok")
    return redirect(url_for("project_detail", pid=pid, tab="tender"))


@app.route("/project/<int:pid>/save-ecom", methods=["POST"])
@login_required
def save_ecom(pid: int):
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))

    supplier_name = (
        request.form.get("ecom_supplier_name")
        or "中国船舶采购电子商务平台电子商城（）"
    )
    unit_prices_raw = request.form.getlist("ecom_unit_price")
    unit_prices: list[float | None] = []
    for v in unit_prices_raw:
        s = (v or "").strip()
        if not s:
            unit_prices.append(None)
            continue
        try:
            unit_prices.append(float(s))
        except ValueError:
            unit_prices.append(None)

    cur.execute(
        """UPDATE projects
           SET ecom_supplier_name=?, ecom_unit_prices=?
           WHERE id=?""",
        (supplier_name, json_dumps(unit_prices), pid),
    )
    recompute_project_status(conn, pid)
    conn.commit()
    conn.close()
    if wa:
        return ajax_jsonify(True, "保存成功")
    flash("网超信息已保存", "ok")
    return redirect(url_for("project_detail", pid=pid, tab="tender"))


@app.route("/project/<int:pid>/save-contract", methods=["POST"])
@login_required
def save_contract(pid: int):
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))

    f = request.form
    sign_date = f.get("contract_sign_date") or None
    tend_end = proj.get("tender_end_date")
    if sign_date and tend_end and sign_date < tend_end:
        conn.close()
        if wa:
            return ajax_jsonify(False, "合同签订日期不得早于挂网结束日期", 400)
        flash("合同签订日期不得早于挂网结束日期", "error")
        return redirect(url_for("project_detail", pid=pid, tab="contract"))

    # 验收依据与挂网管理「文件」中有/无一致，不由合同页单独勾选
    basis = []
    if proj.get("tech_agreement"):
        basis.append("技术协议")
    if proj.get("warranty_agreement"):
        basis.append("质保协议")
    if proj.get("criteria_agreement"):
        basis.append("验收准则")

    pm = (f.get("payment_method") or "").strip()
    if pm in ("", "按节点支付"):
        pm = "按比例支付"
    engineering_settlement = 1 if f.get("engineering_settlement") == "1" else 0

    cur.execute(
        """UPDATE projects SET
            contract_amount=?, contract_sign_date=?,
            accept_basis=?, payment_method=?, engineering_settlement=?
        WHERE id=?""",
        (
            float(f.get("contract_amount") or 0) or None,
            sign_date,
            json_dumps(basis),
            pm,
            engineering_settlement,
            pid,
        ),
    )
    camt = float(f.get("contract_amount") or 0) or 0
    labels = f.getlist("pay_node_label")
    ratios = f.getlist("pay_node_ratio")
    amounts_in = f.getlist("pay_node_amount")
    row_ids = f.getlist("pay_row_id")
    # 按金额支付时比例列为 disabled，浏览器不提交 pay_node_ratio，须以标签/行数为准
    n = max(len(labels), len(row_ids), len(amounts_in), len(ratios))
    if n == 0:
        n = 1

    submitted_ids: list[int] = []
    for i in range(n):
        rid = (row_ids[i] if i < len(row_ids) else "") or ""
        rid = rid.strip()
        if rid.isdigit():
            submitted_ids.append(int(rid))

    if submitted_ids:
        cur.execute(
            f"DELETE FROM payment_nodes WHERE project_id = ? AND id NOT IN ({','.join('?' * len(submitted_ids))})",
            (pid, *submitted_ids),
        )
    else:
        cur.execute("DELETE FROM payment_nodes WHERE project_id = ?", (pid,))

    for i in range(n):
        label = (labels[i] if i < len(labels) else "") or ""
        label = label.strip()
        ratio_raw = ratios[i] if i < len(ratios) else ""
        ratio_raw = (ratio_raw or "").strip()
        rid = (row_ids[i] if i < len(row_ids) else "") or ""
        rid = rid.strip()

        if pm == "按金额支付":
            ratio_val = None
            amt_raw = amounts_in[i] if i < len(amounts_in) else ""
            amt_raw = (amt_raw or "").strip().replace(",", ".")
            try:
                amt = float(amt_raw) if amt_raw else None
            except ValueError:
                amt = None
        else:
            ratio_val = float(ratio_raw) if ratio_raw else None
            amt = (camt * ratio_val / 100.0) if (camt and ratio_val is not None) else None

        if rid.isdigit():
            cur.execute(
                """UPDATE payment_nodes SET sort_order=?, node_label=?, ratio=?, amount=?
                   WHERE id=? AND project_id=?""",
                (i, label or None, ratio_val, amt, int(rid), pid),
            )
        else:
            cur.execute(
                """INSERT INTO payment_nodes (project_id, sort_order, node_label, ratio, amount, pay_date, reimburse_date)
                   VALUES (?,?,?,?,?,?,?)""",
                (pid, i, label or None, ratio_val, amt, None, None),
            )

    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    proj_after = dict(cur.fetchone())
    recompute_project_status(conn, pid, proj_after)
    conn.commit()
    cur.execute(
        "SELECT id, node_label, ratio, amount FROM payment_nodes WHERE project_id = ? ORDER BY sort_order, id",
        (pid,),
    )
    payment_rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    if wa:
        return ajax_jsonify(
            True,
            "保存成功：合同已保存，状态已更新为「合同已签」",
            payment_rows=payment_rows,
        )
    flash("合同已保存，状态已更新为「合同已签」", "ok")
    return redirect(url_for("project_detail", pid=pid, tab="contract"))


@app.route("/project/<int:pid>/save-warranty-protocol", methods=["POST"])
@login_required
def save_warranty_protocol(pid: int):
    """仅保存质保开始节点、质保期限、质量控制点明细，并同步生产过程见证名称/类型。"""
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))

    f = request.form
    qc_list = collect_qc_points_from_form(f)
    witness_synced = sync_witness_points_from_qc(proj, qc_list)
    cur.execute(
        """UPDATE projects SET
            warranty_start_node=?, warranty_years=?,
            quality_control_points=?, witness_points=?
        WHERE id=?""",
        (
            f.get("warranty_start_node"),
            float(f.get("warranty_years") or 0) or None,
            json_dumps(qc_list),
            json_dumps(witness_synced),
            pid,
        ),
    )
    conn.commit()
    conn.close()
    if wa:
        return ajax_jsonify(True, "质保协议已保存")
    flash("质保协议已保存", "ok")
    if (request.form.get("save_from") or "").strip() == "file":
        nav_qs: dict[str, str] = {}
        nav_from = (request.form.get("file_nav_from") or "tender").strip().lower()
        if nav_from in ("contract", "tender"):
            nav_qs["from"] = nav_from
        return redirect(url_for("project_file_detail", pid=pid, kind="warranty", **nav_qs))
    return redirect(url_for("project_detail", pid=pid, tab="contract"))


@app.route("/project/<int:pid>/save-payment-meta", methods=["POST"])
@login_required
def save_payment_meta(pid: int):
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))
    f = request.form
    if proj.get("engineering_settlement"):
        assessed_raw = (f.get("assessed_price") or "").strip().replace(",", ".")
        try:
            assessed_price = float(assessed_raw) if assessed_raw else None
        except ValueError:
            assessed_price = None
    else:
        assessed_price = None
    cur.execute("UPDATE projects SET assessed_price=? WHERE id=?", (assessed_price, pid))
    pn_ids = f.getlist("pn_row_id")
    pn_pays = f.getlist("pn_pay_date")
    pn_reims = f.getlist("pn_reimburse_date")
    for i, rid in enumerate(pn_ids):
        rid = (rid or "").strip()
        if not rid.isdigit():
            continue
        pdt = (pn_pays[i] if i < len(pn_pays) else "") or None
        rdt = (pn_reims[i] if i < len(pn_reims) else "") or None
        pdt = pdt.strip() if pdt else None
        rdt = rdt.strip() if rdt else None
        cur.execute(
            """UPDATE payment_nodes SET pay_date=?, reimburse_date=?
               WHERE id=? AND project_id=?""",
            (pdt, rdt, int(rid), pid),
        )
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    proj_after = dict(cur.fetchone())
    recompute_project_status(conn, pid, proj_after)
    conn.commit()
    conn.close()
    if wa:
        return ajax_jsonify(True, "付款信息已保存")
    flash("付款信息已保存", "ok")
    return redirect(url_for("project_detail", pid=pid, tab="payment"))


@app.route("/project/<int:pid>/save-acceptance/<section>", methods=["POST"])
@login_required
def save_acceptance(pid: int, section: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        flash("无权操作", "error")
        return redirect(url_for("index"))

    col = {
        "source": "accept_source",
        "arrival": "accept_arrival",
        "inbound": "accept_inbound",
        "install": "accept_install",
        "warranty": "accept_warranty",
    }.get(section)
    if not col:
        conn.close()
        return redirect(url_for("project_detail", pid=pid, tab="contract"))

    payload = {k: v for k, v in request.form.items()}
    cur.execute(f"UPDATE projects SET {col} = ? WHERE id = ?", (json_dumps(payload), pid))
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    proj_after = dict(cur.fetchone())
    recompute_project_status(conn, pid, proj_after)
    conn.commit()
    conn.close()
    flash("验收信息已保存", "ok")
    # 保存仅停留在当前步骤；“下一步”由前端按钮控制
    return redirect(url_for("project_detail", pid=pid, tab="acceptance", step=section))


@app.route("/project/<int:pid>/save-witness", methods=["POST"])
@login_required
def save_witness(pid: int):
    wa = wants_ajax()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        if wa:
            return ajax_jsonify(False, "项目不存在", 404)
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        if wa:
            return ajax_jsonify(False, "无权操作", 403)
        flash("无权操作", "error")
        return redirect(url_for("index"))

    count = int(request.form.get("witness_count", "1") or 1)
    count = max(1, min(count, QC_WITNESS_MAX_ROWS))
    points = []
    for i in range(count):
        p = {
            "name": request.form.get(f"w_name_{i}"),
            "time": request.form.get(f"w_time_{i}"),
            "place": request.form.get(f"w_place_{i}"),
            "category": request.form.get(f"w_category_{i}"),
            "status_desc": request.form.get(f"w_status_{i}"),
            "result": request.form.get(f"w_result_{i}"),
            "record": request.form.get(f"w_record_{i}"),
            "issue": request.form.get(f"w_issue_{i}"),
        }
        if any(p.values()):
            points.append(p)
    cur.execute("UPDATE projects SET witness_points = ? WHERE id = ?", (json_dumps(points), pid))
    conn.commit()
    conn.close()
    if wa:
        return ajax_jsonify(True, "保存成功：生产过程见证已保存")
    flash("生产过程见证已保存", "ok")
    return redirect(url_for("project_detail", pid=pid, tab="witness"))


@app.route("/api/suppliers")
@login_required
def api_suppliers():
    q = request.args.get("q", "").strip()
    conn = get_db()
    cur = conn.cursor()
    if q:
        cur.execute(
            "SELECT id, name, contact, phone, qualified_no FROM suppliers WHERE name LIKE ? ORDER BY name LIMIT 20",
            (f"%{q}%",),
        )
    else:
        cur.execute("SELECT id, name, contact, phone, qualified_no FROM suppliers ORDER BY name LIMIT 50")
    rows = [
        {"id": r[0], "name": r[1], "contact": r[2], "phone": r[3], "qualified_no": r[4]}
        for r in cur.fetchall()
    ]
    conn.close()
    return jsonify(rows)


@app.route("/api/vue/session")
@api_login_required
def api_vue_session():
    return jsonify(
        {
            "ok": True,
            "username": g.username,
            "roles": list(g.roles),
        }
    )


@app.route("/api/vue/login", methods=["POST"])
def api_vue_login():
    body = request.get_json(silent=True) or {}
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "")
    if not username:
        return ajax_jsonify(False, "请输入用户名", 400)
    if skip_login():
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id, username FROM users WHERE username = ?", (username,))
        row = cur.fetchone()
        if not row:
            cur.execute("SELECT id, username FROM users WHERE username = ?", ("admin",))
            row = cur.fetchone()
        conn.close()
        if not row:
            return ajax_jsonify(False, "未找到可用用户", 400)
        session["user_id"] = row[0]
        session["username"] = row[1]
        roles = list(get_roles(row[0]))
        return jsonify({"ok": True, "username": row[1], "roles": roles})

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, username, password_hash FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    conn.close()
    if not row or not check_password_hash(row[2], password):
        return ajax_jsonify(False, "用户名或密码错误", 401)
    session["user_id"] = row[0]
    session["username"] = row[1]
    roles = list(get_roles(row[0]))
    return jsonify({"ok": True, "username": row[1], "roles": roles})


@app.route("/api/vue/logout", methods=["POST"])
def api_vue_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/vue/projects")
@api_login_required
def api_vue_projects():
    projects = fetch_projects_for_user(g.user_id, g.roles, None, "seq", "asc")
    conn = get_db()
    out = []
    for p in projects:
        cur = conn.cursor()
        cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (p["id"],))
        row = cur.fetchone()
        if not row:
            continue
        out.append(_vue_project_from_row(conn, dict(row)))
    conn.close()
    return jsonify({"ok": True, "items": out})


@app.route("/api/vue/projects", methods=["POST"])
@api_login_required
def api_vue_project_create():
    body = request.get_json(silent=True) or {}
    code = str(body.get("project_code") or "").strip()
    name = str(body.get("purchase_item_name") or "").strip()
    end_date = str(body.get("tender_end_date") or "").strip()
    if not code or not name or not end_date:
        return ajax_jsonify(False, "项目代号、采购品名称、挂网结束日期为必填", 400)

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO projects (
            project_code, purchase_item_name, model_spec, unit, quantity, delivery_date,
            category, exec_mode, tender_end_date, risk_text, mitigation_text,
            flag_inbound, flag_warranty, status, purchaser_user_id, created_at, purchase_items, quote_mode
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            code,
            name,
            "",
            "",
            None,
            "",
            "外购",
            "合同",
            end_date,
            json_dumps(["进度风险"]),
            "提前采购",
            1,
            1,
            "挂网中",
            g.user_id,
            date.today().isoformat(),
            json_dumps(
                [
                    {
                        "purchase_item_name": name,
                        "model_spec": "",
                        "unit": "",
                        "quantity": 1,
                        "delivery_date": "",
                    }
                ]
            ),
            "询价",
        ),
    )
    pid = cur.lastrowid
    conn.commit()
    cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
    row = cur.fetchone()
    out = _vue_project_from_row(conn, dict(row))
    conn.close()
    return jsonify({"ok": True, "item": out})


@app.route("/api/vue/projects/<int:pid>")
@api_login_required
def api_vue_project_get(pid: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return ajax_jsonify(False, "项目不存在", 404)
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        conn.close()
        return ajax_jsonify(False, "无权访问该项目", 403)
    out = _vue_project_from_row(conn, proj)
    conn.close()
    return jsonify({"ok": True, "item": out})


@app.route("/api/vue/projects/<int:pid>", methods=["PUT"])
@api_login_required
def api_vue_project_save(pid: int):
    body = request.get_json(silent=True) or {}
    conn = get_db()
    try:
        _vue_upsert_project(conn, pid, body)
        conn.commit()
        cur = conn.cursor()
        cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
        row = cur.fetchone()
        if not row:
            return ajax_jsonify(False, "项目不存在", 404)
        out = _vue_project_from_row(conn, dict(row))
        return jsonify({"ok": True, "item": out})
    except PermissionError as e:
        conn.rollback()
        return ajax_jsonify(False, str(e), 403)
    except ValueError as e:
        conn.rollback()
        return ajax_jsonify(False, str(e), 404)
    except Exception as e:
        conn.rollback()
        return ajax_jsonify(False, f"保存失败：{e}", 500)
    finally:
        conn.close()


# --- 管理员：用户管理 ---
@app.route("/admin/users", methods=["GET", "POST"])
@admin_required
def admin_users():
    conn = get_db()
    cur = conn.cursor()
    if request.method == "POST":
        act = request.form.get("action")
        if act == "add":
            u = request.form.get("username", "").strip()
            pw = request.form.get("password", "")
            dn = request.form.get("display_name", "").strip()
            if u and pw:
                try:
                    cur.execute(
                        "INSERT INTO users (username, password_hash, display_name, created_at) VALUES (?,?,?,?)",
                        (u, generate_password_hash(pw), dn or u, date.today().isoformat()),
                    )
                    uid = cur.lastrowid
                    cur.execute("INSERT INTO user_roles (user_id, role) VALUES (?,?)", (uid, "purchaser"))
                    conn.commit()
                    flash("用户已创建（默认采购经办人）", "ok")
                except Exception as e:
                    conn.rollback()
                    flash(str(e), "error")
        elif act == "set_roles":
            uid = request.form.get("user_id", type=int)
            want_lead = bool(request.form.get("role_project_lead"))
            codes_raw = request.form.get("project_codes", "")
            codes = [c.strip() for c in codes_raw.replace("，", ",").split(",") if c.strip()]
            if want_lead and not codes:
                flash("项目负责人须至少填写至少一个项目代号", "error")
            else:
                cur.execute("DELETE FROM user_roles WHERE user_id = ?", (uid,))
                for role in ("admin", "project_lead", "purchaser"):
                    if request.form.get(f"role_{role}"):
                        cur.execute(
                            "INSERT OR IGNORE INTO user_roles (user_id, role) VALUES (?,?)", (uid, role)
                        )
                cur.execute("DELETE FROM user_project_scopes WHERE user_id = ?", (uid,))
                if want_lead:
                    for c in codes:
                        cur.execute(
                            "INSERT INTO user_project_scopes (user_id, project_code) VALUES (?,?)",
                            (uid, c),
                        )
                conn.commit()
                flash("权限已更新", "ok")

    cur.execute("SELECT id, username, display_name FROM users ORDER BY id")
    users = [dict(r) for r in cur.fetchall()]
    for u in users:
        cur.execute("SELECT role FROM user_roles WHERE user_id = ?", (u["id"],))
        u["roles"] = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT project_code FROM user_project_scopes WHERE user_id = ?", (u["id"],))
        u["scopes"] = [r[0] for r in cur.fetchall()]
    conn.close()
    return render_template("admin_users.html", users=users)


@app.route("/admin/suppliers", methods=["GET"])
@login_required
def admin_suppliers():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM suppliers ORDER BY name")
    suppliers = [dict(r) for r in cur.fetchall()]
    conn.close()
    return render_template("admin_suppliers.html", suppliers=suppliers)


@app.route("/admin/suppliers/new", methods=["GET", "POST"])
@login_required
def admin_supplier_new():
    if request.method == "POST":
        f = request.form
        name = (f.get("name") or "").strip()
        if not name:
            flash("供应商名称不能为空", "error")
            return render_template("admin_supplier_new.html", s=f)
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id FROM suppliers WHERE name = ?", (name,))
        if cur.fetchone():
            conn.close()
            flash("该供应商名称已存在，请使用列表右侧“编辑”修改", "error")
            return render_template("admin_supplier_new.html", s=f)
        cur.execute(
            """INSERT INTO suppliers (name, contact, phone, qualified, qualified_no, bank, account, cnaps)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                name,
                f.get("contact"),
                f.get("phone"),
                1 if f.get("qualified") else 0,
                f.get("qualified_no"),
                f.get("bank"),
                f.get("account"),
                f.get("cnaps"),
            ),
        )
        conn.commit()
        conn.close()
        flash("供应商已新增", "ok")
        return redirect(url_for("admin_suppliers"))
    return render_template("admin_supplier_new.html", s={})


@app.route("/admin/suppliers/<int:sid>/edit", methods=["GET", "POST"])
@login_required
def admin_supplier_edit(sid: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM suppliers WHERE id = ?", (sid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("供应商不存在", "error")
        return redirect(url_for("admin_suppliers"))
    supplier = dict(row)

    if request.method == "POST":
        f = request.form
        new_name = (f.get("name") or "").strip()
        if not new_name:
            flash("供应商名称不能为空", "error")
            conn.close()
            return render_template("admin_supplier_edit.html", s=supplier)
        cur.execute("SELECT id FROM suppliers WHERE name = ? AND id != ?", (new_name, sid))
        if cur.fetchone():
            conn.close()
            flash("该供应商名称已被其他记录使用", "error")
            rep = dict(supplier)
            rep.update(
                name=new_name,
                contact=f.get("contact"),
                phone=f.get("phone"),
                qualified=1 if f.get("qualified") else 0,
                qualified_no=f.get("qualified_no"),
                bank=f.get("bank"),
                account=f.get("account"),
                cnaps=f.get("cnaps"),
            )
            return render_template("admin_supplier_edit.html", s=rep)
        cur.execute(
            """UPDATE suppliers SET name=?, contact=?, phone=?, qualified=?, qualified_no=?,
               bank=?, account=?, cnaps=? WHERE id=?""",
            (
                new_name,
                f.get("contact"),
                f.get("phone"),
                1 if f.get("qualified") else 0,
                f.get("qualified_no"),
                f.get("bank"),
                f.get("account"),
                f.get("cnaps"),
                sid,
            ),
        )
        conn.commit()
        conn.close()
        flash("供应商信息已更新", "ok")
        return redirect(url_for("admin_suppliers"))

    conn.close()
    return render_template("admin_supplier_edit.html", s=supplier)


@app.route("/admin/project-library", methods=["GET"])
@login_required
def admin_project_library():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM project_library ORDER BY project_code")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return render_template("admin_project_library.html", rows=rows)


@app.route("/admin/project-library/new", methods=["GET", "POST"])
@login_required
def admin_project_library_new():
    if request.method == "POST":
        f = request.form
        code = (f.get("project_code") or "").strip()
        name = (f.get("project_name") or "").strip() or None
        start_date = (f.get("start_date") or "").strip() or None
        if not code:
            flash("项目代号不能为空", "error")
            return render_template("admin_project_library_new.html", r=f)
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id FROM project_library WHERE project_code = ?", (code,))
        if cur.fetchone():
            conn.close()
            flash("该项目代号已存在，请使用编辑修改", "error")
            return render_template("admin_project_library_new.html", r=f)
        cur.execute(
            "INSERT INTO project_library (project_code, project_name, start_date) VALUES (?, ?, ?)",
            (code, name, start_date),
        )
        conn.commit()
        conn.close()
        flash("项目库条目已新增", "ok")
        return redirect(url_for("admin_project_library"))
    return render_template("admin_project_library_new.html", r={})


@app.route("/admin/project-library/<int:rid>/edit", methods=["GET", "POST"])
@login_required
def admin_project_library_edit(rid: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM project_library WHERE id = ?", (rid,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("项目库条目不存在", "error")
        return redirect(url_for("admin_project_library"))
    r0 = dict(row)

    if request.method == "POST":
        f = request.form
        code = (f.get("project_code") or "").strip()
        name = (f.get("project_name") or "").strip() or None
        start_date = (f.get("start_date") or "").strip() or None
        if not code:
            conn.close()
            flash("项目代号不能为空", "error")
            return render_template("admin_project_library_edit.html", r=r0)
        cur.execute("SELECT id FROM project_library WHERE project_code = ? AND id != ?", (code, rid))
        if cur.fetchone():
            conn.close()
            flash("该项目代号已被其他条目使用", "error")
            rep = dict(r0)
            rep.update(project_code=code, start_date=start_date)
            return render_template("admin_project_library_edit.html", r=rep)
        cur.execute(
            "UPDATE project_library SET project_code = ?, project_name = ?, start_date = ? WHERE id = ?",
            (code, name, start_date, rid),
        )
        conn.commit()
        conn.close()
        flash("项目库条目已更新", "ok")
        return redirect(url_for("admin_project_library"))

    conn.close()
    return render_template("admin_project_library_edit.html", r=r0)


@app.route("/admin")
@login_required
def admin_home():
    return render_template("admin_home.html", is_admin="admin" in g.roles)


def _read_md_section(md_path: str, start_marker: str, end_marker: str) -> str:
    """读取 markdown 文件中指定区间（纯文本展示用）。"""
    try:
        with open(md_path, "r", encoding="utf-8") as f:
            txt = f.read()
    except FileNotFoundError:
        return "未找到需求文档内容。"

    start_idx = txt.find(start_marker)
    if start_idx < 0:
        return "未找到起始标记。"
    end_idx = txt.find(end_marker, start_idx + len(start_marker))
    if end_idx < 0:
        end_idx = len(txt)
    return txt[start_idx:end_idx].strip()


def get_doc_templates() -> list[dict]:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, name, sort_order, template_file_path, is_system_sample FROM doc_templates ORDER BY sort_order, id"
    )
    rows = [dict(r) for r in cur.fetchall()]
    # 为“文件名/预览按钮可用性”提供前端所需字段
    for t in rows:
        tfp = t.get("template_file_path")
        if tfp:
            # template_file_path 建议存“文件名/相对路径”，此处统一按文件名展示与读取
            t["template_filename"] = os.path.basename(tfp)
            abs_path = os.path.join(TEMPLATE_FILES_DIR, t["template_filename"])
            t["template_has_file"] = os.path.exists(abs_path)
        else:
            t["template_filename"] = ""
            t["template_has_file"] = False
    conn.close()
    return rows


def get_doc_placeholders() -> list[dict]:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT id, placeholder_name, formula_text
           FROM doc_placeholders
           ORDER BY placeholder_name"""
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_detail_field_catalog() -> list[dict]:
    """详情页可用字段目录（按模块分组），供占位符公式引用插入。"""
    return [
        {
            "group": "挂网管理",
            "fields": [
                {"name": "项目代号", "key": "projectCode"},
                {"name": "项目名称", "key": "projectName"},
                {"name": "采购品名称（多组）", "key": "pname[]"},
                {"name": "型号规格（多组）", "key": "mSpec[]"},
                {"name": "单位（多组）", "key": "unit[]"},
                {"name": "数量（多组）", "key": "sl[]"},
                {"name": "交付日期（多组）", "key": "jfrq[]"},
                {"name": "采购类别-外购（☑/□）", "key": "category[1]"},
                {"name": "采购类别-外包（☑/□）", "key": "category[2]"},
                {"name": "执行方式-合同（☑/□）", "key": "execMode[1]"},
                {"name": "执行方式-非合同（☑/□）", "key": "execMode[2]"},
                {"name": "技术协议-有（☑/□）", "key": "techAt[1]"},
                {"name": "技术协议-无（☑/□）", "key": "techAt[2]"},
                {"name": "质保协议-有（☑/□）", "key": "warAt[1]"},
                {"name": "质保协议-无（☑/□）", "key": "warAt[2]"},
                {"name": "安全协议-有（☑/□）", "key": "safetyAgreement[1]"},
                {"name": "安全协议-无（☑/□）", "key": "safetyAgreement[2]"},
                {"name": "保密协议-有（☑/□）", "key": "securityAgreement[1]"},
                {"name": "保密协议-无（☑/□）", "key": "securityAgreement[2]"},
                {"name": "采购计划总表序号", "key": "planTableNo"},
                {"name": "采购计划金额（万元）", "key": "planAmountWan"},
                {"name": "源地验收", "key": "flagPreSite"},
                {"name": "入所验收", "key": "flagInbound"},
                {"name": "安装调试验收", "key": "flagInstall"},
                {"name": "质保到期验收", "key": "flagWarranty"},
                {"name": "挂网单编号", "key": "tenderNo"},
                {"name": "挂网结束日期", "key": "tenderEndDate"},
                {"name": "采购风险", "key": "riskText"},
                {"name": "规避措施", "key": "mitigationText"},
                {"name": "项目状态", "key": "status"},
            ],
        },
        {
            "group": "采购申请表",
            "fields": [
                {"name": "是否属于固定资产", "key": "fixedAsset"},
                {"name": "采购模式", "key": "procureMode"},
                {"name": "单一来源", "key": "singleSource"},
                {"name": "信息发布", "key": "publishChannel"},
                {"name": "编制采购实施方案", "key": "buildImplPlan"},
                {"name": "选用第三方服务代理机构", "key": "thirdPartyAgent"},
                {"name": "涉密采购", "key": "classifiedProcure"},
                {"name": "包装运输要求", "key": "packReq"},
                {"name": "验收要求", "key": "acceptReq"},
            ],
        },
        {
            "group": "挂网结果（报价）",
            "fields": [
                {"name": "推荐供应商", "key": "recommendedSupplierId"},
                {"name": "最终供方", "key": "finalSupplierId"},
                {"name": "报价表-供方名称（多行）", "key": "tenderQuotes[].supplierName"},
                {"name": "报价表-报价（多行）", "key": "tenderQuotes[].quote"},
                {"name": "报价表-联系人（多行）", "key": "tenderQuotes[].contact"},
                {"name": "报价表-联系电话（多行）", "key": "tenderQuotes[].phone"},
                {"name": "报价表-合格供方编号（多行）", "key": "tenderQuotes[].qualifiedNo"},
            ],
        },
        {
            "group": "合同管理",
            "fields": [
                {"name": "合同额", "key": "contractAmount"},
                {"name": "审定价", "key": "assessedPrice"},
                {"name": "合同签订日期", "key": "contractSignDate"},
                {"name": "验收依据", "key": "acceptBasis"},
                {"name": "质保开始节点", "key": "warrantyStartNode"},
                {"name": "质保期限（年）", "key": "warrantyYears"},
                {"name": "付款方式", "key": "paymentMethod"},
                {"name": "付款节点-节点名称（多行）", "key": "paymentNodes[].nodeLabel"},
                {"name": "付款节点-比例%（多行）", "key": "paymentNodes[].ratio"},
                {"name": "付款节点-金额（多行，合同额×比例）", "key": "paymentNodes[].amount"},
                {"name": "付款节点-支付日期（多行）", "key": "paymentNodes[].payDate"},
                {"name": "付款节点-报销日期（多行）", "key": "paymentNodes[].reimburseDate"},
            ],
        },
        {
            "group": "验收管理",
            "fields": [
                {"name": "源地验收-验收时间", "key": "acceptSourceTime"},
                {"name": "源地验收-验收地点", "key": "acceptSourcePlace"},
                {"name": "源地验收-源地验收单号", "key": "acceptSourceDocNo"},
                {"name": "入所验收-验收时间", "key": "acceptInboundTime"},
                {"name": "入所验收-验收地点", "key": "acceptInboundPlace"},
                {"name": "入所验收-检验记录", "key": "acceptInboundRecord"},
                {"name": "入所验收-文件资料", "key": "acceptInboundFiles"},
                {"name": "入所验收-检验结论", "key": "acceptInboundConclusion"},
                {"name": "入所验收-入所验收单号", "key": "acceptInboundDocNo"},
                {"name": "安装调试验收-验收时间", "key": "acceptInstallTime"},
                {"name": "安装调试验收-验收地点", "key": "acceptInstallPlace"},
                {"name": "安装调试验收-使用部门", "key": "acceptInstallDept"},
                {"name": "安装调试验收-设备状态", "key": "acceptInstallState"},
                {"name": "安装调试验收-验收依据", "key": "acceptInstallBasis"},
                {"name": "安装调试验收-检验记录", "key": "acceptInstallRecord"},
                {"name": "安装调试验收-检验结论", "key": "acceptInstallConclusion"},
                {"name": "安装调试验收-安装调试验收单号", "key": "acceptInstallDocNo"},
                {"name": "质保到期验收-使用部门", "key": "acceptWarrantyDept"},
                {"name": "质保到期验收-质保到期验收单号", "key": "acceptWarrantyDocNo"},
                {"name": "生产过程见证点（多条）", "key": "witnessPoints[]"},
            ],
        },
        {
            "group": "付款管理",
            "fields": [
                {"name": "开户行", "key": "payBank"},
                {"name": "账号", "key": "payAccount"},
                {"name": "联行号", "key": "payCnaps"},
            ],
        },
    ]


@app.route("/admin/template-library")
@login_required
def admin_template_library():
    # 归纳系统内“可生成文件”的按钮种类（与 project_detail 里的 export_doc kind 保持一致）
    export_kinds = [
        {"kind": "tender", "label": "生成挂网管理单（文本）"},
        {"kind": "purchase", "label": "打印采购申请表"},
    ]

    # 为每个 kind 自动确保存在“绑定模板块”
    # 这样页面只需按 kind 显示一行：文件名 + 上传/预览，即可落盘并用于后续导出。
    conn = get_db()
    cur = conn.cursor()
    kind_rows: list[dict] = []

    for ek in export_kinds:
        cur.execute("SELECT template_id FROM doc_template_kind_binds WHERE kind = ?", (ek["kind"],))
        row = cur.fetchone()
        tid = row[0] if row else None

        if not tid:
            # 创建一个新的模板块（每个导出按钮对应一个模板块）
            cur.execute(
                """INSERT INTO doc_templates (name, sort_order, template_file_path, is_system_sample)
                   VALUES (?,?,?,?)""",
                (ek["label"], 0, None, 0),
            )
            tid = cur.lastrowid
            cur.execute(
                """INSERT INTO doc_template_kind_binds (kind, template_id)
                   VALUES (?,?)
                   ON CONFLICT(kind) DO UPDATE SET
                     template_id=excluded.template_id,
                     updated_at=datetime('now','localtime')""",
                (ek["kind"], tid),
            )

        cur.execute(
            "SELECT id, name, sort_order, template_file_path, is_system_sample FROM doc_templates WHERE id = ?",
            (tid,),
        )
        tr = cur.fetchone()
        tpl = dict(tr) if tr else {}

        tfp = tpl.get("template_file_path")
        if tfp:
            tpl["template_filename"] = os.path.basename(tfp)
            tpl["template_has_file"] = os.path.exists(os.path.join(TEMPLATE_FILES_DIR, tpl["template_filename"]))
        else:
            tpl["template_filename"] = ""
            tpl["template_has_file"] = False

        kind_rows.append({"kind": ek["kind"], "label": ek["label"], "tpl": tpl})

    conn.commit()
    conn.close()

    return render_template("admin_template_library.html", kind_rows=kind_rows)


_ALLOWED_TEMPLATE_UPLOAD_EXT = frozenset({".docx", ".doc", ".rtf", ".txt", ".pdf"})


def _sanitize_client_upload_basename(client_filename: str, ext: str) -> str:
    """使用上传文件的原始文件名（可含中文），去掉路径与 Windows 非法字符。"""
    name = os.path.basename((client_filename or "").replace("\\", "/").replace("\x00", ""))
    if not name or name in (".", ".."):
        return f"template{ext}"
    stem, client_ext = os.path.splitext(name)
    use_ext = (client_ext or ext).lower()
    if use_ext not in _ALLOWED_TEMPLATE_UPLOAD_EXT:
        use_ext = ext
    illegal = '<>:"/\\|?*'
    for ch in illegal:
        stem = stem.replace(ch, "_")
    stem = stem.rstrip(" .") or "template"
    return stem + use_ext


def _disambiguate_template_save_name(
    candidate: str,
    old_basename: str | None,
    used_by_others: set[str],
) -> str:
    """与其它模板已占用名或磁盘上无关文件冲突时，在主干后加短随机串。"""

    def _free(name: str) -> bool:
        if name in used_by_others:
            return False
        if old_basename and name == old_basename:
            return True
        return not os.path.exists(os.path.join(TEMPLATE_FILES_DIR, name))

    if _free(candidate):
        return candidate
    stem, ext = os.path.splitext(candidate)
    for _ in range(50):
        alt = f"{stem}_{uuid4().hex[:8]}{ext}"
        if _free(alt):
            return alt
    return f"{stem}_{uuid4().hex}{ext}"


@app.route("/admin/template-library/upload/<int:tid>", methods=["POST"])
@login_required
def admin_template_upload(tid: int):
    file = request.files.get("template_file")
    if not file or not file.filename:
        flash("请先选择模板文件后再上传", "error")
        return redirect(url_for("admin_template_library"))

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in _ALLOWED_TEMPLATE_UPLOAD_EXT:
        flash("不支持的文件类型：仅支持 .docx/.doc/.rtf/.txt/.pdf", "error")
        return redirect(url_for("admin_template_library"))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM doc_templates WHERE id = ?", (tid,))
    if cur.fetchone() is None:
        conn.close()
        flash("模板不存在", "error")
        return redirect(url_for("admin_template_library"))

    cur.execute("SELECT id, template_file_path FROM doc_templates")
    old_basename = None
    used_by_others: set[str] = set()
    for oid, tfp in cur.fetchall():
        if not tfp or not str(tfp).strip():
            continue
        bn = os.path.basename(tfp)
        if oid == tid:
            old_basename = bn
        else:
            used_by_others.add(bn)

    candidate = _sanitize_client_upload_basename(file.filename, ext)
    save_basename = _disambiguate_template_save_name(
        candidate, old_basename, used_by_others
    )
    save_path = os.path.join(TEMPLATE_FILES_DIR, save_basename)
    file.save(save_path)

    cur.execute("UPDATE doc_templates SET template_file_path=? WHERE id=?", (save_basename, tid))
    conn.commit()
    conn.close()

    if old_basename and old_basename != save_basename:
        old_path = os.path.join(TEMPLATE_FILES_DIR, old_basename)
        if os.path.isfile(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass

    flash("模板文件上传成功", "ok")
    return redirect(url_for("admin_template_library"))


@app.route("/admin/template-library/preview/<int:tid>")
@login_required
def admin_template_preview(tid: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT template_file_path FROM doc_templates WHERE id = ?", (tid,))
    row = cur.fetchone()
    conn.close()

    if not row:
        flash("模板不存在", "error")
        return redirect(url_for("admin_template_library"))

    tfp = row[0]
    if not tfp:
        flash("该模板尚未上传文件", "error")
        return redirect(url_for("admin_template_library"))

    # tfp 在本实现中存“模板文件名”（不含目录）
    filename = os.path.basename(tfp)
    abs_path = os.path.join(TEMPLATE_FILES_DIR, filename)
    if not os.path.exists(abs_path):
        flash("模板文件不存在（可能已被删除）", "error")
        return redirect(url_for("admin_template_library"))

    return send_from_directory(
        TEMPLATE_FILES_DIR,
        filename,
        as_attachment=False,
        download_name=filename,
    )


@app.route("/admin/template-library/bind/save", methods=["POST"])
@login_required
def admin_template_bind_save():
    export_kinds = ["tender", "purchase"]
    conn = get_db()
    cur = conn.cursor()
    for kind in export_kinds:
        tid_raw = (request.form.get(f"{kind}_template_id") or "").strip()
        tid = int(tid_raw) if tid_raw.isdigit() else None
        cur.execute(
            """
            INSERT INTO doc_template_kind_binds (kind, template_id)
            VALUES (?,?)
            ON CONFLICT(kind) DO UPDATE SET
              template_id=excluded.template_id,
              updated_at=datetime('now','localtime')
            """,
            (kind, tid),
        )
    conn.commit()
    conn.close()
    flash("生成按钮映射已保存", "ok")
    return redirect(url_for("admin_template_library"))


@app.route("/admin/placeholders")
@login_required
def admin_placeholders():
    placeholders = get_doc_placeholders()
    field_catalog = get_detail_field_catalog()
    return render_template(
        "admin_placeholders.html", placeholders=placeholders, field_catalog=field_catalog
    )


@app.route("/admin/placeholders/save", methods=["POST"])
@login_required
def admin_placeholder_save():
    wa = wants_ajax()
    placeholder_name = (request.form.get("placeholder_name") or "").strip()
    formula_text = (request.form.get("formula_text") or "").strip()

    if not placeholder_name:
        if wa:
            return ajax_jsonify(False, "占位符名称不能为空", 400)
        flash("占位符名称不能为空", "error")
        return redirect(url_for("admin_placeholders"))

    conn = get_db()
    cur = conn.cursor()
    today = date.today().isoformat()
    cur.execute(
        """
        INSERT INTO doc_placeholders (placeholder_name, formula_text, created_at, updated_at)
        VALUES (?,?,?,?)
        ON CONFLICT(placeholder_name) DO UPDATE
          SET formula_text=excluded.formula_text,
              updated_at=excluded.updated_at
        """,
        (placeholder_name, formula_text, today, today),
    )
    conn.commit()
    placeholders = get_doc_placeholders()
    conn.close()

    if wa:
        return ajax_jsonify(
            True,
            "占位符已保存（如已存在则更新公式）",
            placeholders=placeholders,
        )
    flash("占位符已保存", "ok")
    return redirect(url_for("admin_placeholders"))


def _ctx_binary_choice(
    base_key: str, selected: str | None, option_labels: tuple[str, str]
) -> dict[str, str]:
    """两项互斥选择：{base[i]} → 「选项 ☑/□」。"""
    sel = (selected or "").strip()
    out: dict[str, str] = {}
    for i, lab in enumerate(option_labels, start=1):
        mark = "☑" if sel == lab else "□"
        out[f"{base_key}[{i}]"] = f"{lab} {mark}"
    return out


def _ctx_yes_no(base_key: str, checked: int | bool | None) -> dict[str, str]:
    """勾选类「有/无」两档：{base[1]} 为「有」，{base[2]} 为「无」；勾选时 有☑、无□，未勾选时相反。"""
    ok = bool(checked)
    return {
        f"{base_key}[1]": f"有 {'☑' if ok else '□'}",
        f"{base_key}[2]": f"无 {'□' if ok else '☑'}",
    }


@app.route("/project/<int:pid>/export/<kind>")
@login_required
def export_doc(pid: int, kind: str):
    """导出挂网/采购申请文档。

    kind == 'tender' 时仍使用简易文本导出；
    kind == 'purchase' 时若已在“文件生成管理”上传对应模板，则使用 Word 模板生成。
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute(SQL_PROJECT_BY_ID_WITH_LIB_NAME, (pid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        flash("项目不存在", "error")
        return redirect(url_for("index"))
    proj = dict(row)
    if not user_can_view_project(g.user_id, g.roles, proj):
        flash("无权访问", "error")
        return redirect(url_for("index"))

    safe_item = (proj.get("purchase_item_name") or "").replace("/", "_").replace("\\", "_")

    if kind == "tender":
        # 仍按原先的纯文本导出
        text = (
            "挂网管理单\n"
            f"项目代号：{proj['project_code']}\n"
            f"采购品：{proj['purchase_item_name']}\n"
            f"挂网结束日期：{proj.get('tender_end_date') or ''}\n"
        )
        name = f"挂网管理_{proj['project_code']}_{safe_item}.txt"
        out_path = os.path.join(GENERATED_FILES_DIR, name)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        return send_from_directory(
            GENERATED_FILES_DIR,
            name,
            as_attachment=True,
            download_name=name,
            mimetype="text/plain; charset=utf-8",
        )

    if kind in ("purchase", "purchase_apply"):
        bind_kind = "purchase" if kind == "purchase_apply" else kind
        # 优先使用“文件生成管理”里的按钮映射绑定的模板块
        tpl = None
        conn2 = get_db()
        cur2 = conn2.cursor()
        cur2.execute("SELECT template_id FROM doc_template_kind_binds WHERE kind = ?", (bind_kind,))
        b = cur2.fetchone()
        tpl_id = b[0] if b else None
        if tpl_id:
            cur2.execute(
                "SELECT id, name, sort_order, template_file_path, is_system_sample FROM doc_templates WHERE id = ?",
                (tpl_id,),
            )
            tr = cur2.fetchone()
            if tr:
                tpl = dict(tr)
                tfp = tpl.get("template_file_path")
                if tfp:
                    tpl["template_filename"] = os.path.basename(tfp)
                    tpl["template_has_file"] = os.path.exists(
                        os.path.join(TEMPLATE_FILES_DIR, tpl["template_filename"])
                    )
                else:
                    tpl["template_filename"] = ""
                    tpl["template_has_file"] = False
        conn2.close()

        if (not tpl or not tpl.get("template_has_file")):
            # 回退：任意一个已上传文件的模板
            for t in get_doc_templates():
                if t.get("template_has_file"):
                    tpl = t
                    break

        if tpl and tpl.get("template_filename") and tpl.get("template_has_file"):
            # 使用 docx 模板生成
            tpl_filename = tpl["template_filename"]
            tpl_path = os.path.join(TEMPLATE_FILES_DIR, tpl_filename)
            if os.path.exists(tpl_path):
                doc = Document(tpl_path)

                # 构建用于替换的上下文（仅覆盖当前实现中常用字段）
                cat = proj.get("category") or "外购"
                exec_m = proj.get("exec_mode") or "合同"
                purchase_items = json_loads(proj.get("purchase_items"), None) or [
                    {
                        "purchase_item_name": proj.get("purchase_item_name") or "",
                        "model_spec": proj.get("model_spec") or "",
                        "unit": proj.get("unit") or "",
                        "quantity": proj.get("quantity"),
                        "delivery_date": proj.get("delivery_date") or "",
                    }
                ]
                first_item = purchase_items[0] if purchase_items else {
                    "purchase_item_name": proj.get("purchase_item_name") or "",
                    "model_spec": proj.get("model_spec") or "",
                    "unit": proj.get("unit") or "",
                    "quantity": proj.get("quantity"),
                    "delivery_date": proj.get("delivery_date") or "",
                }
                ctx: dict[str, str] = {
                    "projectCode": proj.get("project_code") or "",
                    "projectName": proj.get("project_name") or "",
                    # 兼容旧占位符：仍暴露单值字段，取第一组
                    "purchaseItemName": first_item.get("purchase_item_name") or "",
                    "modelSpec": first_item.get("model_spec") or "",
                    "unit": first_item.get("unit") or "",
                    "sl": first_item.get("quantity") or "",
                    "jfrq": first_item.get("delivery_date") or "",
                    "riskText": risk_marks_text(parse_risk_selected(proj.get("risk_text")) or ["进度风险"]),
                    "planTableNo": proj.get("plan_table_no") or "",
                    "mitigationText": proj.get("mitigation_text") or "",
                    "category": cat,
                    "execMode": exec_m,
                    "contractAmount": proj.get("contract_amount") or "",
                    "assessedPrice": proj.get("assessed_price") or "",
                }
                apply_data = get_purchase_apply_defaults(
                    json_loads(proj.get("purchase_apply_form"), {})
                )
                ctx.update(
                    {
                        "fixedAsset": "是" if apply_data.get("fixed_asset") == "1" else "否",
                        "procureMode": apply_data.get("procure_mode") or "",
                        "singleSource": "是" if apply_data.get("single_source") == "1" else "否",
                        "publishChannel": apply_data.get("publish_channel") or "",
                        "buildImplPlan": "是" if apply_data.get("build_impl_plan") == "1" else "否",
                        "thirdPartyAgent": "是" if apply_data.get("third_party_agent") == "1" else "否",
                        "classifiedProcure": "是" if apply_data.get("classified_procure") == "1" else "否",
                        "packReq": apply_data.get("pack_req") or "",
                        "acceptReq": apply_data.get("accept_req") or "",
                    }
                )
                # 新多组占位符：pname[i]/mSpec[i]/unit[i]/sl[i]/jfrq[i]
                ctx.update(_ctx_purchase_items(purchase_items))
                ctx.update(_ctx_binary_choice("category", cat, ("外购", "外包")))
                ctx.update(_ctx_binary_choice("execMode", exec_m, ("合同", "非合同")))
                ctx.update(_ctx_yes_no("techAt", proj.get("tech_agreement")))
                ctx.update(_ctx_yes_no("warAt", proj.get("warranty_agreement")))
                ctx.update(_ctx_yes_no("safetyAgreement", proj.get("safety_agreement")))
                ctx.update(
                    _ctx_yes_no("securityAgreement", proj.get("security_agreement"))
                )

                # 简单字符串级替换：遍历段落与表格单元格（长键先替换，避免与短键冲突）
                def _replace_in_text(text: str) -> str:
                    if not text:
                        return text
                    for k, v in sorted(ctx.items(), key=lambda kv: len(kv[0]), reverse=True):
                        text = text.replace(
                            "{" + k + "}", str(v) if v is not None else ""
                        )
                    # 多组采购品：支持任意下标（如 {pname[3]}）；超出组数替换为空
                    def _array_repl(m):
                        base = m.group(1)
                        idx = int(m.group(2)) - 1
                        if idx < 0 or idx >= len(purchase_items):
                            return ""
                        it = purchase_items[idx] or {}
                        mapping = {
                            "pname": it.get("purchase_item_name"),
                            "mSpec": it.get("model_spec"),
                            "unit": it.get("unit"),
                            "sl": it.get("quantity"),
                            "jfrq": it.get("delivery_date"),
                        }
                        val = mapping.get(base)
                        return "" if val is None else str(val)

                    text = re.sub(r"\{(pname|mSpec|unit|sl|jfrq)\[(\d+)\]\}", _array_repl, text)
                    return text

                for p in doc.paragraphs:
                    if "{" in p.text:
                        new_text = _replace_in_text(p.text)
                        if new_text != p.text:
                            for r in list(p.runs):
                                r.text = ""
                            p.add_run(new_text)

                for tbl in doc.tables:
                    for row in tbl.rows:
                        for cell in row.cells:
                            for p in cell.paragraphs:
                                if "{" in p.text:
                                    new_text = _replace_in_text(p.text)
                                    if new_text != p.text:
                                        for r in list(p.runs):
                                            r.text = ""
                                        p.add_run(new_text)

                out_name = f"采购申请_{proj['project_code']}_{safe_item}.docx"
                out_path = os.path.join(GENERATED_FILES_DIR, out_name)
                doc.save(out_path)
                return send_from_directory(
                    GENERATED_FILES_DIR,
                    out_name,
                    as_attachment=True,
                    download_name=out_name,
                    mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )

        # 若没有可用模板文件，则回退到文本导出
        text = (
            "采购申请单\n"
            f"项目代号：{proj['project_code']}\n"
            f"采购品：{proj['purchase_item_name']}\n"
        )
        name = f"采购申请_{proj['project_code']}_{safe_item}.txt"
        out_path = os.path.join(GENERATED_FILES_DIR, name)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        return send_from_directory(
            GENERATED_FILES_DIR,
            name,
            as_attachment=True,
            download_name=name,
            mimetype="text/plain; charset=utf-8",
        )

    # 其他 kind：回退到详情页
    return redirect(url_for("project_detail", pid=pid))


@app.route("/project/<int:pid>/delete", methods=["POST"])
@login_required
def project_delete(pid: int):
    if "admin" not in g.roles:
        flash("仅管理员可删除项目", "error")
        return redirect(url_for("index"))
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM projects WHERE id = ?", (pid,))
    conn.commit()
    conn.close()
    flash("已删除", "ok")
    return redirect(url_for("index"))


if __name__ == "__main__":
    os.makedirs(os.path.join(os.path.dirname(__file__), "data"), exist_ok=True)
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
