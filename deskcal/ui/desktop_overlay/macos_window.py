"""AppKit policy for the DeskToDo desktop panel."""

import ctypes

import objc
from AppKit import (
    NSApplication,
    NSPanel,
    NSWindowCollectionBehaviorFullScreenDisallowsTiling,
    NSWindowCollectionBehaviorFullScreenNone,
    NSWindowCollectionBehaviorIgnoresCycle,
    NSWindowCollectionBehaviorStationary,
    NSWindowStyleMaskResizable,
)
from Quartz import CGWindowLevelForKey, kCGNormalWindowLevelKey


def _native_window(widget):
    view = objc.objc_object(c_void_p=ctypes.c_void_p(int(widget.winId())))
    window = view.window()
    if window is None:
        raise RuntimeError("DeskToDo 窗口尚未连接到 macOS 原生窗口")
    return window


def apply_desktop_level(widget) -> None:
    window = _native_window(widget)
    # Keep the panel behind app windows and above the desktop's input surfaces.
    window.setLevel_(CGWindowLevelForKey(kCGNormalWindowLevelKey) - 1)
    if window.ignoresMouseEvents():
        window.setIgnoresMouseEvents_(False)
    # Keep the panel in its desktop Space when Mission Control rearranges apps.
    window.setCollectionBehavior_(
        NSWindowCollectionBehaviorStationary
        | NSWindowCollectionBehaviorIgnoresCycle
        | NSWindowCollectionBehaviorFullScreenNone
        | NSWindowCollectionBehaviorFullScreenDisallowsTiling
    )
    # DeskToDo's adjustment overlay is the only user-initiated move/resize path.
    window.setMovableByWindowBackground_(False)
    window.setMovable_(False)
    if window.styleMask() & NSWindowStyleMaskResizable:
        window.setStyleMask_(window.styleMask() & ~NSWindowStyleMaskResizable)
    if isinstance(window, NSPanel):
        window.setBecomesKeyOnlyIfNeeded_(True)
    window.setHidesOnDeactivate_(False)
    window.setCanHide_(False)
    window.setExcludedFromWindowsMenu_(True)
    window.setHasShadow_(False)


def focus_task_editor(widget) -> None:
    window = _native_window(widget)
    application = NSApplication.sharedApplication()
    if not application.isActive():
        # A click on the background calendar explicitly requested a text editor.
        application.activateIgnoringOtherApps_(True)
    window.makeKeyAndOrderFront_(None)
