"""CLI 全链路测试：init → db → scan → tokenize → render → verify。"""

from __future__ import annotations

import json
import sqlite3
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
    db_arg,
    make_pack,
    make_rule,
    make_temp_dir,
    seed_db,
    write_rule_db,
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


def _setup(tmp: Path, *, rules=None, seed: bool = False, profile=("novel",)):
    result = run_cli(["init", "--dest", "."], tmp)
    assert_eq(result.returncode, 0, result.stderr)
    (tmp / "chapters").mkdir(exist_ok=True)
    if seed:
        spec = seed_db(tmp, profile=profile)
    else:
        spec = write_rule_db(
            tmp,
            rules or [make_rule("kill", "杀死", replacement="做掉")],
            profile=profile,
            name="novel",
        )
    return tmp / "compliance", db_arg(spec)


def test_init_creates_docs_only():
    tmp = make_temp_dir()
    try:
        compliance, _ = _setup(tmp)
        for relative in ("README.md", "scan-report.md", "chapters/README.md"):
            assert_true((compliance / relative).exists(), f"缺少 {relative}")
        assert_true(not (compliance / "rules.json").exists())
        assert_true(not (compliance / "rewrite-map.json").exists())
    finally:
        cleanup(tmp)


def test_db_init_seed_and_check():
    tmp = make_temp_dir()
    try:
        result = run_cli(
            [
                "db",
                "init",
                "--db",
                "base=./base.db",
                "--seed",
                "base",
                "--profile",
                "novel,urban",
            ],
            tmp,
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_in("规则 85", result.stdout)

        check = run_cli(["db", "check", "--db", "base=./base.db"], tmp)
        assert_eq(check.returncode, 0, check.stdout + check.stderr)
        assert_in("0 error", check.stdout)

        stats = run_cli(["db", "stats", "--db", "base=./base.db", "--json"], tmp)
        payload = json.loads(stats.stdout)
        assert_eq(payload[0]["schema_version"], "2")
        assert_true(payload[0]["rules"] >= 80)
    finally:
        cleanup(tmp)


def test_scan_report_and_exit_code():
    tmp = make_temp_dir()
    try:
        compliance, db_value = _setup(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        result = run_cli(
            [
                "scan",
                "--db",
                db_value,
                "--in",
                "chapters",
                "--report",
                "compliance/scan-report.md",
            ],
            tmp,
        )
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        report = (compliance / "scan-report.md").read_text(encoding="utf-8")
        assert_in("violence", report)
        assert_in("novel", report)
        assert_in("杀死", report)
    finally:
        cleanup(tmp)


def test_scan_keep_only_exits_zero():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(
            tmp,
            rules=[
                make_rule("observe", "自杀", strategy="keep", replacement="", note="人工判断")
            ],
        )
        (tmp / "chapters" / "keep.md").write_text("他选择了自杀。", encoding="utf-8")
        result = run_cli(["scan", "--db", db_value, "--in", "chapters"], tmp)
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_in("keep", result.stdout)
    finally:
        cleanup(tmp)


def test_tokenize_dry_run_does_not_write_but_prints_diff():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        path = tmp / "chapters" / "ch1.md"
        original = "他杀死了对方。"
        path.write_text(original, encoding="utf-8")
        result = run_cli(
            [
                "tokenize",
                "--db",
                db_value,
                "--in",
                "chapters/ch1.md",
                "--in-place",
                "--dry-run",
                "--diff",
                "--report",
                "compliance/dry-run-report.md",
            ],
            tmp,
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_eq(path.read_text(encoding="utf-8"), original)
        assert_in("-他杀死了对方。", result.stdout)
        assert_in('+他${{"novel"."kill"}}了对方。', result.stdout)
        assert_true(not (tmp / "chapters" / "ch1.md.bak").exists())
        assert_true(
            not (tmp / "compliance" / "dry-run-report.md").exists(),
            "dry-run 不应写报告文件",
        )
    finally:
        cleanup(tmp)


def test_tokenize_in_place_preserves_bom_crlf_and_writes_artifacts():
    tmp = make_temp_dir()
    try:
        compliance, db_value = _setup(tmp)
        path = tmp / "chapters" / "ch1.md"
        original = "他杀死了对方。\r\n第二行也杀死了他。"
        path.write_bytes(b"\xef\xbb\xbf" + original.encode("utf-8"))

        result = run_cli(
            [
                "tokenize",
                "--db",
                db_value,
                "--in",
                "chapters/ch1.md",
                "--in-place",
                "--rewrite-queue",
                "compliance/rewrite-queue.md",
                "--report",
                "compliance/token-report.md",
            ],
            tmp,
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)

        data = path.read_bytes()
        assert_true(data.startswith(b"\xef\xbb\xbf"), "BOM 应保留")
        assert_eq(data.count(b"\n"), data.count(b"\r\n"), "不应出现孤立 LF")
        text = data[3:].decode("utf-8")
        assert_in('${{"novel"."kill"}}', text)
        assert_not_in("杀死", text)

        backup = tmp / "chapters" / "ch1.md.bak"
        assert_true(backup.exists(), "就地写入应生成 .bak")
        assert_in("杀死", backup.read_text(encoding="utf-8-sig"))

        report = (compliance / "token-report.md").read_text(encoding="utf-8")
        assert_in("tokenized", report)
        queue = (compliance / "rewrite-queue.md").read_text(encoding="utf-8")
        assert_in("无待改写项", queue)
    finally:
        cleanup(tmp)


def test_tokenize_out_keeps_source():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        source = tmp / "src" / "ch1.md"
        source.parent.mkdir()
        source.write_text("他杀死了对方。", encoding="utf-8")

        result = run_cli(
            ["tokenize", "--db", db_value, "--in", "src", "--out", "tokenized"], tmp
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_eq(source.read_text(encoding="utf-8"), "他杀死了对方。")
        output = (tmp / "tokenized" / "ch1.md").read_text(encoding="utf-8")
        assert_in('${{"novel"."kill"}}', output)
    finally:
        cleanup(tmp)


def test_render_uses_current_database_value():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        run_cli(
            ["tokenize", "--db", db_value, "--in", "chapters", "--out", "tokenized"], tmp
        )

        first = run_cli(
            ["render", "--db", db_value, "--in", "tokenized", "--out", "final"], tmp
        )
        assert_eq(first.returncode, 0, first.stdout + first.stderr)
        assert_in("做掉", (tmp / "final" / "ch1.md").read_text(encoding="utf-8"))

        conn = sqlite3.connect(str(tmp / "novel.db"))
        conn.execute("UPDATE rules SET replacement=? WHERE id=?", ("干掉", "kill"))
        conn.commit()
        conn.close()

        second = run_cli(
            ["render", "--db", db_value, "--in", "tokenized", "--out", "final2"], tmp
        )
        assert_eq(second.returncode, 0, second.stdout + second.stderr)
        assert_in("干掉", (tmp / "final2" / "ch1.md").read_text(encoding="utf-8"))
    finally:
        cleanup(tmp)


def test_render_missing_rule_aborts_without_write():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        source = tmp / "tokenized" / "ch1.md"
        source.parent.mkdir()
        source.write_text('开头${{"novel"."missing"}}结尾', encoding="utf-8")

        result = run_cli(
            ["render", "--db", db_value, "--in", "tokenized", "--out", "final"], tmp
        )
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        assert_in("E-TOKEN-MISSING", result.stderr)
        assert_true(not (tmp / "final" / "ch1.md").exists(), "失败时不应写出文件")

        tolerant = run_cli(
            [
                "render",
                "--db",
                db_value,
                "--in",
                "tokenized",
                "--out",
                "final3",
                "--keep-unresolved",
            ],
            tmp,
        )
        assert_eq(tolerant.returncode, 1, tolerant.stdout + tolerant.stderr)
        output = (tmp / "final3" / "ch1.md").read_text(encoding="utf-8")
        assert_in('${{"novel"."missing"}}', output)
    finally:
        cleanup(tmp)


def test_verify_plain_text_is_residual():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        result = run_cli(["verify", "--db", db_value, "--in", "chapters"], tmp)
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        assert_in("残留", result.stdout)
    finally:
        cleanup(tmp)


def test_verify_tokenized_clean_exits_zero():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        run_cli(
            ["tokenize", "--db", db_value, "--in", "chapters", "--out", "tokenized"], tmp
        )
        result = run_cli(["verify", "--db", db_value, "--in", "tokenized"], tmp)
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_in("零残留", result.stdout)
    finally:
        cleanup(tmp)


def test_verify_rewrite_token_requires_review():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(
            tmp,
            rules=[
                make_rule(
                    "gore.l3",
                    "肠子流了一地",
                    category="gore",
                    strategy="rewrite",
                    replacement="场面惨烈",
                )
            ],
        )
        (tmp / "chapters" / "ch1.md").write_text("现场肠子流了一地。", encoding="utf-8")
        run_cli(
            [
                "tokenize",
                "--db",
                db_value,
                "--in",
                "chapters",
                "--out",
                "tokenized",
                "--rewrite-queue",
                "compliance/rewrite-queue.md",
            ],
            tmp,
        )
        queue = (tmp / "compliance" / "rewrite-queue.md").read_text(encoding="utf-8")
        assert_in("gore.l3", queue)

        result = run_cli(["verify", "--db", db_value, "--in", "tokenized"], tmp)
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        assert_in("待复核", result.stdout)
    finally:
        cleanup(tmp)


def test_directory_recursion_skips_compliance_and_binary():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        nested = tmp / "chapters" / "sub"
        nested.mkdir()
        (nested / "ch2.md").write_text("他杀死了对方。", encoding="utf-8")
        (tmp / "chapters" / "bad.txt").write_bytes(b"\x80\xff\xfe")
        (tmp / "chapters" / "ignored.bin").write_bytes(b"\x00\x01")
        (tmp / "compliance" / "ignored.md").write_text("他杀死了对方。", encoding="utf-8")

        result = run_cli(
            [
                "scan",
                "--db",
                db_value,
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


def test_db_check_broken_library_exits_one():
    tmp = make_temp_dir()
    try:
        spec = write_rule_db(
            tmp, [make_rule("empty", "杀死", strategy="replace", replacement="")]
        )
        result = run_cli(["db", "check", "--db", db_arg(spec)], tmp)
        assert_eq(result.returncode, 1, result.stdout + result.stderr)
        assert_in("error", result.stdout)
    finally:
        cleanup(tmp)


def test_apply_alias_still_tokenizes():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        (tmp / "chapters" / "ch1.md").write_text("他杀死了对方。", encoding="utf-8")
        result = run_cli(
            ["apply", "--db", db_value, "--in", "chapters", "--out", "tokenized"], tmp
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        assert_in("更名", result.stderr)
        assert_in(
            '${{"novel"."kill"}}',
            (tmp / "tokenized" / "ch1.md").read_text(encoding="utf-8"),
        )
    finally:
        cleanup(tmp)


def test_literal_dollar_brace_roundtrip():
    tmp = make_temp_dir()
    try:
        _, db_value = _setup(tmp)
        (tmp / "chapters" / "ch1.md").write_text(
            "变量 ${{ 不是占位符，他杀死了对方。", encoding="utf-8"
        )
        run_cli(
            ["tokenize", "--db", db_value, "--in", "chapters", "--out", "tokenized"], tmp
        )
        tokenized = (tmp / "tokenized" / "ch1.md").read_text(encoding="utf-8")
        assert_in("\\${{", tokenized)

        result = run_cli(
            ["render", "--db", db_value, "--in", "tokenized", "--out", "final"], tmp
        )
        assert_eq(result.returncode, 0, result.stdout + result.stderr)
        final = (tmp / "final" / "ch1.md").read_text(encoding="utf-8")
        assert_in("变量 ${{ 不是占位符", final)
        assert_in("做掉", final)
    finally:
        cleanup(tmp)


def test_performance_200k_chars_500_rules():
    rules = [
        make_rule(f"r{index:03d}", f"词{index:03d}", replacement=f"替换{index:03d}")
        for index in range(500)
    ]
    pack = make_pack(rules)
    text = "词000普通文本 " * 25000
    assert_true(len(text) >= 200000, "性能用例长度不足")
    started = time.perf_counter()
    matches = core.scan_text(text, pack)
    elapsed = time.perf_counter() - started
    assert_true(len(matches) >= 25000)
    assert_true(elapsed < 5.0, f"扫描耗时 {elapsed:.2f}s，超过 5s 阈值")
