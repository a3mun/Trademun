from enum import Enum
from types import SimpleNamespace

from core.centrifuge_state import get_centrifuge_state


class ClientState(Enum):
    CONNECTED = "connected"
    CONNECTING = "connecting"
    DISCONNECTED = "disconnected"


def test_centrifuge_sdk_state_enum_is_normalized():
    assert get_centrifuge_state(SimpleNamespace(state=ClientState.CONNECTED)) == "connected"
    assert get_centrifuge_state(SimpleNamespace(state=ClientState.CONNECTING)) == "connecting"
    assert get_centrifuge_state(SimpleNamespace(state=ClientState.DISCONNECTED)) == "disconnected"


def test_centrifuge_string_state_is_supported():
    assert get_centrifuge_state(SimpleNamespace(state="DISCONNECTED")) == "disconnected"


def test_legacy_connected_property_is_only_a_fallback():
    assert get_centrifuge_state(SimpleNamespace(connected=True)) == "connected"
    assert get_centrifuge_state(SimpleNamespace(connected=False)) == "disconnected"
    assert get_centrifuge_state(SimpleNamespace()) == "unknown"


def test_realistic_client_without_connected_property_uses_state():
    client = SimpleNamespace(state=ClientState.DISCONNECTED)
    assert not hasattr(client, "connected")
    assert get_centrifuge_state(client) == "disconnected"
