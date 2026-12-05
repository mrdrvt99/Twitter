import json
import os
import re
import urllib.request
from pathlib import Path

OWNER = "mrdrvt99"
REPO = "Twitter"
RAW_BASE = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/v7"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

TWEAKS = [
    {"key": "sideloaded", "label": "Sideloaded", "dev": "NeoFreeBird", "bundle_suffix": "sideloaded"},
    {"key": "trollstore", "label": "TrollStore", "dev": "NeoFreeBird", "bundle_suffix": "trollstore"},
]

COMMON_ENTITLEMENTS = [
    "aps-environment",
    "com.apple.developer.associated-domains",
    "com.apple.security.application-groups",
    "keychain-access-groups",
    "com.apple.developer.siri",
    "com.apple.developer.usernotifications.time-sensitive",
    "com.apple.developer.usernotifications.communication",
    "get-task-allow",
]


def fetch_releases():
    releases = []
    page = 1
    while True:
        url = f"https://api.github.com/repos/{OWNER}/{REPO}/releases?per_page=100&page={page}"
        req = urllib.request.Request(url)
        req.add_header("Accept", "application/vnd.github+json")
        if GITHUB_TOKEN:
            req.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
        with urllib.request.urlopen(req) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
        releases.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return releases


def extract_version(filename: str, tag_name: str) -> str:
    m = re.search(r"_(\d+\.\d+(?:\.\d+)*)_", filename)
    if m:
        return m.group(1)
    m = re.search(r"v?(\d+\.\d+(?:\.\d+)*)", tag_name)
    return m.group(1) if m else "1.0.0"


def build_source(releases):
    apps = []

    for tweak in TWEAKS:
        versions = []
        for rel in releases:
            if rel.get("draft"):
                continue
            tag = rel.get("tag_name", "")
            for asset in rel.get("assets", []):
                name = asset.get("name", "")
                if not (name.endswith(".ipa") or name.endswith(".tipa")):
                    continue
                if tweak["key"] not in name.lower():
                    continue

                ver = extract_version(name, tag)
                date_str = asset.get("updated_at") or rel.get("published_at")
                versions.append({
                    "version": ver,
                    "date": date_str,
                    "localizedDescription": f"NeoFreeBird {ver} ({tweak['label']})",
                    "downloadURL": asset["browser_download_url"],
                    "size": asset["size"],
                    "minOSVersion": "15.0",
                })

        seen = set()
        unique = []
        for v in sorted(versions, key=lambda x: x["date"], reverse=True):
            if v["version"] not in seen:
                seen.add(v["version"])
                unique.append(v)

        if not unique:
            continue

        latest = unique[0]
        apps.append({
            "name": f"NeoFreeBird ({tweak['label']})",
            "bundleIdentifier": f"com.atebits.Tweetie2.{tweak['bundle_suffix']}",
            "developerName": tweak["dev"],
            "subtitle": f"NeoFreeBird + {tweak['label']}",
            "localizedDescription": f"NeoFreeBird pre-patched for {tweak['label']}.",
            "category": "social",
            "version": latest["version"],
            "versionDate": latest["date"],
            "versionDescription": latest["localizedDescription"],
            "downloadURL": latest["downloadURL"],
            "size": latest["size"],
            "iconURL": f"{RAW_BASE}/assets/Twitter.png",
            "tintColor": "1DA1F2",
            "screenshotURLs": [],
            "appPermissions": {
                "entitlements": COMMON_ENTITLEMENTS,
                "privacy": {},
            },
            "versions": unique,
        })

    if not apps:
        raise SystemExit("No matching releases found, apps.json left unchanged")

    source = {
        "name": "NeoFreeBird",
        "identifier": "com.mrdrvt99.twitter",
        "apiVersion": "v2",
        "subtitle": "Twitter / X with NeoFreeBird",
        "description": "AltStore/SideStore/Feather source for NeoFreeBird (sideloaded + TrollStore).",
        "iconURL": f"{RAW_BASE}/assets/Twitter.png",
        "website": f"https://github.com/{OWNER}/{REPO}",
        "sourceURL": f"{RAW_BASE}/apps.json",
        "apps": apps,
        "news": [],
    }
    Path("apps.json").write_text(json.dumps(source, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build_source(fetch_releases())
