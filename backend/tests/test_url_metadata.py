import socket

import httpx
import pytest

from app.services.url_metadata import (
    UrlMetadataError,
    _build_pinned_request_target,
    fetch_url_metadata,
    parse_html_metadata,
    validate_public_url,
)


def test_parse_html_metadata_course_with_json_ld():
    html = """
    <html>
      <head>
        <title>Building AI Agents - DeepLearning.AI</title>
        <meta property="og:title" content="Building AI Agents" />
        <meta property="og:description" content="Hands-on course on autonomous agents." />
        <meta property="og:site_name" content="DeepLearning.AI" />
        <script type="application/ld+json">
          {
            "@context": "https://schema.org",
            "@type": "Course",
            "name": "Building AI Agents",
            "provider": {"@type": "Organization", "name": "DeepLearning.AI"},
            "timeRequired": "PT2H30M",
            "keywords": "AI, Agents, Python"
          }
        </script>
      </head>
      <body>Hello</body>
    </html>
    """
    meta = parse_html_metadata(
        html,
        original_url="https://www.deeplearning.ai/short-courses/building-ai-agents/",
        final_url="https://www.deeplearning.ai/short-courses/building-ai-agents/",
    )
    assert meta.title == "Building AI Agents"
    assert meta.description == "Hands-on course on autonomous agents."
    assert meta.creator == "DeepLearning.AI"
    assert meta.suggested_category == "course"
    assert meta.estimated_minutes == 150
    assert meta.tags == ["ai", "agents", "python"]


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "http://localhost:8000/health",
        "http://127.0.0.1:5432/",
        "http://169.254.169.254/computeMetadata/v1/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://10.0.0.1/admin",
        "http://192.168.1.1/",
        "http://172.16.0.1/",
        "http://[::1]:8000/",
        "http://service.internal/",
        "http://localhost./",
        "http://metadata.google.internal./computeMetadata/v1/",
        "https://example.com:6379/",
        "https://user:pass@example.com/course",
    ],
)
def test_validate_public_url_blocks_ssrf_targets(bad_url):
    with pytest.raises(UrlMetadataError):
        validate_public_url(bad_url)


def test_build_pinned_request_target_pins_ip_and_sni():
    req_url, headers, extensions = _build_pinned_request_target(
        "https://courses.example.com/path?a=1",
        "courses.example.com",
        "93.184.216.34",
        443,
    )
    assert req_url == "https://93.184.216.34/path?a=1"
    assert headers == {"Host": "courses.example.com"}
    assert extensions == {"sni_hostname": "courses.example.com"}


def test_validate_public_url_blocks_dns_resolving_to_private_ip(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(UrlMetadataError, match="private or reserved"):
        validate_public_url("https://evil-rebind.example.com/course")


@pytest.mark.anyio
async def test_fetch_url_metadata_success_and_redirect_ssrf_block(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "courses.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        if host == "internal.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.42", port))]
        raise socket.gaierror("unknown host")

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/course":
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=(
                    "<html><head><title>FastAPI Mastery</title>"
                    '<meta name="author" content="Jane Doe">'
                    '<meta name="description" content="Learn FastAPI deeply.">'
                    "</head></html>"
                ),
            )
        if request.url.path == "/redir-private":
            return httpx.Response(
                302,
                headers={"location": "http://internal.example.com/secret"},
            )
        if request.url.path == "/binary":
            return httpx.Response(
                200,
                headers={"content-type": "application/pdf"},
                content=b"%PDF-1.4...",
            )
        if request.url.path == "/bad-charset":
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=bogus-charset-999"},
                content=b"<html><head><title>Fallback Charset</title></head></html>",
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    meta = await fetch_url_metadata("https://courses.example.com/course", transport=transport)
    assert meta.title == "FastAPI Mastery"
    assert meta.creator == "Jane Doe"
    assert meta.description == "Learn FastAPI deeply."

    meta_bad_cs = await fetch_url_metadata(
        "https://courses.example.com/bad-charset", transport=transport
    )
    assert meta_bad_cs.title == "Fallback Charset"

    with pytest.raises(UrlMetadataError, match="private or reserved"):
        await fetch_url_metadata("https://courses.example.com/redir-private", transport=transport)

    with pytest.raises(UrlMetadataError, match="Unsupported content type"):
        await fetch_url_metadata("https://courses.example.com/binary", transport=transport)
