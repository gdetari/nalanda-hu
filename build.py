"""Build dist/ from the Markdown files in texts/."""
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit

try:
    import brotli  # noqa: F401 (fontTools needs it to write WOFF2)
    from fontTools.subset import main as subset
except ImportError:
    subset = None

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist"
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
TEMPLATE = (ROOT / "page.html").read_text(encoding="utf-8")
CATEGORIES = SITE.get("categories", [])
LETTERS = {"tibetan": "[\u0f00-\u0fff]", "devanagari": "[\u0900-\u097f\u200c\u200d]"}
# The lines in the body use the regular weight. The titles use the medium weight.
WEIGHTS = {"regular": '(?<=<p class="chant">)', "medium": '(?<!<p class="chant">)'}
MARKDOWN = "commonmark_x-raw_html-raw_attribute-fenced_divs-bracketed_spans"
BASE_URL = os.getenv("SITE_BASE_URL", "").rstrip("/")
url = urlsplit(BASE_URL)
if BASE_URL and (url.scheme not in {"https", "http"} or not url.netloc):
    raise SystemExit("SITE_BASE_URL must be an absolute HTTP(S) URL, including any site path.")
BASE = escape(url.path.rstrip("/"))


def pandoc(text, source, target, *options):
    cmd = ["pandoc", "-f", source, "-t", target, *options]
    return subprocess.check_output(cmd, input=text, encoding="utf-8")


def font_letters(html):
    """List each script font with the letters that the page sets in it."""
    for script, letters in LETTERS.items():
        for weight, place in WEIGHTS.items():
            text = "".join(re.findall(place + '<span class="script"[^>]*>([^<]*)', html))
            yield f"noto-serif-{script}-{weight}.woff2", "".join(sorted(set(re.findall(letters, text))))


def page(title, content, path="/", description=""):
    name = SITE["title"]
    description = description or SITE["description"]
    summary = f'<meta name="description" content="{escape(description)}">' if description else ""
    display = title if title == name else f"{title} · {name}"
    canonical = f'<link rel="canonical" href="{escape(BASE_URL + path)}">' if BASE_URL else ""
    # Fetch the script fonts early, only on pages that use them.
    preload = "".join(
        f'<link rel="preload" href="{BASE}/fonts/{name}" as="font" type="font/woff2" crossorigin>'
        for name, used in font_letters(content) if used
    )
    return TEMPLATE.format(
        title=escape(display), name=escape(name), language=escape(SITE.get("language", "en")),
        description=summary, email=escape(SITE["contact_email"]),
        base=BASE, canonical=canonical, preload=preload, content=content,
    )


def chant(body):
    """Style a paragraph that holds a line in Tibetan or Sanskrit script and its reading on the next line."""
    def style(match):
        language = "bo" if match[1] >= "\u0f00" else "sa"
        return f'<p class="chant"><span class="script" lang="{language}">{match[1]}</span>'
    return re.sub(r"<p>([\u0900-\u097f\u0f00-\u0fff][^<]*)<br />\s*(?=[^<]*</p>)", style, body)


def text_page(source, path, highlighting):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", source.stem):
        raise SystemExit(f"{source.name}: use a lowercase hyphenated filename")
    doc = json.loads(pandoc(source.read_text(encoding="utf-8"), MARKDOWN, "json"))
    meta = doc["meta"]
    doc["meta"] = {}
    if meta.get("draft", {}).get("c") is True:
        raise SystemExit(f"{source.name}: draft is in texts/. Move it outside texts/ before publishing.")

    def field(key):
        value = meta.get(key, {"t": "MetaString", "c": ""})
        if value["t"] == "MetaString":
            return value["c"]
        if value["t"] != "MetaInlines":
            raise SystemExit(f"{source.name}: {key} must be text")
        plain = {**doc, "blocks": [{"t": "Plain", "c": value["c"]}]}
        return pandoc(json.dumps(plain), "json", "plain").strip()

    title, category, author = field("title"), field("category"), field("author")
    if not title:
        raise SystemExit(f"{source.name}: title is required")
    if category and category not in CATEGORIES:
        raise SystemExit(f"{source.name}: category must be one of: {', '.join(CATEGORIES)}")
    subtitle = field("subtitle")
    subline = f'<p class="subtitle">{escape(subtitle)}</p>' if subtitle else ""
    sources = ""
    for key, language, label in (("sanskrit", "sa", "szkt."), ("tibetan", "bo", "tib.")):
        if reading := field(f"{key}_hu"):
            script = field(f"{key}_script")
            original = f'<span class="script" lang="{language}">{escape(script)}</span>' if script else ""
            sources += f'<p class="source">{original}<small>{label}</small> {escape(reading)}</p>'
    byline = f'<p class="author">{escape(author)}</p>' if author else ""
    body = chant(pandoc(json.dumps(doc), "json", "html5", "--wrap=none", highlighting))
    heading = f'<div class="heading">{byline}<h1>{escape(title)}</h1>{subline}{sources}</div>'
    content = f'<article>{heading}<div class="prose">{body}</div></article>'
    return title, category, field("tibetan_script"), page(title, content, path, field("description"))


def homepage(groups):
    sections = []
    for category, entries in groups.items():
        if not entries:
            continue
        if category:
            sections.append(f'<h2 class="category">{escape(category.capitalize())}</h2>')
        links = "".join(link for _, link in sorted(entries))
        sections.append(f'<ul class="entries">{links}</ul>')
    intro = f'<p>{escape(SITE["description"])}</p>' if SITE["description"] else ""
    return page(SITE["title"], intro + ("".join(sections) or "<p>No texts yet.</p>"))


def shrink_fonts(text):
    """Keep only the letters that the texts use. Without fontTools the site gets the full fonts."""
    for name, used in font_letters(text):
        if subset and used:
            subset([str(ROOT / "fonts" / name), f"--text={used}", "--flavor=woff2", f"--output-file={OUT / 'fonts' / name}"])


def build():
    options = subprocess.check_output(["pandoc", "--help"])
    highlighting = "--syntax-highlighting=none" if b"--syntax-highlighting" in options else "--no-highlight"
    pages = {}
    groups = {name: [] for name in [*CATEGORIES, ""]}
    for source in sorted((ROOT / "texts").glob("*.md")):
        if source.is_symlink() or not source.is_file():
            continue
        path = f"/texts/{source.stem}/"
        title, category, tibetan, html = text_page(source, path, highlighting)
        pages[path] = html
        script = f'<span class="script" lang="bo">{escape(tibetan)}</span>' if tibetan else ""
        link = f'<li><a href="{BASE}{path}">{script}{escape(title)}</a></li>'
        groups[category].append((title.casefold(), link))
    pages["/"] = homepage(groups)

    if OUT.is_symlink():
        raise SystemExit("dist/ must not be a symlink")
    if OUT.exists():
        shutil.rmtree(OUT)
    for path, html in pages.items():
        folder = OUT / path.lstrip("/")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(html, encoding="utf-8")
    shutil.copyfile(ROOT / "style.css", OUT / "style.css")
    for folder in ("fonts", "images"):
        shutil.copytree(ROOT / folder, OUT / folder)
    shrink_fonts("".join(pages.values()))
    (OUT / ".nojekyll").touch()
    print(f"Built {len(pages) - 1} text(s).")


if __name__ == "__main__":
    build()
