#!/usr/bin/env python3
"""Wallow Baby blog generator.

Posts live as Markdown files in content/blog/. Each file starts with a small
header block, then the post in Markdown:

    ---
    title: How to wean one feed at a time
    date: 2026-12-31
    excerpt: One or two sentences shown on cards and in Google.
    cover: /assets/img/blog/my-photo.webp
    cover_alt: What the photo shows
    tags: Weaning, Tips
    ---
    Your post starts here. ## Headings, - lists, 1. lists, **bold**,
    *italic*, [links](/recipes/) and > quotes all work.

    Put ![photo description](/assets/img/blog/photo.webp) on its own line for a
    photo inside the post.

    Put [[serum]] on its own line to drop in the Wallow serum box, or
    [[guide]] for the free Starter Guide box.

Commands:
  python tools/blog.py new "Post title"   # makes content/blog/<slug>.md
  python tools/blog.py build              # writes public/blog/**, the homepage
                                          # bulletin board, sitemap.xml, llms.txt

Standard library only. On Windows: py tools\\blog.py build
"""
import datetime as dt, html, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from partials import PUBLIC, ROOT, SITE, BRAND, esc, page, breadcrumbs  # noqa: E402

CONTENT = ROOT / "content" / "blog"
OUT = PUBLIC / "blog"
HOME = PUBLIC / "index.html"
TILTS = ["-3deg", "2.5deg", "-1.5deg", "3deg", "-2deg", "1.5deg"]
PINS = ["var(--red)", "var(--peri-deep)", "var(--sun)", "var(--l5)", "var(--l2)", "var(--l4)"]


# ---------- loading ----------

def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def parse(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\s*\n(.*?)\n---\s*\n(.*)", text, re.S)
    if not m:
        sys.exit(f"{path.name}: missing the --- header block at the top")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    for k in ("title", "date", "excerpt"):
        if not meta.get(k):
            sys.exit(f"{path.name}: header needs '{k}:'")
    try:
        meta["date_obj"] = dt.date.fromisoformat(meta["date"])
    except ValueError:
        sys.exit(f"{path.name}: date must look like 2026-12-31")
    meta["slug"] = meta.get("slug") or path.stem
    meta["tags"] = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    meta["body_md"] = m.group(2).strip()
    meta["draft"] = meta.get("draft", "").lower() in ("yes", "true")
    words = len(re.findall(r"\w+", meta["body_md"]))
    meta["minutes"] = max(1, round(words / 220))
    cov = meta.get("cover", "")
    if cov and not (PUBLIC / cov.lstrip("/")).exists():
        print(f"  warning: {path.name}: cover image {cov} not found")
    return meta


def load(include_drafts=False):
    if not CONTENT.exists():
        return []
    posts = [parse(p) for p in sorted(CONTENT.glob("*.md"))]
    if not include_drafts:
        posts = [p for p in posts if not p["draft"] and p["date_obj"] <= dt.date.today()]
    return sorted(posts, key=lambda p: (p["date_obj"], p["title"]), reverse=True)


# ---------- tiny Markdown ----------

def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{m.group(2)}"'
               + (' rel="noopener" target="_blank"' if m.group(2).startswith("http") else "") + f">{m.group(1)}</a>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def markdown(md, blocks):
    out, para, lst, ltype = [], [], [], None

    def flush():
        nonlocal para, lst, ltype
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>"); para = []
        if lst:
            out.append(f"<{ltype}>" + "".join(f"<li>{inline(i)}</li>" for i in lst) + f"</{ltype}>"); lst = []; ltype = None

    for raw in md.splitlines():
        line = raw.rstrip()
        s = line.strip()
        if not s:
            flush(); continue
        if s in blocks:
            flush(); out.append(blocks[s]); continue
        im = re.match(r"!\[([^\]]*)\]\(([^)\s]+)\)$", s)
        if im:
            flush(); out.append(f'<figure class="post-photo"><img src="{esc(im.group(2))}" width="1200" height="900" loading="lazy" alt="{esc(im.group(1))}"></figure>'); continue
        h = re.match(r"(#{2,3})\s+(.*)", s)
        if h:
            flush(); lvl = len(h.group(1)); out.append(f"<h{lvl}>{inline(h.group(2))}</h{lvl}>"); continue
        if s.startswith(">"):
            flush(); out.append(f'<blockquote>{inline(s.lstrip("> "))}</blockquote>'); continue
        ul = re.match(r"[-*]\s+(.*)", s)
        ol = re.match(r"\d+[.)]\s+(.*)", s)
        if ul or ol:
            t = "ul" if ul else "ol"
            if para:
                flush()
            if ltype and ltype != t:
                flush()
            ltype = t; lst.append((ul or ol).group(1)); continue
        if lst and raw.startswith(("  ", "\t")):
            lst[-1] += " " + s; continue
        if lst:
            flush()
        para.append(s)
    flush()
    return "\n".join(out)


# ---------- pieces ----------

def fmt_date(d):
    return d.strftime("%B %-d, %Y") if sys.platform != "win32" else d.strftime("%B %#d, %Y")


def blocks():
    from recipes import SERUM_BOX, OPTIN  # reuse the recipe page boxes
    return {"[[serum]]": SERUM_BOX, "[[guide]]": OPTIN}


def polaroid(p, i, heading="h3"):
    tilt, pin = TILTS[i % len(TILTS)], PINS[i % len(PINS)]
    img = (f'<img src="{esc(p["cover"])}" width="1200" height="900" loading="lazy" alt="{esc(p.get("cover_alt", ""))}">'
           if p.get("cover") else '<span class="polaroid__blank">Wallow</span>')
    return f"""<a class="polaroid" href="/blog/{p['slug']}/" style="--tilt:{tilt};--pin:{pin}">
  <span class="pin" aria-hidden="true"></span>
  <span class="polaroid__photo">{img}</span>
  <span class="polaroid__cap">
    <span class="polaroid__date">{fmt_date(p['date_obj'])}</span>
    <{heading} class="polaroid__title">{esc(p['title'])}</{heading}>
    <span class="polaroid__more">Read it &rarr;</span>
  </span>
</a>"""


def board(posts):
    """Homepage bulletin board: the two newest posts."""
    two = posts[:2]
    if not two:
        return ""
    cards = "\n".join(polaroid(p, i) for i, p in enumerate(two))
    return f"""<section class="section board-section" aria-labelledby="board-h"><div class="wrap">
  <div class="corkboard">
    <div class="board-note" style="--pin:var(--red)"><span class="pin" aria-hidden="true"></span>
      <p class="eyebrow" style="color:var(--ink)">Fresh from the blog</p>
      <h2 id="board-h">Notes from the weaning journey</h2>
      <a class="btn btn--red" href="/blog/">See all posts</a>
    </div>
    <div class="board-pins">
{cards}
    </div>
  </div>
</div></section>"""


def post_page(p, posts):
    others = [o for o in posts if o["slug"] != p["slug"]][:2]
    crumbs, crumbs_ld = breadcrumbs([("Home", "/"), ("Blog", "/blog/"), (p["title"], f"/blog/{p['slug']}/")])
    tags = "".join(f'<span class="chip chip--sm">{esc(t)}</span>' for t in p["tags"])
    cover = (f'<figure class="post-cover"><img src="{esc(p["cover"])}" width="1200" height="900" alt="{esc(p.get("cover_alt", ""))}"></figure>'
             if p.get("cover") else "")
    more = ""
    if others:
        more = ('<section class="section bg-peri-soft"><div class="wrap stack" style="gap:28px">'
                '<h2 class="center" style="text-align:center">Keep reading</h2><div class="polaroid-grid">'
                + "\n".join(polaroid(o, i + 1) for i, o in enumerate(others)) + "</div></div></section>")
    ld = [crumbs_ld, {
        "@type": "BlogPosting", "headline": p["title"], "description": p["excerpt"],
        "datePublished": p["date"], "dateModified": p.get("updated", p["date"]),
        "mainEntityOfPage": f"{SITE}/blog/{p['slug']}/",
        "image": f"{SITE}{p['cover']}" if p.get("cover") else f"{SITE}/assets/img/og/default.jpg",
        "author": {"@id": f"{SITE}/#org"}, "publisher": {"@id": f"{SITE}/#org"},
        "keywords": ", ".join(p["tags"]),
    }]
    body = f"""<article>
<section class="section post-hero"><div class="wrap">
  {crumbs}
  <div class="post-head">
    <div class="stack" style="gap:16px">
      <p class="eyebrow">{esc(p['tags'][0]) if p['tags'] else 'Blog'}</p>
      <h1 class="post-title">{esc(p['title'])}</h1>
      <p class="lede">{esc(p['excerpt'])}</p>
      <p class="post-meta"><time datetime="{p['date']}">{fmt_date(p['date_obj'])}</time> · {p['minutes']} min read</p>
    </div>
    {cover}
  </div>
</div></section>
<section class="section" style="padding-top:20px"><div class="wrap">
  <div class="prose post-body">
{markdown(p['body_md'], blocks())}
    <div class="post-tags">{tags}</div>
    {'' if re.search(r"medical (advice|diagnosis)", p['body_md'], re.I) else '<p class="post-note">This post is general information, not medical advice. Talk to your pediatrician or doctor about your own situation.</p>'}
  </div>
</div></section>
</article>
{more}"""
    return page(f"{p['title']} | {BRAND} Blog", p["excerpt"], f"/blog/{p['slug']}/", body, active="/blog/",
                og_type="article", jsonld=ld)


def index_page(posts):
    grid = "\n".join(polaroid(p, i, "h2") for i, p in enumerate(posts)) or "<p>Posts coming soon.</p>"
    ld = [{"@type": "Blog", "name": f"{BRAND} Blog", "url": f"{SITE}/blog/",
           "blogPost": [{"@type": "BlogPosting", "headline": p["title"], "url": f"{SITE}/blog/{p['slug']}/",
                         "datePublished": p["date"]} for p in posts]}]
    body = f"""<section class="section bg-peri"><div class="wrap stack center">
  <p class="eyebrow">The Wallow Blog</p>
  <h1>Notes from the weaning journey</h1>
  <p class="lede">Gentle weaning tips, first-foods ideas and honest mom-to-mom notes for the season when nursing winds down and mealtimes ramp up.</p>
</div></section>
<section class="section"><div class="wrap">
  <div class="polaroid-grid">
{grid}
  </div>
</div></section>"""
    return page(f"Blog: Weaning Tips & First Foods | {BRAND}", "Gentle weaning tips, first-foods ideas and mom-to-mom notes from Wallow Baby.",
                "/blog/", body, active="/blog/", jsonld=ld)


def write_home_board(posts):
    text = HOME.read_text(encoding="utf-8")
    block = "<!-- blog-board:start -->\n" + board(posts) + "\n<!-- blog-board:end -->"
    if "<!-- blog-board:start -->" in text:
        text = re.sub(r"<!-- blog-board:start -->.*?<!-- blog-board:end -->", lambda m: block, text, flags=re.S)
    else:  # first run: place the board just before the closing call to action
        anchor = '<section class="section bg-sun"><div class="wrap stack center">\n  <h2>Ready when you are</h2>'
        if anchor not in text:
            sys.exit("Couldn't find where to put the board on the homepage; add <!-- blog-board:start --><!-- blog-board:end --> to index.html")
        text = text.replace(anchor, block + "\n\n" + anchor, 1)
    HOME.write_text(text, encoding="utf-8")


def write_llms(posts):
    p = PUBLIC / "llms.txt"
    text = p.read_text(encoding="utf-8")
    lines = "\n".join(f"- [{x['title']}]({SITE}/blog/{x['slug']}/): {x['excerpt']}" for x in posts)
    block = f"<!-- blog:start -->\n{lines}\n<!-- blog:end -->"
    if "<!-- blog:start -->" in text:
        text = re.sub(r"<!-- blog:start -->.*?<!-- blog:end -->", lambda m: block, text, flags=re.S)
    else:
        text = text.rstrip() + f"\n\n## Blog\n{block}\n"
    p.write_text(text, encoding="utf-8")


def build():
    import recipes
    posts = load()
    OUT.mkdir(parents=True, exist_ok=True)
    live = set()
    for p in posts:
        d = OUT / p["slug"]
        d.mkdir(exist_ok=True)
        (d / "index.html").write_text(post_page(p, posts), encoding="utf-8")
        live.add(p["slug"])
    for d in OUT.iterdir():
        if d.is_dir() and d.name not in live and (d / "index.html").exists():
            (d / "index.html").unlink(); d.rmdir(); print("  removed", d.name)
    (OUT / "index.html").write_text(index_page(posts), encoding="utf-8")
    write_home_board(posts)
    recipes.write_sitemap(recipes.load())
    write_llms(posts)
    print(f"Built {len(posts)} blog posts, blog index, homepage board, sitemap.xml, llms.txt")


def new(title):
    CONTENT.mkdir(parents=True, exist_ok=True)
    path = CONTENT / f"{slugify(title)}.md"
    if path.exists():
        sys.exit(f"{path} already exists")
    path.write_text(f"""---
title: {title}
date: {dt.date.today().isoformat()}
excerpt: One or two sentences about this post.
cover: /assets/img/blog/{slugify(title)}.webp
cover_alt: Describe the photo
tags: Weaning
draft: yes
---
Start writing here. Delete the "draft: yes" line when it's ready to go live.

## A heading

- A list item

[[serum]]
""", encoding="utf-8")
    print("Created", path)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "new":
        new(" ".join(sys.argv[2:]))
    elif len(sys.argv) == 2 and sys.argv[1] == "build":
        build()
    else:
        print(__doc__)
