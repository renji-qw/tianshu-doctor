#!/usr/bin/env bash
# 用 dpkg-deb 把 tianshu-doctor 打成 Debian 安装包。
# 纯打包：不制作 ISO、不出盘、不触及内核。
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-0.1.0}"
OUT_DIR="${2:-$ROOT_DIR/dist}"
PKG_NAME="tianshu-doctor"
ARCH="all"

BUILD_DIR="$(mktemp -d)"
trap 'rm -rf "$BUILD_DIR"' EXIT

PKG_DIR="$BUILD_DIR/${PKG_NAME}_${VERSION}"
INSTALL_DIR="$PKG_DIR/usr/share/${PKG_NAME}"
mkdir -p "$INSTALL_DIR/core" "$INSTALL_DIR/gui" "$INSTALL_DIR/assets/fonts" \
         "$PKG_DIR/DEBIAN" "$PKG_DIR/usr/bin"

# 程序文件
cp "$ROOT_DIR/core/collect.py" "$INSTALL_DIR/core/"
cp "$ROOT_DIR/core/report.py"  "$INSTALL_DIR/core/"
cp "$ROOT_DIR/gui/tianshu_metrics_gui.py" "$INSTALL_DIR/gui/"
cp "$ROOT_DIR/assets/fonts/NotoSansSC-Subset.otf" "$INSTALL_DIR/assets/fonts/"
cp "$ROOT_DIR/README.md" "$INSTALL_DIR/"
cp "$ROOT_DIR/LICENSE"  "$INSTALL_DIR/"

# 可执行入口
cat > "$PKG_DIR/usr/bin/tianshu-collect" <<'EOF'
#!/usr/bin/env bash
exec python3 /usr/share/tianshu-doctor/core/collect.py "$@"
EOF
cat > "$PKG_DIR/usr/bin/tianshu-report" <<'EOF'
#!/usr/bin/env bash
exec python3 /usr/share/tianshu-doctor/core/report.py "$@"
EOF
cat > "$PKG_DIR/usr/bin/tianshu-gui" <<'EOF'
#!/usr/bin/env bash
exec python3 /usr/share/tianshu-doctor/gui/tianshu_metrics_gui.py "$@"
EOF
chmod 0755 "$PKG_DIR/usr/bin/"*

# 控制文件
INSTALLED_SIZE=$(du -sk "$PKG_DIR/usr" | cut -f1)
cat > "$PKG_DIR/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: python3
Installed-Size: ${INSTALLED_SIZE}
Maintainer: tianshu-doctor contributors
Description: 电脑指标体检工具（采集器 + Tkinter GUI + 报告绘图）
 采集本机内存/CPU/磁盘/uptime，输出 JSON/CSV，用 matplotlib 绘图，
 并提供 Tkinter 面板从 GitHub Release 拉取并汇总数据。
 本包不含内核模块、不制作 ISO、不写盘。
EOF

mkdir -p "$OUT_DIR"
DEB_FILE="$OUT_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"
dpkg-deb --build --root-owner-group "$PKG_DIR" "$DEB_FILE"
echo "已生成: $DEB_FILE"
