from . import (
    account,
    auth,
    challenges,
    coffee,
    exchange,
    groups,
    matches,
    members,
    seasons,
    stats,
    system,
    teams,
    tournaments,
)

ALL_ROUTES = (
    auth,
    account,
    system,
    groups,
    members,
    matches,
    seasons,
    stats,
    challenges,
    teams,
    coffee,
    tournaments,
    exchange,
)


def register_routes(app) -> None:
    for module in ALL_ROUTES:
        module.routes.register(app)
