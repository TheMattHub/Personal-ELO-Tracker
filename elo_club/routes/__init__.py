from . import (
    account,
    auth,
    challenges,
    coffee,
    demo,
    exchange,
    groups,
    matches,
    members,
    play,
    seasons,
    stats,
    system,
    teams,
    tournaments,
)

ALL_ROUTES = (
    auth,
    demo,
    account,
    system,
    groups,
    members,
    matches,
    play,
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
