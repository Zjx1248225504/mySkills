#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把提测表格写进阿里邮箱：默认进草稿箱，加 --send 才真发（SMTP）。纯标准库，无需装依赖。

用法:
    # 默认：写草稿
    python mail.py --html <表格 html> --subject "提测-【xxx】"
    # 发送（等价于 /tapd-qa-submit:send）
    python mail.py --html <表格 html> --subject "提测-【xxx】" --send
    # 试跑，不连邮箱
    python mail.py --html <表格 html> --subject "提测-【xxx】" --dry-run

凭据（不要写进仓库/不要贴聊天里）二选一：
  1) 配置文件: %USERPROFILE%\\.tapd-qa-submit\\mail.json
     {
       "host": "imap.qiye.aliyun.com",
       "port": 993,
       "user": "you@yourdomain.com",
       "password": "<客户端安全密码/授权码>",
       "folder": "",
       "to": "测试部 <ceshi@vzan.com>",
       "cc": "产品部 <chanpin@vzan.com>,技术部 <jishu@vzan.com>",
       "smtp_host": "",      # 可留空，按 imap host 自动推导
       "smtp_port": 465
     }
  2) 环境变量: ALIYUN_MAIL_USER / ALIYUN_MAIL_PASS / [ALIYUN_MAIL_HOST] / [ALIYUN_MAIL_FOLDER] / [ALIYUN_MAIL_TO] / [ALIYUN_MAIL_CC]
"""

import argparse
import imaplib
import json
import os
import re
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage
from email.utils import formataddr, formatdate, getaddresses, make_msgid

DEFAULT_CONFIG = os.path.join(os.path.expanduser("~"), ".tapd-qa-submit", "mail.json")
IMAP_HOSTS = ("imap.qiye.aliyun.com", "imap.aliyun.com")
SMTP_BY_IMAP = {
    "imap.qiye.aliyun.com": "smtp.qiye.aliyun.com",
    "imap.aliyun.com": "smtp.aliyun.com",
}


def load_config(path, require_creds=True):
    cfg = {
        "host": os.environ.get("ALIYUN_MAIL_HOST", ""),
        "port": int(os.environ.get("ALIYUN_MAIL_PORT", "993")),
        "user": os.environ.get("ALIYUN_MAIL_USER", ""),
        "password": os.environ.get("ALIYUN_MAIL_PASS", ""),
        "folder": os.environ.get("ALIYUN_MAIL_FOLDER", ""),
        "to": os.environ.get("ALIYUN_MAIL_TO", ""),
        "cc": os.environ.get("ALIYUN_MAIL_CC", ""),
        "smtp_host": os.environ.get("ALIYUN_MAIL_SMTP_HOST", ""),
        "smtp_port": int(os.environ.get("ALIYUN_MAIL_SMTP_PORT", "465")),
    }
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            cfg.update({k: v for k, v in json.load(fh).items() if v not in (None, "")})
    if require_creds and (not cfg["user"] or not cfg["password"]):
        sys.exit(
            "缺少邮箱凭据。请在 %s 里填 user / password 后重试。\n"
            "  password 用邮箱「客户端安全密码 / 授权码」，不是登录密码；并确认已开启 IMAP/SMTP。" % path
        )
    return cfg


def read_table(path):
    with open(path, "r", encoding="utf-8") as fh:
        raw = fh.read()
    m = re.search(r"(?is)<table.*?</table>", raw)
    if not m:
        sys.exit("未在 %s 中找到 <table>，请确认传入的是提测表格 HTML。" % path)
    return m.group(0)


def to_plain(table_html):
    # 先吃掉标签之间的源码换行/缩进，否则每个单元格会被拆成独立行
    table_html = re.sub(r">\s+<", "><", table_html)
    text = re.sub(r"(?is)<br\s*/?>", " / ", table_html)
    text = re.sub(r"(?is)</td>", " | ", text)
    text = re.sub(r"(?is)</tr>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", "", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
    )
    lines = []
    for ln in text.splitlines():
        ln = re.sub(r"[ \t]+", " ", ln).strip(" |").strip()
        if ln:
            lines.append(ln)
    return "\n".join(lines)


def normalize_addrs(raw, label):
    """把 '测试部 <qa@x.com>, tech@x.com' 规整成 ASCII 安全的头值；缺真实地址直接报错。"""
    if not raw or not raw.strip():
        return ""
    pairs = getaddresses([raw])
    if not pairs:
        sys.exit("%s 解析失败：%r" % (label, raw))
    out = []
    for name, addr in pairs:
        if not addr or "@" not in addr:
            sys.exit(
                "%s 里「%s」不是合法邮箱地址。请写成 测试部 <qa@yourdomain.com> 或直接用 qa@yourdomain.com。"
                % (label, (name or addr or raw).strip())
            )
        out.append(formataddr((name, addr), charset="utf-8") if name else addr)
    return ", ".join(out)


def build_message(cfg, subject, table_html, to_addr, cc_addr=""):
    msg = EmailMessage()
    msg["From"] = cfg["user"]
    to_raw = normalize_addrs(to_addr, "收件人")
    cc_raw = normalize_addrs(cc_addr, "抄送")
    if to_raw:
        msg["To"] = to_raw
    if cc_raw:
        msg["Cc"] = cc_raw
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    msg.set_content(to_plain(table_html))
    body = (
        '<!doctype html><html><head><meta charset="utf-8"></head>'
        '<body style="margin:0;padding:0;">' + table_html + "</body></html>"
    )
    msg.add_alternative(body, subtype="html")
    return msg


def pick_drafts_folder(conn, preferred):
    if preferred:
        return preferred
    typ, data = conn.list()
    if typ != "OK":
        return "Drafts"
    fallback = None
    for item in data:
        if isinstance(item, bytes):
            item = item.decode("utf-8", "replace")
        if "\\Drafts" in item:
            quoted = re.findall(r'"([^"]*)"', item)
            if quoted:
                return quoted[-1]
    for item in data:
        if isinstance(item, bytes):
            item = item.decode("utf-8", "replace")
        quoted = re.findall(r'"([^"]*)"', item)
        if quoted and quoted[-1] in ("Drafts", "&g0l6P3ux-", "\u8349\u7a3f\u7bb1"):
            fallback = quoted[-1]
            break
    return fallback or "Drafts"


def imap_hosts(cfg):
    return [cfg["host"]] if cfg["host"] else list(IMAP_HOSTS)


def save_draft(cfg, msg, subject):
    last_err = None
    for host in imap_hosts(cfg):
        try:
            ctx = ssl.create_default_context()
            conn = imaplib.IMAP4_SSL(host, int(cfg["port"]), ssl_context=ctx)
            conn.login(cfg["user"], cfg["password"])
            folder = pick_drafts_folder(conn, cfg.get("folder", ""))
            typ, resp = conn.append(
                '"%s"' % folder,
                "\\Draft",
                imaplib.Time2Internaldate(time.time()),
                msg.as_bytes(),
            )
            conn.logout()
            if typ != "OK":
                raise RuntimeError("APPEND 失败: %s %s" % (typ, resp))
            print("OK 已写入草稿箱: %s / %s (host=%s, %d bytes)" % (folder, subject, host, len(msg.as_bytes())))
            return True
        except imaplib.IMAP4.error as exc:
            text = str(exc)
            if "AUTH" in text.upper() or "LOGIN" in text.upper():
                sys.exit(
                    "登录失败（%s）：请确认已开启 IMAP、且使用「客户端安全密码/授权码」而不是登录密码。\n原始错误: %s"
                    % (host, text)
                )
            last_err = exc
        except Exception as exc:  # noqa: BLE001 - 换下一个 host 继续试
            last_err = exc
    sys.exit("写入草稿失败：%s" % last_err)


def send_mail(cfg, msg):
    hosts = []
    if cfg.get("smtp_host"):
        hosts.append(cfg["smtp_host"])
    else:
        for h in imap_hosts(cfg):
            mapped = SMTP_BY_IMAP.get(h)
            if mapped and mapped not in hosts:
                hosts.append(mapped)
        if not hosts:
            hosts.append("smtp.qiye.aliyun.com")
    last_err = None
    for host in hosts:
        try:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, int(cfg.get("smtp_port") or 465), context=ctx, timeout=30) as s:
                s.login(cfg["user"], cfg["password"])
                s.send_message(msg)
            print(
                "OK 已发送: %s (smtp=%s, to=%s, cc=%s)"
                % (msg["Subject"], host, msg.get("To", ""), msg.get("Cc", "") or "-")
            )
            return True
        except smtplib.SMTPAuthenticationError as exc:
            sys.exit(
                "SMTP 登录失败（%s）：请确认已开启 SMTP、且使用「客户端安全密码/授权码」。\n原始错误: %s" % (host, exc)
            )
        except Exception as exc:  # noqa: BLE001 - 换下一个 host 继续试
            last_err = exc
    sys.exit("发送失败：%s" % last_err)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", required=True, help="渲染好的提测表格 HTML")
    ap.add_argument("--subject", required=True, help="邮件主题，如 提测-【xxx】")
    ap.add_argument("--to", default="", help="收件人（逗号分隔；留空用配置里的 to）")
    ap.add_argument("--cc", default="", help="抄送（逗号分隔；留空用配置里的 cc）")
    ap.add_argument("--send", action="store_true", help="真发出去（SMTP）；不加则只写草稿")
    ap.add_argument("--config", default=DEFAULT_CONFIG)
    ap.add_argument("--dry-run", action="store_true", help="只打印将要写入的邮件，不连接邮箱")
    args = ap.parse_args()

    cfg = load_config(args.config, require_creds=not args.dry_run)
    table_html = read_table(args.html)
    msg = build_message(
        cfg,
        args.subject,
        table_html,
        args.to or cfg.get("to", ""),
        args.cc or cfg.get("cc", ""),
    )

    if args.dry_run:
        mode = "SEND" if args.send else "DRAFT"
        print(
            "DRY-RUN mode=%s to=%s cc=%s\n%s"
            % (mode, msg.get("To", "-"), msg.get("Cc", "-"), msg.as_string()[:800])
        )
        return

    if args.send:
        if not msg.get("To"):
            sys.exit("发送模式下必须有收件人：配置里填 to，或用 --to 指定。")
        send_mail(cfg, msg)
    else:
        save_draft(cfg, msg, args.subject)


if __name__ == "__main__":
    main()
