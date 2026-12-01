# Windows 开发与打包指南

安装和日常使用见 [Windows 用户指南](../USER_GUIDE.md)。以下命令从仓库根目录运行。

## 从源码运行

### 环境要求

- Windows；
- 64 位 Python 3；
- 项目依赖见 [`requirements.txt`](../requirements.txt)。

PyQt6 固定为 `6.6.1`。项目曾在部分 Windows 环境中遇到新版 Qt 的 `Qt6Core.dll` 加载失败（`WinError 127`），原因与处理记录见 [Windows 已知问题](known-issues.md)。

### 安装与启动

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m deskcal.main
```

仓库不会提交 `secrets/`。因此，从源码运行时，除天气外的功能可以正常使用；如需天气功能，需要准备自己的和风天气项目凭证：

1. 运行 `python scripts/gen_qweather_keypair.py` 生成 Ed25519 密钥对；
2. 将公钥上传到和风天气控制台；
3. 在 `deskcal/services/weather_service.py` 中填写自己的 `PROJECT_ID` 和 `KID`；
4. 将私钥保留在 `secrets/qweather/ed25519-private.pem`，不要提交到 Git。

## 测试

```powershell
python -m pytest tests -q
```

当前测试覆盖任务模型与存储、同步合并、凭证加密、节假日、组件配置、课表模型与导入、课程提醒、主界面引导等核心逻辑。

## 打包发布

在 Windows 上使用 PyInstaller 生成单目录应用，再用 Inno Setup 生成安装包。下方命令假设 Inno Setup 6 安装在当前用户的默认目录。

```powershell
python -m pip install pyinstaller
python -m PyInstaller desktodo.spec --noconfirm
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

构建产物：

- `dist/DeskToDo/`：PyInstaller 单目录应用；
- `installer_output/DeskToDo-Setup-1.8.exe`：Inno Setup 安装包。

> 当前 Windows 打包配置会包含本地的 `secrets/qweather/`。安装包中的私钥可以被提取。公开分发时应先将天气凭证移到服务端或调整打包配置。
