"""独立 WPK 工具。无参数时仅预览，不会写出资源包。"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from collections.abc import Iterator
from ntpath import isreserved

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.project import Project, relative_name

DEFAULT_PROJECT = Path(__file__).resolve().parents[1]
Plan = dict[str, dict[str, int]]


def _check_name(name: str) -> None:
    if (not name or name != name.strip() or name.endswith(".")
            or name.lower().endswith(".wpk") or not all(c.isalnum() or c in "-_." for c in name)
            or isreserved(name)):
        raise ValueError(f"无效包名 {name!r}，请使用不带后缀的名称")


def _files(root: Path, relative: str) -> Iterator[tuple[str, int]]:
    """只遍历清单指定的目录，拒绝符号链接及 Windows 目录联接。"""
    path = root
    for part in Path(relative).parts:
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"不能打包链接或目录联接: {path}")
    if path.is_dir():
        for child in sorted(path.iterdir()):
            yield from _files(root, child.relative_to(root).as_posix())
    elif path.is_file():
        name = path.relative_to(root).as_posix()
        if relative_name(name) != name or path.suffix.lower() == ".wpk":
            raise ValueError(f"不支持的包内路径: {name}")
        yield name, path.stat().st_size
    else:
        raise ValueError(f"清单中的资源不存在或不是普通文件: {path}")


def plan(project: Project, only: str | None = None) -> Plan:
    if project.resources.is_symlink() or project.resources.is_junction():
        raise ValueError("资源根目录不能是链接或目录联接")
    if not project.packages:
        raise ValueError("game.toml 缺少 [packages] 分组")
    if only is not None and only not in project.packages:
        raise ValueError(f"未定义的包: {only}")
    result: Plan = {}
    used: dict[str, str] = {}
    names: set[str] = set()
    for name, inputs in project.packages.items():
        _check_name(name)
        if name.casefold() in names:
            raise ValueError(f"包名忽略大小写后重复: {name}")
        names.add(name.casefold())
        if only is not None and only != name:
            continue
        files: dict[str, int] = {}
        for source in inputs:
            for path, size in _files(project.resources, source):
                key = path.casefold()
                if key in used:
                    raise ValueError(f"资源重复: {path}（{used[key]} 与 {name}）")
                used[key] = name
                files[path] = size
        if not files:
            raise ValueError(f"包 {name} 没有可写入的文件")
        result[name] = dict(sorted(files.items()))
    return result


def inspect_archive(path: Path, *, verify: bool) -> dict[str, int]:
    """检查 ZIP 条目和压缩方式。校验模式按块读取并核对 CRC，不解压到磁盘。"""
    if path.suffix.lower() != ".wpk":
        raise ValueError("请选择 .wpk 文件")
    with zipfile.ZipFile(path, "r") as archive:
        entries: dict[str, int] = {}
        used: set[str] = set()
        for item in archive.infolist():
            name = item.filename
            if (relative_name(name) != name or item.is_dir() or name.casefold() in used
                    or name != item.orig_filename):
                raise ValueError(f"无效或重复的包内路径: {name}")
            if (item.compress_type != zipfile.ZIP_STORED or item.compress_size != item.file_size
                    or item.flag_bits & 1):
                raise ValueError(f"条目不是普通的 ZIP 仅存储文件: {name}")
            used.add(name.casefold())
            entries[name] = item.file_size
        if not entries:
            raise ValueError("资源包为空")
        if verify:
            bad = archive.testzip()
            if bad is not None:
                raise ValueError(f"CRC 校验失败: {bad}")
        return entries


def build(project: Project, packages: Plan, destination: Path, *, replace: bool = False) -> None:
    destination = destination.resolve()
    if destination.is_relative_to(project.resources.resolve()):
        raise ValueError("输出目录不能位于资源目录内")
    for name in packages:
        _check_name(name)
        target = destination / f"{name}.wpk"
        if target.is_symlink() or (target.exists() and (not replace or not target.is_file())):
            raise ValueError(f"目标已存在: {target}。更新文件请显式指定 --replace")
    destination.mkdir(exist_ok=True, parents=True)
    # 在同一文件系统中暂存，等全部包校验通过后才替换各目标文件。
    with tempfile.TemporaryDirectory(dir=destination, prefix=".wpk-") as staging:
        for name, entries in packages.items():
            staged = Path(staging) / f"{name}.wpk"
            with zipfile.ZipFile(staged, "x", compression=zipfile.ZIP_STORED,
                                 allowZip64=True, strict_timestamps=False) as archive:
                for relative, size in entries.items():
                    source = project.resources / relative
                    before = source.stat()
                    if before.st_size != size:
                        raise ValueError(f"资源大小在预览后变更: {relative}")
                    archive.write(source, arcname=relative)
                    after = source.stat()
                    if (before.st_mtime_ns, before.st_ino) != (after.st_mtime_ns, after.st_ino):
                        raise ValueError(f"写入过程中资源发生变更: {relative}")
            if inspect_archive(staged, verify=True) != entries:
                raise ValueError(f"包内文件清单不匹配: {name}")
        for name in packages:
            path = Path(staging) / f"{name}.wpk"
            target = destination / path.name
            if replace:
                os.replace(path, target)
            elif os.name == "nt":
                path.rename(target)
            else:
                # 创建新目标，不覆盖检查后由其他进程生成的包。
                os.link(path, target)


def report(name: str, entries: dict[str, int], verbose: bool) -> None:
    print(f"{name}  {len(entries)} 个文件  {sum(entries.values()):,} 字节")
    if verbose:
        for relative, size in entries.items():
            print(f"  {size:>13,}  {relative}")


def main() -> int:
    parser = argparse.ArgumentParser(description="WPK 资源打包器（ZIP，仅存储）。默认只预览。")
    commands = parser.add_subparsers(dest="command")
    for name, help_text in (("plan", "预览清单，不写文件"), ("build", "生成并校验 WPK")):
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("--project", type=Path, default=DEFAULT_PROJECT, help="项目目录或 game.toml")
        cmd.add_argument("--only", help="只选择一个包名，不含后缀")
        cmd.add_argument("--verbose", "-v", action="store_true", help="列出每个资源")
        if name == "build":
            cmd.add_argument("--output", type=Path, help="默认使用项目下的 build/data")
            cmd.add_argument("--replace", action="store_true", help="允许替换已有的同名包")
    for name, help_text in (("list", "查看包内清单"), ("verify", "检查格式并校验全部文件")):
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("archive", type=Path)
    args = parser.parse_args(sys.argv[1:] or ["plan"])
    try:
        if args.command in ("list", "verify"):
            entries = inspect_archive(args.archive, verify=args.command == "verify")
            report(args.archive.name, entries, args.command == "list")
            if args.command == "verify":
                print("格式和 CRC 校验通过")
            return 0
        project = Project.load(args.project)
        packages = plan(project, args.only)
        print(f"{project.title}  |  ZIP_STORED  |  {project.resources}")
        for name, entries in packages.items():
            report(f"{name}.wpk", entries, args.verbose)
        if args.command == "plan":
            print("仅预览，未写入资源包。")
        else:
            output = args.output or project.root / "build/data"
            build(project, packages, output, replace=args.replace)
            print(f"已生成并校验 {len(packages)} 个包，输出目录 {output.resolve()}")
        return 0
    except (OSError, ValueError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
