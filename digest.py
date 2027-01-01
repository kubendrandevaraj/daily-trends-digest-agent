"""Read food-industry RSS feeds and create a daily five-story digest."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.error import URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
MAX_FEED_BYTES = 5_000_000


@dataclass
class Story:
    source: str
    title: str
    link: str
    published: datetime
    summary: str


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip += 1
        elif tag in {"p", "br", "div", "li"} and not self.skip:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.skip:
            self.skip -= 1
        elif tag in {"p", "div", "li"} and not self.skip:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain_text(value):
    parser = PlainText()
    parser.feed(value or "")
    return " ".join("".join(parser.parts).split())


def parse_date(value):
    if not value:
        return None
    try:
        date = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            date = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc)


def clean_link(value):
    try:
        parts = urlsplit(value.strip())
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
            return ""
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), ""))
    except ValueError:
        return ""


def parse_feed(data, source):
    root = ET.fromstring(data)
    # Remove XML namespaces so both RSS and Atom fields use the same names.
    for element in root.iter():
        element.tag = element.tag.split("}")[-1]
    items = root.findall(".//item") + root.findall(".//entry")
    stories = []
    for item in items:
        title = plain_text(item.findtext("title"))
        link = item.findtext("link") or ""
        if not link:
            for node in item.findall("link"):
                if node.get("rel", "alternate") == "alternate":
                    link = node.get("href", "")
                    break
        link = clean_link(link)
        date = parse_date(item.findtext("pubDate") or item.findtext("published") or item.findtext("updated"))
        summary = plain_text(item.findtext("description") or item.findtext("summary") or "")
        if title and link and date:
            stories.append(Story(source, title, link, date, summary))
    return stories


def fetch_feed(feed):
    request = Request(feed["url"], headers={"User-Agent": "Mozilla/5.0 DailyFoodDigest/1.0"})
    with urlopen(request, timeout=30) as response:
        data = response.read(MAX_FEED_BYTES + 1)
    if len(data) > MAX_FEED_BYTES:
        raise ValueError("Feed exceeds the size limit")
    return parse_feed(data, feed["name"])


def fetch_all(feeds):
    stories, errors = [], []
    with ThreadPoolExecutor(max_workers=min(5, max(1, len(feeds)))) as pool:
        futures = {pool.submit(fetch_feed, feed): feed["name"] for feed in feeds}
        for future in as_completed(futures):
            try:
                stories.extend(future.result())
            except (OSError, URLError, ValueError, ET.ParseError) as exc:
                errors.append(f"{futures[future]}: {exc}")
    return stories, sorted(errors)


def title_words(title):
    return set(re.findall(r"[a-z0-9]+", title.casefold()))


def select_stories(stories, now, days=14, count=5):
    cutoff = now - timedelta(days=days)
    candidates = sorted((s for s in stories if cutoff <= s.published <= now + timedelta(hours=1)),
                        key=lambda s: (s.published, s.source, s.title), reverse=True)
    unique, links, words = [], set(), []
    for story in candidates:
        tokens = title_words(story.title)
        if story.link in links:
            continue
        if any(len(tokens & old) / max(1, len(tokens | old)) >= 0.70 for old in words):
            continue
        unique.append(story)
        links.add(story.link)
        words.append(tokens)
    # Prefer one recent story per publisher before filling remaining slots.
    selected, used_sources = [], set()
    for story in unique:
        if story.source not in used_sources:
            selected.append(story)
            used_sources.add(story.source)
            if len(selected) == count:
                return selected
    for story in unique:
        if story not in selected:
            selected.append(story)
            if len(selected) == count:
                break
    return selected


def short_summary(story):
    # Feed-based extractive summary, limited to a short lead sentence.
    lead = re.split(r"(?<=[.!?])\s+", story.summary, maxsplit=1)[0].strip()
    if not lead or lead.casefold().rstrip(".") == story.title.casefold().rstrip("."):
        return "Headline-only item; open the source for details."
    words = lead.split()
    if len(words) > 22:
        return " ".join(words[:22]).rstrip(",;:") + "…"
    return lead


def post_idea(story):
    words = (story.title + " " + story.summary).casefold()
    rules = [
        (("officer", "ceo", "appoint", "acquisition", "merger", "m&a", "integration"),
         "Discuss how food companies can keep customers informed during business changes."),
        (("data hub", "consumer data", "research", "survey", "insight"),
         "Share one customer insight your brand uses to improve the shopping experience."),
        (("recall", "safety", "contamin", "allergen", "label"),
         "Create a practical explainer on how your brand checks product quality and labels."),
        (("packag", "sustainab", "recycl", "waste", "plastic"),
         "Share a behind-the-scenes look at your packaging choices and their trade-offs."),
        (("launch", "introduc", "new product", "flavor", "flavour", "innovation"),
         "Invite followers to suggest flavors or products they would like to see next."),
        (("price", "pricing", "cost", "inflation", "sales", "retail"),
         "Share a customer-focused post on how to get value from your product."),
        (("protein", "nutrition", "ingredient", "health", "diet"),
         "Explain one ingredient choice in your products using clear, factual language."),
    ]
    for terms, idea in rules:
        if any(term in words for term in terms):
            return idea
    return "Ask your audience how this development could change their food shopping habits."


def escape_md(value):
    return re.sub(r"([\\`*_[\]<>])", r"\\\1", value)


def render_digest(stories, now, days, demo=False):
    heading = f"# Daily food trends digest — {now:%Y-%m-%d} (UTC)"
    lines = [heading, "", f"Coverage window: last {days} days. Stories are selected for recency and source variety.", ""]
    if demo:
        lines += ["> Offline demo. All stories and links below are fictional examples.", ""]
    for story in stories:
        age = " · older than 24h" if now - story.published > timedelta(hours=24) else ""
        lines += [
            f"- **[{escape_md(story.title)}]({story.link})** — {escape_md(story.source)}, {story.published:%Y-%m-%d}{age}",
            f"  - Summary: {escape_md(short_summary(story))}",
            f"  - Post idea: {post_idea(story)}",
            "",
        ]
    return "\n".join(lines)


def demo_stories(now):
    rows = [
        ("Food Dive", "Example: a snack brand introduces oat bites", "A fictional snack maker is testing two oat flavors."),
        ("Food Business News", "Example: bakery packaging uses less plastic", "A fictional bakery has redesigned its wrappers."),
        ("Food Manufacture", "Example: chilled food producers review costs", "A fictional survey compares production costs."),
        ("FoodSafetyTech", "Example: a labeling guide for small producers", "A fictional guide explains how to review labels."),
        ("FoodNavigator", "Example: beverage makers explore plant ingredients", "A fictional beverage team is testing plant ingredients."),
    ]
    return [Story(source, title, f"https://example.org/story/{i+1}", now - timedelta(hours=i+1), summary)
            for i, (source, title, summary) in enumerate(rows)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Use fictional offline example stories")
    parser.add_argument("--days", type=int, default=14, help="Maximum story age in days (default: 14)")
    parser.add_argument("--output", type=Path, help="Markdown output path")
    args = parser.parse_args()
    if args.days < 1:
        parser.error("--days must be at least 1")
    now = datetime.now(timezone.utc)
    if args.demo:
        stories = demo_stories(now)
    else:
        feeds = json.loads((ROOT / "feeds.json").read_text(encoding="utf-8"))
        stories, errors = fetch_all(feeds)
        for error in errors:
            print(f"Feed warning: {error}", file=sys.stderr)
    selected = select_stories(stories, now, args.days)
    if len(selected) < 5:
        print(f"Only {len(selected)} distinct recent stories found. Try again or increase --days.", file=sys.stderr)
        return 1
    output = args.output or ROOT / "digests" / f"{now:%Y-%m-%d}{'-demo' if args.demo else ''}.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    digest = render_digest(selected, now, args.days, args.demo)
    output.write_text(digest, encoding="utf-8")
    print(digest)
    print(f"Saved to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
