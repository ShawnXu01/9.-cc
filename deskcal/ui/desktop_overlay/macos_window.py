"""AppKit policy for the DeskToDo desktop panel."""

import ctypes

import objc
from AppKit import (
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenNone,
    NSWindowCollectionBehaviorIgnoresCycle,
    NSWindowCollectionBehaviorStationary,
)
from Quartz import CGWindowLevelForKey, kCGNormalWindowLevelKey


def apply_desktop_level(widget) -> None:
    view = objc.objc_object(c_void_p=ctypes.c_void_p(int(widget.winId())))
    window = view.window()
    if window is None:
        raise RuntimeError("DeskToDo 面板尚未连接到 macOS 原生窗口")

    # Keep the panel behind app windows and above the desktop's input surfaces.
    window.setLevel_(CGWindowLevelForKey(kCGNormalWindowLevelKey) - 1)
    if window.ignoresMouseEvents():
        window.setIgnoresMouseEvents_(False)
    window.setCollectionBehavior_(
        NSWindowCollectionBehaviorCanJoinAllSpaces
        | NSWindowCollectionBehaviorStationary
        | NSWindowCollectionBehaviorIgnoresCycle
        | NSWindowCollectionBehaviorFullScreenNone
    )
    window.setHidesOnDeactivate_(False)
    window.setCanHide_(False)
    window.setExcludedFromWindowsMenu_(True)
    window.setHasShadow_(False)
