"""Validate the identity on a package PR against its canonical upstream project."""
import base64
import json
import re
import urllib.error
import urllib.request

from source_repositories import canonical_repository


def authorised(record, login, fetch):
    owner, name = canonical_repository(record["repository"]).split("github.com/")[1].split("/")
    if owner.casefold() == login.casefold():
        return True
    # Fetch from the canonical default branch. An arbitrary PR commit or fork
    # cannot grant itself permission to publish someone else's project.
    path = f"repos/{owner}/{name}/contents/.github/blyx-publishers.json"
    data = fetch(path)
    if data is None:
        return False
    if data.get("type") != "file" or data.get("size", 16385) > 16384 or data.get("encoding") != "base64":
        raise ValueError("Invalid upstream publisher list")
    doc = json.loads(base64.b64decode(data["content"]))
    names = doc.get("github") if isinstance(doc, dict) else None
    if not isinstance(names, list) or any(not isinstance(s,str) or not re.fullmatch(r"[A-Za-z0-9-]{1,39}",s) for s in names):
        raise ValueError("Invalid upstream GitHub logins")
    return login.casefold() in {s.casefold() for s in names}


def public_file(path):
    req = urllib.request.Request("https://api.github.com/" + path, headers={"User-Agent": "blyx-nest-source-review"})
    try:
        with urllib.request.urlopen(req, timeout=30) as result:
            return json.load(result)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
