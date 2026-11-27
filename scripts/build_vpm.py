#!/usr/bin/env python3
"""Build a VRChat Package Manager (VPM) package, zip archive, and repo listing from CoplayDev/unity-mcp."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import shutil
import stat
import subprocess
import sys
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any


def run_git(args: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        check=check,
    )


def _handle_remove_readonly(func: Any, path: str, _exc: Any) -> None:
    os.chmod(path, stat.S_IWRITE)
    func(path)


def rmtree_force(path: Path) -> None:
    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_handle_remove_readonly)
    else:
        shutil.rmtree(path, onerror=_handle_remove_readonly)


def fetch_upstream_source(repo_url: str, subdir: str, ref: str, cache_dir: Path) -> Path:
    """Clone or update the upstream repository into cache_dir and return the subdir path."""
    cache_dir.parent.mkdir(parents=True, exist_ok=True)

    if cache_dir.exists():
        rmtree_force(cache_dir)

    cloned = False
    try:
        run_git(
            [
                "-c",
                "core.longpaths=true",
                "clone",
                "--depth",
                "1",
                "--filter=blob:none",
                "--sparse",
                "--branch",
                ref,
                repo_url,
                str(cache_dir),
            ]
        )
        run_git(["sparse-checkout", "set", subdir], cwd=cache_dir)
        cloned = True
    except subprocess.CalledProcessError:
        rmtree_force(cache_dir)

    if not cloned:
        try:
            run_git(["-c", "core.longpaths=true", "clone", "--depth", "1", "--branch", ref, repo_url, str(cache_dir)])
            cloned = True
        except subprocess.CalledProcessError:
            rmtree_force(cache_dir)
            # Fallback if ref is a commit SHA or non-branch ref
            run_git(["-c", "core.longpaths=true", "clone", repo_url, str(cache_dir)])
            run_git(["checkout", ref], cwd=cache_dir)

    source_path = cache_dir / subdir
    if not source_path.is_dir():
        raise FileNotFoundError(f"Expected upstream directory not found: {source_path}")
    return source_path


def copy_clean_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git", ".DS_Store"))


def create_vpm_zip(package_dir: Path, zip_path: Path) -> str:
    """Create a VPM-compliant zip with package.json at archive root and POSIX '/' paths."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()

    files = sorted(
        p for p in package_dir.rglob("*") if p.is_file() and ".git" not in p.parts
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            rel = file_path.relative_to(package_dir).as_posix()
            zi = zipfile.ZipInfo(filename=rel, date_time=(2020, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, file_path.read_bytes())

    sha256 = hashlib.sha256()
    with zip_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha256.update(chunk)
    return sha256.hexdigest().lower()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def compute_zip_url(
    zip_filename: str,
    version: str,
    repo_url: str,
    zip_base_url: str | None,
    github_release_repo: str | None,
) -> str:
    if github_release_repo:
        gh_repo = github_release_repo.strip("/")
        return f"https://github.com/{gh_repo}/releases/download/v{version}/{zip_filename}"
    if zip_base_url:
        return f"{zip_base_url.rstrip('/')}/{zip_filename}"
    if repo_url.startswith(("http://", "https://")) and "<username>" not in repo_url:
        base = repo_url.rsplit("/", 1)[0]
        return f"{base}/packages/{zip_filename}"
    return f"./{zip_filename}"


def render_index_html(
    repo_name: str,
    repo_id: str,
    repo_author: str,
    repo_url: str,
    packages: dict[str, Any],
) -> str:
    vcc_link = "vcc://vpm/addRepo?url=" + urllib.parse.quote(repo_url, safe="")
    escaped_repo_name = html.escape(repo_name)
    escaped_repo_id = html.escape(repo_id)
    escaped_repo_author = html.escape(repo_author)
    escaped_repo_url = html.escape(repo_url)
    escaped_vcc_link = html.escape(vcc_link)

    package_cards: list[str] = []
    for pkg_name, pkg_entry in sorted(packages.items()):
        versions = pkg_entry.get("versions", {})
        sorted_versions = sorted(versions.keys(), reverse=True)
        latest = versions[sorted_versions[0]] if sorted_versions else {}
        display_name = html.escape(str(latest.get("displayName") or pkg_name))
        description = html.escape(str(latest.get("description") or ""))
        unity_ver = html.escape(str(latest.get("unity") or "2022.3"))

        version_rows: list[str] = []
        for ver in sorted_versions:
            vmeta = versions[ver]
            ver_esc = html.escape(ver)
            zip_url = html.escape(str(vmeta.get("url") or "#"))
            sha = html.escape(str(vmeta.get("zipSHA256") or ""))
            version_rows.append(
                f"""
                <tr>
                  <td><code>{ver_esc}</code></td>
                  <td><a class="dl-link" href="{zip_url}">Download .zip</a></td>
                  <td><code class="sha" title="{sha}">{sha[:16]}...</code></td>
                </tr>"""
            )

        package_cards.append(
            f"""
            <section class="card">
              <div class="pkg-head">
                <div>
                  <h2>{display_name}</h2>
                  <p class="pkg-id"><code>{html.escape(pkg_name)}</code> · Unity {unity_ver}+</p>
                </div>
              </div>
              <p class="desc">{description}</p>
              <table>
                <thead>
                  <tr><th>Version</th><th>Archive</th><th>SHA-256</th></tr>
                </thead>
                <tbody>
                  {''.join(version_rows)}
                </tbody>
              </table>
            </section>"""
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escaped_repo_name}</title>
  <style>
    :root {{
      color-scheme: dark;
      --bg: #0d1117;
      --surface: #161b22;
      --border: #30363d;
      --text: #e6edf3;
      --muted: #8b949e;
      --accent: #58a6ff;
      --btn: #238636;
      --btn-hover: #2ea043;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 2rem 1rem;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    main {{ max-width: 860px; margin: 0 auto; }}
    .hero, .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.5rem;
      margin-bottom: 1.25rem;
    }}
    h1 {{ margin: 0 0 0.25rem; font-size: 1.75rem; }}
    h2 {{ margin: 0 0 0.25rem; font-size: 1.25rem; }}
    .meta, .pkg-id {{ color: var(--muted); margin: 0 0 1rem; font-size: 0.9rem; }}
    .desc {{ white-space: pre-line; color: #c9d1d9; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; margin-top: 1rem; }}
    .btn {{
      display: inline-block;
      background: var(--btn);
      color: #fff;
      text-decoration: none;
      font-weight: 600;
      padding: 0.65rem 1.1rem;
      border-radius: 8px;
      border: none;
      cursor: pointer;
    }}
    .btn:hover {{ background: var(--btn-hover); }}
    .url-box {{
      display: flex;
      gap: 0.5rem;
      flex: 1 1 320px;
      align-items: center;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.45rem 0.75rem;
    }}
    .url-box input {{
      width: 100%;
      background: transparent;
      border: none;
      color: var(--text);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.85rem;
      outline: none;
    }}
    .copy-btn {{
      background: #21262d;
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 0.3rem 0.65rem;
      cursor: pointer;
    }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; font-size: 0.9rem; }}
    th, td {{ text-align: left; padding: 0.5rem 0.4rem; border-bottom: 1px solid var(--border); }}
    th {{ color: var(--muted); font-weight: 600; }}
    a.dl-link {{ color: var(--accent); text-decoration: none; }}
    a.dl-link:hover {{ text-decoration: underline; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
  </style>
</head>
<body>
  <main>
    <header class="hero">
      <h1>{escaped_repo_name}</h1>
      <p class="meta">ID: <code>{escaped_repo_id}</code> · Author: {escaped_repo_author}</p>
      <div class="actions">
        <a class="btn" href="{escaped_vcc_link}">Add to VCC / ALCOM</a>
        <div class="url-box">
          <input id="repoUrl" type="text" readonly value="{escaped_repo_url}" aria-label="VPM Repository URL">
          <button class="copy-btn" type="button" onclick="copyRepoUrl()">Copy URL</button>
        </div>
      </div>
    </header>
    {''.join(package_cards)}
  </main>
  <script>
    function copyRepoUrl() {{
      const input = document.getElementById('repoUrl');
      input.select();
      navigator.clipboard.writeText(input.value);
    }}
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build VPM module and repository listing for MCP for Unity.")
    parser.add_argument("--config", default="vpm-config.json", help="Path to vpm-config.json")
    parser.add_argument("--ref", default=None, help="Override upstream git ref/branch/tag")
    parser.add_argument("--source-dir", default=None, help="Existing local MCPForUnity directory (skips git clone)")
    parser.add_argument("--repo-url", default=None, help="Public URL to index.json")
    parser.add_argument("--zip-base-url", default=None, help="Base URL where .zip archives are hosted")
    parser.add_argument("--github-release-repo", default=None, help="GitHub owner/repo for release download URLs")
    parser.add_argument("--existing-index", default=None, help="Path to existing index.json to merge versions from")
    parser.add_argument("--out-dir", default=".", help="Output root directory")
    parser.add_argument("--github-output", default=None, help="Path to write GitHub Actions outputs")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (out_dir / config_path).resolve() if (out_dir / config_path).exists() else config_path.resolve()
    config = load_json(config_path)

    upstream_repo = config["upstreamRepo"]
    upstream_subdir = config.get("upstreamSubdir", "MCPForUnity")
    upstream_ref = args.ref or config.get("upstreamRef", "main")
    repo_id = config["repoId"]
    repo_name = config["repoName"]
    repo_author = config["repoAuthor"]
    repo_url = args.repo_url or config["repoUrl"]
    default_vpm_deps = config.get("vpmDependencies", {})

    if args.source_dir:
        src_dir = Path(args.source_dir).resolve()
        if not src_dir.is_dir():
            raise FileNotFoundError(f"--source-dir does not exist: {src_dir}")
    else:
        src_dir = fetch_upstream_source(
            repo_url=upstream_repo,
            subdir=upstream_subdir,
            ref=upstream_ref,
            cache_dir=out_dir / ".cache" / "unity-mcp",
        )

    raw_manifest = load_json(src_dir / "package.json")
    package_name = raw_manifest["name"]
    version = raw_manifest["version"]

    package_dir = out_dir / "packages" / package_name
    copy_clean_tree(src_dir, package_dir)

    manifest = load_json(package_dir / "package.json")
    if "vpmDependencies" not in manifest or not isinstance(manifest["vpmDependencies"], dict):
        manifest["vpmDependencies"] = dict(default_vpm_deps)
    if "hideInEditor" not in manifest:
        manifest["hideInEditor"] = False
    write_json(package_dir / "package.json", manifest)

    zip_filename = f"{package_name}-{version}.zip"
    zip_path = out_dir / "dist" / zip_filename
    zip_sha256 = create_vpm_zip(package_dir, zip_path)

    packages: dict[str, Any] = {}
    if args.existing_index:
        existing_path = Path(args.existing_index)
        if existing_path.is_file():
            try:
                existing_data = load_json(existing_path)
                if isinstance(existing_data.get("packages"), dict):
                    packages = existing_data["packages"]
            except (json.JSONDecodeError, OSError):
                pass

    pkg_entry = packages.setdefault(package_name, {"versions": {}})
    versions = pkg_entry.setdefault("versions", {})

    version_manifest = dict(manifest)
    version_manifest["url"] = compute_zip_url(
        zip_filename=zip_filename,
        version=version,
        repo_url=repo_url,
        zip_base_url=args.zip_base_url,
        github_release_repo=args.github_release_repo,
    )
    version_manifest["zipSHA256"] = zip_sha256
    versions[version] = version_manifest

    index_data = {
        "name": repo_name,
        "id": repo_id,
        "author": repo_author,
        "url": repo_url,
        "packages": packages,
    }
    index_json_path = out_dir / "site" / "index.json"
    write_json(index_json_path, index_data)

    index_html_path = out_dir / "site" / "index.html"
    index_html_path.write_text(
        render_index_html(
            repo_name=repo_name,
            repo_id=repo_id,
            repo_author=repo_author,
            repo_url=repo_url,
            packages=packages,
        ),
        encoding="utf-8",
        newline="\n",
    )

    gh_out = args.github_output or os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with Path(gh_out).open("a", encoding="utf-8") as f:
            f.write(f"package_name={package_name}\n")
            f.write(f"version={version}\n")
            f.write(f"tag=v{version}\n")
            f.write(f"zip_filename={zip_filename}\n")
            f.write(f"zip_path={zip_path}\n")
            f.write(f"zip_sha256={zip_sha256}\n")

    print(f"package_dir : {package_dir}")
    print(f"version     : {version}")
    print(f"zip_path    : {zip_path}")
    print(f"zip_sha256  : {zip_sha256}")
    print(f"index_json  : {index_json_path}")
    print(f"index_html  : {index_html_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
