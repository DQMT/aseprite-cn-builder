# aseprite-cn-builder

一键构建**简体中文版 Aseprite** 的 GitHub Actions 仓库，基于 [a1393323447/aseprite-builder](https://github.com/a1393323447/aseprite-builder) 改造（[DQMT/aseprite-builder](https://github.com/DQMT/aseprite-builder) 只是该项目的未改动 fork，本项目直接以原始项目为上游）。

与上游相比，本仓库构建出的三平台压缩包**首次启动**就自动具备：

| 项目 | 默认值 |
| --- | --- |
| 界面语言 | `sChinese`（简体中文） |
| 界面主题 | `aseprite-theme-pixel`（中文像素字体主题；扩展同时附带深色版 `aseprite-theme-pixel-dark`） |
| 便携配置 | 压缩包内的 `aseprite.ini` 已写入上述语言与主题 |

汉化文本与主题均来自 [J-11/Aseprite-Simplified-Chinese](https://github.com/J-11/Aseprite-Simplified-Chinese)，本项目不修改其文本内容，只在构建时下载、校验并整合进 Aseprite。

---

## 一、直接下载 / 一键构建

> **⚠️ 构建前必读：Aseprite EULA 规则（非常重要）**
>
> Aseprite 采用专有 [Aseprite EULA](https://github.com/aseprite/aseprite/blob/main/EULA.txt)（并非开源许可证），本仓库的构建流程同样受其约束：
>
> 1. **仅限个人使用**：EULA 允许为个人目的编译、修改源码（第 1、2(g) 条），但**禁止向任何第三方分发 Aseprite 软件副本**（第 2(b) 条 "Distribution. You may not distribute copies of the SOFTWARE PRODUCT to third parties."）。因此通过本仓库构建出的 ZIP / 解压后的程序**只能自己使用，不得重新打包、公开分享、上传网盘、做镜像或提供给他人下载**。
> 2. **不要公开传播构建产物**：公开仓库的 Actions Artifacts 与 Release 资产对所有人可见，等同于公开分发。触发构建时请把仓库 / Fork 设为 **Private**（或使用取消勾选的"不发布到 GitHub Releases"并注意 Artifact 可见性），**下载完成后及时删除 Release 资产与 Actions Artifacts**。
> 3. **不得移除版权声明**：请保留软件内的版权声明（EULA 第 2(a) 条）。
> 4. **不得反向工程**：禁止对构建产物进行反向工程、反编译或反汇编（EULA 第 2(c) 条）。
> 5. **责任自负**：使用本仓库构建的产物即表示你已阅读并同意 Aseprite EULA；如不同意，请不要构建或使用。

### 方式一：直接下载发布包

打开仓库的 **Releases** 页面，下载对应平台的 ZIP（如果还没有发布包，先按方式二或方式三触发一次构建）。

> **EULA 提醒**：发布资产是受 Aseprite EULA 约束的软件副本；请仅在个人范围内下载使用，下载完成后及时删除 Release 中的构建产物，不要二次分发。

### 方式二：Fork 后手动触发（推荐）

> **EULA 提醒**：Fork 后触发构建会自动把 ZIP 上传到 Release / Artifacts。为遵守 Aseprite EULA 的"不得向第三方分发"要求，**强烈建议将 Fork 仓库设为 Private**；如果 Fork 是公开的，请在下载后立即删除本次生成的 Release 与 Artifacts，且不要分享下载链接。

1. Fork 本仓库。
2. 在 Fork 仓库的 **Actions** 页面启用工作流 **Build and release Aseprite (简体中文)**；如果需要 Intel Mac 版本，也启用 **Build and release Aseprite (macOS x86 · 简体中文)**。
3. 打开 **Actions → Build and release Aseprite (简体中文) → Run workflow**。
4. 勾选要构建的平台（`windows`、`linux`、`macos` 默认全选），点击 **Run workflow**。
   - 勾选 **发布到 GitHub Releases**（默认）：构建成功后自动按 Aseprite 版本号打 tag 并上传资产（tag 已存在时复用）。
   - 取消勾选：不创建 Release，只把各平台 ZIP 作为 Actions Artifacts 上传，适合只验证构建。

说明：

- 一个平台都不勾选时，工作流会在开始前报错停止。
- 通过 GitHub API 触发时，平台参数为 `windows`、`linux`、`macos`，省略时默认为 `true`。
- macOS（Apple Silicon）默认包含在 `macos` 平台中；Intel Mac 版由独立的 x86 工作流构建。

### 方式三：Push 触发自动构建并发布

向 `main` 分支推送对 `BuildLog.md` 的修改，会自动构建全平台并发布 Release（与上游行为一致）。想重新构建最新正式版 Aseprite 时，往 `BuildLog.md` 追加一行即可。

> **EULA 提醒**：自动发布同样会把构建产物公开到 Release。公开仓库推送前请确认你接受产物被他人下载的风险；如需避免公开分发，请改用 Private 仓库触发构建，并在使用后删除发布资产。

---

## 二、产物说明

| 平台 | 文件名 | 说明 |
| --- | --- | --- |
| Windows x64 | `Aseprite-<版本号>-Windows.zip` | 解压即用；便携模式，`aseprite.ini` 与 `aseprite.exe` 同目录 |
| Linux x64 | `Aseprite-<版本号>-Linux.zip` | 解压后运行 `aseprite` |
| macOS（Apple Silicon） | `Aseprite-<版本号>-macOS.zip` | 内含 `Aseprite.app` 与根目录 `aseprite` 启动器，ad-hoc 签名 |
| macOS（Intel） | `Aseprite-<版本号>-macOS-x86.zip` | 由独立 x86 工作流构建，命名与 Apple Silicon 版区分，避免同名资产冲突 |

- 解压后首次启动即为简体中文界面 + 中文像素主题。
- macOS 包**未使用 Developer ID 签名，也未公证**，Gatekeeper 可能拦截；请确认信任来源后右键 → 打开。详见包内 `README-macOS.txt`。
- 如果电脑上已有旧版 Aseprite 的配置，本构建不会主动删除它：
  - Windows 便携版：直接删除新解压目录里的 `aseprite.ini` 即可恢复本构建的默认中文配置。
  - 其他情况：首次启动若仍是旧语言 / 旧主题，可在 **编辑 → 首选项 → 通用** 中把语言改为 `简体中文 (sChinese)`，在主题列表里选择 `Aseprite-theme-pixel`；或删除用户配置中的 `general.language`、`theme.selected` 两项。
  - 用户配置位置：Windows `%AppData%\Aseprite\aseprite.ini`；Linux `~/.config/aseprite/aseprite.ini`；macOS `~/Library/Application Support/Aseprite/aseprite.ini`。

---

## 三、工作流相对上游做了哪些改造

1. **编译默认值改为中文**
   `Apply Simplified Chinese defaults` 步骤在 CMake 配置前改写 `aseprite/data/pref.xml`（Aseprite 构建时会把该文件生成并编译进二进制，作为首选项默认值），把 `general.language` 的默认值改为 `sChinese`，把 `theme.selected` 的默认值改为 `aseprite-theme-pixel`。这样 Windows / Linux / macOS 首次启动（包括不使用便携配置文件的 Linux 与 macOS）都默认是中文界面 + 中文像素主题。

2. **下载并校验汉化资源**
   `Download Simplified Chinese language and pixel theme` 步骤在耗时编译开始之前下载固定版本的汉化语言包与像素主题扩展，并严格校验 SHA-256；下载失败或校验不通过会立即终止构建。

3. **把语言和主题装进构建产物**
   `Install Simplified Chinese language and pixel theme` 步骤在清理构建目录之后执行：
   - 从 `Aseprite.1.3rc1.aseprite-extension` 中取出 `sChinese.ini`，写入 `data/strings/sChinese.ini`，并补充 `[_] display_name = 简体中文`，让语言下拉列表显示为 `简体中文 (sChinese)`；
   - 把 `zhuti-xiangsu.aseprite-extension` 里的 `aseprite-theme-pixel` 主题目录解压到 `data/extensions/`，Aseprite 会把它作为内置扩展自动加载（同时提供亮色 `aseprite-theme-pixel` 与深色 `aseprite-theme-pixel-dark`）。

4. **构建产物自检**
   `Verify Simplified Chinese build` 步骤检查 `sChinese.ini`、主题扩展（`package.json`、`theme.xml`、`sheet.png`、字体等）以及生成的 `pref.xml.cpp` 中默认语言 / 默认主题确实为中文配置；任意一项不满足都会让构建失败。

5. **便携配置显式写入中文设置**
   压缩包里的 `aseprite.ini` 不再只有一行注释，而是包含 `[general] language = sChinese` 与 `[theme] selected = aseprite-theme-pixel`。

6. **Intel macOS 产物改名**
   独立 x86 工作流的产物改为 `Aseprite-<版本号>-macOS-x86.zip`，避免和 Apple Silicon 版上传同名资产时冲突。

---

## 四、汉化资源版本与更新

当前固定使用 J-11 发布的 `1.3-rc1` 资源（适配 Aseprite 1.3 系列，包含带深色模式的像素主题）：

| 资源 | 主题 / 语言 id | 下载地址 | SHA-256 |
| --- | --- | --- | --- |
| 语言包 `Aseprite.1.3rc1.aseprite-extension` | `sChinese` | https://github.com/J-11/Aseprite-Simplified-Chinese/releases/download/1.3-rc1/Aseprite.1.3rc1.aseprite-extension | `716a12b41d9bde73a89e32da29c037aa6c02a18b892e59d1dc6f0521347377d9` |
| 像素主题 `zhuti-xiangsu.aseprite-extension` | `aseprite-theme-pixel`、`aseprite-theme-pixel-dark` | https://github.com/J-11/Aseprite-Simplified-Chinese/releases/download/1.3-rc1/zhuti-xiangsu.aseprite-extension | `ab6dea7ce5ea377ddc2dccd1aee12b7f9b19a6b23ad33eceb99f51194e029e46` |

更新方法：到 J-11 仓库获取新版本资源后，**同步修改以下两个文件顶部 `env` 中的 `CN_LANGUAGE_URL`、`CN_LANGUAGE_SHA256`、`CN_THEME_URL`、`CN_THEME_SHA256` 四项**：

- `.github/workflows/build_and_release.yaml`
- `.github/workflows/build_and_release_macOS_x86.yaml`

如果新资源中语言 / 主题 id 有变化，还需要同步修改 `CN_LANGUAGE_ID` / `CN_THEME_ID`。

> 说明：汉化基于 `1.3-rc1`，而工作流总是构建 Aseprite 最新的正式版。新版 Aseprite 新增的界面文案没有对应翻译时会自动回退为英文，不影响其他中文文本和主题。

---

## 五、本地回归测试

测试不依赖真实 Aseprite 构建，只需要 Python 标准库（3.8+）：

```sh
python3 -m unittest discover -s tests -v
# Windows 可用：python -m unittest discover -s tests -v
```

每次 push 或 Pull Request 时，仓库里的 **Unit tests** 工作流也会在 `ubuntu-latest` 上自动运行整套测试；macOS 打包脚本测试需要 POSIX 符号链接，因此在 Windows 本地会自动跳过（在 Linux / macOS 上完整运行）。

覆盖内容：

- 平台选择逻辑（含所有勾选组合）；
- `apply-cn-defaults.py` 改写默认值（幂等、定位失败时报错、不误改其他配置）；
- `fetch-cn-resources.py` 下载、重试与校验和失败处理；
- `install-cn-resources.py` 校验 SHA-256、安装语言文件与主题、拒绝路径穿越 / 符号链接、缺失资源时报错；
- `verify-cn-build.py` 对构建产物的自检（语言、主题、编译默认值）；
- macOS 打包脚本、Linux 启动冒烟脚本（沿用上游测试）。

---

## 六、注意事项与已知限制

- **Linux 构建环境**：固定使用 `ubuntu-24.04`（`ubuntu-latest` 迁移到 Ubuntu 26.04 后，Aseprite 内置 libarchive 的静态 OpenSSL 依赖会导致链接失败）。打包前会用全新的临时 `HOME`、`XDG_CONFIG_HOME`、`ASEPRITE_USER_FOLDER` 运行 `aseprite --version` 做冒烟测试，它只验证构建产物能否启动，不等同于完整 GUI 或各发行版兼容性测试。
- **macOS 签名**：打包脚本只做 ad-hoc 签名并验证解压后的 `--version`，不测试访达 / GUI 启动，也不代表 Gatekeeper 信任。
- **EULA（请务必遵守）**：Aseprite 使用专有 [Aseprite EULA](https://github.com/aseprite/aseprite/blob/main/EULA.txt)，而非开源许可证。其中：
  - 第 2(b) 条明确**禁止向第三方分发软件副本**（"You may not distribute copies of the SOFTWARE PRODUCT to third parties."）；
  - 第 2(g) 条只允许出于**个人目的**编译和修改源码，或向 Aseprite 官方提交贡献；
  - 第 2(a)、2(c) 条分别禁止移除版权声明与反向工程。
  因此本仓库构建出的 ZIP / 可执行文件仅限**个人自用**，不得公开分享、重新分发或以任何形式提供给第三方；下载后请删除 Release 资产与 Actions Artifacts。本仓库只提供构建脚本，不分发 Aseprite 源码或二进制，构建与使用产生的合规责任由使用者自行承担。
- **第三方资源**：汉化作者若删除或更换其 Release 资产，需要按第四节更新下载地址并重新触发构建。

---

## 七、许可与致谢

- 本项目基于 [a1393323447/aseprite-builder](https://github.com/a1393323447/aseprite-builder)（MIT License，Copyright (c) 2023 朕与将军解战袍）改造，沿用 MIT License，见 [`LICENSE`](LICENSE)。[DQMT/aseprite-builder](https://github.com/DQMT/aseprite-builder) 是原项目的未改动 fork，本项目以原始项目 a1393323447/aseprite-builder 作为改造基础。
- 汉化语言包与中文像素主题来自 [J-11/Aseprite-Simplified-Chinese](https://github.com/J-11/Aseprite-Simplified-Chinese)，版权归原作者所有；主题基于 Aseprite 官方主题（CC-BY-4.0）修改。
- Aseprite 版权归 Igara Studio S.A. / David Capello 所有；本仓库只提供构建脚本，不分发 Aseprite 源码或二进制。使用构建产物须遵守 [Aseprite EULA](https://github.com/aseprite/aseprite/blob/main/EULA.txt)。
