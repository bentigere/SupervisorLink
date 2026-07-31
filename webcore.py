"""A tiny WSGI micro-framework: URL routing, request parsing and response
building. Deliberately framework-free (no Flask/Werkzeug) so the app has
zero third-party runtime dependencies beyond Jinja2 for templates."""

import re
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlencode

CONVERTERS = {
    "int": (r"\d+", int),
    "str": (r"[^/]+", str),
}

ROUTE_PARAM_RE = re.compile(r"<(?:(\w+):)?(\w+)>")


def compile_pattern(pattern):
    """Turn a Flask-style pattern like /staff/areas/<int:area_id>/edit into a
    compiled regex plus a map of parameter name -> converter function."""
    converters = {}

    def replace(match):
        conv_name = match.group(1) or "str"
        param_name = match.group(2)
        regex, _ = CONVERTERS[conv_name]
        converters[param_name] = CONVERTERS[conv_name][1]
        return f"(?P<{param_name}>{regex})"

    regex_pattern = "^" + ROUTE_PARAM_RE.sub(replace, pattern) + "$"
    return re.compile(regex_pattern), converters


class Route:
    def __init__(self, method, pattern, endpoint, handler):
        self.method = method
        self.pattern = pattern
        self.endpoint = endpoint
        self.handler = handler
        self.regex, self.converters = compile_pattern(pattern)

    def match(self, method, path):
        if method != self.method:
            return None
        m = self.regex.match(path)
        if not m:
            return None
        return {name: self.converters[name](value) for name, value in m.groupdict().items()}

    def build_url(self, **kwargs):
        url = self.pattern
        for name in list(kwargs.keys()):
            placeholder_re = re.compile(r"<(?:\w+:)?" + re.escape(name) + r">")
            if placeholder_re.search(url):
                url = placeholder_re.sub(str(kwargs.pop(name)), url)
        if kwargs:
            url += "?" + urlencode(kwargs)
        return url


class Router:
    def __init__(self):
        self.routes = []

    def add(self, method, pattern, endpoint, handler):
        self.routes.append(Route(method, pattern, endpoint, handler))

    def match(self, method, path):
        for route in self.routes:
            kwargs = route.match(method, path)
            if kwargs is not None:
                return route, kwargs
        return None, None

    def url_for(self, endpoint, **kwargs):
        for route in self.routes:
            if route.endpoint == endpoint:
                return route.build_url(**kwargs)
        raise ValueError(f"No route registered for endpoint '{endpoint}'")


class Request:
    def __init__(self, environ):
        self.environ = environ
        self.method = environ["REQUEST_METHOD"]
        self.path = environ.get("PATH_INFO") or "/"
        self.query = parse_qs(environ.get("QUERY_STRING", ""))

        self.cookies = SimpleCookie()
        if environ.get("HTTP_COOKIE"):
            self.cookies.load(environ["HTTP_COOKIE"])

        self.form = {}
        if self.method == "POST":
            try:
                length = int(environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                length = 0
            raw = environ["wsgi.input"].read(length) if length else b""
            body = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            self.form = {k: v[0] for k, v in parse_qs(body).items()}

    def args_get(self, key, default=""):
        values = self.query.get(key)
        return values[0] if values else default

    def form_get(self, key, default=""):
        return self.form.get(key, default)

    def cookie_get(self, key):
        if key in self.cookies:
            return self.cookies[key].value
        return None


class Response:
    def __init__(self, body="", status="200 OK", headers=None):
        self.body = body
        self.status = status
        self.headers = headers or [("Content-Type", "text/html; charset=utf-8")]

    def set_cookie(self, key, value, max_age=None):
        cookie = f"{key}={value}; Path=/; HttpOnly"
        if max_age is not None:
            cookie += f"; Max-Age={max_age}"
        self.headers.append(("Set-Cookie", cookie))


def redirect(location, status="302 Found"):
    return Response(body="", status=status, headers=[("Location", location)])

