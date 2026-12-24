from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 512 * 1024  # 512 KB
REQUEST_TIMEOUT_SECONDS = 6.0
USER_AGENT = "IteraMetadataBot/1.0 (+https://itera.app)"
_ALLOWED_PORTS = {None, 80, 443}

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "metadata.goog",
}

_COURSE_DOMAINS = (
    "udemy.com",
    "coursera.org",
    "edx.org",
    "deeplearning.ai",
    "pluralsight.com",
    "skillshare.com",
    "udacity.com",
    "domestika.org",
    "frontendmasters.com",
    "egghead.io",
    "scrimba.com",
    "codecademy.com",
    "datacamp.com",
    "fast.ai",
    "khanacademy.org",
    "linkedin.com/learning",
    "masterclass.com",
)
_BOOK_DOMAINS = (
    "goodreads.com",
    "openlibrary.org",
    "storygraph.com",
    "oreilly.com/library",
    "manning.com",
    "pragprog.com",
)
_VIDEO_DOMAINS = ("youtube.com", "youtu.be", "vimeo.com", "ted.com")
_PODCAST_DOMAINS = ("podcasts.apple.com", "open.spotify.com/show", "overcast.fm", "pocketcasts.com")
_GAME_DOMAINS = ("store.steampowered.com", "igdb.com", "howlongtobeat.com", "itch.io")
_MOVIE_DOMAINS = ("imdb.com", "letterboxd.com", "themoviedb.org")

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$",
    re.IGNORECASE,
)


class UrlMetadataError(Exception):
    """Raised when URL validation, SSRF protection, or fetching fails."""


@dataclass
class UrlMetadata:
    url: str
    final_url: str
    title: str | None = None
    description: str | None = None
    creator: str | None = None
    site_name: str | None = None
    suggested_category: str | None = None
    estimated_minutes: int | None = None
    tags: list[str] = field(default_factory=list)


def _is_ip_public(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return False
    return addr.is_global


def _parse_and_check_url_basics(raw_url: str) -> tuple[str, Any, str, int]:
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise UrlMetadataError("URL cannot be empty")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise UrlMetadataError("Only http and https URLs are allowed")
    if parsed.username is not None or parsed.password is not None:
        raise UrlMetadataError("URLs with embedded credentials are not allowed")
    try:
        port = parsed.port
    except ValueError as exc:
        raise UrlMetadataError("Invalid port in URL") from exc
    if port not in _ALLOWED_PORTS:
        raise UrlMetadataError("Only standard HTTP(S) ports 80 and 443 are allowed")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UrlMetadataError("URL must include a valid hostname")
    if (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise UrlMetadataError("Target host is not allowed")
    effective_port = port or (443 if parsed.scheme == "https" else 80)
    return cleaned, parsed, hostname, effective_port


def _validate_resolved_ips(hostname: str, addr_infos: list[Any]) -> str:
    resolved_ips = sorted({str(info[4][0]) for info in addr_infos if info and info[4]})
    if not resolved_ips:
        raise UrlMetadataError(f"Hostname resolved to no IP addresses: {hostname}")
    for ip in resolved_ips:
        if not _is_ip_public(ip):
            raise UrlMetadataError("Target host resolves to a private or reserved IP address")
    return resolved_ips[0]


def validate_public_url(raw_url: str) -> str:
    """Validate URL scheme, hostname, port, and resolved IP addresses against SSRF."""
    cleaned, _parsed, hostname, effective_port = _parse_and_check_url_basics(raw_url)

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if not _is_ip_public(hostname):
            raise UrlMetadataError("Target IP address is not publicly routable")
        return cleaned

    try:
        addr_infos = socket.getaddrinfo(hostname, effective_port)
    except socket.gaierror as exc:
        raise UrlMetadataError(f"Could not resolve hostname: {hostname}") from exc

    _validate_resolved_ips(hostname, addr_infos)
    return cleaned


async def resolve_public_url(raw_url: str) -> tuple[str, str, str, int]:
    """Asynchronously validate a URL and return (cleaned_url, hostname, pinned_ip, port)."""
    cleaned, _parsed, hostname, effective_port = _parse_and_check_url_basics(raw_url)

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if not _is_ip_public(hostname):
            raise UrlMetadataError("Target IP address is not publicly routable")
        return cleaned, hostname, hostname, effective_port

    loop = asyncio.get_running_loop()
    try:
        addr_infos = await loop.getaddrinfo(hostname, effective_port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UrlMetadataError(f"Could not resolve hostname: {hostname}") from exc

    pinned_ip = _validate_resolved_ips(hostname, addr_infos)
    return cleaned, hostname, pinned_ip, effective_port


def _build_pinned_request_target(
    url: str, hostname: str, pinned_ip: str, port: int
) -> tuple[str, dict[str, str], dict[str, Any]]:
    """Build IP-pinned request URL, Host header, and TLS SNI extension to prevent DNS rebinding."""
    parsed = urlparse(url)
    ip_host = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
    default_port = 443 if parsed.scheme == "https" else 80
    pinned_netloc = f"{ip_host}:{port}" if port != default_port else ip_host
    pinned_url = urlunparse(parsed._replace(netloc=pinned_netloc))
    host_header = f"{hostname}:{port}" if port != default_port else hostname
    extensions: dict[str, Any] = {}
    if parsed.scheme == "https":
        extensions["sni_hostname"] = hostname
    return pinned_url, {"Host": host_header}, extensions


class _MetadataHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.title_chunks: list[str] = []
        self.meta: dict[str, str] = {}
        self.in_json_ld = False
        self._json_ld_chunks: list[str] = []
        self.json_ld_blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
        if tag_l == "title":
            self.in_title = True
        elif tag_l == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content") or ""
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif tag_l == "script" and attr_map.get("type", "").lower() == "application/ld+json":
            self.in_json_ld = True
            self._json_ld_chunks = []

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "title":
            self.in_title = False
        elif tag_l == "script" and self.in_json_ld:
            self.in_json_ld = False
            raw = "".join(self._json_ld_chunks).strip()
            if raw:
                self.json_ld_blocks.append(raw)
            self._json_ld_chunks = []

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_chunks.append(data)
        elif self.in_json_ld:
            self._json_ld_chunks.append(data)


def _parse_iso_duration_minutes(raw: str | None) -> int | None:
    if not raw or not isinstance(raw, str):
        return None
    m = _ISO_DURATION_RE.match(raw.strip())
    if not m:
        return None
    days = int(m.group("days") or 0)
    hours = int(m.group("hours") or 0)
    minutes = int(m.group("minutes") or 0)
    seconds = int(m.group("seconds") or 0)
    total = days * 1440 + hours * 60 + minutes + (1 if seconds >= 30 else 0)
    return total if 1 <= total <= 10000 else None


def _extract_name_from_jsonld_entity(entity: Any) -> str | None:
    if isinstance(entity, str):
        return entity.strip() or None
    if isinstance(entity, dict):
        name = entity.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    if isinstance(entity, list):
        names = [_extract_name_from_jsonld_entity(item) for item in entity]
        clean = [n for n in names if n]
        if clean:
            return ", ".join(clean[:3])
    return None


def _infer_category_from_url(url: str) -> str | None:
    lower = url.lower()
    if any(dom in lower for dom in _COURSE_DOMAINS):
        return "course"
    if any(dom in lower for dom in _BOOK_DOMAINS):
        return "book"
    if any(dom in lower for dom in _VIDEO_DOMAINS):
        return "video"
    if any(dom in lower for dom in _PODCAST_DOMAINS):
        return "podcast"
    if any(dom in lower for dom in _GAME_DOMAINS):
        return "game"
    if any(dom in lower for dom in _MOVIE_DOMAINS):
        return "movie"
    return None


def parse_html_metadata(html: str, *, original_url: str, final_url: str) -> UrlMetadata:
    """Extract structured OpenGraph, meta, and JSON-LD fields from an HTML document."""
    parser = _MetadataHTMLParser()
    parser.feed(html)

    raw_title = (
        parser.meta.get("og:title")
        or parser.meta.get("twitter:title")
        or " ".join("".join(parser.title_chunks).split())
        or None
    )
    description = (
        parser.meta.get("og:description")
        or parser.meta.get("description")
        or parser.meta.get("twitter:description")
        or None
    )
    site_name = parser.meta.get("og:site_name") or None
    creator = parser.meta.get("author") or None
    suggested_category = _infer_category_from_url(final_url) or _infer_category_from_url(
        original_url
    )
    estimated_minutes: int | None = None
    tags: list[str] = []

    ld_type_to_category = {
        "course": "course",
        "learningresource": "course",
        "book": "book",
        "audiobook": "book",
        "videoobject": "video",
        "movie": "movie",
        "tvseries": "series",
        "podcastseries": "podcast",
        "podcastepisode": "podcast",
        "videogame": "game",
    }

    for block in parser.json_ld_blocks[:5]:
        try:
            parsed_ld = json.loads(block)
        except json.JSONDecodeError:
            continue
        nodes: list[dict[str, Any]] = []
        if isinstance(parsed_ld, dict):
            if isinstance(parsed_ld.get("@graph"), list):
                nodes.extend(n for n in parsed_ld["@graph"] if isinstance(n, dict))
            nodes.append(parsed_ld)
        elif isinstance(parsed_ld, list):
            nodes.extend(n for n in parsed_ld if isinstance(n, dict))

        for node in nodes:
            raw_type = node.get("@type")
            types = (
                [raw_type]
                if isinstance(raw_type, str)
                else (raw_type if isinstance(raw_type, list) else [])
            )
            for t in types:
                mapped = ld_type_to_category.get(str(t).lower())
                if mapped and suggested_category is None:
                    suggested_category = mapped
            if not raw_title and isinstance(node.get("name"), str) and node["name"].strip():
                raw_title = node["name"].strip()
            if (
                not description
                and isinstance(node.get("description"), str)
                and node["description"].strip()
            ):
                description = node["description"].strip()
            if not creator:
                creator = _extract_name_from_jsonld_entity(
                    node.get("author") or node.get("creator") or node.get("provider")
                )
            if estimated_minutes is None:
                estimated_minutes = _parse_iso_duration_minutes(
                    node.get("timeRequired") or node.get("duration")
                )
            keywords = node.get("keywords")
            if isinstance(keywords, str):
                tags.extend(k.strip().lower() for k in keywords.split(",") if k.strip())
            elif isinstance(keywords, list):
                tags.extend(str(k).strip().lower() for k in keywords if str(k).strip())

    if not creator and site_name:
        creator = site_name

    # Deduplicate tags preserving order
    dedup_tags: list[str] = []
    seen: set[str] = set()
    for t in tags:
        cleaned = " ".join(t.split())[:50]
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            dedup_tags.append(cleaned)

    return UrlMetadata(
        url=original_url,
        final_url=final_url,
        title=raw_title[:500] if raw_title else None,
        description=description[:1500] if description else None,
        creator=creator[:250] if creator else None,
        site_name=site_name[:120] if site_name else None,
        suggested_category=suggested_category,
        estimated_minutes=estimated_minutes,
        tags=dedup_tags[:8],
    )


async def fetch_url_metadata(
    raw_url: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> UrlMetadata:
    """Safely fetch a public webpage and extract metadata with DNS-rebinding & SSRF protection."""
    current_url, hostname, pinned_ip, port = await resolve_public_url(raw_url)

    client_kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(REQUEST_TIMEOUT_SECONDS),
        "follow_redirects": False,
        "trust_env": False,
        "headers": {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
        },
    }
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                if transport is None:
                    req_url, extra_headers, extensions = _build_pinned_request_target(
                        current_url, hostname, pinned_ip, port
                    )
                else:
                    req_url, extra_headers, extensions = current_url, {}, {}

                async with client.stream(
                    "GET", req_url, headers=extra_headers, extensions=extensions
                ) as resp:
                    if resp.status_code in {301, 302, 303, 307, 308}:
                        location = resp.headers.get("location")
                        if not location:
                            raise UrlMetadataError("Redirect response missing Location header")
                        next_url = urljoin(current_url, location)
                        current_url, hostname, pinned_ip, port = await resolve_public_url(next_url)
                        continue

                    if resp.status_code >= 400:
                        raise UrlMetadataError(f"Remote page returned HTTP {resp.status_code}")

                    content_type = resp.headers.get("content-type", "").lower()
                    if content_type and "html" not in content_type and "xml" not in content_type:
                        raise UrlMetadataError(
                            f"Unsupported content type for metadata extraction: {content_type}"
                        )

                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in resp.aiter_bytes():
                        total += len(chunk)
                        if total > MAX_RESPONSE_BYTES:
                            chunks.append(chunk[: MAX_RESPONSE_BYTES - (total - len(chunk))])
                            break
                        chunks.append(chunk)

                    raw_bytes = b"".join(chunks)
                    encoding = resp.encoding or "utf-8"
                    try:
                        html = raw_bytes.decode(encoding, errors="replace")
                    except LookupError:
                        html = raw_bytes.decode("utf-8", errors="replace")
                    return parse_html_metadata(
                        html, original_url=raw_url.strip(), final_url=current_url
                    )
            except UrlMetadataError:
                raise
            except httpx.HTTPError as exc:
                raise UrlMetadataError(f"Failed to fetch URL: {exc}") from exc

    raise UrlMetadataError("Too many redirects while fetching URL")
