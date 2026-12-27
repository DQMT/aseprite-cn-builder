#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验并安装 Aseprite 简体中文资源（sChinese 语言包 + 中文像素主题）。

资源来源：https://github.com/J-11/Aseprite-Simplified-Chinese
.aseprite-extension 本质上是 ZIP 扩展包，本脚本会：
  1. 校验下载文件的 SHA-256；
  2. 找到 id 为 sChinese 的语言条目，写入 <data>/strings/sChinese.ini；
  3. 找到声明了 aseprite-theme-pixel 的扩展目录，复制到 <data>/extensions/。
所有校验完成之后才会写入磁盘，避免留下半套资源。
"""

import argparse
import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import sys
import zipfile
from pathlib import Path

DEFAULT_DISPLAY_NAME = "简体中文"


class InstallError(Exception):
    pass


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path, expected, label):
    if not re.match(r"^[0-9a-fA-F]{64}$", expected or ""):
        raise InstallError("{}: invalid SHA-256 value {!r}".format(label, expected))
    if not Path(path).is_file():
        raise InstallError("{}: file not found: {}".format(label, path))
    actual = sha256_of(path)
    if actual.lower() != expected.lower():
        raise InstallError(
            "{}: SHA-256 mismatch for {}\n  expected: {}\n  actual:   {}".format(
                label, path, expected.lower(), actual))
    return actual.lower()


def check_safe_archive(zf, label):
    """拒绝绝对路径、.. 路径穿越与符号链接条目。"""
    for info in zf.infolist():
        name = info.filename
        if not name:
            continue
        if name.startswith("/") or name.startswith("\\") or re.match(r"^[A-Za-z]:", name):
            raise InstallError("{}: archive contains an absolute path: {!r}".format(label, name))
        normalized = posixpath.normpath(name.replace("\\", "/"))
        if normalized == ".." or normalized.startswith("../") or "/../" in normalized:
            raise InstallError("{}: archive contains an unsafe path: {!r}".format(label, name))
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise InstallError("{}: archive contains a symbolic link: {!r}".format(label, name))


def find_contribution(zf, label, kind, item_id):
    """在扩展包的 package.json 中查找 contributes.<kind> 里 id 匹配的唯一条目。"""
    matches = []
    for name in zf.namelist():
        if not name.endswith("package.json"):
            continue
        try:
            package = json.loads(zf.read(name).decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError):
            continue
        if not isinstance(package, dict):
            continue
        contributes = package.get("contributes")
        if not isinstance(contributes, dict):
            continue
        items = contributes.get(kind)
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("id") == item_id:
                matches.append((name, package, item))
    if len(matches) != 1:
        raise InstallError(
            "{}: expected exactly one '{}' entry with id '{}' in package.json, found {}".format(
                label, kind, item_id, len(matches)))
    return matches[0]


def resolve_inside_package(root, rel, label):
    """把扩展内相对路径解析为 ZIP 内的规范路径，并确认没有逃出扩展目录。"""
    if not isinstance(rel, str) or not rel:
        raise InstallError("{}: empty or invalid relative path".format(label))
    rel_posix = rel.replace("\\", "/")
    if rel_posix.startswith("/") or re.match(r"^[A-Za-z]:", rel_posix):
        raise InstallError("{}: absolute path is not allowed: {!r}".format(label, rel))
    joined = posixpath.normpath(posixpath.join(root, rel_posix) if root else rel_posix)
    if joined == ".." or joined.startswith("../"):
        raise InstallError("{}: path escapes the extension package: {!r}".format(label, rel))
    if root and not (joined == root or joined.startswith(root + "/")):
        raise InstallError("{}: path escapes the extension package: {!r}".format(label, rel))
    return joined


def prepare_language(zf, language_id, display_name):
    """读取并校验语言文件，返回 (目标文件名, 写入内容)。"""
    label = "language extension"
    pkg_json, _, item = find_contribution(zf, label, "languages", language_id)
    root = posixpath.dirname(pkg_json)
    member = resolve_inside_package(root, item.get("path"), label)
    if member not in set(zf.namelist()):
        raise InstallError("{}: package does not contain {}".format(label, member))

    text = zf.read(member).decode("utf-8-sig")
    if not re.search(r"^\[[^\]]+\]", text, re.M):
        raise InstallError("{}: {} has no translation sections".format(label, member))
    if not re.search(r"[\u4e00-\u9fff]", text):
        raise InstallError("{}: {} contains no Chinese text".format(label, member))
    if not re.search(r"^\[_\]\s*$", text, re.M):
        # 语言下拉列表会显示 "简体中文 (sChinese)"，而不是 "sChinese (sChinese)"。
        text = text.rstrip("\n") + "\n\n[_]\ndisplay_name = {}\n".format(display_name)
    return language_id + ".ini", text


def prepare_theme(zf, theme_id):
    """读取并校验主题扩展，返回 (扩展目录名, [(相对路径, 字节内容)])。"""
    label = "theme extension"
    pkg_json, package, item = find_contribution(zf, label, "themes", theme_id)
    root = posixpath.dirname(pkg_json).rstrip("/")
    if not root:
        raise InstallError("{}: package.json must live inside an extension folder".format(label))

    pkg_name = package.get("name")
    if not isinstance(pkg_name, str) or not re.match(r"^[A-Za-z0-9_.-]+$", pkg_name):
        raise InstallError("{}: invalid package name {!r}".format(label, pkg_name))

    prefix = root + "/"
    theme_path = resolve_inside_package(root, item.get("path"), label)
    files = []
    names = set()
    for info in zf.infolist():
        name = info.filename
        if info.is_dir() or name.endswith("/"):
            continue
        if not name.startswith(prefix):
            continue
        rel = name[len(prefix):]
        if not rel:
            continue
        files.append((rel, zf.read(info)))
        names.add(posixpath.join(root, rel) if root else rel)

    # 校验 package.json 中声明的每一套主题（例如亮色 + 深色）都存在且资源完整。
    themes = package.get("contributes", {}).get("themes", [])
    for theme in themes:
        if not isinstance(theme, dict):
            raise InstallError("{}: invalid themes entry".format(label))
        declared = resolve_inside_package(root, theme.get("path"), label)
        xml_name = posixpath.join(declared, "theme.xml")
        sheet_name = posixpath.join(declared, "sheet.png")
        if xml_name not in names:
            raise InstallError(
                "theme '{}': package does not contain {}".format(theme.get("id"), xml_name))
        if sheet_name not in names:
            raise InstallError(
                "theme '{}': package does not contain {}".format(theme.get("id"), sheet_name))
        xml_text = zf.read(xml_name).decode("utf-8-sig")
        if "<theme" not in xml_text:
            raise InstallError("theme '{}': {} is not a theme.xml".format(theme.get("id"), xml_name))
        for font_tag in re.findall(r"<font\b[^>]*>", xml_text):
            file_match = re.search(r'\bfile="([^"]+)"', font_tag)
            if not file_match:
                continue
            font_name = posixpath.normpath(posixpath.join(declared, file_match.group(1)))
            if not (font_name == root or font_name.startswith(root + "/")):
                raise InstallError(
                    "theme '{}': font path escapes the package: {}".format(
                        theme.get("id"), file_match.group(1)))
            if font_name not in names:
                raise InstallError(
                    "theme '{}': missing font file {}".format(
                        theme.get("id"), file_match.group(1)))

    if not files:
        raise InstallError("{}: extension folder {} contains no files".format(label, root))
    return pkg_name, files


def install_theme_files(data_dir, pkg_name, files):
    extensions_dir = data_dir / "extensions"
    extensions_dir.mkdir(parents=True, exist_ok=True)
    dest = extensions_dir / pkg_name
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or not dest.is_dir():
            raise InstallError("refusing to replace non-directory theme path: {}".format(dest))
        shutil.rmtree(dest)
    for rel, data in files:
        target = dest.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return dest


def validate_installed_theme(theme_dir, theme_id):
    pkg_path = theme_dir / "package.json"
    if not pkg_path.is_file():
        raise InstallError("installed theme is missing {}".format(pkg_path))
    try:
        package = json.loads(pkg_path.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise InstallError("invalid {}: {}".format(pkg_path, exc))
    themes = (package.get("contributes") or {}).get("themes")
    if not isinstance(themes, list):
        raise InstallError("{} does not declare any themes".format(pkg_path))
    matched = [t for t in themes if isinstance(t, dict) and t.get("id") == theme_id]
    if len(matched) != 1:
        raise InstallError(
            "{}: expected exactly one theme with id '{}', found {}".format(
                pkg_path, theme_id, len(matched)))
    for theme in themes:
        rel = theme.get("path", ".")
        theme_path = (theme_dir / rel).resolve()
        try:
            theme_path.relative_to(theme_dir.resolve())
        except ValueError:
            raise InstallError("theme path escapes package: {!r}".format(rel))
        for name in ("theme.xml", "sheet.png"):
            if not (theme_path / name).is_file():
                raise InstallError("theme '{}': missing {}".format(theme.get("id"), name))


def install(data_dir, language_ext, language_sha256, language_id,
            theme_ext, theme_sha256, theme_id, display_name):
    verify_sha256(language_ext, language_sha256, "language extension")
    verify_sha256(theme_ext, theme_sha256, "theme extension")

    data_dir = Path(data_dir).resolve()
    strings_dir = data_dir / "strings"
    if not (strings_dir / "en.ini").is_file():
        raise InstallError(
            "{} does not look like an Aseprite data directory (missing strings/en.ini)".format(
                data_dir))

    try:
        with zipfile.ZipFile(language_ext) as zf:
            check_safe_archive(zf, "language extension")
            lang_filename, lang_text = prepare_language(zf, language_id, display_name)
        with zipfile.ZipFile(theme_ext) as zf:
            check_safe_archive(zf, "theme extension")
            pkg_name, theme_files = prepare_theme(zf, theme_id)
    except zipfile.BadZipFile as exc:
        raise InstallError("invalid extension archive: {}".format(exc))

    language_dest = strings_dir / lang_filename
    with open(language_dest, "w", encoding="utf-8", newline="\n") as f:
        f.write(lang_text)

    theme_dest = install_theme_files(data_dir, pkg_name, theme_files)
    validate_installed_theme(theme_dest, theme_id)
    return language_dest, theme_dest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", default=os.environ.get("CN_DATA_DIR"),
        help="Aseprite 构建产物的 data 目录")
    parser.add_argument(
        "--language-extension", default=os.environ.get("CN_LANGUAGE_EXT"),
        help="已下载的 sChinese 语言扩展包 (.aseprite-extension) 路径")
    parser.add_argument(
        "--language-sha256", default=os.environ.get("CN_LANGUAGE_SHA256"),
        help="语言扩展包的 SHA-256")
    parser.add_argument(
        "--language-id", default=os.environ.get("CN_LANGUAGE_ID", "sChinese"),
        help="语言 id")
    parser.add_argument(
        "--display-name", default=os.environ.get("CN_LANGUAGE_DISPLAY_NAME", DEFAULT_DISPLAY_NAME),
        help="语言下拉列表中显示的名称")
    parser.add_argument(
        "--theme-extension", default=os.environ.get("CN_THEME_EXT"),
        help="已下载的中文像素主题扩展包 (.aseprite-extension) 路径")
    parser.add_argument(
        "--theme-sha256", default=os.environ.get("CN_THEME_SHA256"),
        help="主题扩展包的 SHA-256")
    parser.add_argument(
        "--theme-id", default=os.environ.get("CN_THEME_ID", "aseprite-theme-pixel"),
        help="主题 id")
    args = parser.parse_args(argv)

    for option, value in (("--data-dir / CN_DATA_DIR", args.data_dir),
                          ("--language-extension / CN_LANGUAGE_EXT", args.language_extension),
                          ("--language-sha256 / CN_LANGUAGE_SHA256", args.language_sha256),
                          ("--theme-extension / CN_THEME_EXT", args.theme_extension),
                          ("--theme-sha256 / CN_THEME_SHA256", args.theme_sha256)):
        if not value:
            parser.error("missing required value: " + option)

    try:
        language_dest, theme_dest = install(
            args.data_dir, args.language_extension, args.language_sha256, args.language_id,
            args.theme_extension, args.theme_sha256, args.theme_id, args.display_name)
    except (InstallError, OSError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        return 1

    print("Installed language: {} -> {}".format(args.language_id, language_dest))
    print("Installed theme: {} -> {}".format(args.theme_id, theme_dest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
