"""Build dist/ from the Markdown files in texts/."""
from collections import defaultdict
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
LETTERS = {"tibetan": "[\u0f00-\u0fff]", "devanagari": "[\u0900-\u097f\u200c\u200d]"}
# The lines in the body use the regular weight. The titles use the medium weight.
WEIGHTS = {"regular": '(?<=<p class="chant">)', "medium": '(?<!<p class="chant">)'}
MARKDOWN = "commonmark_x-raw_html-raw_attribute-fenced_divs-bracketed_spans"
BASE_URL = os.getenv("SITE_BASE_URL", "").rstrip("/")
BASE = escape(urlsplit(BASE_URL).path)


def pandoc(source, target, *options):
    cmd = ["pandoc", "-f", MARKDOWN, "-t", target, "--wrap=none", *options, source]
    return subprocess.check_output(cmd, encoding="utf-8")


def element(html, value):
    """Put the value into the HTML, or leave the HTML out when there is no value."""
    return html.format(escape(value)) if value else ""


def font_letters(html):
    """List each script font that the page uses with the letters that it sets."""
    for name, letters in LETTERS.items():
        for weight, place in WEIGHTS.items():
            text = "".join(re.findall(place + '<span class="script"[^>]*>([^<]*)', html))
            if used := set(re.findall(letters, text)):
                yield f"noto-serif-{name}-{weight}.woff2", "".join(sorted(used))


def page(title, content, path="/", description=""):
    name = SITE["title"]
    # Fetch the script fonts early, only on pages that use them.
    preload = "".join(
        f'<link rel="preload" href="{BASE}/fonts/{font}" as="font" type="font/woff2" crossorigin>'
        for font, _ in font_letters(content)
    )
    return TEMPLATE.format(
        title=escape(title if title == name else f"{title} · {name}"), name=escape(name),
        language=escape(SITE["language"]), email=escape(SITE["contact_email"]), base=BASE,
        description=element('<meta name="description" content="{}">', description or SITE["description"]),
        canonical=element('<link rel="canonical" href="{}">', BASE_URL and BASE_URL + path),
        preload=preload, content=content,
    )


def chant(body):
    """Style a paragraph that holds a line in Tibetan or Sanskrit script and its reading on the next line."""
    def style(match):
        language = "bo" if match[1] >= "\u0f00" else "sa"
        return f'<p class="chant"><span class="script" lang="{language}">{match[1]}</span>'
    return re.sub(r"<p>([\u0900-\u097f\u0f00-\u0fff][^<]*)<br />\s*(?=[^<]*</p>)", style, body)


def sources(body):
    """Style a paragraph that holds a Sanskrit or Tibetan title like the ones under the title of a page."""
    return re.sub(r"<p>(szkt\.|tib\.)\s", r'<p class="source"><small>\1</small> ', body)


def read_fields(source):
    def stop(message):
        raise SystemExit(f"{source.name}: {message}")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", source.stem):
        stop("use a lowercase hyphenated filename")
    fields = defaultdict(str, json.loads(pandoc(source, "plain", f"--template={ROOT / 'tools/fields.txt'}")))
    if fields["draft"] is True:
        stop("draft is in texts/. Move it outside texts/ before publishing.")
    if not fields["title"]:
        stop("title is required")
    if fields["category"] not in [*SITE["categories"], ""]:
        stop(f"category must be one of: {', '.join(SITE['categories'])}")
    return fields


def text_page(source, fields, path):
    heading = element('<p class="author">{}</p>', fields["author"])
    heading += element("<h1>{}</h1>", fields["title"])
    heading += element('<p class="subtitle">{}</p>', fields["subtitle"])
    for key, language, label in (("sanskrit", "sa", "szkt."), ("tibetan", "bo", "tib.")):
        if reading := fields[f"{key}_hu"]:
            script = element(f'<span class="script" lang="{language}">{{}}</span>', fields[f"{key}_script"])
            heading += f'<p class="source">{script}<small>{label}</small> {escape(reading)}</p>'
    body = sources(chant(pandoc(source, "html5")))
    content = f'<article><div class="heading">{heading}</div><div class="prose">{body}</div></article>'
    return page(fields["title"], content, path, fields["description"])


def homepage(groups):
    content = element("<p>{}</p>", SITE["description"])
    for category, entries in groups.items():
        if entries:
            links = "".join(link for _, link in sorted(entries))
            content += element('<h2 class="category">{}</h2>', category.capitalize()) + f'<ul class="entries">{links}</ul>'
    return page(SITE["title"], content)


def build():
    pages = {}
    groups = {name: [] for name in [*SITE["categories"], ""]}
    for source in sorted((ROOT / "texts").glob("*.md")):
        path = f"/texts/{source.stem}/"
        fields = read_fields(source)
        pages[path] = text_page(source, fields, path)
        script = element('<span class="script" lang="bo">{}</span>', fields["tibetan_script"])
        link = f'<li><a href="{BASE}{path}">{script}{escape(fields["title"])}</a></li>'
        groups[fields["category"]].append((fields["title"].casefold(), link))
    pages["/"] = homepage(groups)

    if OUT.exists():
        shutil.rmtree(OUT)
    for path, html in pages.items():
        folder = OUT / path.lstrip("/")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(html, encoding="utf-8")
    shutil.copyfile(ROOT / "style.css", OUT / "style.css")
    for folder in ("fonts", "images"):
        shutil.copytree(ROOT / folder, OUT / folder)
    # Keep only the letters that the texts use. Without fontTools the site gets the full fonts.
    if subset:
        for font, used in font_letters("".join(pages.values())):
            subset([str(ROOT / "fonts" / font), f"--text={used}", "--flavor=woff2", f"--output-file={OUT / 'fonts' / font}"])
    (OUT / ".nojekyll").touch()
    print(f"Built {len(pages) - 1} text(s).")


if __name__ == "__main__":
    build()
