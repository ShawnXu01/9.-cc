# DeskToDo

DeskToDo 把月历、待办和课表放在桌面上。面板位于壁纸上方、普通应用窗口下方，露出桌面时即可查看和操作。

## 下载安装

| 平台 | 当前版本 | 下载安装包 | 使用指南 |
| --- | --- | --- | --- |
| macOS（Apple 芯片，macOS 13 或更新版本） | 1.8 | [下载 .dmg](https://github.com/ShawnXu01/DeskToDo/releases/download/v1.8-macos/DeskToDo-1.8-macOS-arm64.dmg) · [macOS 发布说明](https://github.com/ShawnXu01/DeskToDo/releases/tag/v1.8-macos) | [macOS 使用指南](https://github.com/ShawnXu01/DeskToDo/blob/codex/macos-port/docs/macos.md) |
| Windows（x64 兼容） | 1.8 | [下载 .exe](https://github.com/ShawnXu01/DeskToDo/releases/download/v1.8/DeskToDo-Setup-1.8.exe) · [Windows 发布说明](https://github.com/ShawnXu01/DeskToDo/releases/tag/v1.8) | [Windows 用户指南](https://github.com/ShawnXu01/DeskToDo/blob/master/USER_GUIDE.md) |

- **macOS**：打开 `.dmg`，把 `DeskToDo.app` 拖入「应用程序」，推出磁盘映像，再从「应用程序」启动。安装包内置运行环境。此版本尚未经过 Apple 公证，首次打开如果被拦截，请先核对下载来源，再按 [Apple 的说明](https://support.apple.com/zh-cn/102445) 处理。
- **Windows**：双击 `.exe`，按安装向导操作。可在向导中选择创建桌面快捷方式和开机自启动。

[查看所有历史版本](https://github.com/ShawnXu01/DeskToDo/releases)

## 功能

- **月历与待办**：支持翻月或连续滚动浏览、优先级、重复任务，以及独立的无日期待办。
- **课表**：按学期管理课程，可设置课前提醒，并预览和导入 CSV。macOS 版还支持独立的 Section 字段、悬停详情和多个带名称的课程资料链接。
- **桌面组件**：可按需启用课表、待办、时钟、天气、倒计时和进度条。macOS 可创建多个独立面板，例如右侧放月历、左侧放课表。
- **桌面布局**：解锁后可拖动和缩放。位置和尺寸按显示器组合保存，macOS 可在「显示屏设置」一次保存所有面板。

启动后，从 **macOS 菜单栏** 或 **Windows 通知区域** 的 DeskToDo 图标打开设置、锁定桌面位置或退出应用。

## 跨设备同步与本地数据

在两台设备的「设置 → 数据同步」配置有 Gist 权限的 GitHub Token。已有同步记录时，可填写同一个 Gist ID。保存后重启 DeskToDo，再点「立即同步」。Gist 同步覆盖日期任务和无日期待办，课表、窗口布局和组件配置保存在各自设备上。

| 平台 | 默认数据位置 |
| --- | --- |
| macOS | `~/Library/Application Support/DeskToDo/` |
| Windows | `%APPDATA%\DeskCal\` |

备份前先退出应用，再复制数据目录。换设备时可重新配置 Gist Token。

## 待办

- [ ] 将 macOS 版的多独立桌面面板功能移植到 Windows。当前 Windows 版只有一个桌面面板。

## 源码与构建

- **macOS**：[源码分支 `codex/macos-port`](https://github.com/ShawnXu01/DeskToDo/tree/codex/macos-port) · [构建指南](https://github.com/ShawnXu01/DeskToDo/blob/codex/macos-port/docs/macos.md#开发和构建)
- **Windows**：[源码分支 `master`](https://github.com/ShawnXu01/DeskToDo/tree/master) · [开发与打包指南](https://github.com/ShawnXu01/DeskToDo/blob/master/docs/windows.md) · [已知问题](https://github.com/ShawnXu01/DeskToDo/blob/master/docs/known-issues.md)

## 许可证

[MIT License](LICENSE)
