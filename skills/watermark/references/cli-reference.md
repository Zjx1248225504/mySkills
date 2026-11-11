# watermark CLI 参数参考

## 概述

watermark 是一个跨平台命令行工具，用于为图片批量添加图片水印。支持 JPEG、PNG、GIF、BMP、TIFF 格式。

## 用法

```bash
watermark -i <输入路径> -o <输出目录> -w <水印图片> [选项]
```

## 必填参数

| 参数 | 说明 |
|------|------|
| `-i, --input <path>` | 输入图片或目录路径 |
| `-o, --output <path>` | 输出目录路径（不存在时自动创建） |
| `-w, --watermark <path>` | 水印图片路径（推荐使用带透明通道的 PNG） |

## 可选参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--pos <pos>` | string | `bottom-right` | 水印位置。预设名或自定义坐标 `x,y` |
| `--opacity` | float | `1.0` | 水印透明度，范围 `0.0 ~ 1.0` |
| `--scale` | float | `1.0` | 水印缩放比例，>0。与 `--width` 互斥 |
| `--width` | int | `0` | 水印固定宽度（像素），0 表示不指定。与 `--scale` 互斥 |
| `-r, --recursive` | bool | `false` | 递归处理子目录 |
| `-c, --concurrency` | int | `1` | 并发处理数量，>=1。值越大越快但内存占用越高 |
| `--format` | string | `""` | 输出格式：`jpeg`/`png`/`gif`/`bmp`/`tiff`。空表示保留原格式 |
| `-v, --verbose` | bool | `false` | 详细日志输出（DEBUG 级别） |
| `--version` | - | - | 显示版本信息 |
| `-h, --help` | - | - | 显示帮助信息 |

## 预设位置

```
top-left     top     top-right
   left      center    right
bottom-left  bottom  bottom-right
```

## 支持格式

- **输入**：JPEG (.jpg/.jpeg)、PNG (.png)、GIF (.gif)、BMP (.bmp)、TIFF (.tiff/.tif)
- **输出**：默认保留原格式，可通过 `--format` 指定目标格式
- **水印**：推荐 PNG（支持透明通道）

## 使用示例

### 基础用法

```bash
# 单张图片加水印
watermark -i ./photo.jpg -o ./output -w ./logo.png

# 批量处理整个目录
watermark -i ./photos -o ./output -w ./logo.png

# 指定位置和透明度
watermark -i ./photo.jpg -o ./out -w ./wm.png --pos bottom-right --opacity 0.8
```

### 高级用法

```bash
# 自定义坐标位置
watermark -i ./photo.jpg -o ./out -w ./wm.png --pos 100,200

# 水印缩放到 200px 宽度，递归处理
watermark -i ./photos -o ./out -w ./logo.png --width 200 --recursive

# 缩放至 50% + 并发 4 个
watermark -i ./photos -o ./out -w ./logo.png --scale 0.5 --concurrency 4

# 输出为统一格式
watermark -i ./photos -o ./out -w ./wm.png --format png

# 左上角半透明水印 + 详细日志
watermark -i ./photos -o ./out -w ./wm.png --pos top-left --opacity 0.5 -v
```

### 参数互斥规则

- `--scale` 和 `--width` 不能同时使用。`--width` > 0 时，`--scale` 必须保持默认值 1.0。

## 退出码

| 退出码 | 含义 |
|--------|------|
| `0` | 全部处理成功 |
| `1` | 存在处理失败的文件，或参数错误 |
