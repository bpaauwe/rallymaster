"""Stylesheet links that change when the file does: url_for('static', ...) plus ?v=<first 10 hex of the
file's hash>, so a browser, or a phone's service worker, fetches a restyled site.css instead of keeping
an old copy that lacks newer color tokens. Use {{ css_url('site.css') }} in templates."""
import hashlib
import os

from flask import current_app, url_for

_seen = {}


def version(filename):
    path = os.path.join(current_app.static_folder, filename)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    key = (path, mtime)
    if key not in _seen:
        with open(path, "rb") as f:
            _seen[key] = hashlib.sha256(f.read()).hexdigest()[:10]
    return _seen[key]


def css_url(filename):
    v = version(filename)
    return url_for("static", filename=filename, v=v) if v else url_for("static", filename=filename)
