"""Movements, one file per sport."""


def movement(sport: str):
    """The module of a sport and the function that builds its movement."""
    if sport == "cycling":
        from . import cycling
        return cycling, cycling.ride
    if sport == "running":
        from . import running
        return running, running.run
    if sport == "squat":
        from . import squat
        return squat, squat.squat
    raise ValueError(f"no movement yet for {sport}")
