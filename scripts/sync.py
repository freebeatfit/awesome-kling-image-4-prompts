#!/usr/bin/env python3
import io
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
FX = "https://api.fxtwitter.com/status/"
MAX_PREVIEW_SIDE = 1024
PREVIEW_QUALITY = 82
MAX_DOWNLOAD_BYTES = 25_000_000
ID_PATTERN = re.compile(r"^[a-z0-9-]{1,64}$")
POST_PATH = re.compile(r"/([A-Za-z0-9_]{1,15})/status/([0-9]+)(?:/.*)?")
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
PROMPT_HEADER = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?(?:prompt(?:[ \t]+(?:below|here))?|提示[词詞]|プロンプト)"
    r"[ \t]*(?:\*\*)?(?:[👇⬇↓️：:]+[ \t]*(?:\*\*)?[ \t]*|$)"
)
PROMPT_START = re.compile(r"(?im)^(?:create|generate|use (?:the|this|@)|transform|change|replace|make a)\s+")
REFS = re.compile(
    r"(?i)@\s*(?:image|element|图|画像)|[<\[]+(?:image|element)[ _]*\d"
    r"|\b(?:reference|uploaded|provided) images?\b|\bwithout changing any original\b"
)
WEB_LINK = re.compile(r"(?i)(?:https?://\S+|(?<![A-Za-z0-9_])www\.[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")

CATEGORIES = {
    "posters-typography": ("poster/typography", "posters-typography", "poster", "typography"),
    "photo-edit": ("photo edit", "photo-edit", "image-edit", "editing"),
    "portraits": ("portrait", "portraits", "fashion"),
    "product": ("product", "commercial", "advertising"),
    "storyboards-series": ("storyboard/series", "storyboards-series", "storyboard", "series"),
    "ecommerce-web": ("ecommerce/web", "ecommerce-web", "ecommerce", "web", "slides"),
    "lifestyle-documentary": ("lifestyle/documentary", "lifestyle-documentary", "lifestyle", "documentary"),
    "food": ("food", "food-drink", "drink"),
    "landscapes-nature": ("landscape", "wildlife/nature", "landscapes-nature", "wildlife", "nature"),
    "architecture-interior": ("architecture/interior", "architecture-interior", "architecture", "interior"),
    "illustration-3d": ("anime/illustration", "3d/character", "illustration-3d", "anime", "illustration", "3d"),
    "more": (),
}
CATEGORY_BY_SOURCE = {source: category for category, keys in CATEGORIES.items() for source in keys}
LANGUAGES = {"zh": "zh-CN", "zh-cn": "zh-CN"}
MODES = {
    "text-to-image": "text-to-image",
    "t2i": "text-to-image",
    "image-edit": "image-edit",
    "i2i": "image-edit",
    "edit": "image-edit",
}
RATIOS = {
    (21, 9): "21:9",
    (16, 9): "16:9",
    (3, 2): "3:2",
    (4, 3): "4:3",
    (5, 4): "5:4",
    (1, 1): "1:1",
    (3, 4): "3:4",
    (2, 3): "2:3",
    (9, 16): "9:16",
}

SOURCES = ()


@dataclass(frozen=True)
class Candidate:
    post_url: str
    creator: str
    title: str
    category: str
    prompt: str = ""
    mode: str = ""
    language: str = ""
    from_post_text: bool = False
    media_hint: str = ""


def request_bytes(url, limit=MAX_DOWNLOAD_BYTES):
    request = Request(url, headers={"User-Agent": "awesome-kling-image-4-prompts/1.0"})
    with urlopen(request, timeout=25) as response:
        return response.read(limit)


def read_json(url):
    return json.loads(request_bytes(url))


def post_address(url):
    parts = urlsplit(url)
    match = POST_PATH.fullmatch(parts.path)
    if parts.scheme == "https" and parts.hostname in {"x.com", "twitter.com", "www.x.com", "www.twitter.com"} and match:
        return match.groups()
    return None


def media_path(url):
    return urlsplit(url).path.rsplit(".", 1)[0]


def full_prompt(text):
    return text.strip() if isinstance(text, str) and len(text.strip()) >= 20 else ""


def prompt_has_web_link(text):
    return bool(isinstance(text, str) and WEB_LINK.search(text))


def prompt_from_caption(text):
    marker = PROMPT_HEADER.search(text)
    start = PROMPT_START.search(text)
    if not marker and not start:
        return ""
    offset = marker.end() if marker else start.start()
    cleaned = re.sub(r"(?:\s+https://t\.co/\S+)+\s*$", "", text[offset:]).strip()
    return cleaned if len(cleaned) >= 80 else ""


def discover(sources):
    candidates = []
    loaded = 0
    for url, read in sources:
        try:
            rows = read_json(url)
            if not isinstance(rows, list):
                raise ValueError("expected a JSON list")
            found = list(read(rows))
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Source skipped {url}: {error}", flush=True)
            continue
        loaded += 1
        candidates.extend(found)
        print(f"Source loaded {url}: {len(rows)} rows, {len(found)} candidates", flush=True)
    return loaded, candidates


def group_posts(candidates):
    posts = defaultdict(list)
    invalid = 0
    for candidate in candidates:
        address = post_address(candidate.post_url)
        creator = candidate.creator.removeprefix("@")
        if not address or address[0].lower() != creator.lower():
            invalid += 1
            continue
        posts[address[1]].append(candidate)
    return posts, invalid


def verify_post(post_id):
    try:
        result = read_json(FX + post_id)
    except HTTPError as error:
        if error.code in {404, 410}:
            return {"status": "missing post"}
        raise
    if result.get("code") in {404, 410}:
        return {"status": "missing post"}
    tweet = result["tweet"]
    if str(tweet["id"]) != post_id:
        raise ValueError(f"FxTwitter returned a different post for {post_id}")
    photos = []
    for photo in (tweet.get("media") or {}).get("photos", []):
        url = urlsplit(photo.get("url") or "")
        if (url.scheme, url.hostname) != ("https", "pbs.twimg.com"):
            continue
        photos.append({
            "url": photo["url"],
            "width": photo.get("width"),
            "height": photo.get("height"),
        })
    return {
        "status": "found",
        "creator": tweet["author"]["screen_name"],
        "photos": photos,
        "language": tweet.get("lang") or "und",
        "prompt": prompt_from_caption(tweet["text"]),
        "likes": tweet.get("likes") or 0,
    }


def resize_jpeg(raw_bytes):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        if raw_bytes.startswith(b"\xff\xd8") and raw_bytes.endswith(b"\xff\xd9"):
            return raw_bytes
        return None
    img = Image.open(io.BytesIO(raw_bytes))
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        bg.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    width, height = img.size
    long_side = max(width, height)
    if long_side > MAX_PREVIEW_SIDE:
        scale = MAX_PREVIEW_SIDE / long_side
        img = img.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=PREVIEW_QUALITY, optimize=True)
    return buf.getvalue()


def download_preview(image_url):
    parts = urlsplit(image_url)
    urls = [image_url]
    if parts.hostname == "pbs.twimg.com":
        path = media_path(image_url)
        urls = [
            urlunsplit((parts.scheme, parts.netloc, path, urlencode({"format": "jpg", "name": size}), ""))
            for size in ("large", "medium", "small")
        ]
    for url in urls:
        try:
            raw = request_bytes(url, MAX_DOWNLOAD_BYTES)
        except HTTPError as error:
            if error.code != 404:
                raise
            continue
        jpeg = resize_jpeg(raw)
        if jpeg:
            return jpeg
    return None


def prompt_language(prompt, declared, post_language):
    if declared:
        return LANGUAGES.get(declared.lower(), declared)
    east_asian = EAST_ASIAN.findall(prompt)
    if len(east_asian) >= sum(c.isascii() and c.isalpha() for c in prompt) / 3 and east_asian:
        return "ja" if re.search(r"[\u3040-\u30ff]", prompt) else "zh-CN"
    normalized = LANGUAGES.get(post_language.lower(), post_language)
    return normalized if normalized not in {"zh-CN", "ja", "und", "qme", "zxx"} else "en"


def image_ratio(photo):
    width, height = photo.get("width"), photo.get("height")
    if width and height:
        if height / width > 2.2:
            return "long-vertical"
        nearest = min(RATIOS, key=lambda ratio: abs(width / height - ratio[0] / ratio[1]))
        if abs(width / height - nearest[0] / nearest[1]) < 0.08:
            return RATIOS[nearest]
    return None


def prompt_mode(candidates, prompt):
    declared = next((MODES[entry.mode.lower()] for entry in candidates if entry.mode.lower() in MODES), "")
    if declared:
        return declared
    if REFS.search(prompt):
        return "image-edit"
    return "text-to-image"


def prompt_category(candidates):
    mapped = [
        CATEGORY_BY_SOURCE[entry.category.lower()]
        for entry in candidates
        if entry.category.lower() in CATEGORY_BY_SOURCE
    ]
    return mapped[0] if mapped else "more"


def choose_entry(post_id, candidates, verified, titles, added):
    if verified["status"] != "found":
        return verified["status"], None
    creator = verified["creator"]
    matched = [entry for entry in candidates if entry.creator.removeprefix("@").lower() == creator.lower()]
    if not matched:
        return "author mismatch", None
    photos = verified.get("photos") or []
    if not photos:
        return "no creator image", None
    selected = next((entry for entry in matched if entry.prompt), None)
    prompt = selected.prompt if selected else verified["prompt"]
    if not prompt:
        return "no full prompt", None
    if any(prompt_has_web_link(text) for text in (verified.get("prompt", ""), *(entry.prompt for entry in matched))):
        return "prompt contains web link", None
    title = titles.get(post_id) or next(
        (entry.title for entry in matched if entry.title and not EAST_ASIAN.search(entry.title)), ""
    )
    if not title:
        return "no English title", None
    if selected and selected.media_hint:
        photo = next((p for p in photos if media_path(p["url"]) == media_path(selected.media_hint)), None)
        if photo is None:
            return "prompt and creator image differ", None
    elif len(photos) == 1:
        photo = photos[0]
    else:
        return "ambiguous creator image", None

    entry_id = f"x-{post_id}"
    if not ID_PATTERN.fullmatch(entry_id):
        return "invalid id", None

    return "ready", {
        "id": entry_id,
        "title": title,
        "category": prompt_category(matched),
        "mode": prompt_mode(matched, prompt),
        "aspect_ratio": image_ratio(photo) or "1:1",
        "language": prompt_language(prompt, selected.language if selected else "", verified["language"]),
        "prompt": prompt,
        "creator": f"@{creator}",
        "post_url": f"https://x.com/{creator}/status/{post_id}",
        "image_url": photo["url"],
        "watermark": "no",
        "date_added": added,
    }


def read_local(path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def write_if_changed(path, content):
    if path.exists() and path.read_bytes() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temp = Path(staged.name)
        try:
            staged.write(content)
            staged.close()
            temp.chmod(0o644)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sync(root=ROOT, sources=None):
    active_sources = SOURCES if sources is None else sources
    data = root / "data"
    existing = read_local(data / "prompts.json", [])

    if not active_sources:
        for entry in existing:
            write_if_changed(data / "prompts" / f"{entry['id']}.txt", entry["prompt"].encode("utf-8"))
        print(
            f"No external sources configured. Verified {len(existing)} local prompts from "
            f"{len({entry['creator'].lower() for entry in existing})} creators."
        )
        return 0

    loaded, candidates = discover(active_sources)
    if not loaded:
        print("No source loaded. No files changed.")
        return 1

    verification = read_local(data / "verification.json", {})
    titles = read_local(data / "english-titles.json", {})
    published = {
        address[1]
        for entry in existing
        if (address := post_address(entry.get("post_url", ""))) is not None
    }
    posts, invalid = group_posts(candidates)
    duplicates = len(candidates) - invalid - len(posts)
    results = Counter()
    if invalid:
        results["invalid X URL or creator"] = invalid
    pending = {}
    for post_id, group in sorted(posts.items()):
        if post_id in published:
            results["already published"] += 1
        elif not any(entry.prompt or entry.from_post_text for entry in group):
            results["no full prompt"] += 1
        else:
            pending[post_id] = group

    unchecked = [post_id for post_id in pending if post_id not in verification]
    added = datetime.now(timezone.utc).date().isoformat()
    new_entries = []
    new_previews = {}
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for post_id, result in zip(unchecked, pool.map(verify_post, unchecked)):
                verification[post_id] = result
            ready = {}
            for post_id, group in pending.items():
                status, entry = choose_entry(post_id, group, verification[post_id], titles, added)
                if entry:
                    ready[post_id] = entry
                else:
                    results[status] += 1
            image_urls = (entry["image_url"] for entry in ready.values())
            for entry, preview in zip(ready.values(), pool.map(download_preview, image_urls)):
                if preview:
                    new_entries.append(entry)
                    new_previews[entry["id"]] = preview
                else:
                    results["preview download failed"] += 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Verification stopped: {error}. No files changed.", flush=True)
        return 1

    entries = existing + new_entries
    for entry in entries:
        write_if_changed(data / "prompts" / f"{entry['id']}.txt", entry["prompt"].encode("utf-8"))
    for entry_id, preview in new_previews.items():
        write_if_changed(root / "previews" / f"{entry_id}.jpg", preview)
    write_if_changed(data / "verification.json", json_bytes(verification))
    write_if_changed(data / "prompts.json", json_bytes(entries))

    print(f"{len(candidates)} candidates; {len(posts)} unique X posts; {duplicates} duplicates")
    print(f"FxTwitter checks: {len(unchecked)} new, {len(pending) - len(unchecked)} cached")
    print(
        f"X posts verified: {sum(result['status'] == 'found' for result in verification.values())} found, "
        f"{sum(result['status'] == 'missing post' for result in verification.values())} missing in cache"
    )
    print(
        f"Published: {len(new_entries)} new, {len(entries)} total, "
        f"{len({entry['creator'].lower() for entry in entries})} creators"
    )
    for reason, count in sorted(results.items()):
        print(f"{reason}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(sync())
