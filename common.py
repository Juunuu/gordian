"""Shared boundary validation, independent of semantic producers."""
class MapError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise MapError(message)


