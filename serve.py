#!/usr/bin/env python3
"""Hardened static server for isitgoingtorain.app on CHONK (:9007).
Replaces bare `python3 -m http.server` so dotfiles, .git, markdown, python,
and directory listings are never exposed, plain HTTP & www. 301-redirect to
https://isitgoingtorain.app, bad bots get 403, and full security headers ship.
"""
import os
import re
import sys
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "9007"))
HOST = os.environ.get("HOST", "127.0.0.1")

GOOD_BOT_RE = re.compile(
    r"googlebot|google-inspectiontool|storebot-google|bingbot|msnbot|applebot(?!-extended)|"
    r"duckduckbot|kagi|teclis|marginalia|qwant|mojeek|seznam|naver|yeti|brave|yandexbot|"
    r"facebookexternalhit|facebot|meta-externalfetcher|twitterbot|discordbot|slackbot|"
    r"telegrambot|whatsapp|linkedinbot|pinterest|redditbot|bluesky|cardyb|mastodon|signal|"
    r"embedly|iframely|oembed|skypeuripreview|snapchat|bingpreview|oai-searchbot|chatgpt-user|"
    r"perplexitybot|perplexity-user|claude-searchbot|claude-user|duckassistbot|mistralai-user|"
    r"indexnow|chrome-lighthouse|pagespeed|playwright|curl",
    re.I,
)
BAD_BOT_RE = re.compile(
    r"gptbot|claudebot|anthropic-ai|claude-web|ccbot|bytespider|google-extended|applebot-extended|"
    r"meta-externalagent|facebookbot|amazonbot|amzn-searchbot|diffbot|omgili|cohere-ai|"
    r"mistralai-training|youbot|ai2bot|imagesiftbot|webzio|timpibot|pangubot|img2dataset|kimibot|"
    r"awariobot|awariosmartbot|awariorssbot|turnitinbot|magpie-crawler|ahrefsbot|semrushbot|"
    r"mj12bot|dotbot|blexbot|dataforseobot|serpstatbot|barkrowler|seekportbot|zoominfobot|"
    r"petalbot|baiduspider|sogou|yisouspider|httrack|webcopier|scrapy|zgrab|masscan|nuclei|"
    r"nikto|sqlmap|wpscan|gobuster|ffuf|acunetix|censys|shodan",
    re.I,
)
BLOCKED_PATH_RE = re.compile(
    r"(^|/)\.|"
    r"^/(wp-admin|wp-login|wp-content|wp-includes|xmlrpc\.php|wp-json|phpmyadmin|pma|adminer|cgi-bin|boaform|actuator|solr|telescope|serve\.py|CNAME|LICENSE|README\.md|SECURITY\.md)|"
    r"\.(php|phtml|asp|aspx|jsp|cgi|sql|bak|md|py|ya?ml)$",
    re.I,
)


class PerimeterStaticHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, fmt, *args):
        return

    def end_headers(self):
        self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(self), payment=(), usb=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://hits.madebypablo.app; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: https:; "
            "connect-src 'self' https://api.open-meteo.com https://geocoding-api.open-meteo.com https://wttr.in https://hits.madebypablo.app; "
            "manifest-src 'self'; worker-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'",
        )
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        """Serve themed 404.html for human browser misses instead of bare Python error HTML."""
        if code in (404, 500):
            err_path = os.path.join(ROOT, "404.html")
            if os.path.isfile(err_path):
                with open(err_path, "rb") as f:
                    body = f.read()
                if code == 500:
                    body = body.replace(
                        b"404 \xc2\xb7 window weather club",
                        b"500 \xc2\xb7 window weather club",
                    ).replace(
                        b"Clear skies, nothing here.",
                        b"Sky check hit a cloudbank.",
                    )
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Robots-Tag", "noindex, nofollow")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
                return
        super().send_error(code, message, explain)

    def list_directory(self, path):
        self.send_error(404, "Not Found")
        return None

    def _guard(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path or "/"
        decoded_path = urllib.parse.unquote(path)
        host = (self.headers.get("Host") or "").lower()
        is_local = host.startswith("127.0.0.1") or host.startswith("localhost")
        proto = (self.headers.get("X-Forwarded-Proto") or "").lower()

        if not is_local and (proto == "http" or host == "www.isitgoingtorain.app"):
            target = f"https://isitgoingtorain.app{self.path}"
            self.send_response(301)
            self.send_header("Location", target)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True

        if not path.startswith("/.well-known/") and (BLOCKED_PATH_RE.search(path) or BLOCKED_PATH_RE.search(decoded_path)):
            body = b"Not Found\n"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return True

        if path not in ("/robots.txt", "/sitemap.xml") and not path.startswith("/.well-known/"):
            ua = self.headers.get("User-Agent") or ""
            if ua and not GOOD_BOT_RE.search(ua) and BAD_BOT_RE.search(ua):
                body = b"Forbidden\n"
                self.send_response(403)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "private, no-store")
                self.send_header("Vary", "User-Agent")
                self.send_header("X-Robots-Tag", "noindex, nofollow")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)
                return True
        return False

    def do_GET(self):
        if not self._guard():
            super().do_GET()

    def do_HEAD(self):
        if not self._guard():
            super().do_HEAD()


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), PerimeterStaticHandler)
    print(f"isitgoingtorain perimeter server listening on http://{HOST}:{PORT}", file=sys.stderr)
    server.serve_forever()
