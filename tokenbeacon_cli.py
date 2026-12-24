"""Standard-library CLI. The optional MCP server is a separate entry point."""

import argparse
import html
import json
import sys
from pathlib import Path

import tokenbeacon_core as core


def label(s):
    return html.escape(s).translate(
        {ord(c): "&#" + str(ord(c)) + ";" for c in r"|[]()*_\`!~"}
    )


def markdown(report):
    lines = [
        "# 算力灯塔 · 24 小时网关榜单",
        "",
        f"截至 {report['as_of']}（UTC） · 排序 {report['sort']} · 至少 {report['min_samples']} 次正常响应",
        "",
        report["note"],
        "",
        f"共 {report['eligible']} 家符合条件，展示 {len(report['items'])} 家。",
        "",
        "| 排名 | 站点 | 正常 / 总样本 | 可达率 | P50 | P95 |",
        "| ---: | :--- | ---: | ---: | ---: | ---: |",
    ]
    for i, r in enumerate(report["items"], 1):
        lines.append(
            f"| {i} | [{label(r['name'])}]({r['url']}) | {r['ok']} / {r['samples']} | "
            f"{r['uptime_pct']:.2f}% | {r['p50_ms']} ms | {r['p95_ms']} ms |"
        )
    if report["excluded"]:
        lines += ["", "## 未入榜", ""]
        for r in report["excluded"]:
            lines.append(
                f"- [{label(r['name'])}]({r['url']}) · {r['reason']}（正常 {r['ok']} / 总计 {r['samples']}）"
            )
    lines += [
        "",
        "[公开数据](https://tokenbeacon.cc/data) · [服务条款与报价](https://tokenbeacon.cc/rankings) · [自带 Key 实测](https://tokenbeacon.cc/check)",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="算力灯塔 · 复算网关榜单，按用量查价")
    subs = parser.add_subparsers(required=True, dest="cmd")
    rank = subs.add_parser("rank", help="24 小时网关榜单")
    rank.add_argument("--sort", choices=["uptime", "p50", "p95"], default="uptime")
    rank.add_argument("--min-samples", type=int, default=30)
    rank.add_argument("--limit", type=int, default=10)
    rank.add_argument("--format", choices=["md", "json"], default="md")
    source = rank.add_mutually_exclusive_group()
    source.add_argument("--save", type=Path, help="保存精简快照供离线复算")
    source.add_argument("--from-file", type=Path, help="离线读取快照")
    rank.add_argument("--report", type=Path, help="直接输出 UTF-8 文件")
    price = subs.add_parser("price", help="比较常规分组报价，加 --min-uptime 联合筛选")
    price.add_argument("model")
    price.add_argument("--input", type=int, default=1_000_000)
    price.add_argument("--output", type=int, default=100_000)
    price.add_argument("--cache-percent", type=float, default=0)
    price.add_argument("--min-uptime", type=float)
    a = parser.parse_args()
    try:
        if a.cmd == "rank":
            if (
                a.report
                and (a.save or a.from_file)
                and a.report.resolve() == (a.save or a.from_file).resolve()
            ):
                parser.error("快照和报告需要不同的文件路径")
            if a.from_file:
                if a.from_file.stat().st_size > core.LIMIT:
                    raise core.DataError("Snapshot exceeds 16 MiB")
                data = core.snapshot(
                    json.loads(a.from_file.read_text(encoding="utf-8-sig"))
                )
            else:
                data = core.snapshot()
            result = core.rank(
                data, limit=a.limit, min_samples=a.min_samples, sort=a.sort
            )
            if a.save:
                a.save.write_text(
                    json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8"
                )
            output = (
                markdown(result)
                if a.format == "md"
                else json.dumps(result, ensure_ascii=False, indent=2)
            )
            if a.report:
                a.report.write_text(output + "\n", encoding="utf-8")
                return
        else:
            if (
                not a.model.strip()
                or len(a.model) > 155
                or not 0 <= a.cache_percent <= 100
                or not all(0 <= x <= 10**10 for x in (a.input, a.output))
            ):
                parser.error("模型、用量或缓存命中率超出范围")
            args = {
                "model": a.model,
                "input": a.input,
                "output": a.output,
                "cache_percent": a.cache_percent,
            }
            if a.min_uptime is None:
                result = core.call("compare_prices", **args)
            else:
                if not 0 <= a.min_uptime <= 100:
                    parser.error("可达率须在 0 到 100 之间")
                result = core.shortlist(**args, min_uptime=a.min_uptime, limit=100)
            output = json.dumps(result, ensure_ascii=False, indent=2)
        print(output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"tokenbeacon: {exc}\n")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
