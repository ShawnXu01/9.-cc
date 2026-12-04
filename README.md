# DeskToDo

DeskToDo 把月历、待办和课表放在桌面上。面板位于壁纸上方、普通应用窗口下方，露出桌面时即可查看和操作。

## 下载安装

| 平台 | 已公开版本 | 下载安装包 | 使用指南 |
| --- | --- | --- | --- |
| macOS（Apple 芯片，macOS 13 或更新版本） | 2.1（第 3 次发布） | [下载 .dmg](https://github.com/ShawnXu01/DeskToDo/releases/download/v2.1-macos-r3/DeskToDo-2.1-macOS-arm64.dmg) · [macOS 发布说明](https://github.com/ShawnXu01/DeskToDo/releases/tag/v2.1-macos-r3) | [macOS 使用指南](https://github.com/ShawnXu01/DeskToDo/blob/codex/macos-port/docs/macos.md) |
| Windows（x64 兼容） | 1.8 | [下载 .exe](https://github.com/ShawnXu01/DeskToDo/releases/download/v1.8/DeskToDo-Setup-1.8.exe) · [Windows 发布说明](https://github.com/ShawnXu01/DeskToDo/releases/tag/v1.8) | [Windows 用户指南](https://github.com/ShawnXu01/DeskToDo/blob/master/USER_GUIDE.md) |

- **macOS**：打开 `.dmg`，把 `DeskToDo.app` 拖入「应用程序」，推出磁盘映像，再从「应用程序」启动。安装包内置运行环境。此版本尚未经过 Apple 公证，首次打开如果被拦截，请先核对下载来源，再按 [Apple 的说明](https://support.apple.com/zh-cn/102445) 处理。
- **Windows**：双击 `.exe`，按安装向导操作。可在向导中选择创建桌面快捷方式和开机自启动。

[查看所有历史版本](https://github.com/ShawnXu01/DeskToDo/releases)

## 功能

- **月历日程（macOS）**：点击日期旁的「＋」新建日程，支持全天或指定时段、地点、多行备注，以及单次或指定多日。单击日程查看详情，双击编辑，拖动六点手柄调整当天顺序。
- **日程类别（macOS）**：设置里提供九个可命名、启用或停用的固定色位。旧日程沿用原色，对应 Exams、School、Trip 和 General。
- **浏览和待办**：支持翻月或连续滚动浏览。无日期待办独立于月历，可单独勾选完成。
- **课表**：按学期管理课程，可设置课前提醒，并预览和导入 CSV。macOS 版还支持独立的 Section 字段、悬停详情和多个带名称的课程资料链接。课程资源与月历详情共用卡片样式。
- **桌面组件**：可按需启用课表、待办、时钟、天气、倒计时和进度条。macOS 可创建多个独立面板，例如右侧放月历、左侧放课表。
- **桌面布局**：解锁后可拖动和缩放。位置和尺寸按显示器组合保存。macOS 桌面面板留在主显示器的桌面空间，首次接入新的显示器组合时优先沿用主屏已有布局。「显示屏设置」可以一次保存所有面板。

在 **macOS 菜单栏** 单击 DeskToDo 图标展开菜单，再选择「打开设置面板」。**Windows 通知区域** 的 DeskToDo 图标也提供设置、锁定位置和退出等操作。

## 跨设备同步与本地数据

在两台设备的「设置 → 数据同步」配置有 Gist 权限的 GitHub Token。已有同步记录时，可填写同一个 Gist ID。保存后重启 DeskToDo，再点「立即同步」。Gist 同步覆盖日期任务和无日期待办。macOS 的日程类别和当天顺序存放在同一个 Gist 的独立文件中。课表、窗口布局和组件配置保存在各自设备上。

| 平台 | 默认数据位置 |
| --- | --- |
| macOS | `~/Library/Application Support/DeskToDo/` |
| Windows | `%APPDATA%\DeskCal\` |

备份前先退出应用，再复制数据目录。换设备时可重新配置 Gist Token。

## Windows 移植待办

Windows 当前版本为 **1.8**。以下功能已在 macOS **2.1** 提供，待移植到 Windows。

- [ ] 日程的具体时段、地点和多行备注，以及日期格的「＋」新建、单击详情和双击编辑。
- [ ] 九个预设日程类别、当天拖动排序，以及 Gist 类别和排序同步。
- [ ] 课程资源与月历详情共用的弹窗样式。
- [ ] 多个独立的桌面面板，以及按显示器组合保存整组面板布局。
- [ ] 首次接入新的显示器组合时，优先沿用同一主屏的已有布局，并为没有位置记录的面板留出空间。
- [ ] 验证独立面板在外接屏切换时仍留在主显示器，并检查 Windows 窗口贴靠在布局锁定时是否会移动或缩放面板。
- [ ] 移植日程列表时，验证浅色和深色主题下的任务区透明度。

## 源码与构建

- **macOS**：[源码分支 `codex/macos-port`](https://github.com/ShawnXu01/DeskToDo/tree/codex/macos-port) · [构建指南](https://github.com/ShawnXu01/DeskToDo/blob/codex/macos-port/docs/macos.md#开发和构建)
- **Windows**：[源码分支 `master`](https://github.com/ShawnXu01/DeskToDo/tree/master) · [开发与打包指南](https://github.com/ShawnXu01/DeskToDo/blob/master/docs/windows.md) · [已知问题](https://github.com/ShawnXu01/DeskToDo/blob/master/docs/known-issues.md)

## 许可证

[MIT License](LICENSE)
