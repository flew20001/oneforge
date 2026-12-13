"""按订单编号保留最近一次更新的完整记录。"""
import argparse
import csv
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TIME_FORMAT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):?[0-5][0-9])?)?"
)


def parse_time(value):
    if not TIME_FORMAT.fullmatch(value):
        raise ValueError(f"updated_at 格式无效 {value!r}，请使用 ISO 8601 日期或时间（最多 6 位小数）")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is not None:
            stamp = stamp.astimezone(timezone.utc)
        return stamp
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"updated_at 无效 {value!r}") from exc


def records(path):
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        while True:
            start = reader.line_num + 1
            try:
                row = next(reader)
            except StopIteration:
                return
            except UnicodeDecodeError as exc:
                raise ValueError(f"{path} 无法按 UTF-8 解码，请检查文件编码") from exc
            except csv.Error as exc:
                raise ValueError(f"{path} 第 {start} 行 CSV 解析失败，{exc}") from exc
            yield f"{path} 第 {start} 行", row


def read_orders(files):
    header = None
    latest = {}
    conflicts = {}
    total = 0
    aware = None
    for path in files:
        rows = records(path)
        first = next(rows, None)
        if first is None:
            raise ValueError(f"{path} 是空文件，缺少表头")
        where, fields = first
        if any(not name.strip() for name in fields) or len(fields) != len(set(fields)):
            raise ValueError(f"{where} 有空列名或重复列名")
        missing = {"order_id", "updated_at"} - set(fields)
        if missing:
            raise ValueError(f"{where} 缺少列 {sorted(missing)}")
        if header is None:
            header = fields
        elif set(header) != set(fields):
            raise ValueError(f"{where} 与 {files[0]} 的列不一致，差异为 {sorted(set(header) ^ set(fields))}")
        for where, values in rows:
            if len(values) != len(fields):
                raise ValueError(f"{where} 应有 {len(fields)} 列，实际有 {len(values)} 列")
            row = dict(zip(fields, values))
            key = row["order_id"]
            if not key.strip() or key.strip() != key:
                raise ValueError(f"{where} order_id 为空或含首尾空白 {key!r}")
            try:
                stamp = parse_time(row["updated_at"])
            except ValueError as exc:
                raise ValueError(f"{where} {exc}") from exc
            if aware is None:
                aware = stamp.tzinfo is not None
            elif aware != (stamp.tzinfo is not None):
                raise ValueError(f"{where} updated_at 混用了带时区和不带时区的时间")
            total += 1
            old = latest.get(key)
            if old is None or stamp > old[0]:
                latest[key] = stamp, row, where
                conflicts.pop(key, None)
            elif stamp == old[0] and row != old[1]:
                conflicts[key] = f"order_id={key!r} 的最新记录时间相同但内容不同，见 {old[2]} 和 {where}"
    if conflicts:
        raise ValueError("\n".join(conflicts.values()))
    return header, latest, total


def write_output(target, header, latest):
    # 先在同一目录写完临时文件，关闭后再替换，兼容 Windows。
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8-sig", newline="", dir=target.parent, delete=False
        ) as stream:
            temp = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=header)
            writer.writeheader()
            for key in sorted(latest):
                writer.writerow(latest[key][1])
        os.replace(temp, target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="合并目录第一层所有 UTF-8 CSV（可带 BOM），跳过输出文件。按 order_id 保留最新整行。",
        epilog="表头列集合须一致。updated_at 支持 2026-01-01、2026-01-01 12:30:00 或 ISO 时间带 Z、+08:00 等偏移。时区须统一有或无。"
    )
    parser.add_argument("source", type=Path, metavar="输入目录")
    parser.add_argument("target", type=Path, metavar="输出.csv")
    args = parser.parse_args()
    try:
        if args.target.suffix.lower() != ".csv":
            raise ValueError("输出文件名须以 .csv 结尾")
        target = args.target.resolve()
        files = sorted(p for p in args.source.iterdir()
                       if p.suffix.lower() == ".csv" and p.is_file() and p.resolve() != target)
        if not files:
            raise ValueError(f"{args.source} 中没有可合并的 CSV（输出文件已排除）")
        header, latest, total = read_orders(files)
        write_output(args.target, header, latest)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"合并失败，{exc}", file=sys.stderr)
        return 1
    print(f"读取 {len(files)} 个文件，共 {total} 条记录，去重 {total - len(latest)} 条，写入 {len(latest)} 条至 {args.target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
