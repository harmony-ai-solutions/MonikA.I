"""Tests for TCP server protocol parsing."""
from harmony_bridge.tcp_server import TCPServer
from harmony_bridge.config import BridgeConfig

def setup_server():
    config = BridgeConfig(config_path="/nonexistent")
    return TCPServer(config, on_message_callback=None)

def test_parse_prefix_only():
    """'chatbot/m' with no body returns None."""
    server = setup_server()
    result = server._parse_message("chatbot/m", client_id=1)
    assert result is None

def test_parse_prefix_with_body():
    """'chatbot/mHello/g0' parses correctly."""
    server = setup_server()
    result = server._parse_message("chatbot/mHello/g0", client_id=1)
    assert result is not None
    assert result["type"] == "text"
    assert result["text"] == "Hello"
    assert result["step"] == 0

def test_parse_body_text():
    """Normal text message parses correctly."""
    server = setup_server()
    result = server._parse_body("Hello Monika/g1", client_id=1)
    assert result["type"] == "text"
    assert result["text"] == "Hello Monika"
    assert result["step"] == 1

def test_parse_body_voice():
    """begin_record message parses as voice type."""
    server = setup_server()
    result = server._parse_body("begin_record/g0", client_id=1)
    assert result["type"] == "voice"
    assert result["step"] == 0

def test_parse_body_quit():
    """QUIT message parses as quit type."""
    server = setup_server()
    for quit_word in ["QUIT", "EXIT", "STOP", "END", "LEAVE"]:
        result = server._parse_body(f"{quit_word}/g5", client_id=1)
        assert result["type"] == "quit"
        assert result["step"] == 5

def test_parse_body_no_step():
    """Message without /g defaults to step 0."""
    server = setup_server()
    result = server._parse_body("Hello", client_id=1)
    assert result["type"] == "text"
    assert result["text"] == "Hello"
    assert result["step"] == 0
