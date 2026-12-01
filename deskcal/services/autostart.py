"""Configure the current user's login item."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

if sys.platform == "win32":
    import winreg
elif sys.platform == "darwin":
    from ServiceManagement import (
        SMAppService,
        SMAppServiceStatusEnabled,
        SMAppServiceStatusNotRegistered,
        SMAppServiceStatusRequiresApproval,
    )

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "DeskCal"


def _default_command() -> str:
    """打包后 sys.executable 就是程序本身；开发环境下是裸 python.exe，
    必须显式带上 -m deskcal.main 才能真正启动程序，否则只会弹出一个空的 Python 控制台。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    interpreter = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{interpreter}" -m deskcal.main --background'


def _set_macos_login_item(enabled: bool) -> Optional[str]:
    if not getattr(sys, "frozen", False):
        return "登录自动启动在打包的 DeskToDo.app 中生效。"
    service = SMAppService.mainAppService()
    status = service.status()
    if enabled:
        if status == SMAppServiceStatusEnabled:
            return None
        if status == SMAppServiceStatusRequiresApproval:
            return "请在系统设置的登录项中允许 DeskToDo。"
        success, error = service.registerAndReturnError_(None)
    else:
        if status == SMAppServiceStatusNotRegistered:
            return None
        success, error = service.unregisterAndReturnError_(None)
    if success:
        return None
    return error.localizedDescription() if error is not None else "无法更新 DeskToDo 登录项。"


def enable_autostart(target_path: Optional[str] = None) -> Optional[str]:
    if sys.platform == "darwin":
        return _set_macos_login_item(True)
    if sys.platform != "win32":
        return None
    command = target_path or _default_command()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
    except OSError:
        pass
    return None


def disable_autostart() -> Optional[str]:
    if sys.platform == "darwin":
        return _set_macos_login_item(False)
    if sys.platform != "win32":
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
    except OSError:
        pass
    return None
