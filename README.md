# 采购管理系统

依据《采购管理需求.md》实现的 Web 版本：**Python（Flask）+ SQLite + HTML/CSS/Jinja2**。

## 虚拟环境与依赖（推荐）

在项目根目录执行（Windows **命令提示符** 或 **PowerShell**）：

```bat
cd 采购管理
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

- **PowerShell** 若提示无法运行脚本，可先执行：`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`，再执行 `.\.venv\Scripts\Activate.ps1`。
- 激活虚拟环境后，提示符前会出现 `(.venv)`，此时 `python`、`pip` 均指向该环境。
- 也可不手动激活，直接使用：`.venv\Scripts\python.exe app.py`，或双击 **`run.bat`**（会用 `.venv` 中的 Python 启动）。

## 运行方式（简要）

```bash
cd 采购管理
pip install -r requirements.txt   # 若已在 .venv 中激活，依赖会装到虚拟环境
python app.py
```

浏览器访问：<http://127.0.0.1:5000>

- 默认管理员：`admin` / `admin123`（首次启动自动写入数据库）
- 数据库文件：`data/app.db`

生产环境请设置环境变量 `SECRET_KEY`。

**登录**：开发阶段默认 **跳过登录页**，并自动以内置 **admin** 用户（管理员）建立会话。正式启用登录界面请设置：

```bat
set SKIP_LOGIN=false
```

（PowerShell：`$env:SKIP_LOGIN="false"`）

## 已实现功能概要

- 登录 / 退出；角色：管理员、项目负责人、采购经办人（权限与数据过滤）
- 首页：项目列表、采购品搜索、按序号/合同签订日期排序
- 新建挂网管理、状态（挂网中 → 挂网结束 → 合同已签）
- 项目详情：挂网管理、报价与供应商自动建档、合同与付款节点、验收与见证、付款账户
- 管理员：用户与权限、项目代号范围；供应商主数据维护
- 简易「挂网管理单 / 采购申请单」文本导出（可后续换 `python-docx`）

未完全覆盖需求文档中「文件生成」第 5 章的模板与公式编辑器，当前为占位导出。
