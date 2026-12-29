#!/usr/bin/env python3
"""Spring 設定拆分工具，Python 3.9+，僅使用標準函式庫。

python split_properties.py ./configs
python split_properties.py uat-one=a.properties prod-fz1=b.properties -f yaml
python split_properties.py ./configs --pair uat-one prod-fz1 --yes -o generated

python split_properties.py ./configs --pair uat1 prod-fz1 --default-from uat1 -f yaml

兩個基準環境相同的設定放共用檔，其他環境可覆寫。清單依整組比較。
未指定 --default-from 不複製額外預設。來源缺少的鍵不補值。
若共用檔新增原環境沒有的鍵，會列出差異並輸出。--strict 可禁止這種輸出。
YAML 以階層、雙引號字串與連續索引清單表示。特殊路徑保留扁平鍵。
每個輸入檔代表一個環境完整的靜態設定。比較 Java Properties 解碼後的字串，
不展開 placeholder，不載入外部設定或模擬 Spring Bean 綁定。輸出不保留註解。
"""
import argparse
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SPACE = " \t\f"
MISSING = object()


def logical_lines(data):
    pending = None
    for n, raw in enumerate(re.split(r"\r\n?|\n", data), 1):
        line = raw.lstrip(SPACE)
        if pending is None:
            start = n
            if not line or line.startswith(("#", "!")):
                if raw in ("#---", "!---"):
                    raise ValueError(f"第 {n} 行含 Spring 多文件分隔符，請先拆成單一文件")
                continue
        else:
            line = pending + line
        if (len(line) - len(line.rstrip("\\"))) % 2:
            pending = line[:-1]
        else:
            pending = None
            if line:
                yield start, line
    if pending is not None:
        yield start, pending


def unescape(s):
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        i += 1
        if c == "\\":
            if i == len(s):
                break
            c = s[i]
            i += 1
            if c == "u":
                digits = s[i:i+4]
                if not re.fullmatch("[0-9a-fA-F]{4}", digits):
                    raise ValueError("無效的 Unicode 跳脫")
                c = chr(int(digits, 16))
                i += 4
            else:
                c = dict(t="\t", n="\n", r="\r", f="\f").get(c, c)
        out.append(c)
    return "".join(out).encode("utf-16-le", "surrogatepass").decode("utf-16-le")


def parse_line(line):
    i = 0
    while i < len(line) and line[i] not in SPACE + ":=":
        i += 2 if line[i] == "\\" else 1
    rest = line[i:].lstrip(SPACE)
    if rest.startswith((":", "=")):
        rest = rest[1:].lstrip(SPACE)
    return unescape(line[:i]), unescape(rest)


def read_props(path, encoding):
    result = {}
    try:
        data = path.read_text(encoding=encoding)
    except UnicodeDecodeError:
        raise ValueError(f"{path} 無法解碼，請用 --encoding 指定來源編碼") from None
    for n, line in logical_lines(data):
        try:
            key, value = parse_line(line)
        except ValueError:
            raise ValueError(f"{path}:{n} 跳脫字元或 Unicode 格式錯誤") from None
        if not key:
            raise ValueError(f"{path}:{n} 不支援空白鍵名")
        if key in result:
            print(f"警告 {path}:{n} 重複鍵 {key!r}，採最後一筆", file=sys.stderr)
        result[key] = value
    return result


def escape(s, key=False):
    out = []
    for i, c in enumerate(s):
        if c == "\\" or (key and c in " :=#!") or (i == 0 and c == " "):
            out.append("\\" + c)
        elif c in "\t\n\r\f":
            out.append("\\" + "tnrf"["\t\n\r\f".index(c)])
        elif not 32 <= ord(c) <= 126:
            b = c.encode("utf-16-be")
            out.extend("\\u" + b[j:j+2].hex() for j in range(0, len(b), 2))
        else:
            out.append(c)
    return "".join(out)


def quote(s):
    # YAML 雙引號純量，保留 true、001、null 和日期等字串的型別。
    return re.sub(r"[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]",
                  lambda m: "\\u%04x" % ord(m[0]), json.dumps(s, ensure_ascii=False))


MAP_PREFIXES = {"logging.level", "logging.group", "spring.jpa.properties",
                "spring.kafka.properties", "spring.datasource.hikari.data-source-properties"}


def yaml_tree(values, prefixes, parent=""):
    """Group simple segments. Keep ambiguous paths literal to preserve the flat keys."""
    groups = {}
    for key in sorted(values):
        head = re.split(r"[.\[]", key, 1)[0]
        groups.setdefault(head, {})[key] = values[key]
    result = {}
    for head, group in groups.items():
        path = f"{parent}.{head}" if parent else head
        suffixes = {k[len(head):]: v for k, v in group.items()}
        if not head or "" in suffixes or parent in prefixes:
            result.update(group)
        elif all(s.startswith(".") and len(s) > 1 and s[1] not in ".[" for s in suffixes):
            children = {s[1:]: v for s, v in suffixes.items()}
            result[head] = yaml_tree(children, prefixes, path)
        else:
            # Only dense zero-based arrays can be expressed without inventing keys.
            items = {}
            for s, v in suffixes.items():
                m = re.fullmatch(r"\[(0|[1-9][0-9]{0,8})\](?:\.([^.\[].*))?", s)
                if not m:
                    break
                items.setdefault(int(m[1]), {})[m[2]] = v
            else:
                if (set(items) == set(range(len(items))) and
                        all(None not in d or len(d) == 1 for d in items.values())):
                    result[head] = [d[None] if None in d else yaml_tree(d, prefixes, f"{path}[{i}]")
                                    for i, d in sorted(items.items())]
                    continue
            result.update(group)
    return result


def yaml_key(k):
    if (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", k)
            and k.lower() not in {"yes", "no", "on", "off", "true", "false", "null", "y", "n"}):
        return k
    return quote(k)


def emit_yaml(f, node, indent=""):
    seq = isinstance(node, list)
    for k, v in (enumerate(node) if seq else node.items()):
        marker = "-" if seq else yaml_key(k) + ":"
        if isinstance(v, str):
            f.write(indent + marker + " " + quote(v) + "\n")
        else:
            f.write(indent + marker + "\n")
            emit_yaml(f, v, indent + "  ")


def write_config(path, values, prefixes=MAP_PREFIXES):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        if path.suffix == ".yaml":
            if values:
                emit_yaml(f, yaml_tree(values, prefixes))
            else:
                f.write("{}\n")
        else:
            for k, v in sorted(values.items()):
                f.write(f"{escape(k, True)}={escape(v)}\n")


def read_output(path):
    """Read only the block YAML subset emitted above, flattening each leaf."""
    if path.suffix == ".properties":
        return read_props(path, "ascii")
    data = path.read_text(encoding="utf-8")
    if data == "{}\n":
        return {}
    result, stack, counts = {}, [""], {}
    decoder = json.JSONDecoder()
    for n, line in enumerate(data.splitlines(), 1):
        text = line.lstrip(" ")
        depth, odd = divmod(len(line) - len(text), 2)
        if odd or depth >= len(stack):
            raise ValueError(f"{path}:{n} YAML 縮排錯誤")
        del stack[depth+1:]
        parent = stack[-1]
        if text == "-" or text.startswith("- "):
            index = counts.get(parent, 0)
            counts[parent] = index + 1
            key = f"{parent}[{index}]"
            rest = text[1:]
        else:
            if text.startswith('"'):
                part, end = decoder.raw_decode(text)
            else:
                part = text.partition(":")[0]
                end = len(part)
            if text[end:end+1] != ":":
                raise ValueError(f"{path}:{n} YAML 鍵名錯誤")
            key = parent + "." + part if parent else part
            rest = text[end+1:]
        if rest:
            if key in result:
                raise ValueError(f"{path}:{n} YAML 鍵重複")
            result[key] = json.loads(rest)
        else:
            stack.append(key)
    return result


def discover(items):
    paths = {}
    seen = set()
    for item in items:
        label = ""
        path = Path(item).expanduser()
        if not path.exists() and "=" in item:
            label, _, raw = item.partition("=")
            path = Path(raw).expanduser()
        if label and path.is_dir():
            path = path / "application.properties"
        if path.is_dir():
            files = sorted(p for p in path.rglob("application*.properties")
                           if p.is_file() and (p.stem == "application" or
                                               p.stem.startswith("application-")))
            if not files:
                raise ValueError(f"{path} 找不到 application*.properties")
        elif path.is_file():
            files = [path]
        else:
            raise ValueError(f"找不到 {path}")
        for p in files:
            p = p.absolute()
            name = label or (p.parent.name if p.stem == "application"
                             else p.stem.removeprefix("application-"))
            if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]*[A-Za-z0-9])?", name):
                raise ValueError(f"{p} 請用 環境名=路徑 指定有效名稱")
            if name.lower() in seen:
                if paths.get(name) == p:
                    continue
                raise ValueError(f"環境名稱重複 {name}，請改用 環境名=檔案路徑")
            paths[name] = p
            seen.add(name.lower())
    if len(paths) < 2:
        raise ValueError("至少需要兩個環境")
    return paths


def array_root(key):
    m = re.match(r"^([^\[]+)\[\d+\]", key)
    return m[1] if m else None


def split(configs, pair, default_from):
    a, b = (configs[name] for name in pair)
    fixed = {k: v for k, v in a.items() if b.get(k, MISSING) == v}
    # A profile replacing a list needs the whole list. Only the selected pair
    # determines whether a list belongs to the shared configuration.
    variable_lists = {array_root(k) for k in (a.keys() | b.keys()) - fixed.keys()} - {None}
    fixed = {k: v for k, v in fixed.items() if array_root(k) not in variable_lists}
    defaults = {}
    if default_from is not None:
        fixed_lists = set(map(array_root, fixed)) - {None}
        defaults = {k: v for k, v in configs[default_from].items()
                    if k not in fixed and array_root(k) not in fixed_lists}
    local = {}
    for name, values in configs.items():
        different = {k for k, v in values.items() if fixed.get(k, MISSING) != v}
        roots = {array_root(k) for k in different | (fixed.keys() - values.keys())} - {None}
        local[name] = {k: v for k, v in values.items() if k in different or array_root(k) in roots}
    return fixed, defaults, local


def select_pair(configs, pair):
    names = list(configs)
    while True:
        if pair is None:
            tokens = input("請選兩個環境，輸入編號或名稱（例 1 2）> ").replace(",", " ").split()
            selected = [names[int(x)-1] if x.isdecimal() and 1 <= int(x) <= len(names)
                        else x for x in tokens]
        else:
            selected = pair
        if len(set(selected)) == len(selected) == 2 and all(x in configs for x in selected):
            break
        if pair is not None:
            raise ValueError("--pair 需指定兩個不同的環境名稱")
        print("請重新選擇兩個不同的環境")
    return selected


def compare(configs, selected, common, show):
    a, b = selected
    x, y = configs[a], configs[b]
    both = x.keys() & y.keys()
    groups = [("兩者相同且列入共用", both & common.keys()),
              ("兩者相同但保留在各環境", {k for k in both if x[k] == y[k]} - common.keys()),
              ("值不同", {k for k in both if x[k] != y[k]}),
              (f"只有 {a} 有（本次比較）", x.keys() - y.keys()),
              (f"只有 {b} 有（本次比較）", y.keys() - x.keys())]
    print(f"\n{a} vs {b}")
    for title, keys in groups:
        print(f"\n{title} ({len(keys)})")
        for k in sorted(keys):
            detail = ""
            if show:
                detail = "  " + " | ".join(f"{n}={configs[n][k]!r}" for n in selected
                                            if k in configs[n])
            print(f"  {k!r}{detail}")


def verify(folder, ext, configs, planned, local):
    base = read_output(folder / f"application.{ext}")
    if base != planned:
        raise ValueError("共用檔回讀不一致")
    errors = []
    for name, original in configs.items():
        override = read_output(folder / f"application-{name}.{ext}")
        if override != local[name]:
            errors.append(f"{name} 環境檔回讀不一致")
        actual = base | override
        missing = original.keys() - actual.keys()
        extra = actual.keys() - original.keys()
        changed = {k for k in original.keys() & actual.keys() if original[k] != actual[k]}
        for title, keys in [("缺少", missing), ("非預期多出", extra - (planned.keys() - original.keys())), ("不同", changed)]:
            if keys:
                errors.append(f"{name} {title} {sorted(keys)!r}")
        print(f"{name} 來源 {len(original)}，缺少 {len(missing)}，多出 {len(extra)}，不同 {len(changed)}")
    if errors:
        raise ValueError("驗證失敗\n" + "\n".join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sources", nargs="*", help="目錄、檔案或 環境名=路徑")
    parser.add_argument("-f", "--format", choices=["properties", "yaml"], default="properties")
    parser.add_argument("-o", "--output", type=Path, help="新目錄，預設依時間命名")
    parser.add_argument("--encoding", default="utf-8-sig", help="來源編碼，預設 UTF-8，可用 latin-1、cp950")
    parser.add_argument("--pair", nargs=2, metavar=("ENV1", "ENV2"), help="指定決定共用設定的兩個基準環境")
    parser.add_argument("--show-values", action="store_true", help="顯示原值，可能含密碼")
    parser.add_argument("--default-from", metavar="ENV", help="複製此環境的變動設定為預設值，環境檔仍保留原值")
    parser.add_argument("--map-prefix", action="append", default=[], help="保留此前綴下的完整 Map 鍵，可重複")
    parser.add_argument("--strict", action="store_true", help="禁止任何環境繼承原本不存在的鍵")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="僅預覽")
    action.add_argument("--yes", action="store_true", help="略過輸出確認")
    args = parser.parse_args()
    if not args.sources:
        while True:
            item = input("輸入路徑或 環境名=路徑，每行一筆，空行結束 > ").strip()
            if not item:
                break
            args.sources.append(item.strip('"'))
    paths = discover(args.sources)
    for i, (name, path) in enumerate(paths.items(), 1):
        print(f"[{i}] {name}  {path}")
    configs = {n: read_props(p, args.encoding) for n, p in paths.items()}
    if args.default_from is not None and args.default_from not in configs:
        parser.error("--default-from 必須是已載入的環境名稱")
    pair = select_pair(configs, args.pair)
    fixed, defaults, local = split(configs, pair, args.default_from)
    compare(configs, pair, fixed, args.show_values)
    common = fixed | defaults
    print(f"\n基準共用 {len(fixed)}，額外預設 {len(defaults)}，共用檔合計 {len(common)}")
    if args.default_from:
        print(f"預設來源 {args.default_from}，複製的鍵 {sorted(defaults)!r}")
        skipped = configs[args.default_from].keys() - common.keys()
        if skipped:
            print(f"基準已固定的清單不追加其他環境的索引 {sorted(skipped)!r}")
    inherited = False
    for name, d in local.items():
        print(f"  {name} 環境檔 {len(d)}")
        for label, section in [("共用", fixed), ("預設", defaults)]:
            extra = section.keys() - configs[name].keys()
            if extra:
                inherited = True
                print(f"  注意 {name} 原本沒有，合併後新增（{label}）{sorted(extra)!r}")
    if inherited and args.strict:
        raise ValueError("--strict 要求完全一致，已停止輸出")
    for name, d in configs.items():
        for k in d:
            if k.startswith(("spring.profiles.", "spring.config.")):
                print(f"注意 {name} 的 {k!r} 可能影響載入流程，請另做 Spring 啟動驗證")
    if args.dry_run:
        return
    target = (args.output or Path(datetime.now().strftime("split-%Y%m%d-%H%M%S-%f"))).expanduser().absolute()
    if target.exists() or target.is_symlink():
        raise ValueError(f"輸出目錄已存在，請改用新目錄 {target}")
    ext = args.format
    prefixes = MAP_PREFIXES | {p.rstrip(".") for p in args.map_prefix}
    if not args.yes and input(f"產生 {ext} 至 {target}？[y/N] ").strip().lower() not in ("y", "yes"):
        print("已取消")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir(mode=0o700)
        write_config(folder / f"application.{ext}", common, prefixes)
        for name, values in local.items():
            write_config(folder / f"application-{name}.{ext}", values, prefixes)
        verify(folder, ext, configs, common, local)
        folder.rename(target)
    status = "原有值一致，但合併後有上述新增鍵" if inherited else "所有環境鍵值完全一致"
    print(f"{status}，輸出至 {target}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, LookupError) as exc:
        sys.exit(f"錯誤：{exc}")
    except (EOFError, KeyboardInterrupt):
        sys.exit("已中止")
