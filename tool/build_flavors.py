#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
build_flavors.py

用途：添加或移除渠道（flavor），并自动更新项目结构：
- 更新 lib/flavors/config.dart：新增/移除枚举、映射、入口配置
- 更新 pubspec.yaml：在 assets 下注册渠道目录
- 生成/删除 lib/flavors/main_<channel>.dart 入口文件
- 生成/删除 assets/flavors/<channel>/ 资源目录（含 README）
- 生成/删除 flutter_native_splash-<channel>.yaml 模板

用法示例：
  添加渠道：
    python tool/build_flavors.py --action add --channel mychannel

  移除渠道：
    python tool/build_flavors.py --action remove --channel mychannel

默认行为：
  显示名称：template (<channel>)
  包名：com.template.app.<channel>
  接口地址：https://api.example.com
"""

import argparse
import re
from pathlib import Path
import sys


def log(msg: str):
    print(f"[build_flavors] {msg}")


def fail(msg: str):
    log(f"ERROR: {msg}")
    sys.exit(1)


def validate_channel(name: str) -> str:
    # 允许小写字母、数字、下划线，必须以字母开头
    if not re.match(r"^[a-z][a-z0-9_]*$", name):
        fail("渠道名必须以小写字母开头，仅包含小写字母、数字、下划线")
    return name


ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "lib"
TOOL = ROOT / "tool"
ASSETS = ROOT / "assets"
PUBSPEC = ROOT / "pubspec.yaml"
CONFIG_DART = LIB / "flavors" / "config.dart"
ANDROID_APP_GRADLE = ROOT / "android" / "app" / "build.gradle.kts"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def update_pubspec_assets(channel: str, add: bool):
    if not PUBSPEC.exists():
        fail(f"未找到 {PUBSPEC}")
    content = read_text(PUBSPEC)

    # 目标行（使用 4 空格缩进，与当前 pubspec 风格一致）
    target_line = f"    - assets/flavors/{channel}/"

    if add:
        if target_line in content:
            log(f"pubspec.yaml 已包含 {channel} 资源目录，跳过添加")
            return
        # 找到 assets/flavors/ 出现的位置，在其后插入一行
        idx = content.find("- assets/flavors/")
        if idx == -1:
            # 如果没有基准目录，插入到 assets 列表的末尾
            lines = content.splitlines()
            try:
                start = next(i for i, l in enumerate(lines) if l.strip() == "assets:")
            except StopIteration:
                fail("pubspec.yaml 中未找到 assets: 配置，请手动添加")
            insert_at = start + 1
            while insert_at < len(lines) and (lines[insert_at].strip().startswith("-") or lines[insert_at].strip() == ""):
                insert_at += 1
            lines.insert(insert_at, target_line)
            write_text(PUBSPEC, "\n".join(lines))
            log(f"已在 pubspec.yaml 的 assets 列表中添加 {channel}")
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
            log(f"已在 pubspec.yaml 注册 assets/flavors/{channel}/")
    else:
        # 兼容不同缩进与尾随空白，使用正则整行移除
        pattern = re.compile(rf"^\s*-\s*assets/flavors/{re.escape(channel)}/\s*$", re.M)
        if not pattern.search(content):
            log(f"pubspec.yaml 未包含 {channel} 资源目录，跳过移除")
            return
        new_content = re.sub(pattern, "", content)
        write_text(PUBSPEC, new_content)
        log(f"已从 pubspec.yaml 移除 assets/flavors/{channel}/")


def update_config_add(channel: str, display_name: str, app_id: str, api_endpoint: str):
    if not CONFIG_DART.exists():
        fail(f"未找到 {CONFIG_DART}")
    text = read_text(CONFIG_DART)

    # 1) enum Flavor { ... }
    enum_pat = re.compile(r"enum\s+Flavor\s*\{([^}]*)\}", re.S)
    m = enum_pat.search(text)
    if not m:
        fail("未能在 config.dart 中定位 enum Flavor")
    enum_body = m.group(1)
    items = [i.strip() for i in enum_body.split(',') if i.strip()]
    if channel in items:
        log(f"config.dart 枚举已包含 {channel}，跳过枚举添加")
    else:
        # 在末尾追加一个项，保持逗号分隔
        new_enum_body = enum_body.rstrip()
        if new_enum_body and not new_enum_body.endswith(','):
            new_enum_body += ','
        new_enum_body += f" {channel}"
        text = text[: m.start(1) ] + new_enum_body + text[ m.end(1) : ]
        log(f"已在 Flavor 枚举中添加 {channel}")

    # 2) AppConfig.forFlavor 兼容两种写法：
    #   a) 表达式：AppConfig.forFlavor(...) => switch (f) { ... };
    #   b) 代码块：static AppConfig forFlavor(Flavor f) { switch (f) { ... } }
    forflavor_expr = re.compile(r"AppConfig\.forFlavor\([^)]*\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    fm = forflavor_expr.search(text)
    if fm:
        switch_body = fm.group(1)
        case_line = f"      Flavor.{channel} => AppConfig(channel: '{channel}', displayName: '{display_name}', appId: '{app_id}', apiEndpoint: Uri.parse('{api_endpoint}')),"
        if case_line in switch_body:
            log("forFlavor 已包含对应 case（表达式写法），跳过")
        else:
            new_switch_body = switch_body.rstrip() + "\n" + case_line + "\n"
            text = text[: fm.start(1) ] + new_switch_body + text[ fm.end(1) : ]
            log("已在 AppConfig.forFlavor（表达式）添加新渠道 case")
    else:
        forflavor_block = re.compile(r"static\s+AppConfig\s+forFlavor\s*\(\s*Flavor\s+f\s*\)\s*\{\s*switch\s*\(\s*f\s*\)\s*\{(.*?)\}\s*\}", re.S)
        fb = forflavor_block.search(text)
        if not fb:
            fail("未能定位 AppConfig.forFlavor 的 switch 块（表达式或代码块）")
        switch_body = fb.group(1)
        # 检查是否已有该渠道 case
        if re.search(rf"case\s+Flavor\.{re.escape(channel)}\s*:", switch_body):
            log("forFlavor 已包含对应 case（代码块写法），跳过")
        else:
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
            log("已在 AppConfig.forFlavor（代码块）添加新渠道 case")

    # 3) String flavorToString(Flavor f) => switch (f) { ... }
    tostr_pat = re.compile(r"String\s+flavorToString\(Flavor\s+f\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    tm = tostr_pat.search(text)
    if not tm:
        fail("未能定位 flavorToString 的 switch 块")
    tostr_body = tm.group(1)
    tostr_case = f"      Flavor.{channel} => '{channel}',"
    if tostr_case in tostr_body:
        log("flavorToString 已包含映射，跳过")
    else:
        new_tostr_body = tostr_body.rstrip() + "\n" + tostr_case + "\n"
        text = text[: tm.start(1) ] + new_tostr_body + text[ tm.end(1) : ]
        log("已在 flavorToString 添加新渠道映射")

    # 4) flavorFromChannel 兼容两种写法：
    #   a) 表达式：Flavor flavorFromChannel(String channel) => switch (channel) { ... };
    #   b) 代码块：Flavor flavorFromChannel(String channel) { ... switch (normalized) { ... } }
    fromch_expr = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*=>\s*switch\s*\([^)]*\)\s*\{(.*?)\};", re.S)
    cm = fromch_expr.search(text)
    if cm:
        from_body = cm.group(1)
        from_case = f"      '{channel}' => Flavor.{channel},"
        if from_case in from_body:
            log("flavorFromChannel 已包含映射（表达式写法），跳过")
        else:
            new_from_body = from_body.rstrip() + "\n" + from_case + "\n"
            text = text[: cm.start(1) ] + new_from_body + text[ cm.end(1) : ]
            log("已在 flavorFromChannel（表达式）添加新渠道映射")
    else:
        fromch_block = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*\{[\s\S]*?switch\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\)\s*\{(.*?)\}\s*[\s\S]*?\}", re.S)
        cb = fromch_block.search(text)
        if not cb:
            fail("未能定位 flavorFromChannel 的 switch 块（表达式或代码块）")
        from_body = cb.group(1)
        # 即使已存在，也确保 default: 位于末尾且新 case 在 default 之前
        case_exists = re.search(rf"case\s+'{re.escape(channel)}'\s*:", from_body) is not None
        case_block = (
            f"    case '{channel}':\n"
            f"      return Flavor.{channel};\n"
        )
        # 找到 default: 的位置
        default_m = re.search(r"^\s*default\s*:.*$", from_body, re.M)
        if default_m:
            insert_at = default_m.start()
            # 若已存在该 case，则先移除再在 default 之前插入，确保顺序正确
            temp_body = re.sub(rf"\s*case\s+'{re.escape(channel)}'\s*:.*?\n", "", from_body, flags=re.S)
            new_from_body = temp_body[:insert_at] + case_block + temp_body[insert_at:]
        else:
            # 无 default: 则追加到末尾
            if case_exists:
                log("flavorFromChannel 已包含映射（代码块写法），顺序无需调整")
                new_from_body = from_body
            else:
                new_from_body = from_body.rstrip() + "\n" + case_block
        text = text[: cb.start(1) ] + new_from_body + text[ cb.end(1) : ]
        log("已在 flavorFromChannel（代码块）添加/调整新渠道映射，并保证 default 在末尾")

    write_text(CONFIG_DART, text)


def update_config_remove(channel: str):
    if not CONFIG_DART.exists():
        fail(f"未找到 {CONFIG_DART}")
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
            log(f"已从 Flavor 枚举移除 {channel}")
        else:
            log("Flavor 枚举不包含该渠道，跳过枚举移除")

    # 从 AppConfig.forFlavor 移除 case（支持表达式与代码块两种写法）
    # 表达式写法：AppConfig.forFlavor(...) => switch (f) { Flavor.mhdw => ..., };
    forflavor_pat_expr = re.compile(r"AppConfig\.forFlavor\([^)]*\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    fm = forflavor_pat_expr.search(text)
    if fm:
        body = fm.group(1)
        case_line = re.compile(rf"\s*Flavor\.{re.escape(channel)}\s*=>[\s\S]*?,\s*")
        new_body = re.sub(case_line, "", body)
        text = text[: fm.start(1) ] + new_body + text[ fm.end(1) : ]
        log("已从 AppConfig.forFlavor（表达式）移除 case")
    else:
        # 代码块写法：static AppConfig forFlavor(Flavor f) { switch (f) { case Flavor.mhdw: return const AppConfig(...); } }
        forflavor_pat_block = re.compile(r"static\s+AppConfig\s+forFlavor\s*\(\s*Flavor\s+f\s*\)\s*\{\s*switch\s*\(\s*f\s*\)\s*\{(.*?)\}\s*\}", re.S)
        fb = forflavor_pat_block.search(text)
        if fb:
            body = fb.group(1)
            case_block_pattern = re.compile(rf"\s*case\s+Flavor\.{re.escape(channel)}\s*:\s*return\s+const\s+AppConfig\([\s\S]*?\);\s*")
            new_body = re.sub(case_block_pattern, "", body)
            text = text[: fb.start(1) ] + new_body + text[ fb.end(1) : ]
            log("已从 AppConfig.forFlavor（代码块）移除 case")

    # 从 flavorToString 移除映射（表达式写法）
    tostr_pat = re.compile(r"String\s+flavorToString\(Flavor\s+f\)\s*=>\s*switch\s*\(f\)\s*\{(.*?)\};", re.S)
    tm = tostr_pat.search(text)
    if tm:
        body = tm.group(1)
        case_line = re.compile(rf"\s*Flavor\.{re.escape(channel)}\s*=>\s*'{re.escape(channel)}',\s*")
        new_body = re.sub(case_line, "", body)
        text = text[: tm.start(1) ] + new_body + text[ tm.end(1) : ]
        log("已从 flavorToString 移除映射")

    # 从 flavorFromChannel 移除映射（支持表达式与代码块）
    fromch_pat_expr = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*=>\s*switch\s*\(channel\)\s*\{(.*?)\};", re.S)
    cm = fromch_pat_expr.search(text)
    if cm:
        body = cm.group(1)
        case_line = re.compile(rf"\s*'{re.escape(channel)}'\s*=>\s*Flavor\.{re.escape(channel)},\s*")
        new_body = re.sub(case_line, "", body)
        text = text[: cm.start(1) ] + new_body + text[ cm.end(1) : ]
        log("已从 flavorFromChannel（表达式）移除映射")
    else:
        fromch_pat_block = re.compile(r"Flavor\s+flavorFromChannel\(String\s+channel\)\s*\{[\s\S]*?switch\s*\(\s*[a-zA-Z_][a-zA-Z0-9_]*\s*\)\s*\{(.*?)\}[\s\S]*?\}", re.S)
        cb = fromch_pat_block.search(text)
        if cb:
            body = cb.group(1)
            case_block_pattern = re.compile(rf"\s*case\s+'{re.escape(channel)}'\s*:\s*return\s+Flavor\.{re.escape(channel)}\s*;\s*")
            new_body = re.sub(case_block_pattern, "", body)
            text = text[: cb.start(1) ] + new_body + text[ cb.end(1) : ]
            log("已从 flavorFromChannel（代码块）移除映射")

    write_text(CONFIG_DART, text)


def create_flavor_entry(channel: str):
    path = LIB / "flavors" / f"main_{channel}.dart"
    if path.exists():
        log(f"入口文件已存在：{path}")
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
    log(f"已创建入口文件 {path}")


def remove_flavor_entry(channel: str):
    path = LIB / "flavors" / f"main_{channel}.dart"
    if path.exists():
        path.unlink()
        log(f"已删除入口文件 {path}")
    else:
        log("入口文件不存在，跳过删除")


def create_assets_folder(channel: str):
    dirp = ASSETS / "flavors" / channel
    dirp.mkdir(parents=True, exist_ok=True)
    readme = dirp / "README.md"
    if not readme.exists():
        write_text(readme, f"# {channel} flavor assets\n\nPlace brand/ad images here.\n")
    log(f"已创建资源目录 {dirp}")


def remove_assets_folder(channel: str):
    dirp = ASSETS / "flavors" / channel
    if dirp.exists():
        # 仅移除我们生成的 README，保留用户可能放置的资源，避免误删
        readme = dirp / "README.md"
        if readme.exists():
            readme.unlink()
        try:
            # 如果目录为空则删除
            next(dirp.iterdir())
            log(f"资源目录非空，已保留：{dirp}")
        except StopIteration:
            dirp.rmdir()
            log(f"已删除空资源目录 {dirp}")
    else:
        log("资源目录不存在，跳过删除")


def create_splash_yaml(channel: str):
    path = ROOT / f"flutter_native_splash-{channel}.yaml"
    if path.exists():
        log(f"splash 配置已存在：{path}")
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
    log(f"已创建 splash 配置 {path}")


def remove_splash_yaml(channel: str):
    path = ROOT / f"flutter_native_splash-{channel}.yaml"
    if path.exists():
        path.unlink()
        log(f"已删除 splash 配置 {path}")
    else:
        log("splash 配置不存在，跳过删除")


def do_add(channel: str, display_name: str, app_id: str, api_endpoint: str):
    update_pubspec_assets(channel, add=True)
    update_config_add(channel, display_name, app_id, api_endpoint)
    create_flavor_entry(channel)
    create_assets_folder(channel)
    create_splash_yaml(channel)
    try:
        update_android_gradle_add(channel)
    except Exception as e:
        log(f"Android Gradle 更新失败（非致命）：{e}")
    log("渠道添加完成")


def do_remove(channel: str):
    update_pubspec_assets(channel, add=False)
    update_config_remove(channel)
    remove_flavor_entry(channel)
    remove_assets_folder(channel)
    remove_splash_yaml(channel)
    try:
        update_android_gradle_remove(channel)
    except Exception as e:
        log(f"Android Gradle 清理失败（非致命）：{e}")
    log("渠道移除完成")


def main():
    parser = argparse.ArgumentParser(description="Add or remove flavors (channels)")
    parser.add_argument("--action", choices=["add", "remove"], required=True, help="操作类型：add 或 remove")
    parser.add_argument("--channel", required=True, help="渠道名字（小写字母开头，仅含小写字母/数字/下划线）")
    # 参数精简：移除自定义显示名、包名与接口地址，统一使用默认值

    args = parser.parse_args()
    channel = validate_channel(args.channel)
    # 统一默认值：与 build_product.py 保持一致
    display_name = f"template ({channel})"
    app_id = f"com.template.app.{channel}"
    api_endpoint = "https://api.example.com"

    log(f"项目根目录：{ROOT}")
    log(f"执行动作：{args.action}，渠道：{channel}")

    if args.action == "add":
        do_add(channel, display_name, app_id, api_endpoint)
    else:
        # 保护：默认渠道不可移除
        if channel == "default":
            fail("默认渠道不能移除。请保留 default 作为基线渠道。")
        do_remove(channel)


 

#############################
# Android Gradle integration #
#############################

def _find_block(text: str, start_keyword: str) -> tuple[int, int] | None:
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
        fail(f"未找到 {ANDROID_APP_GRADLE}")
    gradle = read_text(ANDROID_APP_GRADLE)

    block = _find_block(gradle, "productFlavors")
    if not block:
        fail("未在 build.gradle.kts 中定位 productFlavors 块")
    start, end = block
    body = gradle[gradle.find('{', start) + 1:end]

    # 如果已存在则跳过
    if re.search(rf"create\(\s*\"{re.escape(channel)}\"\s*\)", body):
        log(f"Android productFlavors 已包含 {channel}，跳过添加")
        return

    # 生成 flavor 片段，保持现有风格
    app_name = f"template ({channel.upper()})"
    flavor_snippet = (
        f"        create(\"{channel}\") {{\n"
        f"            dimension = \"store\"\n"
        f"            applicationIdSuffix = \".{channel}\"\n"
        f"            resValue(\"string\", \"app_name\", \"{app_name}\")\n"
        f"        }}\n"
    )

    # 将片段追加到 productFlavors 块体结尾处（在结束大括号前），并确保有换行分隔
    insert_text = ("\n" if end > 0 and gradle[end-1] != "\n" else "") + flavor_snippet
    new_gradle = gradle[:end] + insert_text + gradle[end:]
    write_text(ANDROID_APP_GRADLE, new_gradle)
    log(f"已在 Android productFlavors 添加 {channel}")

def update_android_gradle_remove(channel: str):
    if not ANDROID_APP_GRADLE.exists():
        fail(f"未找到 {ANDROID_APP_GRADLE}")
    gradle = read_text(ANDROID_APP_GRADLE)

    block = _find_block(gradle, "productFlavors")
    if not block:
        log("未定位到 productFlavors，跳过 Android 清理")
        return
    start, end = block
    body = gradle[gradle.find('{', start) + 1:end]

    # 匹配并移除 create("channel") {...}
    pattern = re.compile(rf"\s*create\(\s*\"{re.escape(channel)}\"\s*\)\s*\{{[\s\S]*?\}}\n", re.S)
    new_body = re.sub(pattern, "", body)
    if new_body == body:
        log("Android productFlavors 未包含该渠道，跳过清理")
        return
    new_gradle = gradle[: gradle.find('{', start) + 1 ] + new_body + gradle[end:]
    write_text(ANDROID_APP_GRADLE, new_gradle)
    log(f"已从 Android productFlavors 移除 {channel}")

if __name__ == "__main__":
    main()
