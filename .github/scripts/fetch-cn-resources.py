#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""下载并校验简体中文资源（sChinese 语言包与中文像素主题扩展）。

资源固定指向 J-11/Aseprite-Simplified-Chinese 的 1.3-rc1 发布，
并使用 SHA-256 校验，保证每次构建拿到的都是同一份汉化资源。
"""

import argparse
import hashlib
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path


class FetchError(Exception):
    pass


class ChecksumError(FetchError):
    pass


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url, dest, expected_sha256, attempts=5, timeout=180):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")

    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "aseprite-cn-builder"})
            with urllib.request.urlopen(request, timeout=timeout) as response, \
                    open(part, "wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)

            digest = sha256_of(part)
            if digest.lower() != expected_sha256.lower():
                part.unlink(missing_ok=True)
                raise ChecksumError(
                    "SHA-256 mismatch for {}\n  expected: {}\n  actual:   {}".format(
                        url, expected_sha256.lower(), digest.lower()))
            os.replace(part, dest)
            return digest.lower()
        except ChecksumError:
            raise
        except Exception as exc:  # network errors are retried
            last_error = exc
            part.unlink(missing_ok=True)
            if attempt < attempts:
                time.sleep(min(2 * attempt, 6))
    raise FetchError("failed to download {} after {} attempts: {}".format(url, attempts, last_error))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache-dir",
        default=os.environ.get("CN_CACHE_DIR") or os.path.join(
            os.environ.get("RUNNER_TEMP") or tempfile.gettempdir(), "aseprite-cn"),
        help="资源下载目录")
    parser.add_argument("--attempts", type=int, default=5, help="每个资源的最大下载尝试次数")
    parser.add_argument("--timeout", type=int, default=180, help="单次请求超时时间（秒）")
    args = parser.parse_args(argv)

    jobs = [
        ("language", "CN_LANGUAGE_URL", "CN_LANGUAGE_SHA256", "language.aseprite-extension"),
        ("theme", "CN_THEME_URL", "CN_THEME_SHA256", "theme.aseprite-extension"),
    ]
    cache_dir = Path(args.cache_dir)
    for label, url_key, sha_key, filename in jobs:
        url = os.environ.get(url_key, "")
        expected = os.environ.get(sha_key, "")
        if not url or len(expected) != 64:
            print("ERROR: {} / {} must be set".format(url_key, sha_key), file=sys.stderr)
            return 1
        try:
            digest = fetch(url, cache_dir / filename, expected,
                           attempts=max(1, args.attempts), timeout=args.timeout)
        except (FetchError, OSError) as exc:
            print("ERROR: {}: {}".format(label, exc), file=sys.stderr)
            return 1
        print("{}: ok sha256={} -> {}".format(label, digest, cache_dir / filename))
    return 0


if __name__ == "__main__":
    sys.exit(main())
