"""Build a static curriculum ZIP and verify it against this checkout, offline."""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from flask import g

import content_loader as content
from curriculum_audit import unit_checks, check_distribution, validate_assessment, validate_lesson, validate_question

ROOT = Path(__file__).resolve().parent
ORIGIN = "https://standardbeareracademy.com"
STYLESHEET = "static/css/style.css"
ASSETS = (STYLESHEET, "static/images/social-share.png")
METADATA = ("robots.txt", "sitemap.xml", "llms.txt", "llms-full.txt")
CSS_RESOURCE = re.compile(r"@import|\burl\s*\(", re.I)
SCRIPT_RESOURCE = re.compile(r"\bimport\s*\(|\bnew\s+Image\b")
FORBIDDEN = re.compile(
    r"googletagmanager|google-analytics|gtag\s*\(|\bfetch\s*\(|XMLHttpRequest|sendBeacon|"
    r"WebSocket|EventSource|localStorage|sessionStorage|indexedDB|document\.cookie|serviceWorker|"
    r"csrf_token|parent_token|/api/|/family(?:/|\b)|/login\b|/register\b|My family|Parent sign in",
    re.I,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def slug(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-z0-9_-]+", value), f"Invalid path component {value!r}")
    return value


def catalog(grades):
    """Derive the allowlist independently of sitemap generation."""
    routes = {"/plan/grade1", "/", "/about", "/dashboard", "/privacy", "/terms"}
    routes.update("/grade/" + slug(grade) for grade in grades)
    quizzes = {}
    expected = set()
    for item in content.get_available_courses():
        grade, subject = slug(item["grade"]), slug(item["subject"])
        key = grade + "/" + subject
        course = content.load_course(grade, subject)
        require(grade in grades and (course["grade"], course["subject"]) == (grade, subject),
                f"Course metadata mismatch: {key}")
        routes.add("/course/" + key)
        expected.add(key + "/course.json")
        require(course["units"], f"No units: {key}")
        for unit in course["units"]:
            require(unit["lessons"], f"Empty unit: {key}")
            for lesson in unit["lessons"]:
                path = key + "/" + slug(lesson)
                require(path + ".json" not in expected, f"Duplicate lesson: {path}")
                expected.add(path + ".json")
                record = content.load_lesson(grade, subject, lesson)
                require(record and record["id"] == lesson, f"Missing or mismatched lesson: {path}")
                validate_lesson(record, path)
                routes.add("/lesson/" + path)
        qid = slug(course["quiz_id"])
        expected.add(key + "/" + qid + ".json")
        quiz = content.load_quiz(grade, subject, qid)
        require(quiz and quiz["id"] == qid and quiz["questions"], f"Missing or empty quiz: {key}")
        answers = {}
        for q in quiz["questions"]:
            ident = str(q["id"])
            require(ident.isdigit() and ident not in answers, f"Invalid question {ident} in {key}")
            validate_question(q, f"{key}/{qid}.json Q{ident}")
            answers[ident] = [q["correct"], q["explanation"]]
        check_distribution(quiz["questions"], key)
        validate_assessment(course, quiz["questions"], key)
        quizzes["/quiz/" + key] = answers
        for check, questions in unit_checks(course, key):
            expected.add(f"{key}/{check}.json")
            quizzes[f"/quiz/unit/{key}/{check}"] = {
                str(q["id"]): [q["correct"], q["explanation"]] for q in questions
            }
    root = Path(content.LESSONS_DIR)
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*.json")}
    require(quizzes and actual == expected, f"Curriculum inventory mismatch: {sorted(actual ^ expected)[:5]}")
    return routes | quizzes.keys(), quizzes


def filename(route):
    return "index.html" if route == "/" else route[1:] + ".html"


def load_stylesheet():
    # Universal newlines make the cache key and archived bytes identical across checkouts.
    css = (ROOT / STYLESHEET).read_text(encoding="utf-8").encode("utf-8")
    return css, f"/{STYLESHEET}?v={sha256(css).hexdigest()[:10]}"


class Page(HTMLParser):
    def __init__(self, route, targets, stylesheet_url):
        super().__init__()
        self.route = route
        self.targets = targets
        self.stylesheet_url = stylesheet_url
        self.stylesheets = 0
        self.canonicals = []
        self.links = set()
        self.questions = []
        self.forms = 0
        self.inline = None

    def check_css(self, text):
        require(not CSS_RESOURCE.search(text), f"{self.route}: unexpected CSS resource")

    def handle_data(self, data):
        if self.inline == "style":
            self.check_css(data)
        elif self.inline == "script":
            # Reject the loading mechanisms even when the address is computed.
            require(not SCRIPT_RESOURCE.search(data), f"{self.route}: unexpected script resource")

    def handle_endtag(self, tag):
        if self.inline == tag:
            self.inline = None

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "style" or (tag == "script" and data.get("type") != "application/ld+json"):
            self.inline = tag
        require(tag not in {"iframe", "object", "embed", "base", "frame"} and
                not (tag == "meta" and data.get("http-equiv", "").lower() == "refresh"),
                f"{self.route}: unexpected {tag}")
        if tag == "form":
            self.forms += 1
            require(data == {"id": "quizForm"}, f"{self.route}: unexpected form")
        if "data-question-id" in data:
            self.questions.append(data["data-question-id"])
        if tag == "link" and data.get("rel") == "canonical":
            self.canonicals.append(data.get("href"))
        for attr, value in attrs:
            if attr == "style":
                self.check_css(value or "")
            require(attr not in {"action", "formaction", "srcset", "ping", "srcdoc"}
                    and not (tag == "script" and attr == "src"), f"{self.route}: unexpected {attr}")
            if attr not in {"href", "src", "poster"}:
                continue
            if tag == "link" and attr == "href" and data.get("rel") == "stylesheet":
                require(value == self.stylesheet_url and "/" + STYLESHEET in self.targets,
                        f"{self.route}: incorrect stylesheet URL {value}")
                self.stylesheets += 1
                continue
            require("?" not in value.split("#", 1)[0], f"{self.route}: unexpected query {value}")
            if tag == "link" and value.startswith("data:image/svg+xml,"):
                continue
            if tag == "a" and value.startswith("mailto:"):
                continue
            target = urlsplit(urljoin(ORIGIN + self.route, value))
            require(target.scheme == "https" and target.netloc == urlsplit(ORIGIN).netloc
                    and target.path in self.targets and target.path != "/" + STYLESHEET,
                    f"{self.route}: external or missing target {value}")
            if tag == "a":
                self.links.add(target.path)


def validate_page(route, text, targets, answers=None, *, stylesheet_url=None):
    hit = FORBIDDEN.search(text)
    require(not hit, f"{route}: forbidden dependency {hit and hit.group()}")
    page = Page(route, targets, stylesheet_url or load_stylesheet()[1])
    page.feed(text)
    page.close()
    require(page.stylesheets == 1, f"{route}: expected one stylesheet")
    require(page.canonicals == [ORIGIN + route], f"{route}: incorrect canonical URL")
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
        json.loads(block)
    require(page.forms == int(answers is not None), f"{route}: unexpected form count")
    if answers is not None:
        match = re.search(r"const quizAnswers = new Map\((\[.*?\n\])\);", text, re.S)
        require(match and json.loads(match[1]) == [[k, v] for k, v in answers.items()]
                and page.questions == list(answers) and "gradePractice(answers)" in text,
                f"{route}: quiz key or questions differ from curriculum")
    return page.links


def render(app, route, release_date, *, stylesheet_url=None):
    with app.test_request_context(route, base_url=ORIGIN):
        g.static_export = True
        g.stylesheet_url = stylesheet_url or load_stylesheet()[1]
        g.release_date = release_date
        response = app.full_dispatch_request()
        require(response.status_code == 200 and "Set-Cookie" not in response.headers,
                f"{route}: HTTP {response.status_code} or unexpected cookie")
        return response.get_data()


def generate(app, release_date):
    routes, quizzes = catalog(app.config["ACADEMY_GRADES"])
    targets = routes | {"/" + f for f in ASSETS + METADATA}
    css, stylesheet_url = load_stylesheet()
    require(not CSS_RESOURCE.search(css.decode("utf-8")), "Unexpected CSS resource")
    output = {STYLESHEET: css}
    graph = {}
    for route in sorted(routes):
        data = render(app, route, release_date, stylesheet_url=stylesheet_url)
        graph[route] = validate_page(route, data.decode(), targets, quizzes.get(route),
                                     stylesheet_url=stylesheet_url)
        output[filename(route)] = data
    seen = set()
    queue = ["/"]
    while queue:
        path = queue.pop()
        if path not in seen:
            seen.add(path)
            queue.extend(graph.get(path, ()))
    require(routes <= seen, f"Unreachable pages: {sorted(routes - seen)[:5]}")
    for name in METADATA:
        data = render(app, "/" + name, release_date, stylesheet_url=stylesheet_url)
        require(not FORBIDDEN.search(data.decode()), f"Dynamic dependency in {name}")
        output[name] = data
    locs = [node.text for node in ET.fromstring(output["sitemap.xml"]).iterfind(".//{*}loc")]
    expected = {ORIGIN + path for path in routes | {"/llms.txt", "/llms-full.txt"}}
    require(len(locs) == len(expected) and set(locs) == expected, "Sitemap mismatch")
    for name in ASSETS:
        if name != STYLESHEET:
            output[name] = (ROOT / name).read_bytes()
    print(f"{len(routes)} pages, {len(quizzes)} quizzes, {sum(map(len, quizzes.values()))} questions")
    return output


def manifest(files):
    return "".join(f"{sha256(files[n]).hexdigest()}  {n}\n" for n in sorted(files)).encode()


def verify(path, files):
    # No extraction, including when checking a corrupt or unexpected archive.
    with ZipFile(path) as archive:
        require(Counter(archive.namelist()) == Counter(files.keys()), "Unexpected, duplicate or missing ZIP entry")
        for info in archive.infolist():
            expected = files[info.filename]
            require(info.file_size == len(expected) and archive.read(info) == expected
                    and (info.external_attr >> 16) & 0o170000 == 0o100000,
                    f"ZIP entry mismatch: {info.filename}")
    require(path.with_suffix(".sha256").read_bytes() == manifest(files), "File manifest mismatch")
    print(f"Verified {len(files)} files. ZIP SHA-256 {sha256(path.read_bytes()).hexdigest()}")


def package(files, folder, release_date):
    folder.mkdir(parents=True, exist_ok=True)
    ledger = manifest(files)
    label = f"standard-bearer-academy-static-{release_date}-{sha256(ledger).hexdigest()[:12]}"
    with TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / (label + ".zip")
        with ZipFile(path, "x") as archive:
            for name in sorted(files):
                info = ZipInfo(name)  # Fixed timestamp, ordering and file modes.
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, files[name], compress_type=ZIP_DEFLATED, compresslevel=9)
        digest = path.with_suffix(".sha256")
        digest.write_bytes(ledger)
        verify(path, files)
        digest.replace(folder / digest.name)
        return path.replace(folder / path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today(), help="Sitemap date (YYYY-MM-DD)")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument("--verify", type=Path, help="Compare an existing ZIP and manifest to this checkout")
    args = parser.parse_args()
    os.environ["ACADEMY_STATIC_BUILD"] = "1"
    os.environ["ACADEMY_ACCESS"] = "closed"
    from app import app
    try:
        stamp = args.date.isoformat()
        files = generate(app, stamp)
        if args.verify:
            verify(args.verify, files)
        else:
            print(package(files, args.output, stamp))
    except (ValueError, KeyError, OSError, ET.ParseError, BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
