"""离线合并订单，校验全部输入后才原子替换输出。"""
import argparse
import csv
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sys
import tempfile


def timestamp(value):
    # fromisoformat 会截断超过六位的小数，提前拒绝以避免误判先后。
    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}"
        r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?",
        value,
    ):
        raise ValueError("updated_at 格式错误，请使用 2026-01-01T12:30:00+08:00 等格式")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError) as err:
        raise ValueError("updated_at 日期或时间无效") from err


def records(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = next(reader, [])
            if not {"order_id", "updated_at"} <= set(header):
                raise ValueError("缺少 order_id 或 updated_at 表头")
            if len(set(header)) != len(header) or any(not key.strip() for key in header):
                raise ValueError("表头重复或为空")
            if not columns:
                columns.extend(header)
            elif set(header) != set(columns):
                raise ValueError("列名与首个文件不一致，请统一列名")
            for values in reader:
                if len(values) != len(header):
                    raise ValueError(f"期望 {len(header)} 列，实际 {len(values)} 列")
                row = dict(zip(header, values))
                key = row["order_id"]
                if not key.strip() or key.strip() != key:
                    raise ValueError("order_id 为空或含首尾空白")
                yield key, timestamp(row["updated_at"]), row, f"{path}:{reader.line_num}"
        except UnicodeDecodeError as err:
            raise ValueError(f"{path} 无法按 UTF-8 解码，请检查编码") from err
        except (csv.Error, ValueError) as err:
            raise ValueError(f"{path}:{max(1, reader.line_num)} {err}") from err


def save(output, columns, latest):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", dir=output.parent, encoding="utf-8-sig", newline="", delete=False
        ) as stream:
            temp = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for _, row, _ in latest.values():
                writer.writerow(row)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def merge(folder, output):
    if output.is_symlink() or folder.samefile(output.parent):
        raise ValueError("请将输出放在输入目录之外，并使用普通文件路径")
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".csv" and not p.is_dir())
    if not files:
        raise ValueError(f"{folder} 未找到 CSV 文件")
    columns, latest, conflicts = [], {}, {}
    count = 0
    for path in files:
        if not path.is_file() or (output.exists() and path.samefile(output)):
            raise ValueError(f"输入文件不可用或与输出重合 {path}")
        for key, when, row, source in records(path, columns):
            count += 1
            if key not in latest or when > latest[key][0]:
                latest[key] = when, row, source
                conflicts.pop(key, None)
            elif when == latest[key][0] and row != latest[key][1]:
                conflicts[key] = f"{latest[key][2]} 与 {source}"
    if conflicts:
        raise ValueError(f"{len(conflicts)} 个订单最新时间相同但内容冲突，首处见 {next(iter(conflicts.values()))}")
    if not count:
        raise ValueError("没有订单数据，未写入输出")
    save(output, columns, latest)
    print(f"读取 {len(files)} 个文件，共 {count} 行，去重 {count-len(latest)} 行，保留 {len(latest)} 行")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, metavar="输入目录")
    parser.add_argument("output", type=Path, metavar="输出.csv")
    args = parser.parse_args()
    try:
        merge(args.folder, args.output)
    except (ValueError, csv.Error, OSError) as error:
        print(f"合并失败，{error}", file=sys.stderr)
        sys.exit(1)
