"""Requests from other websites are refused, and every response has the headers (R11)."""

import pytest

from web.browser import HOST, ORIGIN, PORT, Page
from web.conftest import SAMPLE_FILES, WIRE

HEADERS = {
    "content-security-policy": "default-src 'none'; style-src 'self'; form-action 'self'; "
    "base-uri 'none'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
}


def assert_refused(web, response, status=403):
    page = Page(response)
    assert page.status == status
    assert "refused" in page.text
    assert page.link("Go to the start page") == "/"
    assert "parts.csv" not in page.html and "import 1" not in page.html
    assert not web.workspace.list_running_jobs() and not web.workspace.list_results()


@pytest.mark.parametrize(
    "hosts",
    [
        [HOST, HOST],
        [HOST, "evil.example"],
        ["evil.example"],
        [f"evil.example:{PORT}"],
        ["127.0.0.1"],
        [f"127.0.0.1:{PORT + 1}"],
        [f"127.0.0.1:{PORT}.evil.example"],
        [f"[::1]:{PORT}"],
        [f"0.0.0.0:{PORT}"],
        [""],
    ],
)
def test_ac11_1_wrong_host(ready, hosts):
    web = ready()
    request = web.browser.client.build_request("GET", "/")
    del request.headers["host"]
    request.headers = type(request.headers)(
        [*request.headers.multi_items(), *(("Host", host) for host in hosts)]
    )
    assert_refused(web, web.browser.client.send(request))


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_ac11_1_own_addresses(ready, name):
    host = f"{name}:{PORT}"
    client = ready().browser.client
    assert client.get("/", headers={"Host": host}).status_code == 200
    answer = client.post("/changes", headers={"Host": host, "Origin": f"http://{host}"})
    assert answer.status_code == 400  # it reached the form, which is empty


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "",
        "http://evil.example",
        f"https://{HOST}",
        f"http://127.0.0.1:{PORT + 1}",
        f"http://localhost:{PORT}",
        "http://127.0.0.1",
        f"{ORIGIN}/",
    ],
)
@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "OPTIONS"])
def test_ac11_2_a_change_needs_our_own_origin(ready, origin, method):
    web = ready()
    headers = {} if origin is None else {"Origin": origin}
    assert_refused(web, web.browser.client.request(method, "/import", headers=headers))


def test_ac11_2_two_origins(ready):
    web = ready()
    headers = [("Origin", ORIGIN), ("Origin", "http://evil.example")]
    assert_refused(web, web.browser.client.post("/changes", headers=headers, data=WIRE))


@pytest.mark.parametrize("site", ["cross-site", "same-site", "", "unknown"])
@pytest.mark.parametrize("address", ["/", "/style.css", "/unknown"])
def test_ac11_3_requests_from_other_sites(ready, site, address):
    web = ready()
    headers = {"Sec-Fetch-Site": site, "Origin": ORIGIN}
    assert_refused(web, web.browser.client.get(address, headers=headers))
    assert_refused(web, web.browser.client.post(address, headers=headers))
    for allowed in ("same-origin", "none"):
        assert web.browser.client.get("/", headers={"Sec-Fetch-Site": allowed}).status_code == 200


def test_ac11_a_refused_request_is_not_read(start_app):
    """The answer is there before the body, which is then thrown away up to a limit.

    This request also has no `Host`, which the test client would add (AC11.1).
    """
    import asyncio

    from change_impact.web import request_checks

    events = []
    chunk = bytes(1024 * 1024)

    async def receive():
        events.append("read")
        return {"type": "http.request", "body": chunk, "more_body": True}  # without an end

    async def send(message):
        events.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/import",
        "headers": [(b"transfer-encoding", b"chunked")],
    }
    web = start_app()
    asyncio.run(web.app(scope, receive, send))
    start, page, *middle, end = events
    assert start["status"] == 403 and page["body"].endswith(b"</html>")
    assert (b"connection", b"close") in start["headers"]
    assert set(middle) == {"read"}
    assert len(middle) == request_checks.MAX_DISCARDED_BYTES // len(chunk) + 1 == 301
    assert end == {"type": "http.response.body", "body": b"", "more_body": False}
    assert not list(web.workspace.upload_folder.iterdir())


def test_ac11_4_no_get_request_changes_anything(ready, prepare, check_wire):
    from sample_answers import request_text

    web = ready()
    result = check_wire(web)
    preparation = prepare(web, request_text("ECR-001"))
    paths = [route.path for route in web.app._app.routes if "POST" in route.methods]
    assert len(paths) == 8
    for path in paths:
        for page in (result, preparation):
            reference = page.path.split("/")[2]
            answer = web.browser.get(path.replace("{reference}", reference))
            assert answer.status in (200, 404, 405), path
    assert not web.sent()
    assert web.workspace.current_import().number == 1
    assert len(web.workspace.list_results()) == 1
    assert web.browser.get(preparation.path).has_button("Send")


def test_ac11_5_headers_of_every_response(ready, check_wire):
    web = ready()
    client = web.browser.client
    result = check_wire(web).path
    own = {"Origin": ORIGIN}
    responses = [
        client.get("/"),
        client.get("/style.css"),
        client.get(f"{result}/download"),
        client.get("/unknown"),
        client.get("/docs"),
        client.delete("/", headers=own),
        client.post("/changes", headers=own),
        client.post("/import", headers=own, content=b"x" * 200_000_000),
        client.post(f"{result}/find", data={"number": "FG-1001"}, headers=own),
        client.post(
            f"{result}/find", data={"number": "FG-1001"}, headers=own, follow_redirects=False
        ),
        client.get("/", headers={"Host": "evil.example"}),
        client.get("/", headers=own | {"Sec-Fetch-Site": "cross-site"}),
    ]
    codes = [response.status_code for response in responses]
    assert codes == [200, 200, 200, 404, 404, 405, 400, 413, 200, 303, 403, 403]
    for response in responses:
        for name, value in HEADERS.items():
            assert response.headers.get_list(name) == [value]
        is_stylesheet = response.headers["content-type" if response.content else "location"]
        cache = "no-cache" if is_stylesheet.startswith("text/css") else "no-store"
        assert response.headers.get_list("cache-control") == [cache]
        assert not [name for name in response.headers if name.startswith("access-control")]
        assert "server" not in response.headers


@pytest.mark.parametrize("address", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_ac11_6_no_api_documentation(start_app, address):
    assert start_app().browser.get(address).status == 404


def test_ac11_6_the_stylesheet_loads_nothing(start_app):
    sheet = start_app().browser.client.get("/style.css")
    assert sheet.headers["content-type"] == "text/css; charset=utf-8"
    assert "url(" not in sheet.text and "@import" not in sheet.text


def test_ac2_1_a_real_import_passes_the_checks(start_app):
    web = start_app()
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=SAMPLE_FILES)
    assert page.heading == "Import 1 was saved"
