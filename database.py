# -*- coding: utf-8 -*-
"""SQLite 数据库初始化与连接（需求文档第 7 章）"""
import json
import os
import sqlite3
from datetime import date

from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "app.db")


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            display_name TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS user_roles (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            PRIMARY KEY (user_id, role)
        );

        CREATE TABLE IF NOT EXISTS user_project_scopes (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            project_code TEXT NOT NULL,
            PRIMARY KEY (user_id, project_code)
        );

        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            contact TEXT,
            phone TEXT,
            qualified INTEGER DEFAULT 0,
            qualified_no TEXT,
            bank TEXT,
            account TEXT,
            cnaps TEXT
        );

        CREATE TABLE IF NOT EXISTS project_library (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_code TEXT NOT NULL UNIQUE,
            project_name TEXT,
            start_date TEXT
        );

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_code TEXT NOT NULL,
            purchase_item_name TEXT NOT NULL,
            model_spec TEXT,
            unit TEXT,
            quantity REAL,
            delivery_date TEXT,
            purchase_items TEXT,
            quote_mode TEXT DEFAULT '询价',
            ecom_supplier_name TEXT,
            ecom_unit_prices TEXT,
            purchase_apply_form TEXT,
            category TEXT,
            exec_mode TEXT,
            tech_agreement INTEGER DEFAULT 0,
            warranty_agreement INTEGER DEFAULT 0,
            safety_agreement INTEGER DEFAULT 0,
            security_agreement INTEGER DEFAULT 0,
            criteria_agreement INTEGER DEFAULT 0,
            plan_table_no TEXT,
            plan_amount_wan REAL,
            flag_pre_site INTEGER DEFAULT 0,
            flag_inbound INTEGER DEFAULT 1,
            flag_install INTEGER DEFAULT 0,
            flag_warranty INTEGER DEFAULT 1,
            tender_no TEXT,
            tender_end_date TEXT,
            risk_text TEXT,
            mitigation_text TEXT,
            final_supplier_id INTEGER REFERENCES suppliers(id),
            recommended_supplier_id INTEGER REFERENCES suppliers(id),
            status TEXT NOT NULL DEFAULT '挂网中',
            purchaser_user_id INTEGER REFERENCES users(id),
            created_at TEXT NOT NULL,
            contract_amount REAL,
            assessed_price REAL,
            contract_sign_date TEXT,
            accept_basis TEXT,
            warranty_start_node TEXT,
            warranty_years REAL,
            payment_method TEXT,
            pay_bank TEXT,
            pay_account TEXT,
            pay_cnaps TEXT,
            accept_source TEXT,
            accept_inbound TEXT,
            accept_install TEXT,
            accept_warranty TEXT,
            witness_points TEXT,
            quality_control_points TEXT
        );

        CREATE TABLE IF NOT EXISTS tender_quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
            quote REAL,
            contact TEXT,
            phone TEXT,
            qualified_no TEXT,
            sort_order INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS payment_nodes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            sort_order INTEGER DEFAULT 0,
            node_label TEXT,
            ratio REAL,
            amount REAL,
            pay_date TEXT,
            reimburse_date TEXT
        );

        CREATE TABLE IF NOT EXISTS doc_templates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            template_file_path TEXT,
            is_system_sample INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS doc_template_placeholders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id INTEGER NOT NULL REFERENCES doc_templates(id) ON DELETE CASCADE,
            placeholder_name TEXT NOT NULL,
            formula_text TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT,
            UNIQUE (template_id, placeholder_name)
        );

        CREATE TABLE IF NOT EXISTS doc_placeholders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            placeholder_name TEXT NOT NULL UNIQUE,
            formula_text TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_projects_code ON projects(project_code);
        CREATE INDEX IF NOT EXISTS idx_projects_created ON projects(created_at);
        CREATE INDEX IF NOT EXISTS idx_projects_purchaser ON projects(purchaser_user_id);
        CREATE INDEX IF NOT EXISTS idx_scopes_user ON user_project_scopes(user_id, project_code);
        CREATE INDEX IF NOT EXISTS idx_project_library_code ON project_library(project_code);
        """
    )
    conn.commit()

    cur.execute(
        """CREATE TABLE IF NOT EXISTS app_meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )"""
    )
    cur.execute("SELECT 1 FROM app_meta WHERE key = 'migration_acceptance_default_v1'")
    if cur.fetchone() is None:
        cur.execute(
            """UPDATE projects SET flag_inbound = 1, flag_warranty = 1
               WHERE IFNULL(flag_pre_site, 0) = 0 AND IFNULL(flag_inbound, 0) = 0
                 AND IFNULL(flag_install, 0) = 0 AND IFNULL(flag_warranty, 0) = 0"""
        )
        cur.execute(
            "INSERT INTO app_meta (key, value) VALUES ('migration_acceptance_default_v1', '1')"
        )
        conn.commit()

    # 迁移：项目库增加项目名称字段
    cur.execute("PRAGMA table_info(project_library)")
    colnames = [r["name"] for r in cur.fetchall()]
    if "project_name" not in colnames:
        cur.execute("ALTER TABLE project_library ADD COLUMN project_name TEXT")
        conn.commit()

    # 迁移：projects.project_code 不再保持唯一（同一代号可对应多个采购品）
    cur.execute(
        "SELECT 1 FROM app_meta WHERE key = 'migration_projects_code_unique_removed_v1'"
    )
    if cur.fetchone() is None:
        conn.execute("PRAGMA foreign_keys = OFF")
        cur.execute(
            """
            CREATE TABLE projects_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_code TEXT NOT NULL,
                purchase_item_name TEXT NOT NULL,
                model_spec TEXT,
                unit TEXT,
                quantity REAL,
                delivery_date TEXT,
                purchase_items TEXT,
                quote_mode TEXT DEFAULT '询价',
                ecom_supplier_name TEXT,
                ecom_unit_prices TEXT,
                category TEXT,
                exec_mode TEXT,
                tech_agreement INTEGER DEFAULT 0,
                warranty_agreement INTEGER DEFAULT 0,
                safety_agreement INTEGER DEFAULT 0,
                security_agreement INTEGER DEFAULT 0,
                criteria_agreement INTEGER DEFAULT 0,
                plan_table_no TEXT,
                plan_amount_wan REAL,
                flag_pre_site INTEGER DEFAULT 0,
                flag_inbound INTEGER DEFAULT 1,
                flag_install INTEGER DEFAULT 0,
                flag_warranty INTEGER DEFAULT 1,
                tender_no TEXT,
                tender_end_date TEXT,
                risk_text TEXT,
                mitigation_text TEXT,
                final_supplier_id INTEGER REFERENCES suppliers(id),
                recommended_supplier_id INTEGER REFERENCES suppliers(id),
                status TEXT NOT NULL DEFAULT '挂网中',
                purchaser_user_id INTEGER REFERENCES users(id),
                created_at TEXT NOT NULL,
                contract_amount REAL,
                assessed_price REAL,
                contract_sign_date TEXT,
                accept_basis TEXT,
                warranty_start_node TEXT,
                warranty_years REAL,
                payment_method TEXT,
                pay_bank TEXT,
                pay_account TEXT,
                pay_cnaps TEXT,
                accept_source TEXT,
                accept_inbound TEXT,
                accept_install TEXT,
                accept_warranty TEXT,
                witness_points TEXT
            );
            """
        )
        cur.execute(
            """
            INSERT INTO projects_new (
                id,
                project_code,
                purchase_item_name,
                model_spec,
                unit,
                quantity,
                delivery_date,
                category,
                exec_mode,
                tech_agreement,
                warranty_agreement,
                safety_agreement,
                security_agreement,
                plan_table_no,
                plan_amount_wan,
                flag_pre_site,
                flag_inbound,
                flag_install,
                flag_warranty,
                tender_no,
                tender_end_date,
                risk_text,
                mitigation_text,
                final_supplier_id,
                recommended_supplier_id,
                status,
                purchaser_user_id,
                created_at,
                contract_amount,
                assessed_price,
                contract_sign_date,
                accept_basis,
                warranty_start_node,
                warranty_years,
                payment_method,
                pay_bank,
                pay_account,
                pay_cnaps,
                accept_source,
                accept_inbound,
                accept_install,
                accept_warranty,
                witness_points
            )
            SELECT
                id,
                project_code,
                purchase_item_name,
                model_spec,
                unit,
                quantity,
                delivery_date,
                category,
                exec_mode,
                tech_agreement,
                warranty_agreement,
                safety_agreement,
                security_agreement,
                plan_table_no,
                plan_amount_wan,
                flag_pre_site,
                flag_inbound,
                flag_install,
                flag_warranty,
                tender_no,
                tender_end_date,
                risk_text,
                mitigation_text,
                final_supplier_id,
                recommended_supplier_id,
                status,
                purchaser_user_id,
                created_at,
                contract_amount,
                assessed_price,
                contract_sign_date,
                accept_basis,
                warranty_start_node,
                warranty_years,
                payment_method,
                pay_bank,
                pay_account,
                pay_cnaps,
                accept_source,
                accept_inbound,
                accept_install,
                accept_warranty,
                witness_points
            FROM projects
            """
        )
        cur.execute("DROP TABLE projects")
        cur.execute("ALTER TABLE projects_new RENAME TO projects")
        conn.execute("PRAGMA foreign_keys = ON")

        # 重建索引（projects 重建后可能丢失）
        cur.execute("CREATE INDEX IF NOT EXISTS idx_projects_code ON projects(project_code)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_projects_created ON projects(created_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_projects_purchaser ON projects(purchaser_user_id)")

        cur.execute(
            "INSERT INTO app_meta (key, value) VALUES ('migration_projects_code_unique_removed_v1', '1')"
        )
        conn.commit()

    # 迁移：projects 增加 purchase_items（用于支持多采购品组）
    cur.execute("PRAGMA table_info(projects)")
    colnames = [r["name"] for r in cur.fetchall()]
    if "purchase_items" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN purchase_items TEXT")
        conn.commit()
    if "quote_mode" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN quote_mode TEXT DEFAULT '询价'")
        conn.commit()
    if "ecom_supplier_name" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN ecom_supplier_name TEXT")
        conn.commit()
    if "ecom_unit_prices" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN ecom_unit_prices TEXT")
        conn.commit()
    if "purchase_apply_form" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN purchase_apply_form TEXT")
        conn.commit()
    if "quality_control_points" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN quality_control_points TEXT")
        conn.commit()
    if "criteria_agreement" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN criteria_agreement INTEGER DEFAULT 0")
        conn.commit()
    if "flag_arrival" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN flag_arrival INTEGER DEFAULT 0")
        conn.commit()
    if "accept_arrival" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN accept_arrival TEXT")
        conn.commit()
    if "engineering_settlement" not in colnames:
        cur.execute("ALTER TABLE projects ADD COLUMN engineering_settlement INTEGER DEFAULT 0")
        conn.commit()

    # 迁移：payment_nodes 旧版 node_key -> sort_order + node_label
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='payment_nodes'")
    if cur.fetchone():
        cur.execute("PRAGMA table_info(payment_nodes)")
        pn_cols = {r["name"] for r in cur.fetchall()}
        if "node_label" not in pn_cols:
            cur.execute("ALTER TABLE payment_nodes RENAME TO payment_nodes_legacy")
            cur.execute(
                """
                CREATE TABLE payment_nodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    sort_order INTEGER DEFAULT 0,
                    node_label TEXT,
                    ratio REAL,
                    amount REAL,
                    pay_date TEXT,
                    reimburse_date TEXT
                )
                """
            )
            if "node_key" in pn_cols:
                cur.execute(
                    """
                    INSERT INTO payment_nodes (id, project_id, sort_order, node_label, ratio, amount, pay_date, reimburse_date)
                    SELECT id, project_id, COALESCE(node_key, 0),
                           CASE WHEN node_key IS NOT NULL THEN '节点' || CAST(node_key AS TEXT) ELSE '' END,
                           ratio, amount, pay_date, reimburse_date
                    FROM payment_nodes_legacy
                    """
                )
            cur.execute("DROP TABLE payment_nodes_legacy")
            conn.commit()

    # 初始化：默认模板块（示例），用于占位符与公式库管理
    cur.execute("SELECT COUNT(*) FROM doc_templates")
    if cur.fetchone()[0] == 0:
        today = date.today().isoformat()
        cur.execute(
            """
            INSERT INTO doc_templates (name, sort_order, template_file_path, is_system_sample, created_at)
            VALUES (?,?,?,?,?)
            """,
            ("示例模板块一", 0, None, 1, today),
        )
        conn.commit()

    # 迁移：模板相关表补列（兼容旧库）
    cur.execute("PRAGMA table_info(doc_template_placeholders)")
    ph_cols = {r["name"] for r in cur.fetchall()} if cur.description else set()
    if ph_cols:
        if "created_at" not in ph_cols:
            cur.execute("ALTER TABLE doc_template_placeholders ADD COLUMN created_at TEXT")
        if "updated_at" not in ph_cols:
            cur.execute("ALTER TABLE doc_template_placeholders ADD COLUMN updated_at TEXT")
        if "formula_text" not in ph_cols:
            cur.execute("ALTER TABLE doc_template_placeholders ADD COLUMN formula_text TEXT")
        conn.commit()

    # 迁移：占位符从“按模板”迁移为“全局通用”
    cur.execute("SELECT 1 FROM app_meta WHERE key = 'migration_doc_placeholders_global_v1'")
    if cur.fetchone() is None:
        today = date.today().isoformat()
        # 先尝试从旧表去重导入（同名占位符取任意非空公式）
        try:
            cur.execute(
                """
                INSERT OR IGNORE INTO doc_placeholders (placeholder_name, formula_text, created_at, updated_at)
                SELECT placeholder_name,
                       MAX(COALESCE(formula_text,'')) AS formula_text,
                       ?,
                       ?
                FROM doc_template_placeholders
                GROUP BY placeholder_name
                """,
                (today, today),
            )
            conn.commit()
        except Exception:
            # 若旧表不存在或结构异常则忽略
            pass
        cur.execute(
            "INSERT INTO app_meta (key, value) VALUES ('migration_doc_placeholders_global_v1', '1')"
        )
        conn.commit()

    # 默认管理员（若库为空）
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        today = date.today().isoformat()
        cur.execute(
            "INSERT INTO users (username, password_hash, display_name, created_at) VALUES (?,?,?,?)",
            ("admin", generate_password_hash("admin123"), "系统管理员", today),
        )
        uid = cur.lastrowid
        cur.execute("INSERT INTO user_roles (user_id, role) VALUES (?,?)", (uid, "admin"))
        cur.execute("INSERT INTO user_roles (user_id, role) VALUES (?,?)", (uid, "purchaser"))
        conn.commit()

    # 初始化：状态示例数据（仅一次）
    cur.execute("SELECT 1 FROM app_meta WHERE key = 'seed_status_cases_v1'")
    if cur.fetchone() is None:
        today = date.today().isoformat()
        far = "2099-01-01"
        # 确保 demo 用户存在（默认管理员 id=1）
        purchaser_uid = 1

        def ins_proj(pname: str, status: str, **kwargs):
            cur.execute(
                """INSERT INTO projects (
                    project_code, purchase_item_name, category, exec_mode,
                    tender_end_date, quote_mode, ecom_unit_prices,
                    status, purchaser_user_id, created_at,
                    contract_amount, contract_sign_date,
                    flag_pre_site, flag_arrival, flag_inbound, flag_install, flag_warranty,
                    accept_source, accept_arrival, accept_inbound, accept_install, accept_warranty,
                    engineering_settlement, assessed_price
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "ZJ-01",
                    pname,
                    "外购",
                    "合同",
                    kwargs.get("tender_end_date"),
                    kwargs.get("quote_mode", "询价"),
                    kwargs.get("ecom_unit_prices"),
                    status,
                    purchaser_uid,
                    today,
                    kwargs.get("contract_amount"),
                    kwargs.get("contract_sign_date"),
                    kwargs.get("flag_pre_site", 0),
                    kwargs.get("flag_arrival", 0),
                    kwargs.get("flag_inbound", 0),
                    kwargs.get("flag_install", 0),
                    kwargs.get("flag_warranty", 0),
                    kwargs.get("accept_source"),
                    kwargs.get("accept_arrival"),
                    kwargs.get("accept_inbound"),
                    kwargs.get("accept_install"),
                    kwargs.get("accept_warranty"),
                    kwargs.get("engineering_settlement", 0),
                    kwargs.get("assessed_price"),
                ),
            )
            return cur.lastrowid

        # 12 个案例：案例1-案例12 对应 12 个状态（7-18）
        pids = []
        pids.append(ins_proj("案例1", "挂网中", tender_end_date=far))
        pids.append(ins_proj("案例2", "挂网结束", tender_end_date=today))
        pids.append(
            ins_proj(
                "案例3",
                "采购申请中",
                tender_end_date=far,
                quote_mode="网超",
                ecom_unit_prices=json_dumps([1.0]),
            )
        )
        pids.append(
            ins_proj(
                "案例4",
                "合同已签",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
            )
        )
        pids.append(
            ins_proj(
                "案例5",
                "完成源地验收",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
                flag_pre_site=1,
                accept_source=json_dumps({"time": today}),
            )
        )
        pids.append(
            ins_proj(
                "案例6",
                "完成到货验收",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
                flag_arrival=1,
                accept_arrival=json_dumps({"time": today}),
            )
        )
        pids.append(
            ins_proj(
                "案例7",
                "完成入所验收",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
                flag_inbound=1,
                accept_inbound=json_dumps({"time": today}),
            )
        )
        pids.append(
            ins_proj(
                "案例8",
                "完成安装调试验收",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
                flag_install=1,
                accept_install=json_dumps({"time": today}),
            )
        )
        pids.append(
            ins_proj(
                "案例9",
                "完成质保验收",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
                flag_warranty=1,
                accept_warranty=json_dumps({"dept": "部门A"}),
            )
        )
        pids.append(
            ins_proj(
                "案例10",
                "完成工程结算",
                tender_end_date=far,
                contract_amount=100.0,
                contract_sign_date=today,
                engineering_settlement=1,
                assessed_price=88.0,
            )
        )
        pid_pay = ins_proj(
            "案例11",
            "完成支付",
            tender_end_date=far,
            contract_amount=100.0,
            contract_sign_date=today,
        )
        cur.execute(
            "INSERT INTO payment_nodes (project_id, sort_order, node_label, ratio, amount, pay_date, reimburse_date) VALUES (?,?,?,?,?,?,?)",
            (pid_pay, 0, "节点1", None, 10.0, today, None),
        )
        pid_done = ins_proj(
            "案例12",
            "完成",
            tender_end_date=far,
            contract_amount=100.0,
            contract_sign_date=today,
        )
        cur.execute(
            "INSERT INTO payment_nodes (project_id, sort_order, node_label, ratio, amount, pay_date, reimburse_date) VALUES (?,?,?,?,?,?,?)",
            (pid_done, 0, "节点1", None, 10.0, today, today),
        )

        cur.execute("INSERT INTO app_meta (key, value) VALUES ('seed_status_cases_v1', '1')")
        conn.commit()

    conn.close()


def refresh_hanging_statuses():
    """到达挂网结束日期：挂网中 -> 挂网结束"""
    conn = get_db()
    cur = conn.cursor()
    today = date.today().isoformat()
    cur.execute(
        """
        UPDATE projects SET status = '挂网结束'
        WHERE status = '挂网中' AND tender_end_date IS NOT NULL AND tender_end_date <= ?
        """,
        (today,),
    )
    conn.commit()
    conn.close()


def ensure_supplier_by_name(conn, name: str, **kwargs) -> int:
    """名称必填；不存在则创建"""
    name = (name or "").strip()
    if not name:
        raise ValueError("供应商名称不能为空")
    cur = conn.cursor()
    cur.execute("SELECT id FROM suppliers WHERE name = ?", (name,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        """INSERT INTO suppliers (name, contact, phone, qualified, qualified_no, bank, account, cnaps)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            name,
            kwargs.get("contact"),
            kwargs.get("phone"),
            1 if kwargs.get("qualified") else 0,
            kwargs.get("qualified_no"),
            kwargs.get("bank"),
            kwargs.get("account"),
            kwargs.get("cnaps"),
        ),
    )
    return cur.lastrowid


def json_dumps(obj):
    return json.dumps(obj, ensure_ascii=False) if obj is not None else None


def json_loads(s, default=None):
    if not s:
        return default
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return default
