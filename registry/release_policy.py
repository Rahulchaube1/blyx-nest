"""Reviewed withdrawal notices are separate from immutable release records."""
import json


def apply_policy(groups, path):
    policy = json.loads(path.read_bytes())
    if not isinstance(policy, dict) or set(policy) - groups.keys():
        raise ValueError("Release policy names an unknown project")
    for slug, notice in policy.items():
        if not isinstance(notice, dict) or not set(notice) <= {"deprecated", "yanked"}:
            raise ValueError(f"{slug}: unknown notice field")
        versions = {row["version"]: row for row in groups[slug]}
        yanked = notice.get("yanked", {})
        if not isinstance(yanked, dict) or set(yanked) - versions.keys():
            raise ValueError(f"{slug}: unknown withdrawn version")
        for reason in [*yanked.values(), *([notice["deprecated"]] if "deprecated" in notice else [])]:
            if not isinstance(reason, str) or not reason.strip() or len(reason) > 500 or any(ord(c) < 32 for c in reason):
                raise ValueError(f"{slug}: supply a short, single-line public reason")
        for version, reason in yanked.items():
            versions[version]["yanked"] = reason
        if "deprecated" in notice:
            for row in versions.values():
                row["deprecated"] = notice["deprecated"]
