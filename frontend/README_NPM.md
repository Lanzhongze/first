## npm 自动配置（无需预装 Node）

本项目已内置一套 **项目内可携带 Node.js** 的自举脚本，用于解决 Windows 上 `npm` 未安装/不可用的问题。

### 一键安装依赖（会自动下载 Node）

在 `frontend/` 目录打开 PowerShell，执行：

```powershell
.\tools\setup-node.ps1
```

### 启动开发模式

```powershell
.\tools\npm.ps1 run dev
```

### 离线运行（构建产物）

```powershell
.\tools\npm.ps1 run build
```

构建后在 `frontend/dist/` 下，双击 `index.html` 即可离线打开（已设置 `base: './'`）。

### 构建并同步到后端静态目录

如果后端页面或预览使用 `static/web`，请执行：

```powershell
.\tools\npm.ps1 run build:backend
```

该命令会先构建 `frontend/dist/`，再自动同步到 `../static/web/`。

如果只想同步（不重新构建）：

```powershell
.\tools\npm.ps1 run sync:backend
```

