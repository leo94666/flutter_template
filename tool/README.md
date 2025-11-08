# Python 渠道工具脚本（重构版）

本目录现已统一为单文件 Python 构建脚本（build_product.py），移除了所有 PowerShell/Shell 脚本，仅保留 Python 实现。脚本支持参数化配置、完善日志与错误处理、标准化打包输出，并提供单元测试与集成测试。

## 功能概览

- 参数化配置
  - `--channel` 指定渠道（默认：`default`）
  - `--output-path` 指定打包输出路径（默认：`./out`）

- 打包输出规范
  - 输出目录结构：`out/<platform>/<channel>/`，例如 `out/android/default/`
  - Debug 包：直接输出原始包体，无额外处理
  - Release 包：输出 `metadata.json`，包含：
    - `build_time`（格式：`YYYY-MM-DD_HH-MM-SS`）
    - `package_name`
    - `version`
    - `channel`

- 实现要点
  - Python 3.8+ 语法
  - `argparse` 参数解析
  - 标准库 `logging` 日志与错误处理
  - 单元测试与集成测试（`tool/tests`）
  - 自动化构建脚本入口（`tool/auto_build.py`）

## 安装依赖

```bash
python -m pip install -r requirements.txt
```

> 依赖最小化，仅包含 `PyYAML`（如需解析更多 YAML 字段，可扩展使用）。当前版本已用字符串扫描解析 `pubspec.yaml` 的 `version` 字段，不强依赖该库。

## 使用方法

### 单文件脚本使用（build_product.py）

```bash
# 构建：debug APK
py -3 tool/build_product.py --action build --target apk --mode debug --channel default --output-path ./out

# 构建：release APK
py -3 tool/build_product.py --action build --target apk --mode release --channel default --output-path ./out

# 运行：web-server
py -3 tool/build_product.py --action run --channel default --device web-server
```

脚本默认在构建/运行前执行 `flutter pub get` 安装依赖。入口自动选择 `lib/flavors/main_<channel>.dart`，不存在时回退为 `lib/main.dart`。对于 Android 构建将传递 `--flavor <channel>`；对于 Web 设备运行不传递 flavor。

### 格式化 Dart 代码

使用内置的 Dart 格式化模块（调用官方 `dart format`）：

```bash
# 格式化默认目录（lib/ 与 test/），显示统一 diff
py -3 tool/build_product.py --action format_dart

# 指定文件或目录（递归收集 .dart）
py -3 tool/build_product.py --action format_dart --paths lib/ common/ test/widget_test.dart

# 不显示差异（仍生成备份）
py -3 tool/build_product.py --action format_dart --no-show-diff

# 从 .bak 备份恢复原始内容（可逆）
py -3 tool/build_product.py --action format_dart --restore --paths lib/ test/
```

说明：
- 每个文件会生成 `.dart.bak` 备份以确保可逆，差异以统一 diff 输出，并写入 `out/logs/dart_format_report.json` 报告。
- 可通过环境变量 `DART_BIN` 指定 `dart` 可执行文件路径；否则从 `PATH` 自动解析。

## 测试

使用标准库 `unittest`：

```bash
py -3 -m unittest discover -s tool/tests -p "test_*.py"
```

`test_integration.py` 对构建流程进行了轻量集成验证（模拟并检查输出目录与 APK 复制）。

## 说明与约束

- `package_name` 优先从 `android/app/src/<channel>/AndroidManifest.xml` 解析，回退至 `android/app/src/main/AndroidManifest.xml`；若仍未找到，则为 `unknown`。
- 对支持 flavor 的平台（Android）会传递 `--flavor <channel>`；对于 web 设备，将跳过该参数以避免警告。
- 如需扩展到 iOS 或其他平台，可在 `build_product.py` 中新增构建逻辑与输出结构。