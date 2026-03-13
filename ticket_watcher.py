#!/usr/bin/env python3
"""合规票务开售监控脚本。

用途：轮询官方活动页面关键词变化，发现可购票信号后立即提醒。
注意：不绕过验证码/风控，不自动下单。
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Iterable

DEFAULT_KEYWORDS = "立即购买,购票,可购买,有票,立即预订"
MAX_URLS = 20
MAX_RUSH_OPEN_COUNT = 6


def has_sale_signal(page_text: str, keywords: Iterable[str]) -> bool:
    lowered = page_text.lower()
    return any(k.lower() in lowered for k in keywords)


def strip_html(html: str) -> str:
    no_script = re.sub(r"<script[\\s\\S]*?</script>", " ", html, flags=re.I)
    no_style = re.sub(r"<style[\\s\\S]*?</style>", " ", no_script, flags=re.I)
    no_tags = re.sub(r"<[^>]+>", " ", no_style)
    return re.sub(r"\\s+", " ", no_tags).strip()


def fetch_page(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; ticket-watcher/3.0)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def send_webhook(webhook_url: str, message: str, timeout: int) -> None:
    body = urllib.parse.urlencode({"text": message}).encode("utf-8")
    req = urllib.request.Request(webhook_url, data=body, method="POST")
    urllib.request.urlopen(req, timeout=timeout).read()


def load_urls(single_url: str | None, urls_file: str | None) -> list[str]:
    urls: list[str] = []
    if single_url:
        urls.append(single_url.strip())
    if urls_file:
        for raw in Path(urls_file).read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#"):
                urls.append(line)
    deduped: list[str] = []
    seen: set[str] = set()
    for u in urls:
        if u not in seen:
            deduped.append(u)
            seen.add(u)
    return deduped


def is_valid_http_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def try_open(url: str) -> bool:
    for cmd in (["xdg-open", url], ["open", url], ["start", url]):
        try:
            subprocess.Popen(cmd)  # noqa: S603
            return True
        except Exception:
            continue
    return False


def countdown_wait(seconds: int) -> None:
    if seconds <= 0:
        return
    print(f"倒计时 {seconds} 秒后开始监控...")
    while seconds > 0:
        print(f"  {seconds}s", end="\r", flush=True)
        time.sleep(1)
        seconds -= 1
    print(" " * 20, end="\r")


def rush_open(url: str, open_count: int, open_interval_ms: int) -> None:
    if open_count <= 0:
        return
    success = 0
    for _ in range(open_count):
        if try_open(url):
            success += 1
        time.sleep(open_interval_ms / 1000)
    print(f"抢票模式：已尝试打开 {open_count} 次，成功触发 {success} 次")


def run(
    urls: list[str],
    interval: int,
    keywords: list[str],
    timeout: int,
    max_rounds: int,
    open_on_hit: bool,
    webhook_url: str | None,
    rush_open_count: int,
    open_interval_ms: int,
) -> int:
    print(f"开始监控 {len(urls)} 个页面")
    print(f"关键词：{', '.join(keywords)}")
    print(f"轮询间隔：{interval}s")

    rounds = 0
    try:
        while True:
            rounds += 1
            now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for url in urls:
                try:
                    html = fetch_page(url, timeout)
                    text = strip_html(html)
                    if has_sale_signal(text, keywords):
                        hit_message = f"[{now}] ✅ 命中开售关键词：{url}"
                        print(f"\n{hit_message}")
                        print("\a")
                        if webhook_url:
                            try:
                                send_webhook(webhook_url, hit_message, timeout)
                                print("已发送 webhook 通知")
                            except Exception as exc:  # noqa: BLE001
                                print(f"webhook 发送失败：{exc}")
                        if open_on_hit:
                            rush_open(url, rush_open_count, open_interval_ms)
                        return 0
                    print(f"[{now}] {url} 暂未匹配到开售信号。")
                except urllib.error.URLError as exc:
                    print(f"[{now}] {url} 网络请求失败：{exc}")
                except Exception as exc:  # noqa: BLE001
                    print(f"[{now}] {url} 未知错误：{exc}")

            if max_rounds > 0 and rounds >= max_rounds:
                print("达到最大轮询轮次，退出。")
                return 1
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n用户中断，已安全退出。")
        return 130


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="监控官方票务页面，命中后提醒你手动下单。")
    parser.add_argument("url", nargs="?", help="单个官方售票页面 URL")
    parser.add_argument("--urls-file", help="多页面监控：每行一个 URL，支持 # 注释")
    parser.add_argument("--keywords", default=DEFAULT_KEYWORDS, help="逗号分隔关键词")
    parser.add_argument("--interval", type=int, default=3, help="轮询间隔秒数（最小 2）")
    parser.add_argument("--timeout", type=int, default=8, help="请求超时秒数")
    parser.add_argument("--max-rounds", type=int, default=0, help="最大轮询轮次，0 表示不限")
    parser.add_argument("--open-on-hit", action="store_true", help="命中后尝试打开购票页")
    parser.add_argument("--rush-open-count", type=int, default=3, help="抢票模式：命中后连续打开次数")
    parser.add_argument(
        "--open-interval-ms",
        type=int,
        default=250,
        help="抢票模式：每次打开间隔毫秒数（默认 250）",
    )
    parser.add_argument("--countdown", type=int, default=0, help="启动前倒计时秒数")
    parser.add_argument("--webhook", help="命中后向 webhook URL 发送 POST 通知")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    if args.urls_file and not Path(args.urls_file).exists():
        print(f"urls 文件不存在：{args.urls_file}")
        return 2

    urls = load_urls(args.url, args.urls_file)
    if not urls:
        print("请提供 url 或 --urls-file")
        return 2
    if len(urls) > MAX_URLS:
        print(f"URL 数量过多（{len(urls)}），请控制在 {MAX_URLS} 个以内")
        return 2

    invalid_urls = [u for u in urls if not is_valid_http_url(u)]
    if invalid_urls:
        print("存在无效 URL（仅支持 http/https）：")
        for bad in invalid_urls:
            print(f"- {bad}")
        return 2

    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()]
    if not keywords:
        print("关键词不能为空")
        return 2
    if args.interval < 2:
        print("为避免请求过密，interval 不能小于 2 秒")
        return 2
    if args.max_rounds < 0:
        print("max-rounds 不能为负数")
        return 2
    if args.timeout < 2:
        print("timeout 不能小于 2 秒")
        return 2
    if args.countdown < 0:
        print("countdown 不能为负数")
        return 2
    if args.open_interval_ms < 100:
        print("open-interval-ms 不能小于 100")
        return 2
    if args.rush_open_count < 1 or args.rush_open_count > MAX_RUSH_OPEN_COUNT:
        print(f"rush-open-count 需在 1~{MAX_RUSH_OPEN_COUNT} 之间")
        return 2
    if args.webhook and not is_valid_http_url(args.webhook):
        print("webhook 必须是合法的 http/https URL")
        return 2

    countdown_wait(args.countdown)

    return run(
        urls=urls,
        interval=args.interval,
        keywords=keywords,
        timeout=args.timeout,
        max_rounds=args.max_rounds,
        open_on_hit=args.open_on_hit,
        webhook_url=args.webhook,
        rush_open_count=args.rush_open_count,
        open_interval_ms=args.open_interval_ms,
    )


if __name__ == "__main__":
    raise SystemExit(main())
