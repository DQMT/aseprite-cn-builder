# -*- coding: utf-8 -*-
"""Tests for the Simplified Chinese resource pipeline:

  * apply-cn-defaults.py  - patch Aseprite's data/pref.xml defaults
  * fetch-cn-resources.py - download pinned extension archives with SHA-256 checks
  * install-cn-resources.py - unpack sChinese.ini and the pixel theme into bin/data
  * verify-cn-build.py    - verify the built data directory and generated pref code
  * workflow files        - keep both workflows pinned to the same resources
"""

import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".github/scripts"
WORKFLOW_MAIN = ROOT / ".github/workflows/build_and_release.yaml"
WORKFLOW_X86 = ROOT / ".github/workflows/build_and_release_macOS_x86.yaml"

LANGUAGE_ID = "sChinese"
THEME_ID = "aseprite-theme-pixel"
THEME_DARK_ID = "aseprite-theme-pixel-dark"
DISPLAY_NAME = "简体中文"

PREF_XML = (
    '<?xml version="1.0" encoding="utf-8"?>\r\n'
    "<preferences>\r\n"
    "  <types>\r\n"
    '    <enum id="Dummy">\r\n'
    '      <value id="language" value="0" />\r\n'
    "    </enum>\r\n"
    "  </types>\r\n"
    "  <global>\r\n"
    '    <section id="general">\r\n'
    '      <option id="language" type="std::string" default="&quot;en&quot;" />\r\n'
    '      <option id="screen_scale" type="int" default="0" />\r\n'
    "    </section>\r\n"
    '    <section id="theme">\r\n'
    '      <option id="selected" type="std::string" default="&quot;default&quot;" />\r\n'
    '      <option id="font" type="std::string" />\r\n'
    "    </section>\r\n"
    '    <section id="other">\r\n'
    '      <option id="selected" type="std::string" default="&quot;keep-me&quot;" />\r\n'
    "    </section>\r\n"
    "  </global>\r\n"
    "</preferences>\r\n"
)


def clean_env(extra=None):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CN_")}
    if extra:
        env.update(extra)
    return env


def run_script(name, *args, env=None, cwd=None):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args],
        cwd=str(cwd or ROOT), env=clean_env(env), capture_output=True, text=True, timeout=60)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


class ExtensionBundle:
    """Builds realistic .aseprite-extension ZIP fixtures in a temp directory."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.language = self.root / "language.aseprite-extension"
        self.theme = self.root / "theme.aseprite-extension"
        self.language_sha = self.write_language()
        self.theme_sha = self.write_theme()

    def write_language(self, extra_entries=None, lang_path="sChinese.ini", include_txt=True):
        package = {
            "name": "aseprite-language-sChinese",
            "displayName": "Simplified Chinese",
            "version": "1.3rc1",
            "categories": ["Languages"],
            "contributes": {"languages": [{"id": LANGUAGE_ID, "path": lang_path}]},
        }
        ini = (
            "\ufeff# sChinese text\r\n"
            "[menu]\r\n"
            "file = 文件\r\n"
            "save = 保存\r\n"
            "[general]\r\n"
            "ok = 确定\r\n"
            "[theme]\r\n"
            "dark = 深色\r\n"
            "[tools]\r\n"
            "pencil = 铅笔\r\n"
            "[colors]\r\n"
            "red = 红色\r\n"
        )
        entries = {
            "1.3rc1/": None,
            "1.3rc1/package.json": json.dumps(package).encode("utf-8"),
            "1.3rc1/sChinese.ini": ini.encode("utf-8"),
        }
        if include_txt:
            entries["readme.txt"] = b"language readme\r\n"
        if extra_entries:
            entries.update(extra_entries)
        self._write_zip(self.language, entries)
        return sha256_bytes(self.language.read_bytes())

    def write_theme(self, extra_entries=None, drop=None, theme_path=".",
                    theme_ids=(THEME_ID, THEME_DARK_ID)):
        package = {
            "name": "aseprite-theme-pixel",
            "displayName": "Aseprite-theme-pixel",
            "version": "1.3",
            "categories": ["Themes"],
            "contributes": {
                "themes": [
                    {"id": theme_ids[0], "path": theme_path, "variant": "Light"},
                    {"id": theme_ids[1], "path": "./dark", "variant": "Dark"},
                ]
            },
        }
        light_xml = (
            '<?xml version="1.0" encoding="utf-8" ?>\n'
            '<theme name="Pixel" screenscaling="2" uiscaling="1">\n'
            '  <fonts>\n'
            '    <font name="Zfull-GB" type="truetype" file="./Zfull-GB.ttf"></font>\n'
            "  </fonts>\n"
            "</theme>\n"
        )
        dark_xml = light_xml.replace('name="Pixel"', 'name="Pixel Dark"')
        entries = {
            "aseprite-theme-pixel/": None,
            "aseprite-theme-pixel/dark/": None,
            "aseprite-theme-pixel/package.json": json.dumps(package).encode("utf-8"),
            "aseprite-theme-pixel/theme.xml": light_xml.encode("utf-8"),
            "aseprite-theme-pixel/sheet.png": b"\x89PNG light",
            "aseprite-theme-pixel/Zfull-GB.ttf": b"light font bytes",
            "aseprite-theme-pixel/dark/theme.xml": dark_xml.encode("utf-8"),
            "aseprite-theme-pixel/dark/sheet.png": b"\x89PNG dark",
            "aseprite-theme-pixel/dark/Zfull-GB.ttf": b"dark font bytes",
            "1.3-rc1.txt": "主题说明".encode("utf-8"),
        }
        for name in drop or ():
            entries.pop(name, None)
        if extra_entries:
            entries.update(extra_entries)
        self._write_zip(self.theme, entries)
        return sha256_bytes(self.theme.read_bytes())

    @staticmethod
    def _write_zip(path, entries):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in entries.items():
                if data is None:
                    archive.writestr(zipfile.ZipInfo(name), b"")
                else:
                    archive.writestr(name, data)


def make_data_dir(root):
    data = Path(root) / "data"
    (data / "strings").mkdir(parents=True)
    (data / "strings" / "en.ini").write_text("[_]\ndisplay_name = English\n", encoding="utf-8")
    (data / "extensions").mkdir()
    return data


def install_args(bundle, data):
    return [
        "--data-dir", str(data),
        "--language-extension", str(bundle.language),
        "--language-sha256", bundle.language_sha,
        "--theme-extension", str(bundle.theme),
        "--theme-sha256", bundle.theme_sha,
    ]


class ApplyDefaultsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cn defaults ")
        self.addCleanup(self.tmp.cleanup)
        self.pref = Path(self.tmp.name) / "pref.xml"
        self.pref.write_bytes(PREF_XML.encode("utf-8"))

    def test_rewrites_only_general_language_and_theme_selected(self):
        result = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertEqual(result.returncode, 0, result.stderr)
        text = self.pref.read_bytes().decode("utf-8")
        self.assertIn('<option id="language" type="std::string" default="&quot;sChinese&quot;" />', text)
        self.assertIn('<option id="selected" type="std::string" default="&quot;aseprite-theme-pixel&quot;" />', text)
        # Other defaults, including a decoy "selected" option, stay untouched.
        self.assertIn('<option id="screen_scale" type="int" default="0" />', text)
        self.assertIn('id="selected" type="std::string" default="&quot;keep-me&quot;"', text)
        # CRLF line endings are preserved.
        self.assertIn("\r\n", text)
        self.assertEqual(text.count("\n"), text.count("\r\n"))

    def test_is_idempotent(self):
        first = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertEqual(first.returncode, 0, first.stderr)
        after_first = self.pref.read_bytes()
        second = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.pref.read_bytes(), after_first)
        self.assertIn("already set", second.stdout)

    def test_fails_when_option_missing(self):
        broken = PREF_XML.replace('<option id="language" type="std::string" default="&quot;en&quot;" />', "")
        self.pref.write_text(broken, encoding="utf-8")
        before = self.pref.read_bytes()
        result = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("language", result.stderr)
        self.assertEqual(self.pref.read_bytes(), before)

    def test_fails_when_section_missing_or_duplicated(self):
        broken = PREF_XML.replace('<section id="theme">', '<section id="theme-extra">')
        self.pref.write_text(broken, encoding="utf-8")
        result = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("theme", result.stderr)

        duplicated = PREF_XML.replace(
            '<section id="theme">',
            '<section id="theme"><option id="selected" type="std::string" default="&quot;default&quot;" /></section><section id="theme">')
        self.pref.write_text(duplicated, encoding="utf-8")
        result = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertNotEqual(result.returncode, 0)

    def test_fails_when_default_attribute_missing(self):
        broken = PREF_XML.replace(
            '<option id="selected" type="std::string" default="&quot;default&quot;" />',
            '<option id="selected" type="std::string" />')
        self.pref.write_text(broken, encoding="utf-8")
        result = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("default", result.stderr)

    def test_fails_when_file_missing_or_value_invalid(self):
        missing = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref) + ".missing")
        self.assertNotEqual(missing.returncode, 0)
        invalid = run_script("apply-cn-defaults.py", "--pref-xml", str(self.pref),
                             "--theme", 'bad"value')
        self.assertNotEqual(invalid.returncode, 0)

    def test_accepts_environment_defaults(self):
        result = run_script("apply-cn-defaults.py", env={"CN_PREF_XML": str(self.pref)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('&quot;sChinese&quot;', self.pref.read_text(encoding="utf-8"))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class FetchResourcesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cn fetch ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.served = self.root / "served"
        self.served.mkdir()
        (self.served / "lang.bin").write_bytes(b"language archive bytes")
        (self.served / "theme.bin").write_bytes(b"theme archive bytes")
        handler = functools.partial(QuietHandler, directory=str(self.served))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        self.base_url = "http://127.0.0.1:{}".format(self.server.server_address[1])

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def env_for(self, **overrides):
        env = {
            "CN_LANGUAGE_URL": self.base_url + "/lang.bin",
            "CN_LANGUAGE_SHA256": sha256_bytes(b"language archive bytes"),
            "CN_THEME_URL": self.base_url + "/theme.bin",
            "CN_THEME_SHA256": sha256_bytes(b"theme archive bytes"),
        }
        env.update(overrides)
        return env

    def test_downloads_and_verifies_both_archives(self):
        cache = self.root / "cache"
        result = run_script("fetch-cn-resources.py", "--cache-dir", str(cache), "--attempts", "1",
                            env=self.env_for())
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertEqual((cache / "language.aseprite-extension").read_bytes(), b"language archive bytes")
        self.assertEqual((cache / "theme.aseprite-extension").read_bytes(), b"theme archive bytes")
        self.assertEqual([p.name for p in cache.iterdir() if p.name.endswith(".part")], [])

    def test_checksum_mismatch_is_fatal_and_leaves_no_partial_file(self):
        cache = self.root / "cache"
        result = run_script("fetch-cn-resources.py", "--cache-dir", str(cache), "--attempts", "1",
                            env=self.env_for(CN_THEME_SHA256="0" * 64))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 mismatch", result.stderr)
        self.assertFalse((cache / "theme.aseprite-extension").exists())
        self.assertEqual([p.name for p in cache.iterdir() if p.name.endswith(".part")], [])

    def test_http_error_and_missing_environment_fail(self):
        cache = self.root / "cache"
        result = run_script("fetch-cn-resources.py", "--cache-dir", str(cache), "--attempts", "1",
                            env=self.env_for(CN_LANGUAGE_URL=self.base_url + "/missing.bin"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("failed to download", result.stderr)

        result = run_script("fetch-cn-resources.py", "--cache-dir", str(cache),
                            env=self.env_for(CN_LANGUAGE_SHA256=""))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be set", result.stderr)


class InstallResourcesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cn install ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bundle = ExtensionBundle(self.root)
        self.data = make_data_dir(self.root)

    def install(self, *args, bundle=None, env=None):
        bundle = bundle or self.bundle
        return run_script("install-cn-resources.py", *install_args(bundle, self.data), *args, env=env)

    def test_installs_language_and_light_dark_theme(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

        lang = self.data / "strings" / "sChinese.ini"
        self.assertTrue(lang.is_file())
        raw = lang.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "installed ini should be UTF-8 without BOM")
        text = raw.decode("utf-8")
        self.assertIn("file = 文件", text)
        self.assertIn("[_]\ndisplay_name = 简体中文\n", text)

        theme = self.data / "extensions" / "aseprite-theme-pixel"
        self.assertTrue((theme / "package.json").is_file())
        self.assertTrue((theme / "theme.xml").is_file())
        self.assertTrue((theme / "sheet.png").is_file())
        self.assertTrue((theme / "Zfull-GB.ttf").is_file())
        self.assertTrue((theme / "dark" / "theme.xml").is_file())
        self.assertTrue((theme / "dark" / "sheet.png").is_file())
        self.assertTrue((theme / "dark" / "Zfull-GB.ttf").is_file())
        # Top-level notice text outside the extension folder is not installed.
        self.assertFalse((self.data / "extensions" / "1.3-rc1.txt").exists())
        self.assertFalse((self.data / "1.3-rc1.txt").exists())
        self.assertEqual(sorted(p.name for p in (self.data / "extensions").iterdir()),
                         ["aseprite-theme-pixel"])
        self.assertEqual(sorted(p.name for p in (self.data / "strings").iterdir()),
                         ["en.ini", "sChinese.ini"])

    def test_supports_environment_variables_used_by_workflow(self):
        env = {
            "CN_DATA_DIR": str(self.data),
            "CN_LANGUAGE_EXT": str(self.bundle.language),
            "CN_LANGUAGE_SHA256": self.bundle.language_sha,
            "CN_THEME_EXT": str(self.bundle.theme),
            "CN_THEME_SHA256": self.bundle.theme_sha,
            "CN_LANGUAGE_ID": LANGUAGE_ID,
            "CN_THEME_ID": THEME_ID,
        }
        result = run_script("install-cn-resources.py", env=env)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue((self.data / "strings" / "sChinese.ini").is_file())
        self.assertTrue((self.data / "extensions" / "aseprite-theme-pixel" / "theme.xml").is_file())

    def test_reinstall_replaces_theme_and_does_not_duplicate_display_name(self):
        self.assertEqual(self.install().returncode, 0)
        lang = self.data / "strings" / "sChinese.ini"
        theme = self.data / "extensions" / "aseprite-theme-pixel"
        (theme / "stale-file.txt").write_text("stale", encoding="utf-8")
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((theme / "stale-file.txt").exists())
        self.assertEqual(lang.read_text(encoding="utf-8").count("display_name"), 1)

    def test_checksum_mismatch_aborts_before_writing_anything(self):
        args = install_args(self.bundle, self.data)
        args[args.index("--theme-sha256") + 1] = "0" * 64
        result = run_script("install-cn-resources.py", *args)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256 mismatch", result.stderr)
        self.assertFalse((self.data / "strings" / "sChinese.ini").exists())
        self.assertFalse((self.data / "extensions" / "aseprite-theme-pixel").exists())

    def test_unknown_language_or_theme_fails_without_partial_install(self):
        bundle = ExtensionBundle(self.root / "wrong-language")
        ExtensionBundle._write_zip(bundle.language, {
            "1.3rc1/package.json": json.dumps({
                "name": "x",
                "contributes": {"languages": [{"id": "other", "path": "sChinese.ini"}]},
            }).encode("utf-8"),
            "1.3rc1/sChinese.ini": "[menu]\nfile = 文件\n".encode("utf-8"),
        })
        bundle.language_sha = sha256_bytes(bundle.language.read_bytes())
        result = self.install(bundle=bundle)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exactly one", result.stderr)
        self.assertFalse((self.data / "extensions" / "aseprite-theme-pixel").exists())

        theme_bundle = ExtensionBundle(self.root / "wrong-theme")
        theme_bundle.theme_sha = theme_bundle.write_theme(theme_ids=("wrong-theme-id", "wrong-dark-id"))
        result = self.install(bundle=theme_bundle)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exactly one", result.stderr)
        # Language must not be written when the theme fails validation.
        self.assertFalse((self.data / "strings" / "sChinese.ini").exists())

    def test_missing_theme_assets_are_rejected(self):
        for index, (missing, expected) in enumerate((
            ("aseprite-theme-pixel/dark/sheet.png", "does not contain"),
            ("aseprite-theme-pixel/dark/Zfull-GB.ttf", "missing font file"),
            ("aseprite-theme-pixel/theme.xml", "does not contain"),
        )):
            with self.subTest(missing=missing):
                bundle = ExtensionBundle(self.root / "drop-{}".format(index))
                bundle.theme_sha = bundle.write_theme(drop={missing})
                result = self.install(bundle=bundle)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr)
                self.assertFalse((self.data / "extensions" / "aseprite-theme-pixel").exists())

    def test_rejects_path_traversal_and_symlink_entries(self):
        bundle = ExtensionBundle(self.root / "unsafe1")
        bundle.theme_sha = bundle.write_theme(extra_entries={"../escaped.txt": b"escape"})
        result = self.install(bundle=bundle)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsafe path", result.stderr)
        self.assertFalse((self.root / "escaped.txt").exists())

        bundle2 = ExtensionBundle(self.root / "unsafe2")
        info = zipfile.ZipInfo("aseprite-theme-pixel/link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(bundle2.theme, "a") as archive:
            archive.writestr(info, "theme.xml")
        bundle2.theme_sha = sha256_bytes(bundle2.theme.read_bytes())
        result = self.install(bundle=bundle2)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("symbolic link", result.stderr)

    def test_rejects_language_path_escaping_package(self):
        bundle = ExtensionBundle(self.root / "escape")
        bundle.language_sha = bundle.write_language(lang_path="../outside.ini")
        result = self.install(bundle=bundle)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("escapes the extension package", result.stderr)
        self.assertFalse((self.root / "outside.ini").exists())

    def test_requires_aseprite_data_directory(self):
        (self.data / "strings" / "en.ini").unlink()
        result = self.install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("strings/en.ini", result.stderr)

    def test_missing_required_arguments_fail(self):
        result = run_script("install-cn-resources.py")
        self.assertNotEqual(result.returncode, 0)


def make_pref_cpp(root, language=LANGUAGE_ID, theme=THEME_ID):
    build = Path(root) / "build"
    target = build / "src" / "app" / "pref.xml.cpp"
    target.parent.mkdir(parents=True)
    target.write_text(
        "// Don't modify, generated file from pref.xml\n"
        "GeneralPref::GeneralPref(const std::string& name)\n"
        '  : Section(std::string(!name.empty() ? name + ".": "") + "general")\n'
        '  , language(this, "language", "{}")\n'
        "{{\n}}\n"
        "ThemePref::ThemePref(const std::string& name)\n"
        '  : Section(std::string(!name.empty() ? name + ".": "") + "theme")\n'
        '  , selected(this, "selected", "{}")\n'
        "{{\n}}\n".format(language, theme),
        encoding="utf-8")
    return build


class VerifyCnBuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cn verify ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        bundle = ExtensionBundle(self.root)
        self.build = make_pref_cpp(self.root)
        self.data = make_data_dir(self.build / "bin")
        result = run_script("install-cn-resources.py", *install_args(bundle, self.data))
        self.assertEqual(result.returncode, 0, result.stderr)

    def verify(self, *args, env=None):
        if not args:
            args = ("--build-dir", str(self.build), "--data-dir", "bin/data")
        return run_script("verify-cn-build.py", *args, env=env, cwd=self.root)

    def test_passes_with_complete_chinese_resources_and_compiled_defaults(self):
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("sChinese.ini", result.stdout)
        self.assertIn("aseprite-theme-pixel", result.stdout)
        self.assertIn("pref.xml.cpp", result.stdout)

    def test_supports_environment_variables_used_by_workflow(self):
        env = {"CN_DATA_DIR": "bin/data", "CN_LANGUAGE_ID": LANGUAGE_ID, "CN_THEME_ID": THEME_ID}
        result = self.verify("--build-dir", str(self.build), env=env)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_fails_when_language_missing_or_untranslated(self):
        lang = self.data / "strings" / "sChinese.ini"
        lang.unlink()
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing language file", result.stderr)

        lang.write_text("[menu]\nfile = File\n", encoding="utf-8")
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no Chinese text", result.stderr)

        lang.write_text(
            "[_]\ndisplay_name = 简体中文\n[menu]\nfile = 文件\n[a]\nx = 甲\n[b]\ny = 乙\n[c]\nz = 丙\n",
            encoding="utf-8")
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_fails_when_theme_missing(self):
        (self.data / "extensions" / "aseprite-theme-pixel" / "dark" / "sheet.png").unlink()
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing sheet.png", result.stderr)

        (self.data / "extensions" / "aseprite-theme-pixel" / "package.json").write_text(
            json.dumps({"name": "x", "contributes": {"themes": [{"id": "other", "path": "."}]}}),
            encoding="utf-8")
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exactly one extension", result.stderr)

    def test_fails_when_compiled_defaults_are_not_chinese(self):
        for lang, theme, expected in (
            (LANGUAGE_ID, "default", "compiled defaults"),
            ("en", THEME_ID, "compiled defaults"),
        ):
            with self.subTest(language=lang, theme=theme):
                build = make_pref_cpp(self.root / ("b-{}-{}".format(lang, theme)),
                                      language=lang, theme=theme)
                result = self.verify("--build-dir", str(build), "--data-dir", str(self.data))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(expected, result.stderr)

    def test_fails_when_generated_pref_file_is_missing(self):
        build = make_pref_cpp(self.root / "no-pref")
        (build / "src" / "app" / "pref.xml.cpp").unlink()
        result = self.verify("--build-dir", str(build), "--data-dir", str(self.data))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no generated pref.xml.cpp", result.stderr)


class WorkflowPinningTests(unittest.TestCase):
    """Both workflows must apply the same Chinese pipeline and pinned resources."""

    EXPECTED_PINS = (
        "CN_LANGUAGE_ID: sChinese",
        "CN_THEME_ID: aseprite-theme-pixel",
        "https://github.com/J-11/Aseprite-Simplified-Chinese/releases/download/1.3-rc1/Aseprite.1.3rc1.aseprite-extension",
        "CN_LANGUAGE_SHA256: 716a12b41d9bde73a89e32da29c037aa6c02a18b892e59d1dc6f0521347377d9",
        "https://github.com/J-11/Aseprite-Simplified-Chinese/releases/download/1.3-rc1/zhuti-xiangsu.aseprite-extension",
        "CN_THEME_SHA256: ab6dea7ce5ea377ddc2dccd1aee12b7f9b19a6b23ad33eceb99f51194e029e46",
    )
    REQUIRED_SNIPPETS = (
        "apply-cn-defaults.py",
        "fetch-cn-resources.py",
        "install-cn-resources.py",
        "verify-cn-build.py",
        "language = $CN_LANGUAGE_ID",
        "selected = $CN_THEME_ID",
    )

    def test_workflows_share_pinned_chinese_pipeline(self):
        for workflow in (WORKFLOW_MAIN, WORKFLOW_X86):
            text = workflow.read_text(encoding="utf-8")
            with self.subTest(workflow=workflow.name):
                for pin in self.EXPECTED_PINS:
                    self.assertIn(pin, text)
                for snippet in self.REQUIRED_SNIPPETS:
                    self.assertIn(snippet, text)

    def test_main_workflow_step_order(self):
        text = WORKFLOW_MAIN.read_text(encoding="utf-8")
        order = [
            "Apply Simplified Chinese defaults",
            "Download Simplified Chinese language and pixel theme",
            "Generating Makefiles",
            "Compiling",
            "Verify bundled translations",
            "Install Simplified Chinese language and pixel theme",
            "Verify Simplified Chinese build",
            "Make portable zip",
        ]
        positions = [text.index(step) for step in order]
        self.assertEqual(positions, sorted(positions))
        # The portable config is written before zipping/uploading.
        self.assertLess(text.index("Make portable zip"), text.index("Upload release"))


if __name__ == "__main__":
    unittest.main()
