import base64
import hashlib
from urllib.parse import parse_qs, urlparse

from app.services.mcp_auth import authenticate_mcp_bearer


def _pkce_pair(verifier: str = "a" * 64) -> tuple[str, str]:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def test_oauth_discovery_metadata_endpoints(client):
    res_root = client.get("/.well-known/oauth-protected-resource")
    assert res_root.status_code == 200
    body_root = res_root.json()
    assert body_root["resource"].endswith("/mcp")
    assert body_root["bearer_methods_supported"] == ["header"]
    assert "read" in body_root["scopes_supported"]

    res_mcp = client.get("/.well-known/oauth-protected-resource/mcp")
    assert res_mcp.status_code == 200
    assert res_mcp.json() == body_root

    res_as = client.get("/.well-known/oauth-authorization-server")
    assert res_as.status_code == 200
    as_body = res_as.json()
    assert as_body["authorization_endpoint"].endswith("/oauth/authorize")
    assert as_body["token_endpoint"].endswith("/oauth/token")
    assert as_body["registration_endpoint"].endswith("/oauth/register")
    assert "S256" in as_body["code_challenge_methods_supported"]


def test_oauth_full_pkce_flow_refresh_and_revocation(client, db_session):
    # 1. Dynamic client registration (reject insecure non-localhost HTTP)
    bad_reg = client.post(
        "/oauth/register",
        json={"client_name": "Bad", "redirect_uris": ["http://evil.com/cb"]},
    )
    assert bad_reg.status_code == 400

    reg = client.post(
        "/oauth/register",
        json={
            "client_name": "Claude Web",
            "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
        },
    )
    assert reg.status_code == 201
    assert "client_secret" not in reg.json()
    client_id = reg.json()["client_id"]
    redirect_uri = "https://claude.ai/api/mcp/auth_callback"

    # 2. Authorize redirects to frontend consent screen with signed consent_token
    verifier, challenge = _pkce_pair("test-verifier-0123456789abcdefghijklmnopqrstuvwxyz")
    auth_res = client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": "xyz-state",
            "scope": "read write",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert auth_res.status_code == 302
    loc = urlparse(auth_res.headers["location"])
    assert loc.path == "/mcp/authorize"
    consent_token = parse_qs(loc.query)["consent_token"][0]

    # 3. Frontend loads consent info
    info_res = client.get("/api/v1/mcp/oauth/consent-info", params={"consent_token": consent_token})
    assert info_res.status_code == 200
    assert info_res.json()["client_name"] == "Claude Web"
    assert info_res.json()["redirect_host"] == "claude.ai"

    # 4. Deny returns access_denied redirect URL
    deny_res = client.post("/api/v1/mcp/oauth/deny", json={"consent_token": consent_token})
    assert deny_res.status_code == 200
    assert "error=access_denied" in deny_res.json()["redirect_url"]
    assert "state=xyz-state" in deny_res.json()["redirect_url"]

    # 5. Approve issues authorization code
    approve_res = client.post("/api/v1/mcp/oauth/approve", json={"consent_token": consent_token})
    assert approve_res.status_code == 200
    cb_url = urlparse(approve_res.json()["redirect_url"])
    cb_params = parse_qs(cb_url.query)
    assert cb_params["state"] == ["xyz-state"]
    auth_code = cb_params["code"][0]

    # 6. Wrong PKCE verifier fails
    bad_tok = client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": auth_code,
            "redirect_uri": redirect_uri,
            "code_verifier": "wrong-verifier-0123456789abcdefghijklmnopqrstuvwxyz",
        },
    )
    assert bad_tok.status_code == 400
    assert bad_tok.json()["error"] == "invalid_grant"

    # 7. Valid PKCE verifier exchanges code for access + refresh tokens
    tok_res = client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": auth_code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
    )
    assert tok_res.status_code == 200
    tok_data = tok_res.json()
    access_token = tok_data["access_token"]
    refresh_token = tok_data["refresh_token"]
    assert tok_data["token_type"] == "Bearer"
    assert tok_data["scope"] == "read write"

    # 8. Replay of used code is rejected
    replay = client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "code": auth_code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
    )
    assert replay.status_code == 400

    # 9. Access token authenticates MCP principal
    principal = authenticate_mcp_bearer(db_session, access_token)
    assert principal is not None
    assert principal.client_name == "Claude Web"
    assert principal.can_write is True

    # 10. Refresh token rotates and invalidates old refresh token
    ref_res = client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": refresh_token,
        },
    )
    assert ref_res.status_code == 200
    new_access = ref_res.json()["access_token"]
    assert new_access != access_token

    old_ref_reuse = client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "client_id": client_id,
            "refresh_token": refresh_token,
        },
    )
    assert old_ref_reuse.status_code == 400

    # 11. Settings shows connected client and revoking client invalidates tokens
    settings_res = client.get("/api/v1/mcp/settings")
    assert settings_res.status_code == 200
    clients_list = settings_res.json()["oauth_clients"]
    assert len(clients_list) == 1
    assert clients_list[0]["client_name"] == "Claude Web"

    rev_client = client.delete(f"/api/v1/mcp/clients/{client_id}")
    assert rev_client.status_code == 204
    assert authenticate_mcp_bearer(db_session, new_access) is None


def test_mcp_pat_lifecycle_and_global_flags(client, db_session):
    create_res = client.post(
        "/api/v1/mcp/tokens",
        json={"name": "Gemini CLI", "scope": "read write"},
    )
    assert create_res.status_code == 201
    pat_raw = create_res.json()["token"]
    pat_id = create_res.json()["item"]["id"]
    assert pat_raw.startswith("itera_pat_")

    principal = authenticate_mcp_bearer(db_session, pat_raw)
    assert principal is not None
    assert principal.can_write is True

    # Flip read_only=true -> still authenticates, but can_write becomes False
    ro_res = client.put("/api/v1/mcp/settings", json={"read_only": True})
    assert ro_res.status_code == 200
    assert ro_res.json()["read_only"] is True
    principal_ro = authenticate_mcp_bearer(db_session, pat_raw)
    assert principal_ro is not None
    assert principal_ro.can_write is False

    # Flip enabled=false -> authentication fails
    dis_res = client.put("/api/v1/mcp/settings", json={"enabled": False})
    assert dis_res.status_code == 200
    assert authenticate_mcp_bearer(db_session, pat_raw) is None

    # Re-enable and revoke PAT
    client.put("/api/v1/mcp/settings", json={"enabled": True, "read_only": False})
    # Public /oauth/revoke must NOT revoke PATs
    rev_pat_via_oauth = client.post("/oauth/revoke", data={"token": pat_raw})
    assert rev_pat_via_oauth.status_code == 200
    assert authenticate_mcp_bearer(db_session, pat_raw) is not None

    del_res = client.delete(f"/api/v1/mcp/tokens/{pat_id}")
    assert del_res.status_code == 204
    assert authenticate_mcp_bearer(db_session, pat_raw) is None


def test_mcp_security_hardening_cors_pkce_spoofed_host_and_unapproved_clients(client):
    # 1. Spoofed X-Forwarded-Host must not poison discovery metadata
    res = client.get(
        "/.well-known/oauth-protected-resource",
        headers={"X-Forwarded-Host": 'evil.com",foo="bar'},
    )
    assert res.status_code == 200
    assert "evil.com" not in res.json()["resource"]

    # 2. OPTIONS preflight on /mcp and /.well-known/* succeeds without auth with open CORS
    opt_mcp = client.options("/mcp", headers={"Origin": "https://claude.ai"})
    assert opt_mcp.status_code == 204
    assert opt_mcp.headers.get("access-control-allow-origin") == "*"

    opt_wk = client.options(
        "/.well-known/oauth-protected-resource", headers={"Origin": "https://chatgpt.com"}
    )
    assert opt_wk.status_code == 204
    assert opt_wk.headers.get("access-control-allow-origin") == "*"

    # 3. Unapproved DCR client is hidden from Settings oauth_clients list
    reg = client.post(
        "/oauth/register",
        json={"client_name": "Pending Bot", "redirect_uris": ["https://example.com/cb"]},
    )
    assert reg.status_code == 201
    cid = reg.json()["client_id"]
    assert client.get("/api/v1/mcp/settings").json()["oauth_clients"] == []

    # 4. Non-ASCII PKCE code_verifier returns 400 invalid_grant (not 500)
    _, challenge = _pkce_pair("valid-verifier-0123456789abcdefghijklmnopqrstuvwxyz")
    auth_res = client.get(
        "/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": cid,
            "redirect_uri": "https://example.com/cb",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    consent_token = parse_qs(urlparse(auth_res.headers["location"]).query)["consent_token"][0]
    approve_res = client.post("/api/v1/mcp/oauth/approve", json={"consent_token": consent_token})
    code = parse_qs(urlparse(approve_res.json()["redirect_url"]).query)["code"][0]

    non_ascii = client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": cid,
            "code": code,
            "redirect_uri": "https://example.com/cb",
            "code_verifier": "àèìòù" * 15,
        },
    )
    assert non_ascii.status_code == 400
    assert non_ascii.json()["error"] == "invalid_grant"


def test_oauth_flow_with_unauthenticated_db_sessions(monkeypatch, tmp_path):
    """Ensure public /oauth/* endpoints work when get_db has no pre-bound user_id."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    import app.main as app_main
    from app.core.config import settings
    from app.core.database import Base
    from app.main import app

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    monkeypatch.setattr("app.core.database.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.core.extensions._auth_provider", None)
    monkeypatch.setattr("app.core.extensions._startup_validator", None)
    monkeypatch.setattr(settings, "wiki_storage_backend", "local")
    monkeypatch.setattr(settings, "wiki_local_dir", str(tmp_path / "wiki"))

    app.dependency_overrides.clear()
    try:
        with TestClient(app) as raw_client:
            reg = raw_client.post(
                "/oauth/register",
                json={
                    "client_name": "Google Antigravity",
                    "redirect_uris": ["https://antigravity.google/oauth-callback"],
                },
            )
            assert reg.status_code == 201
            client_id = reg.json()["client_id"]
            redirect_uri = "https://antigravity.google/oauth-callback"

            verifier, challenge = _pkce_pair("fresh-session-verifier-0123456789abcdefghijklmno")
            auth_res = raw_client.get(
                "/oauth/authorize",
                params={
                    "response_type": "code",
                    "client_id": client_id,
                    "redirect_uri": redirect_uri,
                    "state": "s-1",
                    "scope": "read write",
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                },
                follow_redirects=False,
            )
            assert auth_res.status_code == 302
            consent_token = parse_qs(urlparse(auth_res.headers["location"]).query)[
                "consent_token"
            ][0]

            info_res = raw_client.get(
                "/api/v1/mcp/oauth/consent-info", params={"consent_token": consent_token}
            )
            assert info_res.status_code == 200
            assert info_res.json()["mcp_enabled"] is True

            approve_res = raw_client.post(
                "/api/v1/mcp/oauth/approve", json={"consent_token": consent_token}
            )
            assert approve_res.status_code == 200
            code = parse_qs(urlparse(approve_res.json()["redirect_url"]).query)["code"][0]

            tok_res = raw_client.post(
                "/oauth/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": client_id,
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": verifier,
                },
            )
            assert tok_res.status_code == 200
            access_token = tok_res.json()["access_token"]
            refresh_token = tok_res.json()["refresh_token"]

            ref_res = raw_client.post(
                "/oauth/token",
                data={
                    "grant_type": "refresh_token",
                    "client_id": client_id,
                    "refresh_token": refresh_token,
                },
            )
            assert ref_res.status_code == 200
            new_access = ref_res.json()["access_token"]
            new_refresh = ref_res.json()["refresh_token"]
            assert new_access != access_token

            rev_res = raw_client.post("/oauth/revoke", data={"token": new_refresh})
            assert rev_res.status_code == 200
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
