# macOS Apple Silicon 构建

社区版与 `dev` 共用根目录的 CMake 工程和 `HachiShifterNext` 目标。Mac 使用 Apple Clang 和 Ninja 构建 Release，目标为 arm64、macOS 14 或更新版本。ONNX Runtime 固定为 1.22.0，自动选择默认使用 CPU。

## 本机构建和验包

需要 Apple Command Line Tools 或 Xcode、CMake 3.24+、Ninja 和 Python 3。

```sh
tools/build-macos.sh build-macos
python3 tools/package-macos.py build-macos
python3 tools/verify-macos-package.py dist/HachiShifterNext-macos-arm64-app.zip
```

构建脚本默认并行度为 2，可用 `CMAKE_BUILD_PARALLEL_LEVEL` 调整。它通过选中的工具链寻找 macOS SDK，也接受 `SDKROOT` 指定的 SDK 路径。重新打包时用 `--output` 指向新的输出目录。

ZIP 包含 `.app`、编译时的源码提交信息、许可证和文件清单，旁边附有 SHA-256。验包脚本先解压并验证清单、架构和签名，再运行仓库已有的冒烟测试，日志写入 `validation/macos/`。

## 功能和发布

默认是 app-only 预览包，包含原生渲染器、翻译目录和 ONNX Runtime。需要权重的算法由用户选择兼容的模型路径。

在 ONNX Runtime 提供 Core ML 的构建中，可以在分析设置中显式选择 CoreML，或对命令行设置 `HACHISHIFTER_INFERENCE=coreml`。语音分析的 FCPE 会把受支持的算子交给 Core ML，GAME 继续使用 CPU。DiffSinger、WCSNDM 等需要独立移植的外部运行时留待后续验证。

`macos-build.yml` 在 `macos` 分支 push、面向 `macos` 的 PR 和手动触发时执行同样的脚本。Actions 产物使用 ad-hoc 签名。选定公开版本后，为对应提交打独立的 Mac 标签，使用发布者的 Developer ID 签名并完成公证，然后验证最终发行包并上传到 fork 的 Releases。发布时提供对应源码、构建脚本与适用许可证，核对拟附带的依赖和模型的分发条款。

仓库变量 `HACHI_LOCAL_MAC_RUNNER` 可以指定本地 runner 标签，供仓库所有者推送 `macos` 分支时使用。GitHub 记录构建和验包结果，本地 runner 的依赖缓存保存在 runner 工作区，ZIP 和测试报告保存在该次任务的工作目录，可直接安装。其他事件由 GitHub 的 `macos-26` runner 执行，并上传对应产物。
