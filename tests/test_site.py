import json
import re
from dataclasses import replace
from itertools import pairwise

import pytest
from pytest import approx

from conftest import ROOT
from lca.cli import main
from lca.report import gather
from lca.site import cases, flow, histogram, waterfall, whole_dots, write_site
from lca.study import load_study


@pytest.fixture(scope="module")
def laptop():
    return load_study(ROOT / "studies" / "laptop")


@pytest.fixture(scope="module")
def facts(laptop):
    return gather(laptop, 200)


@pytest.fixture(scope="module")
def story(laptop, tmp_path_factory):
    folder = tmp_path_factory.mktemp("site")
    return write_site(laptop, [load_study(ROOT / "studies" / "tire")], folder, runs=200)


@pytest.fixture(scope="module")
def page(story):
    return story.parent / "study.html"


def test_waterfall_steps_connect(facts):
    rows = waterfall(facts)
    for before, after in pairwise(rows[:-1]):
        assert after["from"] == approx(before["to"])
    assert rows[-2]["to"] == approx(rows[-1]["to"])
    assert rows[0]["width"] == 100


def test_one_dot_per_kilogram(facts):
    assert whole_dots({"a": 1.6, "b": 1.3, "c": 2.1}) == {"a": 2, "b": 1, "c": 2}
    for width in (900, 360):
        ribbons = flow(facts["results"], width)["ribbons"]
        assert sum(ribbon["dots"] for ribbon in ribbons) == 135
        assert sum(ribbon["kg"] for ribbon in ribbons) == approx(facts["baseline"])


def test_histogram_counts_every_run(facts):
    chart = histogram(facts["spread"])
    assert sum(chart["counts"]) == len(chart["order"]) == 200


def test_scenario_stages_keep_their_labels(laptop, facts, page):
    """The browser gets the stages as a list; as a dictionary they once arrived reordered."""
    text = page.read_text(encoding="utf-8")
    sent = json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>', text, re.DOTALL)[1])
    labels = re.findall(r'<div class="bar"><span>([^<]+)</span>', text.split('id="sure"')[0])
    for case, expected in zip(sent["cases"], cases(laptop, facts), strict=True):
        assert [stage for stage, _ in case["stages"]] == labels
        assert sum(kg for _, kg in case["stages"]) == approx(expected["climate"])
    assert dict(sent["cases"][0]["stages"])["Component"] == approx(89.74, abs=0.005)


@pytest.mark.parametrize(("name", "scripts"), [("index.html", 3), ("study.html", 2)])
def test_page_is_self_contained_and_careful(story, name, scripts):
    text = (story.parent / name).read_text(encoding="utf-8")
    assert not re.findall(r'(?:src|@import|url\()\s*=?\s*["\']?https?:', text)
    assert "<link" not in text
    # The data and the page's own script; the story also says early on that scripts work.
    assert text.count("<script") == scripts
    lowered = text.lower()
    assert "compliant" not in lowered and "certified" not in lowered
    for supplier in ("CATL", "Foxconn", "Hydro"):
        assert supplier not in text


def test_every_local_link_exists(page):
    linked = set()
    for file in (page, page.parent / "index.html", page.parent / "download.html"):
        text = file.read_text(encoding="utf-8")
        links = [link for link in re.findall(r'href="([^"]+)"', text) if "://" not in link]
        for link in links:
            name, _, place = link.partition("#")
            target = page.parent / name if name else file
            assert target.exists(), link
            assert not place or f'id="{place}"' in target.read_text(encoding="utf-8"), link
        linked.update(links)
    assert {"study.html", "report.html", "tire/report.html", "download.html", "lca-blank.xlsx", "lca-laptop.xlsx",
            "lca-program.zip"} <= linked


def test_the_download_page_is_careful(page):
    text = (page.parent / "download.html").read_text(encoding="utf-8")
    assert "<script" not in text and "<link" not in text
    assert "cannot make a study compliant" in text
    assert "86 factors with their sources" in text and "in 28 countries" in text


def test_other_products_are_refused_politely(tmp_path, capsys):
    bottle = str(ROOT / "studies" / "bottle")
    assert main(["site", bottle, "--out", str(tmp_path / "site"), "--runs", "10"]) == 1
    assert "scenarios" in capsys.readouterr().err
    assert not (tmp_path / "site").exists()


def test_the_navigation_leads_somewhere(page):
    text = page.read_text(encoding="utf-8")
    bar = re.search(r'<nav class="contents".*?</nav>', text, re.DOTALL)[0]
    targets = re.findall(r'href="#(\w+)"', bar)
    assert len(targets) >= 5
    assert all(f'<section id="{name}"' in text for name in targets)


def test_no_iso_sentence_without_a_functional_unit(laptop):
    assert gather(laptop, runs=10)["follows_iso"]
    unstated = replace(laptop, info={**laptop.info, "functional_unit": ""})
    assert not gather(unstated, runs=10)["follows_iso"]


def test_the_story_has_a_scene_for_every_part_and_a_card_for_every_button(story):
    text = story.read_text(encoding="utf-8")
    sent = json.loads(re.search(r'<script id="data"[^>]*>(.*?)</script>', text, re.DOTALL)[1])
    beats = re.findall(r'<section class="beat[^"]*" id="(\w+)"', text)
    assert [scene["id"] for scene in sent["scenes"]] == beats
    buttons = re.findall(r'data-card="(\w+)"', text)
    layers = re.findall(r'data-(?:layer|block)="(\w+)"', text)
    assert len(buttons) == 5 + 3 + 2  # buttons, words in the text, guides through the layers
    assert all(f'id="card-{name}"' in text for name in buttons + layers)
    # Without JavaScript every part shows its own finished drawing.
    assert text.count("<noscript><svg") + text.count("<noscript>\n<svg") == len(beats)


def test_the_story_text_stays_while_the_reader_scrolls(story):
    """The text once slid away and faded while the drawing stayed."""
    text = story.read_text(encoding="utf-8")
    beats = re.findall(r'<section class="beat.*?</section>', text, re.DOTALL)
    assert all('<div class="words">' in beat for beat in beats)
    assert re.search(r"\.js \.words \{ position: sticky;", text)
    styles = text.split("</style>")[0].split("<style>")[1]
    hidden = [rule for rule in re.findall(r"[^{}]+\{[^{}]*\}", styles) if ":not(.seen)" in rule]
    assert hidden and not any("opacity" in rule for rule in hidden)


def test_on_a_phone_the_drawing_and_the_text_share_one_screen(story):
    """They were once two boxes with a line between them."""
    text = story.read_text(encoding="utf-8").split("</style>")[0]
    phone = text[text.index("@media (max-width: 48rem)", text.index("share one screen")) :]
    stage = re.findall(r"\.stage \{([^}]*)\}", phone)
    assert stage and not any("border" in rule or "background" in rule for rule in stage)
    assert ".js .stage, .js .beats { grid-area: 1 / 1; }" in phone


def test_the_story_is_short(story):
    """A newcomer reads one idea at a time."""
    text = re.sub(r"<noscript>.*?</noscript>", "", story.read_text(encoding="utf-8"), flags=re.DOTALL)
    for beat in re.findall(r'<section class="beat.*?</section>', text, re.DOTALL):
        said = re.sub(r"<fieldset.*?</fieldset>|<h[12]>.*?</h[12]>|<[^>]+>", " ", beat, flags=re.DOTALL)
        assert len(said.split()) <= 55, said


@pytest.mark.parametrize("name", ["index.html", "study.html", "download.html"])
def test_every_drawn_shape_has_a_colour(story, name):
    """A shape without a style is black. The download page once lost its colours this way."""
    text = (story.parent / name).read_text(encoding="utf-8")
    styles = text.split("</style>")[0]
    shapes = re.findall(r'<(?:rect|polygon|circle)[^>]*class="([^"]+)"', text)
    for shape in set(shapes):
        assert any(re.search(rf"\.{word}\b[^{{]*{{[^}}]*fill:", styles) for word in shape.split()), shape
