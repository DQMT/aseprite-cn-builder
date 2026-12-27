#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Aseprite 源码里的默认语言与默认主题改成简体中文版配置。

Aseprite 在编译时会把 data/pref.xml 生成 C++ 代码并内嵌进可执行文件，
因此修改这里的默认值，可以保证 Windows、Linux、macOS 首次启动时
（即使没有便携配置文件 aseprite.ini）直接使用 sChinese 语言与中文像素主题。
"""

import argparse
import os
import re
import sys

VALUE_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


class DefaultsError(Exception):
    pass


def rewrite_option(xml, section, option, value, description):
    """把指定 section 下唯一 option 的 default 属性改写为 value。

    返回 (新 XML, 是否发生变化, 旧 default 属性, 新 default 属性)。
    """
    if not VALUE_RE.match(value or ""):
        raise DefaultsError("invalid {} value: {!r}".format(description, value))

    section_re = r'<section\s+id="{section}"\s*>(.*?)</section>'.format(
        section=re.escape(section))
    sections = list(re.finditer(section_re, xml, re.DOTALL))
    if len(sections) != 1:
        raise DefaultsError(
            'expected exactly one <section id="{}">, found {}'.format(section, len(sections)))

    body = sections[0].group(1)
    body_start = sections[0].start(1)
    option_re = r'<option\b(?=[^>]*\bid="{option}")[^>]*/>'.format(option=re.escape(option))
    options = list(re.finditer(option_re, body))
    if len(options) != 1:
        raise DefaultsError(
            'expected exactly one <option id="{}"> inside section "{}", found {}'.format(
                option, section, len(options)))

    tag = options[0].group(0)
    default_match = re.search(r'\bdefault="[^"]*"', tag)
    if not default_match:
        raise DefaultsError(
            'option "{}" in section "{}" has no default attribute'.format(option, section))

    new_default = 'default="&quot;{}&quot;"'.format(value)
    new_tag = tag[:default_match.start()] + new_default + tag[default_match.end():]
    start = body_start + options[0].start()
    end = body_start + options[0].end()
    updated = xml[:start] + new_tag + xml[end:]
    return updated, updated != xml, default_match.group(0), new_default


def apply_defaults(pref_xml, language, theme):
    with open(pref_xml, "r", encoding="utf-8", newline="") as f:
        original = f.read()

    xml, language_changed, old_lang, new_lang = rewrite_option(
        original, "general", "language", language, "language")
    xml, theme_changed, old_theme, new_theme = rewrite_option(
        xml, "theme", "selected", theme, "theme")

    if xml != original:
        with open(pref_xml, "w", encoding="utf-8", newline="") as f:
            f.write(xml)

    return {
        "changed": xml != original,
        "language": (language_changed, old_lang, new_lang),
        "theme": (theme_changed, old_theme, new_theme),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pref-xml",
        default=os.environ.get("CN_PREF_XML", os.path.join("aseprite", "data", "pref.xml")),
        help="Aseprite 源码 data/pref.xml 路径")
    parser.add_argument(
        "--language",
        default=os.environ.get("CN_LANGUAGE_ID", "sChinese"),
        help="默认语言 id")
    parser.add_argument(
        "--theme",
        default=os.environ.get("CN_THEME_ID", "aseprite-theme-pixel"),
        help="默认主题 id")
    args = parser.parse_args(argv)

    try:
        result = apply_defaults(args.pref_xml, args.language, args.theme)
    except (DefaultsError, OSError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        return 1

    for key, label, wanted in (("language", "language", args.language),
                               ("theme", "theme", args.theme)):
        changed, old, new = result[key]
        state = "updated" if changed else "already set"
        print("{}: {} ({}, {} -> {})".format(label, wanted, state, old, new))
    print("pref.xml: {} ({})".format(
        "updated" if result["changed"] else "no changes needed", args.pref_xml))
    return 0


if __name__ == "__main__":
    sys.exit(main())
