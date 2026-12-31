#!/usr/bin/env bash
# 无 Gradle 原生 Android APK 构建脚本（aapt2 + javac + d8 + zipalign + apksigner）
# 适配红米 K70（Android 14/15 HyperOS，targetSdk=34）
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$APP_DIR/build"
SDK_DIR="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-/opt/android-sdk}}"

BUILD_TOOLS_DIR="$(ls -d "$SDK_DIR"/build-tools/* 2>/dev/null | sort -V | tail -n 1 || true)"
PLATFORM_JAR="$(ls "$SDK_DIR"/platforms/android-34/android.jar "$SDK_DIR"/platforms/android-*/android.jar 2>/dev/null | sort -V | tail -n 1 || true)"

if [ -z "$BUILD_TOOLS_DIR" ] || [ -z "$PLATFORM_JAR" ]; then
    echo "[ERROR] 未检测到 Android SDK build-tools 或 android.jar。"
    echo "请设置 ANDROID_HOME，或推送至 GitHub 由 build-android.yml 自动编译。"
    exit 1
fi

echo "build-tools: $BUILD_TOOLS_DIR"
echo "platform:    $PLATFORM_JAR"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR/gen" "$BUILD_DIR/obj" "$BUILD_DIR/dex" "$BUILD_DIR/res_compiled"

echo "[1/6] aapt2 编译资源..."
"$BUILD_TOOLS_DIR/aapt2" compile --dir "$APP_DIR/res" -o "$BUILD_DIR/res_compiled/resources.zip"

echo "[2/6] aapt2 链接资源..."
"$BUILD_TOOLS_DIR/aapt2" link \
    -o "$BUILD_DIR/app-unsigned-unaligned.apk" \
    -I "$PLATFORM_JAR" \
    --manifest "$APP_DIR/AndroidManifest.xml" \
    --java "$BUILD_DIR/gen" \
    "$BUILD_DIR/res_compiled/resources.zip"

echo "[3/6] javac 编译源码..."
find "$APP_DIR/src" "$BUILD_DIR/gen" -name "*.java" > "$BUILD_DIR/sources.txt"
javac -source 11 -target 11 -encoding UTF-8 \
    -classpath "$PLATFORM_JAR" \
    -d "$BUILD_DIR/obj" \
    @"$BUILD_DIR/sources.txt"

echo "[4/6] d8 生成 classes.dex..."
CLASS_FILES=()
while IFS= read -r -d '' f; do
    CLASS_FILES+=("$f")
done < <(find "$BUILD_DIR/obj" -name "*.class" -print0)
"$BUILD_TOOLS_DIR/d8" --min-api 26 --lib "$PLATFORM_JAR" --output "$BUILD_DIR/dex" "${CLASS_FILES[@]}"

echo "[5/6] 打包并 zipalign 对齐..."
(cd "$BUILD_DIR/dex" && zip -q -u "$BUILD_DIR/app-unsigned-unaligned.apk" classes.dex)
"$BUILD_TOOLS_DIR/zipalign" -f -p 4 \
    "$BUILD_DIR/app-unsigned-unaligned.apk" \
    "$BUILD_DIR/app-unsigned-aligned.apk"

echo "[6/6] 签名并校验 APK..."
KEYSTORE="$BUILD_DIR/debug.keystore"
if [ ! -f "$KEYSTORE" ]; then
    keytool -genkeypair -v -keystore "$KEYSTORE" \
        -storepass android -alias androiddebugkey -keypass android \
        -keyalg RSA -keysize 2048 -validity 10000 \
        -dname "CN=OmniInfoPulse,OU=Personal,O=Omni,L=Beijing,S=BJ,C=CN" >/dev/null 2>&1
fi

OUT_APK="$BUILD_DIR/OmniInfoPulse-K70.apk"
"$BUILD_TOOLS_DIR/apksigner" sign \
    --ks "$KEYSTORE" \
    --ks-pass pass:android \
    --key-pass pass:android \
    --ks-key-alias androiddebugkey \
    --out "$OUT_APK" \
    "$BUILD_DIR/app-unsigned-aligned.apk"

"$BUILD_TOOLS_DIR/apksigner" verify "$OUT_APK"
echo "=========================================="
echo "构建成功: $OUT_APK ($(du -h "$OUT_APK" | cut -f1))"
echo "红米 K70 安装: adb install -r $OUT_APK"
echo "=========================================="
