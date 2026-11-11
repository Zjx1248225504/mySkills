---
name: watermark
description: 此 skill 用于为图片批量添加图片水印。支持 JPEG/PNG/GIF/BMP/TIFF 格式，九宫格或自定义坐标定位，透明度与缩放控制，递归处理目录及可控并发。当用户需要给图片加水印、批量打水印、照片加水印、图片加水印、给图片打 logo、批量水印处理、watermark 时应使用此 skill。
---

# Watermark - 跨平台图片批量水印工具

此 skill 封装了 watermark CLI 工具，一个无运行时依赖的单一静态二进制文件，可在 Windows / Linux / macOS（含 32 位）上运行。

## 何时使用此 Skill

当用户请求以下任一操作时，触发此 skill：

- 给一张或多张图片添加水印（文字 LOGO 或图片水印）
- 批量处理照片/图片加水印
- "给这些图片打上水印"、"帮我把 logo 放到图片右下角"、"批量加水印"
- 对图片进行透明度叠加处理

**注意**：此工具仅支持 **图片水印**（叠加另一张图片作为水印），不支持文字水印。若用户要求文字水印，告知此限制。

## 工作流程

### 第一步：收集需求

从用户输入中提取或询问以下关键参数（按优先级排列）：

| 优先级 | 参数 | 说明 | 默认值 |
|--------|------|------|--------|
| 必填 | `-i / --input` | 输入图片或目录的绝对路径 | 无 |
| 必填 | `-o / --output` | 输出目录的绝对路径 | 无 |
| 必填 | `-w / --watermark` | 水印图片的绝对路径 | 无 |
| 重要 | `--pos` | 水印位置 | `bottom-right` |
| 重要 | `--opacity` | 透明度 0.0~1.0 | `1.0` |
| 重要 | `--scale` | 缩放比例 | `1.0` |
| 可选 | `--recursive` | 递归子目录 | `false` |
| 可选 | `--concurrency` | 并发数 | `1` |
| 可选 | `--format` | 输出格式 | 保留原格式 |
| 可选 | `--width` | 固定宽度（与 scale 互斥） | `0` |

### 第二步：确认参数完整性

- 所有路径参数必须提供，且需转换为 **绝对路径**
- 缺少必填参数时，向用户询问
- 提醒用户水印图片建议使用透明 PNG 格式以获得最佳效果

### 第三步：调用运行脚本

使用本 skill 提供的平台检测脚本执行水印处理：

**Linux / macOS 环境**：
```bash
bash <skill-dir>/scripts/run.sh -i <input> -o <output> -w <watermark> [options...]
```

**Windows 环境**：
```batch
<skill-dir>\scripts\run.bat -i <input> -o <output> -w <watermark> [options...]
```

其中 `<skill-dir>` 为本 SKILL.md 文件所在目录的绝对路径。

脚本会自动检测当前操作系统和 CPU 架构，选择匹配的二进制文件并透传所有命令行参数。

### 第四步：解读结果

- 成功时输出各文件处理日志与统计信息
- 失败时输出错误原因，向用户解释问题并建议修正方案
- 部分失败时（多文件处理）列出失败文件及原因

## 位置参数参考

九宫格预设位置（默认 `bottom-right`）：

```
top-left      top         top-right
left          center      right
bottom-left   bottom      bottom-right
```

自定义坐标：`--pos 100,200`（水印左上角位于 (100, 200)）

## 常见场景命令模板

### 场景一：单张图片加右下角半透明水印
```
-i /path/to/photo.jpg -o /path/to/output -w /path/to/logo.png --pos bottom-right --opacity 0.7
```

### 场景二：批量处理目录（含子目录，并发 4）
```
-i /path/to/photos -o /path/to/output -w /path/to/logo.png --recursive --concurrency 4
```

### 场景三：将水印缩放至指定宽度并居中
```
-i /path/to/photo.jpg -o /path/to/output -w /path/to/logo.png --width 200 --pos center
```

## 注意事项

1. **路径格式**：传递给脚本的路径应使用绝对路径
2. **输出目录**：程序不会自动创建输出目录，需确保目录已存在
3. **水印格式**：推荐使用透明 PNG 作为水印图片，以获得自然的叠加效果
4. **格式兼容**：支持的输入格式为 JPEG、PNG、GIF、BMP、TIFF
5. **Scale 与 Width 互斥**：不可同时指定 `--scale` 和 `--width`
6. **低配设备**：`--concurrency` 默认为 1，适合老旧设备；多核设备可适当调高
