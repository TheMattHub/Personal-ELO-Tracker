"""Route collector used by the modules in ``elo_club/routes``.

It works like a Flask blueprint but keeps endpoint names flat, so templates call
``url_for('group_matches')`` whichever file the view lives in.
"""

from __future__ import annotations


class Routes:
    def __init__(self) -> None:
        self._rules: list[tuple[str, object, dict]] = []

    def route(self, rule: str, **options):
        def decorator(view):
            self._rules.append((rule, view, options))
            return view

        return decorator

    def get(self, rule: str, **options):
        return self.route(rule, methods=("GET",), **options)

    def post(self, rule: str, **options):
        return self.route(rule, methods=("POST",), **options)

    def register(self, app) -> None:
        for rule, view, options in self._rules:
            app.add_url_rule(rule, endpoint=view.__name__, view_func=view, **options)
