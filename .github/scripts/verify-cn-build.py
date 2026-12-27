#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 Aseprite 构建产物里的简体中文配置是否完整生效。

检查三件事：
  1. 数据目录包含 sChinese 语言文件（且带有中文显示名）；
  2. 数据目录的 extensions 中注册了中文像素主题，且主题文件、字体齐全；
  3. 编译生成的 pref.xml.cpp 中，默认语言与默认主题确实是中文配置。
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path


class VerifyError(Exception):
    pass


def check_language(data_dir, language_id):
    path = data_dir / "strings" / (language_id + ".ini")
    if not path.is_file():
        raise VerifyError("missing language file: {}".format(path))
    text = path.read_text(encoding="utf-8-sig")
    if not re.search(r"[\u4e00-\u9fff]", text):
        raise VerifyError("language file has no Chinese text: {}".format(path))
    sections = re.findall(r"^\[[^\]]+\]", text, re.M)
    if len(sections) < 5:
        raise VerifyError("language file looks incomplete ({} sections): {}".format(len(sections), path))
    if not re.search(r"^\[_\]\s*$", text, re.M) or "display_name" not in text:
        raise VerifyError("language file has no [_] display_name: {}".format(path))
    return path


def check_theme(data_dir, theme_id):
    extensions_dir = data_dir / "extensions"
    if not extensions_dir.is_dir():
        raise VerifyError("missing extensions directory: {}".format(extensions_dir))

    matches = []
    for pkg_path in sorted(extensions_dir.glob("*/package.json")):
        try:
            package = json.loads(pkg_path.read_text(encoding="utf-8-sig"))
        except ValueError:
            continue
        themes = (package.get("contributes") or {}).get("themes")
        if not isinstance(themes, list):
            continue
        for item in themes:
            if isinstance(item, dict) and item.get("id") == theme_id:
                matches.append((pkg_path.parent, item))
    if len(matches) != 1:
        raise VerifyError(
            "expected exactly one extension providing theme '{}', found {}".format(
                theme_id, len(matches)))

    extension_dir, _ = matches[0]
    try:
        package = json.loads((extension_dir / "package.json").read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        raise VerifyError("invalid package.json in {}: {}".format(extension_dir, exc))
    for item in (package.get("contributes") or {}).get("themes") or []:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise VerifyError("invalid theme entry in {}".format(extension_dir))
        theme_dir = (extension_dir / item["path"]).resolve()
        try:
            theme_dir.relative_to(extension_dir.resolve())
        except ValueError:
            raise VerifyError("theme path escapes extension directory: {!r}".format(item.get("path")))
        for name in ("theme.xml", "sheet.png"):
            if not (theme_dir / name).is_file():
                raise VerifyError("theme '{}' is missing {}".format(item.get("id", "?"), name))
        if "<theme" not in (theme_dir / "theme.xml").read_text(encoding="utf-8-sig"):
            raise VerifyError("theme '{}' has an invalid theme.xml".format(item.get("id", "?")))
    return extension_dir


def check_compiled_defaults(build_dir, language_id, theme_id):
    candidates = sorted(build_dir.rglob("pref.xml.cpp"))
    if not candidates:
        raise VerifyError(
            "no generated pref.xml.cpp found under {}; patch data/pref.xml before building".format(
                build_dir))
    patterns = [
        r',\s*language\s*\(\s*this\s*,\s*"language"\s*,\s*"' + re.escape(language_id) + r'"\s*\)',
        r',\s*selected\s*\(\s*this\s*,\s*"selected"\s*,\s*"' + re.escape(theme_id) + r'"\s*\)',
    ]
    for path in candidates:
        text = path.read_text(encoding="utf-8", errors="replace")
        if all(re.search(pattern, text) for pattern in patterns):
            return path, text
    raise VerifyError(
        "generated pref.xml.cpp does not contain compiled defaults language='{}' and theme='{}' "
        "(checked: {})".format(language_id, theme_id, ", ".join(str(p) for p in candidates)))


def verify(build_dir, data_dir, language_id, theme_id):
    build_dir = Path(build_dir).resolve()
    data_path = Path(data_dir)
    if not data_path.is_absolute():
        data_path = build_dir / data_path
    data_path = data_path.resolve()

    language_path = check_language(data_path, language_id)
    theme_dir = check_theme(data_path, theme_id)
    pref_cpp, pref_text = check_compiled_defaults(build_dir, language_id, theme_id)
    return language_path, theme_dir, pref_cpp


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-dir", default=os.environ.get("CN_BUILD_DIR", "."),
        help="Aseprite 的 CMake 构建目录（相对于当前工作目录）")
    parser.add_argument(
        "--data-dir", default=os.environ.get("CN_DATA_DIR"),
        help="构建产物的 data 目录（相对路径基于 --build-dir）")
    parser.add_argument(
        "--language-id", default=os.environ.get("CN_LANGUAGE_ID", "sChinese"))
    parser.add_argument(
        "--theme-id", default=os.environ.get("CN_THEME_ID", "aseprite-theme-pixel"))
    args = parser.parse_args(argv)
    if not args.data_dir:
        parser.error("missing required value: --data-dir / CN_DATA_DIR")

    try:
        language_path, theme_dir, pref_cpp = verify(
            args.build_dir, args.data_dir, args.language_id, args.theme_id)
    except (VerifyError, OSError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        return 1

    print("Verified language file: {}".format(language_path))
    print("Verified theme extension: {}".format(theme_dir))
    print("Verified compiled defaults: {}".format(pref_cpp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
