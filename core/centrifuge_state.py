"""Small compatibility helper for Centrifuge Python SDK connection states."""


def get_centrifuge_state(client) -> str:
    """Return connected/connecting/disconnected without assuming a .connected property."""
    raw_state = getattr(client, "state", None)
    state = getattr(raw_state, "value", raw_state)
    if isinstance(state, str):
        normalized = state.strip().lower()
        if normalized in {"connected", "connecting", "disconnected"}:
            return normalized

    # Compatibility for older SDK versions and simple test doubles.
    connected = getattr(client, "connected", None)
    if connected is True:
        return "connected"
    if connected is False:
        return "disconnected"
    return "unknown"
