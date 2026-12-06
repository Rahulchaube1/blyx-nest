"""Prepare an immutable package and open an authenticated Blyx Nest submission."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request

# The installed driver and its validators ship together in the official archive.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from submit import prepare

UPSTREAM = "Rahulchaube1/blyx-nest"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def token():
    value = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if value:
        return value
    if shutil.which("gh"):
        res = subprocess.run(["gh", "auth", "token", "--hostname", "github.com"], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    raise ValueError("Sign in with gh auth login for github.com, or supply a GitHub publishing credential privately.")


class Github:
    def __init__(self, credential):
        self.credential = credential
        self.opener = urllib.request.build_opener(NoRedirect)

    def call(self, method, path, data=None, optional=False):
        req = urllib.request.Request("https://api.github.com/" + path, method=method,
            data=None if data is None else json.dumps(data).encode(),
            headers={"Authorization": "Bearer " + self.credential, "User-Agent": "blyx-nest",
                     "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=30) as res:
                return json.load(res)
        except urllib.error.HTTPError as err:
            if optional and err.code == 404:
                return None
            raise ValueError(f"GitHub returned HTTP {err.code} for {method} {path.split('?')[0]}") from None


def submit_pr(api, record, files):
    login = api.call("GET", "user")["login"]
    source = record["repository"].removeprefix("https://github.com/")
    source_repo = api.call("GET", "repos/" + source)
    if source_repo.get("private") or not source_repo.get("permissions", {}).get("push"):
        raise ValueError("Sign in with a maintainer account for the public source repository.")
    upstream = api.call("GET", "repos/" + UPSTREAM)
    slug, version = record["slug"], record["version"]
    base = upstream["default_branch"]
    branch = f"nest/{slug}-{version}-{record['sha256'][:12]}"
    if login.casefold() == upstream["owner"]["login"].casefold():
        fork = upstream
    else:
        forkpath = "repos/" + login + "/" + upstream["name"]
        fork = api.call("GET", forkpath, optional=True)
        if fork is None:
            api.call("POST", "repos/" + UPSTREAM + "/forks", {})
            for attempt in range(12):
                fork = api.call("GET", forkpath, optional=True)
                if fork and fork.get("parent"): break
                time.sleep(2)
        if not fork or fork.get("parent", {}).get("id") != upstream["id"]:
            raise ValueError("A writable fork of the official Nest registry is required.")
    origin = "repos/" + UPSTREAM
    project = "repos/" + fork["full_name"]
    pulls = origin + "/pulls?" + urllib.parse.urlencode({"state": "open", "head": login+":"+branch, "base": base})
    existing = api.call("GET", pulls)
    if existing: return existing[0]["html_url"]
    existing_release = api.call("GET", origin + "/contents/" + files[0][0]+"?ref="+urllib.parse.quote(base, safe=""), optional=True)
    if existing_release:
        raise ValueError(f"{slug}@{version} already exists. Publish a new version for changed files.")
    branchref = api.call("GET", project + "/git/ref/heads/" + branch, optional=True)
    if branchref:
        # A retry may find our branch; do not open a PR if anything else was added.
        comparison = api.call("GET", origin + "/compare/" + urllib.parse.quote(base, safe="") + "..." + login + ":" + branch)
        changed = comparison.get("files", [])
        import hashlib
        expected = {p: hashlib.sha1(b"blob " + str(len(body)).encode() + b"\x00" + body).hexdigest() for p, body in files}
        if len(changed) != len(expected) or any(f.get("status") != "added" or expected.get(f["filename"]) != f.get("sha") for f in changed):
            raise ValueError("The existing publishing branch differs from this submission.")
    else:
        head = api.call("GET", origin + "/git/ref/heads/" + base)["object"]["sha"]
        root = api.call("GET", origin + "/git/commits/" + head)["tree"]["sha"]
        entries = []
        for path, body in files:
            blob = api.call("POST", project + "/git/blobs", {"encoding": "base64", "content": base64.b64encode(body).decode()})
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        tree = api.call("POST", project + "/git/trees", {"base_tree": root, "tree": entries})["sha"]
        commit = api.call("POST", project + "/git/commits", {"message": f"Submit {slug} {version}", "tree": tree, "parents": [head]})["sha"]
        api.call("POST", project + "/git/refs", {"ref": "refs/heads/"+branch, "sha": commit})
    pr = api.call("POST", origin + "/pulls", {"title": f"Publish {slug} {version}", "head": login+":"+branch, "base": base,
        "body": f"Source: {record['repository']}/commit/{record['commit']}\n\nArchive SHA-256: `{record['sha256']}`\n\nSubmitted for source and publisher review."})
    return pr["html_url"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--dry-run", action="store_true", help="Build and validate the exact submission offline")
    parser.add_argument("--ref", default="HEAD")
    args = parser.parse_args(argv)
    source = args.source.resolve()
    manifest_bytes = subprocess.check_output(["git","-C",str(source),"show",args.ref+":Blyx.toml"])
    doc = tomllib.loads(manifest_bytes.decode())
    pkg, nest = doc["package"], doc.get("nest", {})
    slug = pkg["name"].removeprefix("blyx-")
    args.repository = nest.get("repository", pkg.get("repository", ""))
    args.module = nest.get("module", slug)
    args.title = nest.get("title", pkg["name"])
    args.kind = nest.get("kind", "library")
    args.description = pkg.get("description", "")
    args.license = pkg.get("license", "")
    paths = []
    for field, default in [("example","examples/main.blyx"), ("expected","examples/expected.txt")]:
        raw = nest.get(field, default)
        if not isinstance(raw, str) or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_./-]*", raw) or any(p in {"",".",".."} for p in raw.split("/")):
            raise ValueError("Use a repository-relative path for " + field)
        paths.append((field, subprocess.check_output(["git","-C",str(source),"show",args.ref+":"+raw])))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for field, body in paths:
            target = root / field
            target.write_bytes(body)
            setattr(args, field, target)
        args.source = source
        preview = args.dry_run
        args.dry_run = False
        prepare(args, output_root=root)
        meta = root/"entries"/slug/(pkg["version"]+".json")
        archive = root/"archives"/slug/(pkg["version"]+".zip")
        record = json.loads(meta.read_bytes())
        print(f"{slug}@{record['version']}  {record['size']} bytes  SHA-256 {record['sha256']}", flush=True)
        if not preview:
            files = [(f.relative_to(root).as_posix(),f.read_bytes()) for f in (meta, archive)]
            print(submit_pr(Github(token()),record,files))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit("nest publish: "+str(error))
