"""A small browser for the tests: it reads pages strictly and submits their forms."""

import asyncio
import secrets
from dataclasses import dataclass, field
from html.parser import HTMLParser

import httpx2
from starlette.testclient import TestClient

PORT = 8000
HOST = f"127.0.0.1:{PORT}"
ORIGIN = f"http://{HOST}"
VOID = {"meta", "link", "br", "input"}


@dataclass(eq=False)
class Element:
    tag: str
    attributes: dict[str, str] = field(default_factory=dict)
    children: list = field(default_factory=list)

    @property
    def text(self) -> str:
        """The text as a reader sees it, with each run of whitespace as one space."""
        return " ".join(self.raw_text.split())

    @property
    def raw_text(self) -> str:
        if self.tag == "br":
            return "\n"
        return "".join(
            child if isinstance(child, str) else child.raw_text for child in self.children
        )

    def all(self, *tags, **attributes):
        """Yield the elements below this one, in the order of the page."""
        for child in self.children:
            if isinstance(child, Element):
                if (not tags or child.tag in tags) and all(
                    child.attributes.get(name) == value for name, value in attributes.items()
                ):
                    yield child
                yield from child.all(*tags, **attributes)

    def one(self, *tags, **attributes):
        found = list(self.all(*tags, **attributes))
        assert len(found) == 1, f"{len(found)} elements {tags} {attributes}"
        return found[0]


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("document")
        self._open = [self.root]

    def handle_starttag(self, tag, attributes):
        names = [name for name, _ in attributes]
        assert len(names) == len(set(names)), f"repeated attribute in {tag}"
        element = Element(tag, {name: value or "" for name, value in attributes})
        self._open[-1].children.append(element)
        if tag not in VOID:
            self._open.append(element)

    def handle_endtag(self, tag):
        assert self._open.pop().tag == tag, f"wrong end tag {tag}"

    def handle_data(self, data):
        # As in a browser, a line break directly after these start tags is not content.
        parent = self._open[-1]
        if parent.tag in ("pre", "textarea") and not parent.children:
            data = data.removeprefix("\n")
        parent.children.append(data)

    def finish(self):
        self.close()
        assert self._open == [self.root], "an element is not closed"
        return self.root


def parse(html):
    builder = _TreeBuilder()
    builder.feed(html)
    return builder.finish()


class Page:
    def __init__(self, response):
        self.response = response
        self.status = response.status_code
        self.path = response.url.raw_path.decode()
        self.html = response.text
        self.root = parse(response.text)

    @property
    def main(self):
        return self.root.one("main")

    @property
    def text(self):
        return self.main.text

    @property
    def heading(self):
        return self.root.one("h1").text

    def section(self, element_id):
        return self.root.one("section", id=element_id)

    def link(self, text):
        """The address of the first link with this text."""
        return next(link for link in self.main.all("a") if link.text == text).attributes["href"]

    def has_button(self, text):
        return any(button.text == text for button in self.main.all("button"))

    def form(self, button):
        return next(
            form
            for form in self.main.all("form")
            if any(item.text == button for item in form.all("button"))
        )


def encode_multipart(fields, files):
    """Encode a form as browsers do. A file is (name, content), and ("", b"") if not chosen."""
    boundary = secrets.token_hex(16)
    pieces = []
    for name, value in fields:
        pieces.append((f'name="{name}"', value.encode()))
    for name, (file_name, content) in files:
        pieces.append((f'name="{name}"; filename="{file_name}"', content))
    body = b"".join(
        f"--{boundary}\r\nContent-Disposition: form-data; {head}\r\n\r\n".encode()
        + content
        + b"\r\n"
        for head, content in pieces
    )
    return body + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def send_in_pieces(app, address, pieces, headers):
    """Send a body without its length, piece by piece, which the test client cannot do."""
    waiting = iter(pieces)
    sent = []

    async def receive():
        piece = next(waiting, None)
        return {"type": "http.request", "body": piece or b"", "more_body": piece is not None}

    async def send(message):
        sent.append(message)

    given = {"Host": HOST, "Origin": ORIGIN, "Transfer-Encoding": "chunked"} | headers
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "path": address,
        "raw_path": address.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(name.lower().encode(), value.encode()) for name, value in given.items()],
    }
    asyncio.run(app(scope, receive, send))
    return Page(
        httpx2.Response(
            sent[0]["status"],
            headers=sent[0]["headers"],
            content=b"".join(message["body"] for message in sent[1:]),
            request=httpx2.Request("POST", ORIGIN + address),
        )
    )


class Browser:
    def __init__(self, app):
        self.client = TestClient(app, base_url=ORIGIN, follow_redirects=True)

    def get(self, address):
        return Page(self.client.get(address))

    def post(self, address, fields=(), files=None):
        """Send a form. It has files if `files` is given."""
        fields = list(fields.items() if isinstance(fields, dict) else fields)
        headers = {"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"}
        if files is None:
            return Page(self.client.post(address, data=dict(fields), headers=headers))
        body, content_type = encode_multipart(fields, list(files.items()))
        headers["Content-Type"] = content_type
        return Page(self.client.post(address, content=body, headers=headers))

    def submit(self, page, button, fields=None, files=None):
        """Fill in a form of the page and choose its button. Other fields keep their values."""
        form = page.form(button)
        values = {}
        chosen = {}
        for item in form.all("input", "select", "textarea"):
            name = item.attributes["name"]
            if item.attributes.get("type") == "file":
                chosen[name] = ("", b"")
            elif item.tag == "select":
                options = list(item.all("option"))
                selected = [one for one in options if "selected" in one.attributes] or options[:1]
                values[name] = selected[0].attributes["value"]
            elif item.tag == "textarea":
                values[name] = item.raw_text.replace("\n", "\r\n")
            else:
                values[name] = item.attributes.get("value", "")
        assert values.keys() >= (fields or {}).keys() and chosen.keys() >= (files or {}).keys()
        values |= fields or {}
        chosen |= files or {}
        is_multipart = form.attributes.get("enctype") == "multipart/form-data"
        assert form.attributes["method"] == "post"
        assert is_multipart or not chosen
        return self.post(form.attributes["action"], values, chosen if is_multipart else None)
