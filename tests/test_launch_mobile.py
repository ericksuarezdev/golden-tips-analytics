"""Check the public mobile theme and real navigation without provider traffic."""
import os
import unittest
from html.parser import HTMLParser
from unittest.mock import patch
from werkzeug.test import Client
from run import app

class MobileLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_dock = False
        self.urls = []
        self.active = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "nav" and "journey-dock" in attrs.get("class", "").split():
            self.in_dock = True
        if self.in_dock and tag == "a":
            self.urls.append(attrs.get("href"))
            if attrs.get("aria-current") == "page":
                self.active.append(attrs.get("href"))
    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_dock = False

class LaunchMobileTests(unittest.TestCase):
    def setUp(self):
        self.client = Client(app)
        env = patch.dict(os.environ, RENDER="false")
        env.start()
        self.addCleanup(env.stop)

    def test_home_and_asset(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'class="golden-mobile"', home.data)
        self.assertIn(b'/archivo/golden-mobile.css', home.data)
        asset = self.client.get("/archivo/golden-mobile.css")
        self.assertEqual(asset.status_code, 200)
        self.assertIn("text/css", asset.content_type)
        self.assertIn(b"--golden-accent: #E8BD59", asset.data)
        self.assertIn(b"min-height: 48px", asset.data)
        self.assertEqual(self.client.get("/archivo/../.env").status_code, 404)

    def test_matchday_navigation(self):
        for league in ("nba", "epl", "laliga"):
            with self.subTest(league=league):
                page = self.client.get("/jornada/?liga="+league)
                self.assertEqual(page.status_code, 200)
                self.assertIn(b"/archivo/golden-mobile.css", page.data)
                links = MobileLinks()
                links.feed(page.get_data(as_text=True))
                self.assertEqual(len(links.urls), 5)
                self.assertEqual(links.active, ["/jornada/?liga="+league])
                self.assertIn("/jornada/?liga=nba", links.urls)
                self.assertIn("/copas/", links.urls)
                self.assertEqual(links.urls[0], "/?sport=nba" if league == "nba" else "/")
