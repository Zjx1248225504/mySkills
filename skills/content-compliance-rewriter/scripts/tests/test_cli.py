"""CLI 全链路测试：init → scan → apply → verify，含编码/备份/报告/性能。"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from support import (
    CLI_PATH,
    assert_eq,
    assert_in,
    assert_not_in,
    assert_true,
    cleanup,
    core,
    make_rule,
    make_temp_dir,
    write_rule_pack,
)


def run_cli(args, cwd: Path):
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *[str(item) for item in args]],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _init(tmp: Path):
    result = run_cli(["init", "--dest", ".", "--profile", "novel,urban"], tmp)
    assert_eq(result.returncode, 0, result.stderr)
    # 内容章节目录由项目自己维护；compliance/chapters 只放处理记录
    (tmp / "chapters").mkdir(exist_ok=True)
    return tmp / "compliance"


def test_init_creates_project_files():
    tmp = make_temp_dir()
    try:
        compliance = _init(tmp)
        for relative in (
            "rules.json",
            "lexicon.base.json",
            "rewrite-map.json",
            "rewrite-map.md",
            "scan-report.md",
            "chapters/README.md",
        ):
            assert_true((compliance / relative).exists(), f"缺少 {relative}")
        data = json.loads((compliance / "rules.json").read_text(encoding="utf-8"))
        assert_eq(data["meta"]["profile"], ["novel", "urban"])
        assert_eq(data["extends"], ["./lexicon.base.json"])
    finally:
        cleanup(tmp)


def test_lint_clean_pack_exits_zero():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        result = run_cli(["lint", "--rules", "compliance/rules.json"], tmp)
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_in("0 error", result.stdout)
    finally:
        cleanup(tmp)


def test_scan_report_and_exit_code():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        result = run_cli(
            [
                "scan",
                "--rules",
                "compliance/rules.json",
                "--in",
                "chapters",
                "--report",
                "compliance/scan-report.md",
            ],
            tmp,
        )
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        report = (tmp / "compliance" / "scan-report.md").read_text(encoding="utf-8")
        assert_in("violence", report)
        assert_in("杀死", report)
    finally:
        cleanup(tmp)


def test_scan_keep_only_exits_zero():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        (tmp / "chapters" / "keep.md").write_text("他选择了自杀。", encoding="utf-8")
        result = run_cli(
            ["scan", "--rules", "compliance/rules.json", "--in", "chapters"], tmp
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_in("keep", result.stdout)
    finally:
        cleanup(tmp)


def test_dry_run_does_not_write_but_prints_diff():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        path = tmp / "chapters" / "ch1.md"
        original = "他杀死了对方。"
        path.write_text(original, encoding="utf-8")
        result = run_cli(
            [
                "apply",
                "--rules",
                "compliance/rules.json",
                "--in",
                "chapters/ch1.md",
                "--in-place",
                "--dry-run",
                "--diff",
            ],
            tmp,
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_eq(path.read_text(encoding="utf-8"), original)
        assert_in("-他杀死了对方。", result.stdout)
        assert_in("+他做掉了对方。", result.stdout)
        assert_true(not (tmp / "chapters" / "ch1.md.bak").exists())
    finally:
        cleanup(tmp)


def test_apply_in_place_preserves_bom_crlf_and_writes_artifacts():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        path = tmp / "chapters" / "ch1.md"
        original = "他杀死了对方。\r\n第二行妈的好傻逼。"
        path.write_bytes(b"\xef\xbb\xbf" + original.encode("utf-8"))

        result = run_cli(
            [
                "apply",
                "--rules",
                "compliance/rules.json",
                "--in",
                "chapters/ch1.md",
                "--in-place",
                "--map-json",
                "compliance/rewrite-map.json",
                "--rewrite-queue",
                "compliance/rewrite-queue.md",
                "--report",
                "compliance/apply-report.md",
            ],
            tmp,
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)

        data = path.read_bytes()
        assert_true(data.startswith(b"\xef\xbb\xbf"), "BOM 应保留")
        assert_eq(data.count(b"\n"), data.count(b"\r\n"), "不应出现孤立 LF")
        text = data[3:].decode("utf-8")
        assert_in("做掉", text)
        assert_not_in("杀死", text)

        backup = tmp / "chapters" / "ch1.md.bak"
        assert_true(backup.exists(), "就地写入应生成 .bak")
        assert_in("杀死", backup.read_text(encoding="utf-8-sig"))

        mapping = json.loads(
            (tmp / "compliance" / "rewrite-map.json").read_text(encoding="utf-8")
        )
        sources = {entry["source"] for entry in mapping["entries"]}
        assert_in("杀死", sources)
        assert_in("妈的", sources)

        markdown = (tmp / "compliance" / "rewrite-map.md").read_text(encoding="utf-8")
        assert_in("BEGIN AUTO-GENERATED", markdown)
        assert_in("| 杀死 |", markdown)

        queue = (tmp / "compliance" / "rewrite-queue.md").read_text(encoding="utf-8")
        assert_in("无待改写项", queue)
        assert_true((tmp / "compliance" / "apply-report.md").exists())

        verify = run_cli(
            ["verify", "--rules", "compliance/rules.json", "--in", "chapters/ch1.md"],
            tmp,
        )
        assert_eq(verify.returncode, 0, verify.stdout + verify.stderr)
    finally:
        cleanup(tmp)


def test_verify_before_apply_exits_one():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        result = run_cli(
            ["verify", "--rules", "compliance/rules.json", "--in", "chapters/ch1.md"],
            tmp,
        )
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        assert_in("残留", result.stdout)
    finally:
        cleanup(tmp)


def test_directory_recursion_skips_compliance_and_binary():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        nested = tmp / "chapters" / "sub"
        nested.mkdir()
        (nested / "ch2.md").write_text("他杀死了对方。", encoding="utf-8")
        (tmp / "chapters" / "bad.txt").write_bytes(b"\x80\xff\xfe")
        (tmp / "chapters" / "ignored.bin").write_bytes(b"\x00\x01")
        (tmp / "compliance" / "ignored.md").write_text("他杀死了对方。", encoding="utf-8")

        result = run_cli(
            [
                "scan",
                "--rules",
                "compliance/rules.json",
                "--in",
                ".",
                "--format",
                "json",
                "--report",
                "compliance/scan.json",
            ],
            tmp,
        )
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        payload = json.loads((tmp / "compliance" / "scan.json").read_text(encoding="utf-8"))
        files = {record["file"] for record in payload["matches"]}
        assert_eq(len(files), 1)
        assert_in("ch2.md", next(iter(files)))
        assert_not_in("compliance", next(iter(files)))
        assert_true(payload["summary"]["skipped"] >= 1)
    finally:
        cleanup(tmp)


def test_apply_to_output_directory_keeps_source():
    tmp = make_temp_dir()
    try:
        _init(tmp)
        source = tmp / "src" / "ch1.md"
        source.parent.mkdir()
        source.write_text("他杀死了对方。", encoding="utf-8")

        result = run_cli(
            [
                "apply",
                "--rules",
                "compliance/rules.json",
                "--in",
                "src",
                "--out",
                "out",
            ],
            tmp,
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_eq(source.read_text(encoding="utf-8"), "他杀死了对方。")
        output = (tmp / "out" / "ch1.md").read_text(encoding="utf-8")
        assert_in("做掉", output)
    finally:
        cleanup(tmp)


def test_lint_broken_pack_exits_one():
    tmp = make_temp_dir()
    try:
        path = write_rule_pack(
            tmp, [make_rule("empty", "杀死", strategy="replace", replacement="")]
        )
        result = run_cli(["lint", "--rules", path], tmp)
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        assert_in("error", result.stdout)
    finally:
        cleanup(tmp)


def test_performance_200k_chars_500_rules():
    tmp = make_temp_dir()
    try:
        rules = [
            make_rule(f"r{index:03d}", f"词{index:03d}", replacement=f"替换{index:03d}")
            for index in range(500)
        ]
        pack = core.load_rule_pack(write_rule_pack(tmp, rules))
        text = "词000普通文本 " * 25000
        assert_true(len(text) >= 200000, "性能用例长度不足")
        started = time.perf_counter()
        matches = core.scan_text(text, pack)
        elapsed = time.perf_counter() - started
        assert_true(len(matches) >= 25000)
        assert_true(elapsed < 5.0, f"扫描耗时 {elapsed:.2f}s，超过 5s 阈值")
    finally:
        cleanup(tmp)
