# DeskToDo macOS 使用与构建指南

## 安装与启动

1. 从 [macOS 1.8 发布页](https://github.com/ShawnXu01/DeskToDo/releases/tag/v1.8-macos) 下载 `DeskToDo-1.8-macOS-arm64.dmg`。
2. 打开磁盘映像，将 `DeskToDo.app` 拖入「应用程序」，然后推出磁盘映像。
3. 从「应用程序」打开 DeskToDo。应用首次启动时显示配置向导。菜单栏图标提供打开设置、锁定位置、临时隐藏和退出等操作。

安装包适用于 Apple 芯片 Mac，要求 macOS 13 或更新版本，内置运行环境。当前构建为本地签名，尚未经过 Apple 公证。首次打开时若系统提示无法验证开发者，请先确认来源，并参照 [Apple 的说明](https://support.apple.com/zh-cn/102445)。

## 桌面面板

面板默认位于主屏幕下方。打开一个普通窗口确认它可以盖住面板，再显示桌面，检查面板的位置和待办操作。日历有点击和滚动两种模式，可从「设置 → 月历与外观」切换。

在「设置 → 桌面组件」点「新建面板」，再点「添加组件」。独立面板可以组合课表、无日期待办、时钟、天气、倒计时和进度条。组件移动时保留配置；「全部关闭」只作用于当前选中的面板。月历在主面板。菜单栏的锁定和临时隐藏控制整组面板，解锁后各面板可独立移动、缩放。

「设置 → 显示屏设置」按显示器组合列出主面板和各独立面板的位置与尺寸。点击「保存当前布局」可以一次保存当前组合下的所有面板。

## 登录项、数据与升级

登录自动启动默认打开，可以在「设置 → 月历与外观」关闭。macOS「系统设置 → 通用 → 登录项与扩展」显示系统登记状态。

常规安装的数据保存在 `~/Library/Application Support/DeskToDo/`。以前在项目根目录使用验收版的用户，可以将磁盘映像中的 `DeskToDo.app` 安装到原项目根目录，继续读取同目录的 `data/`。升级前先从菜单栏退出应用，再替换 `DeskToDo.app`。

Gist Token 保存在 macOS 钥匙串。Gist ID 在数据同步设置中填写，原同步协议只包含日期任务和无日期待办。公开安装包不包含天气私钥。使用项目的和风天气服务时，需要在数据目录下另行配置匹配的 `secrets/qweather/ed25519-private.pem`。

## 开发和构建

在 Apple 芯片 Mac 上，将 `codex/macos-port` 分支检出到工作目录的 `macos-port/` 子目录，然后从工作目录运行：

```bash
conda env create --prefix ./.conda --file macos-port/environment.macos.yml
bash macos-port/scripts/package_macos.sh
```

应用生成在 `.work/dist/DeskToDo.app`，可分发的磁盘映像和 SHA-256 校验文件在 `releases/`。已创建环境时可直接运行打包脚本。
