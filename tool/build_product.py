#!/usr/bin/env python3
"""
单文件 Python 构建脚本：整合原有构建/运行逻辑，提供参数化配置、错误处理与日志记录。

用法示例：
  - 构建 APK（debug）：
      py -3 tool/build_product.py --action build --target apk --mode debug --channel default --output-path ./out
  - 构建 APK（release）：
      py -3 tool/build_product.py --action build --target apk --mode release --channel default --output-path ./out
  - 运行应用（web-server）：
      py -3 tool/build_product.py --action run --channel default --device web-server

说明：不使用任何外部配置文件。所有配置通过命令行参数传入。
"""

import argparse
import logging
import os
import sys
import subprocess
import shutil
from pathlib import Path
from typing import Optional, List
from datetime import datetime
import re
import difflib
import json

try:
    import plistlib  # 用于更新 iOS/macOS Info.plist 的 CHANNEL 字段
except Exception:
    plistlib = None


# ---------------------------- 基础工具 ----------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "template"  # 用于输出包名的应用名称（保持原样不变）

# 兼容 build_flavors 的路径常量
ROOT = PROJECT_ROOT
LIB = ROOT / "lib"
ASSETS = ROOT / "assets"
PUBSPEC = ROOT / "pubspec.yaml"
CONFIG_DART = LIB / "flavors" / "config.dart"
ANDROID_APP_GRADLE = ROOT / "android" / "app" / "build.gradle.kts"


def setup_logger(name: str, log_dir: Optional[Path] = None) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    fmt = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        logger.addHandler(sh)

    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_dir / f"{name}.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)

    return logger


def run_cmd(cmd: List[str], cwd: Optional[Path] = None, env: Optional[dict] = None, logger: Optional[logging.Logger] = None) -> int:
    if logger:
        logger.info(f"Running command: {' '.join(cmd)}")
    try:
        result = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env or os.environ.copy(), check=False)
        if logger:
            logger.info(f"Command exited with code: {result.returncode}")
        return result.returncode
    except FileNotFoundError as e:
        if logger:
            logger.error(f"Command not found: {cmd[0]} - {e}")
        return 127
    except Exception as e:
        if logger:
            logger.error(f"Error running command: {e}")
    return 1


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def safe_copy(src: Path, dst: Path) -> None:
    ensure_dir(dst.parent)
    shutil.copy2(src, dst)

def safe_copytree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    ensure_dir(dst.parent)
    shutil.copytree(src, dst)


# ---------- flavors: helpers (ported from build_flavors) ----------
def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def validate_channel(name: str) -> str:
    # 允许小写字母、数字、下划线，必须以字母开头
    if not re.match(r"^[a-z][a-z0-9_]*$", name):
        raise ValueError("渠道名必须以小写字母开头，仅包含小写字母、数字、下划线")
    return name


def _flavor_token_for_channel(channel: str) -> str:
    """Map channel name to enum token in config.dart.

    Special-case: 'default' channel corresponds to 'defaultFlavor'.
    """
    return "defaultFlavor" if channel == "default" else channel


def channel_defined_in_config(channel: str) -> bool:
    """Check whether the given channel is defined in lib/flavors/config.dart enum Flavor."""
    try:
        if not CONFIG_DART.exists():
            return False
        text = read_text(CONFIG_DART)
        enum_pat = re.compile(r"enum\s+Flavor\s*\{([^}]*)\}", re.S)
        m = enum_pat.search(text)
        if not m:
            return False
        body = m.group(1)
        tokens = [p.strip() for p in body.split(',') if p.strip()]
        return _flavor_token_for_channel(channel) in tokens
    except Exception:
        return False


def update_pubspec_assets(channel: str, add: bool):
    if not PUBSPEC.exists():
        raise FileNotFoundError(f"未找到 {PUBSPEC}")
    content = read_text(PUBSPEC)

    # 目标行（使用 4 空格缩进，与当前 pubspec 风格一致）
    target_line = f"    - assets/flavors/{channel}/"

    if add:
        if target_line in content:
            return
        # 找到 assets/flavors/ 出现的位置，在其后插入一行
        idx = content.find("- assets/flavors/")
        if idx == -1:
            # 如果没有基准目录，插入到 assets 列表的末尾
            lines = content.splitlines()
            try:
                start = next(i for i, l in enumerate(lines) if l.strip() == "assets:")
            except StopIteration:
                raise RuntimeError("pubspec.yaml 中未找到 assets: 配置，请手动添加")
            insert_at = start + 1
            while insert_at < len(lines) and (lines[insert_at].strip().startswith("-") or lines[insert_at].strip() == ""):
                insert_at += 1
            lines.insert(insert_at, target_line)
            write_text(PUBSPEC, "\n".join(lines))
        else:
            # 在首次出现 assets/flavors/ 的下一行插入
            before = content[:idx]
            after = content[idx:]
            # 找到该行末尾的换行
            line_end = after.find("\n")
            if line_end == -1:
                line_end = len(after)
            new_content = before + after[: line_end + 1] + target_line + "\n" + after[line_end + 1 :]
            write_text(PUBSPEC, new_content)
    else:
        # 兼容不同缩进与尾随空白，使用正则整行移除
        pattern = re.compile(rf"^\s*-\s*assets/flavors/{re.escape(channel)}/\s*$", re.M)
        new_content = re.sub(pattern, "", content)
        write_text(PUBSPEC, new_content)


def update_config_add(channel: str, display_name: str, app_id: str, api_endpoint: str):
    if not CONFIG_DART.exists():
        raise FileNotFoundError(f"未找到 {CONFIG_DART}")
    text = read_text(CONFIG_DART)

    # 1) enum Flavor { ... }
    enum_pat = re.compile(r"enum\s+Flavor\s*\{([^}]*)\}", re.S)
    m = enum_pat.search(text)
    if not m:
        raise RuntimeError("未能在 config.dart 中定位 enum Flavor")
    enum_body = m.group(1)
    items = [i.strip() for i in enum_body.split(',') if i.strip()]
    if channel not in items:
        # 在末尾追加一个项，保持逗号分隔
        new_enum_body = enum_body.rstrip()
        if new_enum_body and not new_enum_body.endswith(','):
            new_enum_body += ','
        new_enum_body += f" {channel}"
        text = text[: m.start(1) ] + new_enum_body + text[ m.end(1) : ]

    # 2) AppConfig.forFlavor 兼容两种写法
    forflavor_expr = re.compile(r"AppConfig\.forFlavor\([^)]*\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    fm = forflavor_expr.search(text)
    if fm:
        switch_body = fm.group(1)
        case_line = (
            f"      Flavor.{channel} => AppConfig(channel: '{channel}', displayName: '{display_name}', "
            f"appId: '{app_id}', apiEndpoint: Uri.parse('{api_endpoint}')),"
        )
        if case_line not in switch_body:
            new_switch_body = switch_body.rstrip() + "\n" + case_line + "\n"
            text = text[: fm.start(1) ] + new_switch_body + text[ fm.end(1) : ]
    else:
        forflavor_block = re.compile(r"static\s+AppConfig\s+forFlavor\s*\(\s*Flavor\s+f\s*\)\s*\{\s*switch\s*\(\s*f\s*\)\s*\{(.*?)\}\s*\}", re.S)
        fb = forflavor_block.search(text)
        if not fb:
            raise RuntimeError("未能定位 AppConfig.forFlavor 的 switch 块（表达式或代码块）")
        switch_body = fb.group(1)
        if not re.search(rf"case\s+Flavor\.{re.escape(channel)}\s*:", switch_body):
            case_block = (
                f"      case Flavor.{channel}:\n"
                f"        return const AppConfig(\n"
                f"          flavor: Flavor.{channel},\n"
                f"          apiEndpoint: '{api_endpoint}',\n"
                f"          appId: '{app_id}',\n"
                f"          displayName: '{display_name}',\n"
                f"        );\n"
            )
            new_switch_body = switch_body.rstrip() + "\n" + case_block
            text = text[: fb.start(1) ] + new_switch_body + text[ fb.end(1) : ]

    # 3) String flavorToString(Flavor f)
    tostr_pat = re.compile(r"String\s+flavorToString\(Flavor\s+f\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    tm = tostr_pat.search(text)
    if not tm:
        raise RuntimeError("未能定位 flavorToString 的 switch 块")
    tostr_body = tm.group(1)
    tostr_case = f"      Flavor.{channel} => '{channel}',"
    if tostr_case not in tostr_body:
        new_tostr_body = tostr_body.rstrip() + "\n" + tostr_case + "\n"
        text = text[: tm.start(1) ] + new_tostr_body + text[ tm.end(1) : ]

    # 4) flavorFromChannel 兼容两种写法
    fromch_expr = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*=>\s*switch\s*\([^)]*\)\s*\{(.*?)\};", re.S)
    cm = fromch_expr.search(text)
    if cm:
        from_body = cm.group(1)
        from_case = f"      '{channel}' => Flavor.{channel},"
        if from_case not in from_body:
            new_from_body = from_body.rstrip() + "\n" + from_case + "\n"
            text = text[: cm.start(1) ] + new_from_body + text[ cm.end(1) : ]
    else:
        fromch_block = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*\{[\s\S]*?switch\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\)\s*\{(.*?)\}\s*[\s\S]*?\}", re.S)
        cb = fromch_block.search(text)
        if not cb:
            raise RuntimeError("未能定位 flavorFromChannel 的 switch 块（表达式或代码块）")
        from_body = cb.group(1)
        case_exists = re.search(rf"case\s+'{re.escape(channel)}'\s*:", from_body) is not None
        case_block = (
            f"    case '{channel}':\n"
            f"      return Flavor.{channel};\n"
        )
        default_m = re.search(r"^\s*default\s*:.*$", from_body, re.M)
        if default_m:
            # 先移除已有的该渠道 case，然后基于最新文本重新定位 default 位置，避免索引偏移导致格式错乱
            temp_body = re.sub(rf"\s*case\s+'{re.escape(channel)}'\s*:.*?\n", "", from_body, flags=re.S)
            default_m2 = re.search(r"^\s*default\s*:.*$", temp_body, re.M)
            insert_at = default_m2.start() if default_m2 else len(temp_body)
            new_from_body = temp_body[:insert_at] + case_block + temp_body[insert_at:]
        else:
            if case_exists:
                new_from_body = from_body
            else:
                new_from_body = from_body.rstrip() + "\n" + case_block
        text = text[: cb.start(1) ] + new_from_body + text[ cb.end(1) : ]

    write_text(CONFIG_DART, text)

    # 追加：写回后自动格式化 config.dart，保证 default 分支与整体风格正确
    try:
        # 修复历史格式错乱：将粘连的 "return ...;default:" 纠正为换行形式
        try:
            raw = read_text(CONFIG_DART)
            fixed = re.sub(r"return\s+Flavor\.defaultFlavor;\s*default:", "return Flavor.defaultFlavor;\n    default:", raw)
            # 进一步规范 flavorFromChannel 的 case 顺序：将 default 块置于最后
            try:
                block_pat = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*\{[\s\S]*?switch\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\)\s*\{(.*?)\}[\s\S]*?\}", re.S)
                bm = block_pat.search(fixed)
                if bm:
                    body = bm.group(1)
                    case_pat = re.compile(r"\s*case\s+'([a-z0-9_]+)'\s*:\s*[\s\S]*?return\s+Flavor\.\1\s*;\s*", re.S)
                    default_pat = re.compile(r"\s*default\s*:\s*[\s\S]*?return\s+Flavor\.defaultFlavor\s*;\s*", re.S)
                    # 重新收集完整的 case 代码块顺序
                    case_blocks_iter = list(case_pat.finditer(body))
                    case_code = ''.join(m.group(0) for m in case_blocks_iter)
                    # 保留/补齐 'case \"default\"' 映射
                    default_case_pat = re.compile(r"\s*case\s+'default'\s*:\s*[\s\S]*?return\s+Flavor\.defaultFlavor\s*;\s*", re.S)
                    if default_case_pat.search(body) is None:
                        case_code = (
                            case_code +
                            "    case 'default':\n      return Flavor.defaultFlavor;\n"
                        )
                    default_m = default_pat.search(body)
                    default_code = default_m.group(0) if default_m else ''
                    if default_code:
                        # 移除原始的 case 与 default，再按 case + default 重建
                        temp = case_pat.sub('', body)
                        temp = default_pat.sub('', temp)
                        new_body = case_code + default_code
                        fixed = fixed[: bm.start(1) ] + new_body + fixed[ bm.end(1) : ]
            except Exception:
                pass
            if fixed != raw:
                write_text(CONFIG_DART, fixed)
        except Exception:
            pass
        _ = format_dart_code(paths=[CONFIG_DART], show_diff=False, backup=True)
    except Exception:
        # 格式化失败不阻断流程，仅在日志中可见
        pass


def update_config_remove(channel: str):
    if not CONFIG_DART.exists():
        raise FileNotFoundError(f"未找到 {CONFIG_DART}")
    text = read_text(CONFIG_DART)

    # 从 enum Flavor 移除项
    enum_pat = re.compile(r"enum\s+Flavor\s*\{([^}]*)\}", re.S)
    m = enum_pat.search(text)
    if m:
        enum_body = m.group(1)
        parts = [p.strip() for p in enum_body.split(',') if p.strip()]
        if channel in parts:
            parts = [p for p in parts if p != channel]
            new_body = ', '.join(parts)
            text = text[: m.start(1) ] + new_body + text[ m.end(1) : ]

    # 从 AppConfig.forFlavor 移除 case（表达式与代码块）
    forflavor_pat_expr = re.compile(r"AppConfig\.forFlavor\([^)]*\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    fm = forflavor_pat_expr.search(text)
    if fm:
        body = fm.group(1)
        case_line = re.compile(rf"\s*Flavor\.{re.escape(channel)}\s*=>[\s\S]*?,\s*")
        new_body = re.sub(case_line, "", body)
        text = text[: fm.start(1) ] + new_body + text[ fm.end(1) : ]
    else:
        forflavor_pat_block = re.compile(r"static\s+AppConfig\s+forFlavor\s*\(\s*Flavor\s+f\s*\)\s*\{\s*switch\s*\(\s*f\s*\)\s*\{(.*?)\}\s*\}", re.S)
        fb = forflavor_pat_block.search(text)
        if fb:
            body = fb.group(1)
            case_block_pattern = re.compile(rf"\s*case\s+Flavor\.{re.escape(channel)}\s*:\s*return\s+const\s+AppConfig\([\s\S]*?\);\s*")
            new_body = re.sub(case_block_pattern, "", body)
            text = text[: fb.start(1) ] + new_body + text[ fb.end(1) : ]

    # 从 flavorToString 移除映射（表达式写法）
    tostr_pat = re.compile(r"String\s+flavorToString\(Flavor\s+f\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    tm = tostr_pat.search(text)
    if tm:
        body = tm.group(1)
        case_line = re.compile(rf"\s*Flavor\.{re.escape(channel)}\s*=>\s*'{re.escape(channel)}',\s*")
        new_body = re.sub(case_line, "", body)
        text = text[: tm.start(1) ] + new_body + text[ tm.end(1) : ]

    # 从 flavorFromChannel 移除映射（表达式与代码块）
    fromch_pat_expr = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*=>\s*switch\s*\(channel\)\s*\{(.*?)\};", re.S)
    cm = fromch_pat_expr.search(text)
    if cm:
        body = cm.group(1)
        case_line = re.compile(rf"\s*'{re.escape(channel)}'\s*=>\s*Flavor\.{re.escape(channel)},\s*")
        new_body = re.sub(case_line, "", body)
        text = text[: cm.start(1) ] + new_body + text[ cm.end(1) : ]
    else:
        fromch_pat_block = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*\{[\s\S]*?switch\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\)\s*\{(.*?)\}[\s\S]*?\}", re.S)
        cb = fromch_pat_block.search(text)
        if cb:
            body = cb.group(1)
            case_block_pattern = re.compile(rf"\s*case\s+'{re.escape(channel)}'\s*:\s*return\s+Flavor\.{re.escape(channel)}\s*;\s*")
            new_body = re.sub(case_block_pattern, "", body)
            text = text[: cb.start(1) ] + new_body + text[ cb.end(1) : ]

    write_text(CONFIG_DART, text)

    # 追加：移除后自动格式化 config.dart，保持代码风格统一
    try:
        # 修复历史格式错乱：将粘连的 "return ...;default:" 纠正为换行形式
        try:
            raw = read_text(CONFIG_DART)
            fixed = re.sub(r"return\s+Flavor\.defaultFlavor;\s*default:", "return Flavor.defaultFlavor;\n    default:", raw)
            # 进一步规范 flavorFromChannel 的 case 顺序：将 default 块置于最后
            try:
                block_pat = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*\{[\s\S]*?switch\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\)\s*\{(.*?)\}[\s\S]*?\}", re.S)
                bm = block_pat.search(fixed)
                if bm:
                    body = bm.group(1)
                    case_pat = re.compile(r"\s*case\s+'([a-z0-9_]+)'\s*:\s*[\s\S]*?return\s+Flavor\.\1\s*;\s*", re.S)
                    default_pat = re.compile(r"\s*default\s*:\s*[\s\S]*?return\s+Flavor\.defaultFlavor\s*;\s*", re.S)
                    case_blocks_iter = list(case_pat.finditer(body))
                    case_code = ''.join(m.group(0) for m in case_blocks_iter)
                    default_case_pat = re.compile(r"\s*case\s+'default'\s*:\s*[\s\S]*?return\s+Flavor\.defaultFlavor\s*;\s*", re.S)
                    if default_case_pat.search(body) is None:
                        case_code = (
                            case_code +
                            "    case 'default':\n      return Flavor.defaultFlavor;\n"
                        )
                    default_m = default_pat.search(body)
                    default_code = default_m.group(0) if default_m else ''
                    if default_code:
                        temp = case_pat.sub('', body)
                        temp = default_pat.sub('', temp)
                        new_body = case_code + default_code
                        fixed = fixed[: bm.start(1) ] + new_body + fixed[ bm.end(1) : ]
            except Exception:
                pass
            if fixed != raw:
                write_text(CONFIG_DART, fixed)
        except Exception:
            pass
        _ = format_dart_code(paths=[CONFIG_DART], show_diff=False, backup=True)
    except Exception:
        pass


def create_flavor_entry(channel: str):
    path = LIB / "flavors" / f"main_{channel}.dart"
    if path.exists():
        return
    tpl = f"""
import 'package:flutter/material.dart';
import 'config.dart';
import '../main.dart';

void main() {{
  runApp(MyApp(config: AppConfig.forFlavor(Flavor.{channel})));
}}
"""
    write_text(path, tpl.strip() + "\n")


def remove_flavor_entry(channel: str):
    path = LIB / "flavors" / f"main_{channel}.dart"
    if path.exists():
        path.unlink()


def create_assets_folder(channel: str):
    dirp = ASSETS / "flavors" / channel
    dirp.mkdir(parents=True, exist_ok=True)
    readme = dirp / "README.md"
    if not readme.exists():
        write_text(readme, f"# {channel} flavor assets\n\nPlace brand/ad images here.\n")


def remove_assets_folder(channel: str):
    dirp = ASSETS / "flavors" / channel
    if dirp.exists():
        try:
            shutil.rmtree(dirp, ignore_errors=True)
            logging.info(f"已递归删除资源目录: {dirp}")
        except Exception as e:
            logging.warning(f"删除资源目录失败 {dirp}: {e}")


def remove_output_artifacts(channel: str):
    base = PROJECT_ROOT / "out"
    platforms = ["android", "windows", "macos", "linux", "web"]
    for plat in platforms:
        dirp = base / plat / channel
        if dirp.exists():
            try:
                shutil.rmtree(dirp, ignore_errors=True)
                logging.info(f"已删除输出产物目录: {dirp}")
            except Exception as e:
                logging.warning(f"删除输出产物目录失败 {dirp}: {e}")


def remove_build_screenshots(channel: str):
    dirp = PROJECT_ROOT / "build" / "screenshots" / channel
    if dirp.exists():
        try:
            shutil.rmtree(dirp, ignore_errors=True)
            logging.info(f"已删除截图目录: {dirp}")
        except Exception as e:
            logging.warning(f"删除截图目录失败 {dirp}: {e}")


def update_resource_manager_remove_seed_color(channel: str):
    """从 lib/common/resource_manager.dart 的 _seedColors 映射中移除对应渠道的条目。"""
    path = LIB / "common" / "resource_manager.dart"
    if not path.exists():
        return
    try:
        text = read_text(path)
        # 匹配 _seedColors 映射体
        m = re.search(r"static\s+const\s+Map<\s*Flavor\s*,\s*Color\s*>\s*_seedColors\s*=\s*\{(.*?)\}", text, re.S)
        if not m:
            return
        body = m.group(1)
        token = _flavor_token_for_channel(channel)
        # 移除形如 "Flavor.<token>: <任何值>," 的条目
        entry_pat = re.compile(rf"\s*Flavor\.{re.escape(token)}\s*:\s*[^,]+,\s*", re.S)
        new_body = re.sub(entry_pat, "", body)
        if new_body == body:
            # 没有命中，直接返回
            return
        new_text = text[: m.start(1) ] + new_body + text[ m.end(1) : ]
        write_text(path, new_text)
        logging.info(f"已从 ResourceManager._seedColors 移除 Flavor.{token} 条目")
    except Exception as e:
        logging.warning(f"清理 ResourceManager._seedColors 失败: {e}")


def create_splash_yaml(channel: str):
    path = ROOT / f"flutter_native_splash-{channel}.yaml"
    if path.exists():
        return
    tpl = f"""
flutter_native_splash:
  color: "#ffffff"
  android: true
  ios: true
  web: false
  # 可根据需要调整品牌图路径
  image: assets/flavors/{channel}/brand.png
  branding: assets/flavors/{channel}/brand.png
"""
    write_text(path, tpl.strip() + "\n")


def remove_splash_yaml(channel: str):
    path = ROOT / f"flutter_native_splash-{channel}.yaml"
    if path.exists():
        path.unlink()


def _find_block(text: str, start_keyword: str) -> Optional[tuple[int, int]]:
    """Find a top-level block starting with `start_keyword {` and return (start_idx, end_idx)."""
    start = text.find(start_keyword)
    if start == -1:
        return None
    brace_start = text.find('{', start)
    if brace_start == -1:
        return None
    depth = 0
    i = brace_start
    while i < len(text):
        ch = text[i]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return (start, i)
        i += 1
    return None


def update_android_gradle_add(channel: str):
    if not ANDROID_APP_GRADLE.exists():
        raise FileNotFoundError(f"未找到 {ANDROID_APP_GRADLE}")
    gradle = read_text(ANDROID_APP_GRADLE)

    block = _find_block(gradle, "productFlavors")
    if not block:
        raise RuntimeError("未在 build.gradle.kts 中定位 productFlavors 块")
    start, end = block
    body = gradle[gradle.find('{', start) + 1:end]

    # 如果已存在则跳过
    if re.search(rf"create\(\s*\"{re.escape(channel)}\"\s*\)", body):
        return

    # 生成 flavor 片段，保持现有风格
    app_name = f"template ({channel.upper()})"
    flavor_snippet = (
        f"        create(\"{channel}\") {{\n"
        f"            dimension = \"store\"\n"
        f"            applicationIdSuffix = \".{channel}\"\n" +
        f"            resValue(\"string\", \"app_name\", \"{app_name}\")\n"
        f"        }}\n"
    )

    insert_text = ("\n" if end > 0 and gradle[end-1] != "\n" else "") + flavor_snippet
    new_gradle = gradle[:end] + insert_text + gradle[end:]
    write_text(ANDROID_APP_GRADLE, new_gradle)


def update_android_gradle_remove(channel: str):
    if not ANDROID_APP_GRADLE.exists():
        return
    gradle = read_text(ANDROID_APP_GRADLE)

    block = _find_block(gradle, "productFlavors")
    if not block:
        return
    start, end = block
    body = gradle[gradle.find('{', start) + 1:end]

    # 更健壮的匹配：支持 create("channel") 后块结尾为换行或空白（或紧随其他 flavor）
    pattern = re.compile(rf"\s*create\(\s*\"{re.escape(channel)}\"\s*\)\s*\{{[\s\S]*?\}}\s*", re.S)
    new_body = re.sub(pattern, "", body)
    # 额外清理：移除因删除产生的多余空白与相邻闭合花括号间的多空格
    new_body = re.sub(r"\n{3,}", "\n\n", new_body)
    new_gradle = gradle[: gradle.find('{', start) + 1 ] + new_body + gradle[end:]
    write_text(ANDROID_APP_GRADLE, new_gradle)


def parse_version_from_pubspec(pubspec_path: Path) -> Optional[str]:
    try:
        text = pubspec_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    for line in text.splitlines():
        if line.strip().startswith("version:"):
            return line.split(":", 1)[1].strip()
    return None


def detect_android_package_name(channel: str) -> Optional[str]:
    candidates = [
        PROJECT_ROOT / f"android/app/src/{channel}/AndroidManifest.xml",
        PROJECT_ROOT / "android/app/src/main/AndroidManifest.xml",
    ]
    for p in candidates:
        if p.exists():
            try:
                text = p.read_text(encoding="utf-8")
                import re
                m = re.search(r'package\s*=\s*"([^"]+)"', text)
                if m:
                    return m.group(1)
            except Exception:
                continue
    return None


def update_plist_channel(path: Path, channel: str, logger: Optional[logging.Logger] = None) -> None:
    if not path.exists():
        return
    try:
        if plistlib is None:
            # 退化：无法更新，但不中断流程
            if logger:
                logger.warning("plistlib not available; skipping Info.plist update")
            return
        with path.open('rb') as f:
            pl = plistlib.load(f)
        pl['CHANNEL'] = channel
        with path.open('wb') as f:
            plistlib.dump(pl, f)
        if logger:
            logger.info(f"Updated {path} CHANNEL={channel}")
    except Exception as e:
        if logger:
            logger.warning(f"Failed to update {path}: {e}")


def find_artifacts(target: str) -> List[Path]:
    base = PROJECT_ROOT / "build/app/outputs"
    found: List[Path] = []
    if target == "apk":
        d = base / "flutter-apk"
        if d.exists():
            found = sorted(d.glob("*.apk"), key=lambda p: p.stat().st_mtime, reverse=True)
    elif target == "appbundle":
        d = base / "bundle"
        if d.exists():
            found = sorted(d.rglob("*.aab"), key=lambda p: p.stat().st_mtime, reverse=True)
    return found


def find_windows_bundle_dir(mode: str) -> Optional[Path]:
    """Locate the Windows runner output directory containing the built executable and assets."""
    cfg = "Release" if mode == "release" else "Debug"
    candidates = [
        PROJECT_ROOT / "build" / "windows" / "x64" / "runner" / cfg,
        PROJECT_ROOT / "build" / "windows" / "runner" / cfg,
    ]
    for d in candidates:
        try:
            if d.exists() and any(p.suffix.lower() == ".exe" for p in d.iterdir()):
                return d
        except Exception:
            # If listing fails, skip
            pass
    return None


def get_macos_product_name() -> str:
    """Read macOS PRODUCT_NAME from AppInfo.xcconfig, fallback to project name."""
    cfg = PROJECT_ROOT / "macos" / "Runner" / "Configs" / "AppInfo.xcconfig"
    try:
        if cfg.exists():
            for line in cfg.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith("PRODUCT_NAME") and "=" in s:
                    name = s.split("=", 1)[1].strip()
                    if name:
                        return name
    except Exception:
        pass
    # Fallback: use lowercased app name commonly used by Flutter templates
    return APP_NAME.lower()


def find_macos_app_dir(mode: str) -> Optional[Path]:
    """Locate the macOS .app bundle after flutter build macos."""
    cfg = "Release" if mode == "release" else "Debug"
    product = get_macos_product_name()
    app_path = PROJECT_ROOT / "build" / "macos" / "Build" / "Products" / cfg / f"{product}.app"
    return app_path if app_path.exists() else None


def find_linux_bundle_dir(mode: str) -> Optional[Path]:
    """Locate the Linux relocatable bundle directory produced by CMake install step."""
    cfg = "release" if mode == "release" else "debug"
    bundle = PROJECT_ROOT / "build" / "linux" / "x64" / cfg / "bundle"
    return bundle if bundle.exists() else None


def find_web_build_dir() -> Optional[Path]:
    """Locate the Flutter web build output directory."""
    d = PROJECT_ROOT / "build" / "web"
    return d if d.exists() else None


def remove_android_source_set(channel: str):
    """删除 Android 源集目录 android/app/src/<channel> 及常见变体。

    说明：Flutter 的 flavors 在 Android 对应 sourceSets 目录：
    - android/app/src/<flavor>/
    - 可选的 <flavor>Debug / <flavor>Release 变体（较少使用）
    此方法将尝试删除这些目录（忽略不存在）。
    """
    base = PROJECT_ROOT / "android" / "app" / "src"
    candidates = [
        base / channel,
        base / f"{channel}Debug",
        base / f"{channel}Release",
    ]
    for dirp in candidates:
        if dirp.exists():
            try:
                shutil.rmtree(dirp, ignore_errors=True)
                logging.info(f"已删除 Android 源集目录: {dirp}")
            except Exception as e:
                logging.warning(f"删除 Android 源集目录失败 {dirp}: {e}")


def _to_pascal_case(token: str) -> str:
    """将渠道标识转换为 PascalCase（用于 iOS 资源命名）。

    规则：按非字母数字分隔，分别对片段进行首字母大写后拼接。
    例："google" -> "Google"，"my_channel" -> "MyChannel"。
    """
    parts = re.split(r"[^0-9a-zA-Z]+", token)
    return "".join(p.capitalize() for p in parts if p)


def remove_ios_channel_assets(channel: str):
    """删除 iOS 渠道相关的资源目录与启动文件。

    包含：
    - ios/Runner/Assets.xcassets/BrandingImage<Channel>.imageset
    - ios/Runner/Assets.xcassets/LaunchBackground<Channel>.imageset
    - ios/Runner/Assets.xcassets/LaunchImage<Channel>.imageset
    - ios/Runner/Base.lproj/LaunchScreen<Channel>.storyboard

    注：默认渠道（default）通常对应 Official 命名，不建议移除。
    """
    ch_pascal = _to_pascal_case(channel)
    assets_dir = PROJECT_ROOT / "ios" / "Runner" / "Assets.xcassets"
    base_lproj = PROJECT_ROOT / "ios" / "Runner" / "Base.lproj"
    candidates = [
        assets_dir / f"BrandingImage{ch_pascal}.imageset",
        assets_dir / f"LaunchBackground{ch_pascal}.imageset",
        assets_dir / f"LaunchImage{ch_pascal}.imageset",
        base_lproj / f"LaunchScreen{ch_pascal}.storyboard",
    ]
    for p in candidates:
        try:
            if p.exists():
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                    logging.info(f"已删除 iOS 渠道资源目录: {p}")
                else:
                    p.unlink()
                    logging.info(f"已删除 iOS 渠道文件: {p}")
        except Exception as e:
            logging.warning(f"删除 iOS 渠道资源失败 {p}: {e}")


def write_release_metadata(target_dir: Path, channel: str) -> None:
    ensure_dir(target_dir)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    version = parse_version_from_pubspec(PROJECT_ROOT / "pubspec.yaml") or "unknown"
    package_name = detect_android_package_name(channel) or "unknown"
    data = {
        "build_time": timestamp,
        "package_name": package_name,
        "version": version,
        "channel": channel,
    }
    (target_dir / "metadata.json").write_text(
        __import__('json').dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def resolve_flutter_executable(logger: Optional[logging.Logger] = None) -> str:
    """Return the flutter executable path.
    Priority:
      1) Environment variable FLUTTER_BIN (if set and exists)
      2) PATH lookup via shutil.which("flutter")
      3) android/local.properties -> flutter.sdk/bin/flutter(.bat)
      4) Fallback to literal "flutter"
    """
    # 1) Explicit env var
    env_bin = os.environ.get("FLUTTER_BIN")
    if env_bin and Path(env_bin).exists():
        if logger:
            logger.info(f"Using flutter from FLUTTER_BIN: {env_bin}")
        return env_bin

    # 2) PATH
    from shutil import which as _which
    path_bin = _which("flutter")
    if path_bin:
        if logger:
            logger.info(f"Found flutter in PATH: {path_bin}")
        return path_bin

    # 3) local.properties
    lp = PROJECT_ROOT / "android" / "local.properties"
    try:
        if lp.exists():
            for line in lp.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith("flutter.sdk="):
                    sdk = s.split("=", 1)[1].strip()
                    exe_name = "flutter.bat" if os.name == "nt" else "flutter"
                    exe = Path(sdk) / "bin" / exe_name
                    if exe.exists():
                        if logger:
                            logger.info(f"Using flutter from local.properties: {exe}")
                        return str(exe)
    except Exception:
        # Ignore parsing issues and fall back
        pass

    # 4) Fallback
    if logger:
        logger.warning("Flutter executable not resolved; falling back to 'flutter'. Ensure PATH is configured.")
    return "flutter"


def resolve_dart_executable(logger: Optional[logging.Logger] = None) -> str:
    """Return the dart executable path.
    Priority:
      1) Environment variable DART_BIN (if set and exists)
      2) PATH lookup via shutil.which("dart")
      3) Fallback to literal "dart"
    """
    env_bin = os.environ.get("DART_BIN")
    if env_bin and Path(env_bin).exists():
        if logger:
            logger.info(f"Using dart from DART_BIN: {env_bin}")
        return env_bin

    from shutil import which as _which
    path_bin = _which("dart")
    if path_bin:
        if logger:
            logger.info(f"Found dart in PATH: {path_bin}")
        return path_bin

    if logger:
        logger.warning("Dart executable not resolved; falling back to 'dart'. Ensure PATH is configured.")
    return "dart"


def _collect_dart_files(paths: List[Path]) -> List[Path]:
    files: List[Path] = []
    for p in paths:
        if p.is_dir():
            files.extend(sorted(p.rglob("*.dart")))
        elif p.is_file() and p.suffix == ".dart":
            files.append(p)
    # 去重并保持顺序
    seen = set()
    uniq: List[Path] = []
    for f in files:
        if f not in seen:
            seen.add(f)
            uniq.append(f)
    return uniq


def _write_backup(src: Path, backup_suffix: str = ".bak") -> Optional[Path]:
    try:
        bak = src.with_suffix(src.suffix + backup_suffix)
        shutil.copy2(src, bak)
        return bak
    except Exception:
        return None


def _restore_backups(paths: List[Path], logger: Optional[logging.Logger] = None) -> int:
    """Restore files from `.bak` backups for the given paths (files or directories).
    Returns number of files restored.
    """
    files = _collect_dart_files(paths)
    restored = 0
    for f in files:
        bak = f.with_suffix(f.suffix + ".bak")
        if bak.exists():
            try:
                shutil.copy2(bak, f)
                restored += 1
                if logger:
                    logger.info(f"Restored from backup: {f}")
            except Exception as e:
                if logger:
                    logger.error(f"Restore failed for {f}: {e}")
    return restored


def format_dart_code(paths: List[str], show_diff: bool = True, logger: Optional[logging.Logger] = None) -> dict:
    """格式化 Dart 代码文件，支持批量、备份与差异输出。

    参数：
      - paths: Dart 源文件或目录路径列表。目录将递归收集所有 `.dart` 文件。
      - show_diff: 是否输出格式化前后差异（统一 diff）。
      - logger: 可选日志记录器。

    行为：
      - 为每个文件创建 `.bak` 备份（保留时间戳、权限）。
      - 使用官方 `dart format` 进行标准化格式化，遵循 Dart 风格指南。
      - 捕获并报告格式化过程中可能出现的错误，不影响其他文件处理。
      - 返回结构化报告，包含成功/失败、变更与差异信息。

    返回：
      dict，例如：
      {
        "total": 3,
        "formatted": 2,
        "errors": [ {"path": "...", "error": "..."} ],
        "items": [
          {
            "path": "lib/a.dart",
            "changed": true,
            "backup": "lib/a.dart.bak",
            "diff": "..."  # 可能为空字符串或省略
          }
        ]
      }
    """
    logger = logger or setup_logger("format_dart", PROJECT_ROOT / "out" / "logs")
    dart_bin = resolve_dart_executable(logger)

    input_paths = [Path(p).resolve() for p in paths] if paths else [PROJECT_ROOT / "lib", PROJECT_ROOT / "test"]
    files = _collect_dart_files(input_paths)
    if not files:
        logger.warning("未找到可格式化的 Dart 文件")
        return {"total": 0, "formatted": 0, "errors": [], "items": []}

    report_items = []
    errors = []
    formatted = 0

    for f in files:
        try:
            before = f.read_text(encoding="utf-8")
        except Exception as e:
            errors.append({"path": str(f), "error": f"读取失败: {e}"})
            if logger:
                logger.error(f"读取失败: {f} - {e}")
            continue

        bak = _write_backup(f)
        if not bak:
            errors.append({"path": str(f), "error": "备份失败"})
            if logger:
                logger.error(f"备份失败: {f}")
            # 继续尝试格式化，但记录错误

        # 调用 dart format
        try:
            proc = subprocess.run([dart_bin, "format", str(f)], cwd=str(PROJECT_ROOT), capture_output=True, text=True)
            rc = proc.returncode
            if rc != 0:
                errors.append({"path": str(f), "error": proc.stderr.strip() or proc.stdout.strip() or f"dart format 失败: 退出码 {rc}"})
                if logger:
                    logger.error(f"dart format 失败: {f} (code={rc})\n{proc.stderr}")
        except FileNotFoundError as e:
            errors.append({"path": str(f), "error": f"未找到 dart 可执行文件: {e}"})
            if logger:
                logger.error(f"未找到 dart 可执行文件: {e}")
            break
        except Exception as e:
            errors.append({"path": str(f), "error": f"执行异常: {e}"})
            if logger:
                logger.error(f"执行异常: {f} - {e}")
            continue

        # 读取格式化后内容并生成差异
        try:
            after = f.read_text(encoding="utf-8")
        except Exception as e:
            errors.append({"path": str(f), "error": f"读取格式化后内容失败: {e}"})
            if logger:
                logger.error(f"读取格式化后内容失败: {f} - {e}")
            after = before

        changed = before != after
        diff_text = ""
        if show_diff:
            diff = difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=str(f) + ".bak",
                tofile=str(f),
            )
            diff_text = "".join(diff)

        formatted += 1
        report_items.append({
            "path": str(f),
            "changed": changed,
            "backup": str(f.with_suffix(f.suffix + ".bak")) if bak else None,
            **({"diff": diff_text} if show_diff else {}),
        })

    report = {"total": len(files), "formatted": formatted, "errors": errors, "items": report_items}
    # 将报告写入 out/logs 中，便于审计
    try:
        out_dir = PROJECT_ROOT / "out" / "logs"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "dart_format_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

    # 简要日志
    logger.info(f"Dart 格式化完成：{formatted}/{len(files)} 文件处理，错误 {len(errors)}")
    return report


def cli_format_dart(args: argparse.Namespace) -> int:
    logger = setup_logger("format_dart", PROJECT_ROOT / "out" / "logs")
    if getattr(args, "restore", False):
        paths = [Path(p) for p in (args.paths or [])] if args.paths else [PROJECT_ROOT / "lib", PROJECT_ROOT / "test"]
        restored = _restore_backups(paths, logger)
        logger.info(f"已恢复 {restored} 个文件")
        return 0

    paths = args.paths or []
    report = format_dart_code(paths, show_diff=getattr(args, "show_diff", True), logger=logger)
    # 输出简要结果到控制台
    if report.get("errors"):
        logger.warning(f"发生错误 {len(report['errors'])} 个\n" + "\n".join([f"- {e['path']}: {e['error']}" for e in report["errors"]][:10]))
    return 0


# ---------------------------- 构建与运行逻辑 ----------------------------
def build(args: argparse.Namespace) -> int:
    logger = setup_logger("build", PROJECT_ROOT / "out" / "logs")

    # 环境变量与 Info.plist 更新
    os.environ["CHANNEL"] = args.channel
    logger.info(f"Exported env CHANNEL={args.channel}")
    update_plist_channel(PROJECT_ROOT / "ios/Runner/Info.plist", args.channel, logger)
    update_plist_channel(PROJECT_ROOT / "macos/Runner/Info.plist", args.channel, logger)

    # 渠道存在性检查
    ch = validate_channel(args.channel)
    if not channel_defined_in_config(ch):
        logger.error(
            f"渠道 '{ch}' 未在 lib/flavors/config.dart 的 enum Flavor 中定义。请先添加渠道或更换为已存在渠道。\n"
            f"提示：使用 'py -3 tool/build_product.py --action add --channel {ch}' 来添加该渠道。"
        )
        return 2

    # 依赖安装
    flutter_bin = resolve_flutter_executable(logger)
    # 默认先安装依赖
    rc = run_cmd([flutter_bin, "pub", "get"], cwd=PROJECT_ROOT, logger=logger)
    if rc != 0:
        logger.error("Failed to install dependencies (flutter pub get)")
        return rc

    # 入口选择
    entry = PROJECT_ROOT / f"lib/flavors/main_{args.channel}.dart"
    if not entry.exists():
        entry = PROJECT_ROOT / "lib/main.dart"
    logger.info(f"Using entry: {entry}")

    # 构建命令
    cmd = [flutter_bin, "build", args.target]
    if args.mode == "debug":
        cmd.append("--debug")
    elif args.mode == "release":
        cmd.append("--release")
    else:
        logger.error("--mode must be 'debug' or 'release'")
        return 2

    cmd += ["--dart-define", f"CHANNEL={args.channel}", "-t", str(entry)]

    # 仅在支持的目标传 flavor（Android 构建）
    if args.target in {"apk", "appbundle"}:
        cmd += ["--flavor", args.channel]

    if args.dry_run:
        logger.info(f"Dry run: {' '.join(cmd)}")
        return 0

    rc = run_cmd(cmd, cwd=PROJECT_ROOT, logger=logger)
    if rc != 0:
        return rc

    # 产物处理：Android/Windows 复制到 out/<platform>/<channel>/ 并写 release metadata（release）
    output_root = Path(args.output_path)
    if args.target in {"apk", "appbundle"}:
        artifacts = find_artifacts(args.target)
        if not artifacts:
            logger.error("No artifacts found after build")
            return 1
        artifact = artifacts[0]
        target_dir = output_root / "android" / args.channel
        ensure_dir(target_dir)

        # 生成目标文件名：应用名称_CHANNEL_UPPER_版本号_时间
        # 时间格式精确到分钟（YYYYMMDD_HHMM），保持跨平台文件名兼容（去除空格，使用下划线连接）
        channel_upper = args.channel.upper()
        version_str = parse_version_from_pubspec(PROJECT_ROOT / "pubspec.yaml") or "unknown"
        # 精确到分钟
        timestamp_minute = datetime.now().strftime("%Y%m%d_%H%M")
        # 保持原始版本号格式不变，但移除潜在空格以保证文件名安全
        version_safe = version_str.replace(" ", "")
        # 扩展名与源产物一致（apk/aab）
        ext = ''.join(artifact.suffixes) or ('.apk' if args.target == 'apk' else '.aab')
        output_filename = f"{APP_NAME}_{channel_upper}_{version_safe}_{timestamp_minute}{ext}".lower()
        target_artifact = target_dir / output_filename

        safe_copy(artifact, target_artifact)
        logger.info(f"Copied artifact to: {target_artifact}")
        if args.mode == "release":
            write_release_metadata(target_dir, args.channel)
            logger.info("Wrote release metadata.json")
        else:
            logger.info("Debug build: skip release metadata")
    elif args.target == "windows":
        bundle_dir = find_windows_bundle_dir(args.mode)
        if not bundle_dir:
            logger.error("No Windows build bundle directory found after build")
            return 1
        channel_upper = args.channel.upper()
        version_str = parse_version_from_pubspec(PROJECT_ROOT / "pubspec.yaml") or "unknown"
        timestamp_minute = datetime.now().strftime("%Y%m%d_%H%M")
        version_safe = version_str.replace(" ", "")
        bundle_name = f"{APP_NAME}_{channel_upper}_{version_safe}_{timestamp_minute}".lower()
        target_dir = output_root / "windows" / args.channel / bundle_name
        safe_copytree(bundle_dir, target_dir)
        logger.info(f"Copied Windows bundle directory to: {target_dir}")
        if args.mode == "release":
            write_release_metadata(target_dir, args.channel)
            logger.info("Wrote release metadata.json")
        else:
            logger.info("Debug build: skip release metadata")
    elif args.target == "macos":
        app_dir = find_macos_app_dir(args.mode)
        if not app_dir:
            logger.error("No macOS .app bundle found after build")
            return 1
        channel_upper = args.channel.upper()
        version_str = parse_version_from_pubspec(PROJECT_ROOT / "pubspec.yaml") or "unknown"
        timestamp_minute = datetime.now().strftime("%Y%m%d_%H%M")
        version_safe = version_str.replace(" ", "")
        bundle_name = f"{APP_NAME}_{channel_upper}_{version_safe}_{timestamp_minute}".lower()
        target_dir = output_root / "macos" / args.channel / bundle_name
        ensure_dir(target_dir)
        safe_copytree(app_dir, target_dir / app_dir.name)
        logger.info(f"Copied macOS app bundle to: {target_dir / app_dir.name}")
        if args.mode == "release":
            write_release_metadata(target_dir, args.channel)
            logger.info("Wrote release metadata.json")
        else:
            logger.info("Debug build: skip release metadata")
    elif args.target == "linux":
        bundle_dir = find_linux_bundle_dir(args.mode)
        if not bundle_dir:
            logger.error("No Linux bundle directory found after build")
            return 1
        channel_upper = args.channel.upper()
        version_str = parse_version_from_pubspec(PROJECT_ROOT / "pubspec.yaml") or "unknown"
        timestamp_minute = datetime.now().strftime("%Y%m%d_%H%M")
        version_safe = version_str.replace(" ", "")
        bundle_name = f"{APP_NAME}_{channel_upper}_{version_safe}_{timestamp_minute}".lower()
        target_dir = output_root / "linux" / args.channel / bundle_name
        safe_copytree(bundle_dir, target_dir)
        logger.info(f"Copied Linux bundle directory to: {target_dir}")
        if args.mode == "release":
            write_release_metadata(target_dir, args.channel)
            logger.info("Wrote release metadata.json")
        else:
            logger.info("Debug build: skip release metadata")
    elif args.target == "web":
        web_dir = find_web_build_dir()
        if not web_dir:
            logger.error("No web build directory found after build")
            return 1
        channel_upper = args.channel.upper()
        version_str = parse_version_from_pubspec(PROJECT_ROOT / "pubspec.yaml") or "unknown"
        timestamp_minute = datetime.now().strftime("%Y%m%d_%H%M")
        version_safe = version_str.replace(" ", "")
        bundle_name = f"{APP_NAME}_{channel_upper}_{version_safe}_{timestamp_minute}".lower()
        target_dir = output_root / "web" / args.channel / bundle_name
        safe_copytree(web_dir, target_dir)
        logger.info(f"Copied Web build directory to: {target_dir}")
        if args.mode == "release":
            write_release_metadata(target_dir, args.channel)
            logger.info("Wrote release metadata.json")
        else:
            logger.info("Debug build: skip release metadata")
    else:
        logger.info("Target platform does not implement artifact copy; build completed.")

    return 0


def run(args: argparse.Namespace) -> int:
    logger = setup_logger("run", PROJECT_ROOT / "out" / "logs")
    os.environ["CHANNEL"] = args.channel
    logger.info(f"Exported env CHANNEL={args.channel}")
    update_plist_channel(PROJECT_ROOT / "ios/Runner/Info.plist", args.channel, logger)
    update_plist_channel(PROJECT_ROOT / "macos/Runner/Info.plist", args.channel, logger)

    # 渠道存在性检查
    ch = validate_channel(args.channel)
    if not channel_defined_in_config(ch):
        logger.error(
            f"渠道 '{ch}' 未在 lib/flavors/config.dart 的 enum Flavor 中定义。请先添加渠道或更换为已存在渠道。\n"
            f"提示：使用 'py -3 tool/build_product.py --action add --channel {ch}' 来添加该渠道。"
        )
        return 2

    flutter_bin = resolve_flutter_executable(logger)
    # 默认先安装依赖
    rc = run_cmd([flutter_bin, "pub", "get"], cwd=PROJECT_ROOT, logger=logger)
    if rc != 0:
        logger.error("Failed to install dependencies (flutter pub get)")
        return rc

    entry = PROJECT_ROOT / f"lib/flavors/main_{args.channel}.dart"
    if not entry.exists():
        entry = PROJECT_ROOT / "lib/main.dart"
    logger.info(f"Using entry: {entry}")

    cmd = [flutter_bin, "run", "--dart-define", f"CHANNEL={args.channel}", "-t", str(entry)]

    # 当未指定设备时，默认在所有可用设备运行，并保留 flavor（Android 生效，其他平台忽略）
    if not args.device:
        cmd += ["--flavor", args.channel, "-d", "all"]
    else:
        # Web 设备不加 flavor，其他设备（Android/iOS/macOS）可加
        if not str(args.device).startswith("web"):
            cmd += ["--flavor", args.channel]
        cmd += ["-d", args.device]

    if args.dry_run:
        logger.info(f"Dry run: {' '.join(cmd)}")
        return 0

    return run_cmd(cmd, cwd=PROJECT_ROOT, logger=logger)


# ---------------------------- 参数解析 ----------------------------
def make_parser() -> argparse.ArgumentParser:
    from argparse import RawTextHelpFormatter
    description = (
        "统一的产品构建脚本：集成构建/运行与渠道（flavors）维护。\n"
        "\n"
        "特性：\n"
        "- 单脚本完成 Android/iOS/桌面/Web 构建与运行\n"
        "- 合并 `build_flavors`：支持渠道 add/remove 并自动更新配置\n"
        "- 移除渠道时，递归清理 `assets/flavors/<channel>`、`android/app/src/<channel>`、`ios/Runner` 中渠道 imageset/storyboard 与 `out/*/<channel>`\n"
        "- 同步清理 ResourceManager 中 _seedColors 的对应渠道条目\n"
        "- 构建/运行前校验渠道是否在 config.dart 枚举中定义，未定义则提示\n"
        "- 未指定 `--device` 时，运行默认使用 `-d all`（全设备）\n"
        "- Android 打包产物命名规范：全部小写 `template_<channel>_<version>_<YYYYMMDD_HHMM>.<ext>`\n"
        "- Windows 自动复制可运行目录（exe 与资源）到输出路径\n"
        "- macOS 自动复制 .app 包到输出路径\n"
        "- Linux 自动复制 bundle 目录到输出路径\n"
        "- Web 自动复制 build/web 目录到输出路径\n"
    )

    epilog = (
        "示例：\n"
        "  构建 APK（release，google 渠道）：\n"
        "    py -3 tool/build_product.py --action build --target apk --mode release --channel google --output-path ./out\n"
        "\n"
        "  构建 App Bundle（release，xiaomi 渠道）：\n"
        "    py -3 tool/build_product.py --action build --target appbundle --mode release --channel xiaomi\n"
        "\n"
        "  构建 Windows（release，google 渠道），并复制可运行目录：\n"
        "    py -3 tool/build_product.py --action build --target windows --mode release --channel google --output-path ./out\n"
        "\n"
        "  构建 macOS（release，google 渠道），并复制 .app 包：\n"
        "    py -3 tool/build_product.py --action build --target macos --mode release --channel google --output-path ./out\n"
        "\n"
        "  构建 Linux（release，google 渠道），并复制 bundle 目录：\n"
        "    py -3 tool/build_product.py --action build --target linux --mode release --channel google --output-path ./out\n"
        "\n"
        "  构建 Web（release，google 渠道），并复制 build/web 目录：\n"
        "    py -3 tool/build_product.py --action build --target web --mode release --channel google --output-path ./out\n"
        "\n"
        "  运行应用（未指定设备，默认 -d all）：\n"
        "    py -3 tool/build_product.py --action run --channel google\n"
        "\n"
        "  添加新渠道：\n"
        "    py -3 tool/build_product.py --action add --channel oppo\n"
        "\n"
        "  移除渠道：\n"
        "    py -3 tool/build_product.py --action remove --channel oppo\n"
        "    （将同时删除 assets/flavors/oppo、android/app/src/oppo、ios/Runner 中该渠道 imageset/storyboard 与 out/*/oppo 目录）\n"
        "\n"
        "说明：\n"
        "- Android 构建完成后，产物会复制到 `out/android/<channel>/` 并写入 `metadata.json`（release 模式）。\n"
        "- Windows 构建完成后，会复制完整可运行目录（包含 exe 与资源）到 `out/windows/<channel>/`。\n"
        "- macOS 构建完成后，会复制 `.app` 包到 `out/macos/<channel>/`。\n"
        "- Linux 构建完成后，会复制 `bundle` 目录到 `out/linux/<channel>/`。\n"
        "- Web 构建完成后，会复制 `build/web` 目录到 `out/web/<channel>/`。\n"
        "- 移除渠道会递归删除 `assets/flavors/<channel>`、`android/app/src/<channel>`、`ios/Runner` 中渠道 imageset/storyboard、`lib/flavors/main_<channel>.dart`、`out/*/<channel>` 与 `build/screenshots/<channel>`（若存在）。\n"
        "- 入口文件优先 `lib/flavors/main_<channel>.dart`，不存在时回退 `lib/main.dart`。\n"
        "- 环境变量 `CHANNEL=<channel>` 会被导出，iOS/macOS 的 Info.plist 同步写入 CHANNEL。\n"
        "- `--flavor <channel>` 会传入 Android 构建与运行，Web/桌面平台会忽略该参数。\n"
    )

    p = argparse.ArgumentParser(description=description, epilog=epilog, formatter_class=RawTextHelpFormatter)
    p.add_argument("--action", choices=["build", "run", "add", "remove", "format_dart"], help="执行动作：\n- build/run：构建或运行\n- add/remove：添加或移除渠道（flavors）\n- format_dart：格式化 Dart 源代码文件")
    p.add_argument("--channel", default="default", help="渠道标识（默认 default）。要求：小写字母开头，仅包含小写字母、数字、下划线。")
    p.add_argument("--output-path", default=str(PROJECT_ROOT / "out"), help="打包输出根目录（默认 ./out）。Android 产物归档到 `out/android/<channel>/`；Windows 目录到 `out/windows/<channel>/`；macOS .app 到 `out/macos/<channel>/`；Linux bundle 到 `out/linux/<channel>/`；Web 目录到 `out/web/<channel>/`。")
    p.add_argument("--target", default="apk", choices=["apk", "appbundle", "ios", "windows", "macos", "linux", "web"], help="构建目标：apk/appbundle/ios/windows/macos/linux/web。Android/Windows/macOS/Linux/Web 会进行产物复制。")
    p.add_argument("--mode", default="debug", choices=["debug", "release"], help="构建模式：debug/release。release 模式会写入 `metadata.json`。")
    p.add_argument("--device", help="运行设备标识（如 edge、chrome、web-server、windows、<android-id>）。未指定时默认 `-d all`。")
    # flavors 参数移除：display-name 与 api-endpoint 改为固定默认值
    p.add_argument("--dry-run", action="store_true", help="干跑模式：仅打印将执行的命令，不实际运行。用于调试。")
    # format_dart 专用参数
    p.add_argument("--paths", nargs="*", help="待格式化的 Dart 文件或目录（递归查找 .dart）。未指定则默认扫描 lib/ 与 test/ 目录。")
    p.add_argument("--restore", action="store_true", help="从 .bak 备份恢复原始内容并退出。")
    p.add_argument("--show-diff", dest="show_diff", action="store_true", default=True, help="显示格式化前后差异（统一 diff）。")
    p.add_argument("--no-show-diff", dest="show_diff", action="store_false", help="不显示差异。")
    return p


def main() -> int:
    parser = make_parser()
    args = parser.parse_args()
    try:
        if not args.action:
            print("Missing --action. Run with --help for usage.")
            return 2
        if args.action == "build":
            return build(args)
        elif args.action == "run":
            return run(args)
        elif args.action == "add":
            # 合并自 build_flavors：添加渠道
            logger = setup_logger("flavors:add", PROJECT_ROOT / "out" / "logs")
            ch = validate_channel(args.channel)
            display_name = f"{APP_NAME} ({ch})"
            app_id = f"com.template.app.{ch}"
            api_endpoint = "https://api.example.com"

            logger.info(f"Adding flavor '{ch}'")
            update_pubspec_assets(ch, True)
            create_assets_folder(ch)
            create_splash_yaml(ch)
            create_flavor_entry(ch)
            update_config_add(ch, display_name, app_id, api_endpoint)
            update_android_gradle_add(ch)
            logger.info("Flavor added successfully")
            return 0
        elif args.action == "remove":
            # 合并自 build_flavors：移除渠道
            logger = setup_logger("flavors:remove", PROJECT_ROOT / "out" / "logs")
            ch = validate_channel(args.channel)
            # 保护：默认渠道不可移除
            if ch == "default":
                logger.error("默认渠道不能移除。请保留 default 作为基线渠道。")
                return 2
            logger.info(f"Removing flavor '{ch}'")
            update_config_remove(ch)
            remove_flavor_entry(ch)
            remove_assets_folder(ch)
            remove_splash_yaml(ch)
            update_pubspec_assets(ch, False)
            update_android_gradle_remove(ch)
            # 清理 Android 源集目录
            remove_android_source_set(ch)
            # 清理 iOS 渠道资源与启动文件
            remove_ios_channel_assets(ch)
            # 额外清理：产物与截图
            remove_output_artifacts(ch)
            remove_build_screenshots(ch)
            # 清理 ResourceManager 的种子色映射条目
            update_resource_manager_remove_seed_color(ch)
            logger.info("Flavor removed successfully")
            return 0
        elif args.action == "format_dart":
            return cli_format_dart(args)
        else:
            print("Unknown action", file=sys.stderr)
            return 2
    except Exception as e:
        logger = setup_logger("build_product")
        logger.error(f"Unhandled exception: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

