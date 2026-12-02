"""核对已推送的 Git 定版标签及可选的发布包。"""

import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
DESCRIPTOR = "descriptor.mod"
LIST_FIELDS = {"tags", "dependencies"}
TOKEN = re.compile(r'#[^\r\n]*|"[^"\r\n]*"|[^\s#"={}]+|["={}]')


def git(*args, error, input=None):
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    try:
        result = subprocess.run(
            ["git", *args], cwd=ROOT, env=env, capture_output=True,
            input=input, check=True, timeout=45,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ValueError(error) from None
    return result.stdout


def release_commit(tag, remote):
    ref = f"refs/tags/{tag}"
    local = git("rev-parse", "--verify", ref, error=f"本地缺少标签 {tag}。").strip()
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}",
                 error=f"标签 {tag} 未指向提交。").strip()
    peeled = f"{ref}^{{}}"
    refs = dict(
        line.split(b"\t", 1)[::-1]
        for line in git("ls-remote", "--", remote, ref, peeled,
                        error="无法从配置的远程仓库读取标签。").splitlines()
    )
    if ref.encode() not in refs:
        raise ValueError(f"远程缺少标签 {tag}。")
    remote_object = refs[ref.encode()]
    if remote_object != local or refs.get(peeled.encode(), remote_object) != commit:
        raise ValueError(f"标签 {tag} 的本地与远程对象或目标提交不一致。")
    return commit.decode("ascii")


def descriptor_fields(data, source):
    tokens = [token for token in TOKEN.findall(data.decode("utf-8-sig")) if not token.startswith("#")]
    fields = dict.fromkeys(LIST_FIELDS, ())
    seen = set()
    index = 0

    def scalar(token):
        if token in {'"', "=", "{", "}"}:
            raise ValueError(f"{source} 的 {key} 值无法读取。")
        return token.removeprefix('"').removesuffix('"')

    while index < len(tokens):
        if index + 2 >= len(tokens) or tokens[index + 1] != "=":
            raise ValueError(f"{source} 的描述字段无法读取。")
        key, token = tokens[index], tokens[index + 2]
        index += 3
        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", key):
            raise ValueError(f"{source} 含有无效的描述字段。")
        if key in {"path", "archive"}:
            raise ValueError(f"{source} 含有本机定位字段 {key}。")
        if key in seen and key != "replace_path":
            raise ValueError(f"{source} 重复定义 {key}。")
        seen.add(key)
        if key in LIST_FIELDS:
            if token != "{" or "}" not in tokens[index:]:
                raise ValueError(f"{source} 的 {key} 列表无法读取。")
            end = tokens.index("}", index)
            items = tuple(scalar(item) for item in tokens[index:end])
            fields[key] = tuple(sorted(items)) if key == "tags" else items
            index = end + 1
        elif key == "replace_path":
            fields[key] = tuple(sorted((*fields.get(key, ()), scalar(token))))
        else:
            fields[key] = scalar(token)

    for key in ("version", "remote_file_id", "name", "supported_version"):
        if not fields.get(key, "").strip():
            raise ValueError(f"{source} 缺少 {key}。")
    if not re.fullmatch(r"[1-9][0-9]*", fields["remote_file_id"]):
        raise ValueError(f"{source} 的 remote_file_id 无效。")
    return fields


def committed_files(commit, slug):
    tree = f"{commit}:mods/{slug}"
    entries = {}
    for entry in git("ls-tree", "-r", "-z", tree, error=f"标签缺少模组目录 mods/{slug}。").split(b"\0"):
        if not entry:
            continue
        header, raw_path = entry.split(b"\t", 1)
        mode, _, oid = header.split()
        path = raw_path.decode("utf-8")
        if mode not in {b"100644", b"100755"}:
            raise ValueError(f"标签中的模组路径须为普通文件：{path}")
        entries[path] = oid
    return entries


def committed_hashes(entries):
    batch = b"".join(oid + b"\n" for oid in entries.values())
    blobs = io.BytesIO(git("cat-file", "--batch", input=batch, error="无法读取标签中的文件。"))
    for path in entries:
        header = blobs.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"无法读取标签中的文件：{path}")
        yield path, hashlib.sha256(blobs.read(int(header[2]))).digest()
        blobs.read(1)


def package_files(package, slug):
    if not package.is_dir() or package.is_symlink() or package.is_junction():
        raise ValueError("发布包必须是实体目录。")
    if package.resolve().is_relative_to((ROOT / "mods" / slug).resolve()):
        raise ValueError("请选择独立暂存包或 Steam 下载包。")
    files = {}

    def fail_walk(error):
        raise error

    for directory, children, names in package.walk(on_error=fail_walk):
        for name in children + names:
            path = directory / name
            relative = path.relative_to(package).as_posix()
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"发布包含有链接：{relative}")
            if name in names:
                if not path.is_file():
                    raise ValueError(f"发布包路径须为普通文件：{relative}")
                files[relative] = path
    return files


def check_package(package, slug, entries, expected):
    files = package_files(package, slug)
    missing, extra = sorted(entries.keys() - files.keys()), sorted(files.keys() - entries.keys())
    if missing or extra:
        details = [f"缺少 {path}" for path in missing] + [f"多出 {path}" for path in extra]
        raise ValueError("发布包文件清单不一致\n" + "\n".join(details))

    actual = descriptor_fields(files[DESCRIPTOR].read_bytes(), f"发布包 {DESCRIPTOR}")
    differences = sorted(key for key in expected.keys() | actual.keys() if expected.get(key) != actual.get(key))
    if differences:
        raise ValueError(f"发布包 {DESCRIPTOR} 字段不一致：" + "、".join(differences))

    payload = {path: oid for path, oid in entries.items() if path != DESCRIPTOR}
    mismatches = []
    for path, digest in committed_hashes(payload):
        with files[path].open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").digest() != digest:
                mismatches.append(path)
    if mismatches:
        raise ValueError("发布包 SHA-256 不一致\n" + "\n".join(mismatches))
    print(f"发布包一致：{len(payload)} 个文件的 SHA-256 与 {DESCRIPTOR} 字段均匹配。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("version")
    parser.add_argument("--remote", default="origin", help="配置的 Git 远程名，默认 origin")
    parser.add_argument("--package", type=Path, help="独立的实体暂存包或 Steam 下载包")
    args = parser.parse_args()

    try:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", args.slug):
            raise ValueError("模组标识须以小写字母开头，只能包含小写字母、数字和下划线。")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.version):
            raise ValueError("版本须为三段数字，例如 0.1.2。")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]*", args.remote):
            raise ValueError("请通过 --remote 指定已配置的远程名。")
        remotes = git("remote", error="无法读取 Git 远程配置。").decode("utf-8").splitlines()
        if args.remote not in remotes:
            raise ValueError("指定的 Git 远程名未配置。")

        tag = f"release/{args.slug}/v{args.version}"
        commit = release_commit(tag, args.remote)
        entries = committed_files(commit, args.slug)
        if DESCRIPTOR not in entries:
            raise ValueError(f"标签缺少 mods/{args.slug}/{DESCRIPTOR}。")
        data = git("cat-file", "blob", entries[DESCRIPTOR].decode("ascii"),
                   error=f"无法读取标签中的 {DESCRIPTOR}。")
        expected = descriptor_fields(data, f"标签 {DESCRIPTOR}")
        if expected["version"] != args.version:
            raise ValueError(f"标签 {DESCRIPTOR} 的 version 为 {expected['version']}，应为 {args.version}。")
        if picture := expected.get("picture"):
            if picture not in entries:
                raise ValueError(f"标签中缺少 picture 指向的文件：{picture}")
        print(f"{tag} 在本地和远程均指向 {commit}。")
        print(f"{expected['name']}  {expected['version']}  工坊 ID {expected['remote_file_id']}"
              f"  兼容游戏版本 {expected['supported_version']}")
        if args.package is not None:
            check_package(args.package, args.slug, entries, expected)
    except (OSError, ValueError) as exc:
        print(f"核对失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
