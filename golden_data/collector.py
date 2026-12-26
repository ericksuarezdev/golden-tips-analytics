"""Collect explicitly reviewed public HTTPS datasets; no automatic approval."""
import json
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser
from golden_data.policy import Permissions, require

MAX_BYTES = 5 * 1024 * 1024
AGENT = "GoldenDataCollector/1.0"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

@dataclass(frozen=True)
class ReviewedSource:
    url: str
    permissions: Permissions
    automated_access: bool = False

def _read(url):
    req = Request(url, headers={"User-Agent": AGENT})
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Dataset exceeds size limit")
    return data

def collect_json(source, environment):
    operation = {"lab":"research","production":"publish"}[environment]
    require(source.permissions, operation, environment)
    if not source.automated_access:
        raise PermissionError("Automated access not reviewed")
    url = urlsplit(source.url)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.port not in (None,443):
        raise ValueError("Expected reviewed public HTTPS URL")
    # Sources must be configured by trusted administrators, never by public users.
    robots = RobotFileParser()
    robots.parse(_read("https://" + url.netloc + "/robots.txt").decode("utf-8").splitlines())
    if not robots.can_fetch(AGENT, source.url):
        raise PermissionError("Automated access disallowed by robots policy")
    return json.loads(_read(source.url))
