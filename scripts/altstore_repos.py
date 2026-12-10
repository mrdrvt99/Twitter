import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OWNER = "mrdrvt99"
REPO = "Twitter"
BRANCH = "v7"
RAW_BASE = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
API_URL = f"https://api.github.com/repos/{OWNER}/{REPO}/releases"
ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "apps.json"

VARIANTS = [
    {
        "deploy": "sideloaded",
        "deploy_label": "Sideloaded",
        "branding": "X",
        "branding_label": "X",
        "bundle_suffix": "sideloaded.x",
        "extension": "ipa",
    },
    {
        "deploy": "sideloaded",
        "deploy_label": "Sideloaded",
        "branding": "Twitter",
        "branding_label": "Twitter",
        "bundle_suffix": "sideloaded.twitter",
        "extension": "ipa",
    },
    {
        "deploy": "trollstore",
        "deploy_label": "TrollStore",
        "branding": "X",
        "branding_label": "X",
        "bundle_suffix": "trollstore.x",
        "extension": "tipa",
    },
    {
        "deploy": "trollstore",
        "deploy_label": "TrollStore",
        "branding": "Twitter",
        "branding_label": "Twitter",
        "bundle_suffix": "trollstore.twitter",
        "extension": "tipa",
    },
]

ASSET_RE = re.compile(
    r"_(?P<tweak_version>\d+(?:\.\d+)*)_"
    r"(?P<app_version>\d+(?:\.\d+)*)"
    r"\.(?P<extension>ipa|tipa)$",
    re.IGNORECASE,
)


def parse_date(value):
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def fetch_releases():
    releases = []
    page = 1
    while True:
        request = urllib.request.Request(
            f"{API_URL}?per_page=100&page={page}",
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "AltStore-Source-Generator",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if GITHUB_TOKEN:
            request.add_header("Authorization", f"Bearer {GITHUB_TOKEN}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                batch = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"GitHub API returned HTTP {error.code}: {detail}") from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"GitHub API connection failed: {error.reason}") from error
        except json.JSONDecodeError as error:
            raise RuntimeError("GitHub API returned invalid JSON") from error
        if not isinstance(batch, list):
            raise RuntimeError("Unexpected GitHub releases API response")
        releases.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return releases


def collect_versions(variant, releases):
    found = []
    expected_prefix = f"https://github.com/{OWNER}/{REPO}/releases/download/"
    expected_marker = f"-{variant['branding'].lower()}-{variant['deploy']}_"

    for release in releases:
        if release.get("draft"):
            continue
        for asset in release.get("assets", []):
            filename = asset.get("name", "")
            lower_name = filename.lower()
            if "-dup" in lower_name:
                continue
            if not lower_name.endswith(f".{variant['extension']}"):
                continue
            if expected_marker not in lower_name:
                continue
            match = ASSET_RE.search(filename)
            if not match or match.group("extension").lower() != variant["extension"]:
                continue

            download_url = asset.get("browser_download_url", "")
            size = asset.get("size")
            date_value = (
                asset.get("updated_at")
                or release.get("published_at")
                or release.get("created_at")
            )
            if not download_url.startswith(expected_prefix):
                continue
            if not isinstance(size, int) or size <= 0 or not date_value:
                continue

            tweak_version = match.group("tweak_version")
            app_version = match.group("app_version")
            found.append({
                "version": f"{tweak_version}-{variant['branding']}-{app_version}",
                "date": date_value,
                "localizedDescription": (
                    f"NeoFreeBird {tweak_version} "
                    f"({variant['deploy_label']}, {variant['branding_label']} {app_version})"
                ),
                "downloadURL": download_url,
                "size": size,
                "minOSVersion": "15.0",
                "_identity": (tweak_version, app_version, match.group("extension").lower()),
            })

    found.sort(key=lambda item: parse_date(item["date"]), reverse=True)
    unique = []
    seen = set()
    for item in found:
        identity = item.pop("_identity")
        if identity in seen:
            continue
        seen.add(identity)
        unique.append(item)
    return unique


def build_source(releases):
    apps = []
    for variant in VARIANTS:
        versions = collect_versions(variant, releases)
        if not versions:
            if variant["branding"] == "X":
                raise RuntimeError(
                    f"No matching X {variant['deploy_label']} assets found; apps.json was not changed"
                )
            print(f"[{variant['branding_label']} / {variant['deploy_label']}] no assets found; skipping")
            continue
        latest = versions[0]
        app_name = f"NeoFreeBird {variant['branding_label']} ({variant['deploy_label']})"
        apps.append({
            "name": app_name,
            "bundleIdentifier": f"com.atebits.Tweetie2.{variant['bundle_suffix']}",
            "developerName": "NeoFreeBird",
            "subtitle": f"NeoFreeBird {variant['branding_label']} for {variant['deploy_label']}",
            "localizedDescription": (
                f"NeoFreeBird {variant['branding_label']} build for {variant['deploy_label']}."
            ),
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
                "entitlements": [
                    "aps-environment",
                    "com.apple.developer.associated-domains",
                    "com.apple.security.application-groups",
                    "keychain-access-groups",
                    "com.apple.developer.siri",
                    "com.apple.developer.usernotifications.time-sensitive",
                    "com.apple.developer.usernotifications.communication",
                    "get-task-allow",
                ],
                "privacy": {},
            },
            "versions": versions,
        })
        print(
            f"[{variant['branding_label']} / {variant['deploy_label']}] "
            f"{len(versions)} version(s); latest {latest['version']}"
        )

    source = {
        "name": "NeoFreeBird",
        "identifier": "com.mrdrvt99.twitter",
        "apiVersion": "v2",
        "subtitle": "Twitter / X with NeoFreeBird",
        "description": "AltStore/SideStore/Feather source for NeoFreeBird X and Twitter builds.",
        "iconURL": f"{RAW_BASE}/assets/Twitter.png",
        "website": f"https://github.com/{OWNER}/{REPO}",
        "sourceURL": f"{RAW_BASE}/apps.json",
        "apps": apps,
        "news": [],
    }
    content = json.dumps(source, indent=2, ensure_ascii=False) + "\n"
    json.loads(content)
    atomic_write(OUTPUT, content)


def main():
    releases = fetch_releases()
    if not releases:
        raise RuntimeError("No published GitHub releases were found")
    build_source(releases)
    print("Twitter AltStore source generated successfully")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as error:
        raise SystemExit(f"ERROR: {error}")
