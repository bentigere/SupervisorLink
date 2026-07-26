"""A minimal WSGI test client (built only on the standard library) so the
test suite has no dependency on pytest, Flask or Werkzeug being installed."""

import io
from urllib.parse import urlencode


class TestClient:
    def __init__(self, app):
        self.app = app
        self.cookie = None

    def _call(self, method, path, data=None):
        query_string = ""
        body = b""
        extra_headers = {}

        if "?" in path:
            path, query_string = path.split("?", 1)

        if data is not None:
            encoded = urlencode(data)
            if method == "GET":
                query_string = encoded
            else:
                body = encoded.encode("utf-8")
                extra_headers["CONTENT_LENGTH"] = str(len(body))
                extra_headers["CONTENT_TYPE"] = "application/x-www-form-urlencoded"

        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path,
            "QUERY_STRING": query_string,
            "wsgi.input": io.BytesIO(body),
            "wsgi.errors": io.StringIO(),
            "SERVER_NAME": "localhost",
            "SERVER_PORT": "80",
        }
        environ.update(extra_headers)
        if self.cookie:
            environ["HTTP_COOKIE"] = self.cookie

        captured = {}

        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = headers

        body_iter = self.app(environ, start_response)
        captured["body"] = b"".join(body_iter)

        for key, value in captured["headers"]:
            if key.lower() == "set-cookie":
                self.cookie = value.split(";")[0]

        return captured

    def get(self, path):
        return self._call("GET", path)

    def post(self, path, data=None):
        return self._call("POST", path, data=data or {})

    def _follow(self, result):
        hops = 0
        while result["status"].startswith("3") and hops < 5:
            headers = dict(result["headers"])
            result = self.get(headers["Location"])
            hops += 1
        return result

    def get_follow(self, path):
        return self._follow(self.get(path))

    def post_follow(self, path, data=None):
        return self._follow(self.post(path, data=data))
