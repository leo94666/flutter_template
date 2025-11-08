# Template Flutter App

一个支持多渠道（flavors）、本地化（i18n）与渠道资源管理的 Flutter 应用示例。项目提供统一的构建与运行脚本，简化多平台（Android/iOS/Web/Windows/macOS/Linux）的开发与交付流程。

## 1. 项目概述

### 核心功能与用途
- 多渠道（flavors）运行与构建：通过渠道区分不同品牌或环境配置（如 `default`、`wert`），实现资源与主题的按渠道切换。
- 本地化（i18n）：内置英文与中文文案，支持运行时语言切换。
- 渠道感知的资源管理：按渠道优先顺序解析素材，并在缺失时回退到默认或公共资源目录。
- 启动广告页（可选）：在应用启动时展示渠道广告或品牌图，并提供倒计时跳过与点击跳过。
- 脚本化构建与运维：统一的 Python 构建脚本支持构建、运行、渠道增删与 Dart 代码格式化。

### 适用用户与场景
- 需要面向多品牌或多环境（生产、预发、灰度）的移动/桌面/Web 应用。
- 希望使用统一脚本实现跨平台（Android/iOS/Web/Windows/macOS/Linux）构建与运行。
- 有明确的渠道资源与主题需求，希望在同一工程内按渠道切换。

### 技术栈与依赖项
- 核心：Flutter（Dart 3）、Material 3
- i18n：`flutter_localizations`、`intl`
- UI/资源：`flutter_svg`（SVG 渲染）、`flutter_native_splash`（原生启动页）
- 构建脚本：Python 3（`tool/build_product.py`）

主要依赖（摘自 `pubspec.yaml`）：
```yaml
environment:
  sdk: ^3.9.2

dependencies:
  flutter:
    sdk: flutter
  flutter_localizations:
    sdk: flutter
  intl: ^0.20.2
  flutter_svg: ^2.0.10+1
  flutter_native_splash: ^2.4.1
```

## 2. 功能特性

- 多渠道（flavors）
  - 枚举渠道：`default`、`wert`（可扩展）
  - 渠道配置：`AppConfig.forFlavor()` 返回 `apiEndpoint/appId/displayName` 等配置
  - 入口选择：支持 `--dart-define=CHANNEL=<channel>` 或 `lib/flavors/main_<channel>.dart`
- 本地化（i18n）
  - 支持 `en/zh` 两种语言
  - `AppLocalizations` 提供文案获取与国际化委托配置
  - 页面内支持语言切换（按钮与回调）
- 渠道资源解析与主题
  - 资源路径优先级：`assets/flavors/<channel>` → `assets/flavors/default` → `assets/common`
  - 扩展名优先级：`svg > png > jpg > jpeg > webp`
  - 主题颜色随渠道变化，便于视觉区分
- 启动广告页（SplashAdPage）
  - 精确倒计时 5 秒，可点击跳过，结束后进入首页
  - 优先展示渠道广告资源 `ad.*`，回退到 `brand.*`
- 构建脚本（tool/build_product.py）
  - `build`：构建各平台产物并复制到 `out/<platform>/<channel>`
  - `run`：运行应用（支持设备与渠道）
  - `add/remove`：新增/移除渠道（更新配置与资源）
  - `format_dart`：格式化 Dart 源码（备份与差异报告）

示例效果：
- 首页展示当前渠道，品牌图，语言切换按钮；不同渠道主题色区分明显。

## 3. 安装指南

### 系统要求
- 操作系统：Windows / macOS / Linux（任意一种）
- Flutter SDK：稳定版（建议使用最新稳定版）
- Dart：>= 3.9.2（与 Flutter 版本相匹配）
- Python：>= 3.8（用于运行构建脚本）
- 平台工具：
  - Android：Android Studio / SDK 与构建工具
  - iOS/macOS：Xcode（仅在 macOS 上可用 iOS/macOS 构建）
  - Web：任意现代浏览器

### 安装步骤
1) 安装并配置 Flutter 与平台工具（Android/iOS/桌面）。
2) 拉取依赖：
```bash
flutter pub get
```
3) （可选）安装 Python 3 并确保 `py -3` 可用。
4) 检查或创建渠道资源：
   - 在 `assets/flavors/<channel>/` 放置 `brand.svg/png`、可选 `ad.svg/png` 等素材。

### 环境配置
- `pubspec.yaml` 中已声明资源目录：
  - `assets/common/`
  - `assets/flavors/`
  - `assets/flavors/default/`
- 运行与构建时可通过渠道入口或 `--dart-define=CHANNEL=<channel>` 指定渠道。

## 4. 使用说明

### 基本流程
1) 获取依赖：`flutter pub get`
2) 选择渠道：默认 `default`，或使用 `wert` 等自定义渠道
3) 运行或构建：根据目标平台选择命令

### 脚本命令（Python）
```powershell
# 运行 Web（wert 渠道）
py -3 tool/build_product.py --action run --channel wert --device web

# 构建 Android APK（debug，default 渠道）
py -3 tool/build_product.py --action build --target apk --mode debug --channel default --output-path ./out

# 构建 Android APK（release，google 渠道示例）
py -3 tool/build_product.py --action build --target apk --mode release --channel google --output-path ./out

# 添加渠道（oppo 示例）
py -3 tool/build_product.py --action add --channel oppo

# 移除渠道（oppo 示例）
py -3 tool/build_product.py --action remove --channel oppo

# 格式化 Dart 源码（显示 diff）
py -3 tool/build_product.py --action format_dart --paths lib/ test/

# 从 .bak 恢复（格式化可逆）
py -3 tool/build_product.py --action format_dart --restore --paths lib/ test/
```

### Flutter 原生命令
```bash
# 通过环境常量选择渠道（Web 调试）
flutter run -d web-server --dart-define=CHANNEL=wert

# 指定渠道入口文件
flutter run -d web-server -t lib/flavors/main_wert.dart

# 构建 Web（release）
flutter build web --release
```

### 常见用例
- 新增渠道后，放置渠道资源到 `assets/flavors/<channel>/`，并在 `AppConfig.forFlavor()` 中配置 `appId/displayName/apiEndpoint`。
- 若渠道资源缺失，应用会自动回退到默认或公共资源目录。

## 5. 开发指南

### 项目结构
```
lib/
  common/
    ad_loader.dart        # 广告加载与回退逻辑
    resource_manager.dart # 渠道资源解析与主题色映射
  flavors/
    config.dart           # Flavor 枚举与 AppConfig
    main_default.dart     # default 入口
    main_wert.dart        # wert 入口
  l10n/
    app_en.arb
    app_zh.arb
  page/
    home_page.dart        # 首页展示渠道信息与语言切换
    splash_ad_page.dart   # 启动广告页
  main.dart               # 统一入口，环境常量选择渠道
tool/
  build_product.py        # 构建与运行脚本（build/run/add/remove/format_dart）
```

### 代码贡献
- 提交前运行 `flutter format` / `dart format` 保持代码风格；遵循 `flutter_lints`。
- 建议通过 Pull Request 提交，包含说明与必要的测试。
- 渠道新增时，请同步更新 `AppConfig.forFlavor()`、资源目录与（可选）主题色映射。

### 测试方法
```bash
# 运行单元测试
flutter test
```

注意：示例测试 `test/widget_test.dart` 中的 `MyApp` 需传入 `config` 参数（如 `AppConfig.forFlavor(Flavor.defaultFlavor)`）。如需自定义测试入口，可在测试中构造对应渠道的配置。

## 6. 许可证信息

本项目采用 MIT 许可证开源，详见 [LICENSE](LICENSE)。

Copyright (c) 2024 Template Flutter App

## 7. 联系方式

- 问题反馈：请在项目的 Issue 区提交问题与建议。
- 维护者：欢迎通过 Issue 或邮件进行交流与贡献。

—— 以上内容旨在帮助你快速理解并使用本项目，如需定制或扩展更多渠道与功能，请在 `lib/flavors/config.dart` 与资源目录中进行扩展，并在 `tool/build_product.py` 脚本中集成必要的构建逻辑。