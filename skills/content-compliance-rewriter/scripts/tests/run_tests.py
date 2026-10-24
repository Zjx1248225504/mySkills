#!/usr/bin/env python3
"""零依赖测试执行器。

不放 ``unittest``：部分精简版 Python 发行版缺失 ``difflib``，而
``unittest`` 会间接导入它。测试写成 ``test_*`` 普通函数，这里按模块收集执行。

用法：``python scripts/tests/run_tests.py [模块名...]``
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path
from typing import List, Tuple

TESTS_DIR = Path(__file__).resolve().parent
DEFAULT_MODULES = [
    "test_matching",
    "test_placeholder",
    "test_replacement",
    "test_rules",
    "test_db",
    "test_cli",
]


def load_module(name: str):
    path = TESTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载测试模块：{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main(argv: List[str]) -> int:
    sys.path.insert(0, str(TESTS_DIR))
    sys.path.insert(0, str(TESTS_DIR.parent))
    modules = argv or DEFAULT_MODULES

    total = 0
    failures: List[Tuple[str, str, str]] = []
    for module_name in modules:
        try:
            module = load_module(module_name)
        except Exception:
            failures.append((module_name, "<import>", traceback.format_exc()))
            print(f"FAIL  {module_name}.<import>")
            continue
        tests = [
            (name, getattr(module, name))
            for name in sorted(dir(module))
            if name.startswith("test_") and callable(getattr(module, name))
        ]
        for name, function in tests:
            total += 1
            try:
                function()
                print(f"ok    {module_name}.{name}")
            except Exception:
                failures.append((module_name, name, traceback.format_exc()))
                print(f"FAIL  {module_name}.{name}")

    print("-" * 60)
    if failures:
        for module_name, name, detail in failures:
            print(f"\n### {module_name}.{name}\n{detail}")
        print(f"结果：{total - len(failures)}/{total} 通过，{len(failures)} 失败")
        return 1
    print(f"结果：{total}/{total} 通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
