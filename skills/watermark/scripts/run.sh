#!/bin/bash
# =============================================================================
# watermark skill 启动脚本 (Linux / macOS)
# 自动检测当前 OS 和 CPU 架构，调用匹配的二进制文件。
# 所有命令行参数原样透传给 watermark 二进制。
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ASSETS_DIR="$SCRIPT_DIR/../assets"

# --- 检测操作系统 ---
detect_os() {
    case "$(uname -s)" in
        Linux)  echo "linux" ;;
        Darwin) echo "darwin" ;;
        *)
            echo "ERROR: 不支持的操作系统: $(uname -s)" >&2
            echo "当前支持: Linux, macOS" >&2
            exit 1
            ;;
    esac
}

# --- 检测 CPU 架构 ---
detect_arch() {
    local arch
    arch="$(uname -m)"
    case "$arch" in
        x86_64|amd64)
            echo "amd64"
            ;;
        i386|i486|i586|i686)
            echo "386"
            ;;
        arm64|aarch64)
            echo "arm64"
            ;;
        *)
            echo "ERROR: 不支持的 CPU 架构: $arch" >&2
            echo "当前支持: amd64 (x86_64), 386 (i686), arm64 (aarch64)" >&2
            exit 1
            ;;
    esac
}

# --- 主流程 ---
OS=$(detect_os)
ARCH=$(detect_arch)
BINARY="$ASSETS_DIR/watermark-${OS}-${ARCH}"

# macOS Apple Silicon (arm64)
if [ "$OS" = "darwin" ] && [ "$ARCH" = "arm64" ]; then
    BINARY="$ASSETS_DIR/watermark-darwin-arm64"
fi

if [ ! -f "$BINARY" ]; then
    echo "ERROR: 找不到匹配的二进制文件: $BINARY" >&2
    echo "请确认 skill/assets/ 目录中包含对应平台的制品。" >&2
    exit 1
fi

if [ ! -x "$BINARY" ]; then
    chmod +x "$BINARY" || {
        echo "ERROR: 无法设置二进制文件的可执行权限: $BINARY" >&2
        exit 1
    }
fi

exec "$BINARY" "$@"
