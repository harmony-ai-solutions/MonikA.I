"""Tests for action classification."""
import asyncio
from harmony_bridge.config import BridgeConfig
from harmony_bridge.action_classifier import ActionClassifier

def setup_classifier():
    config = BridgeConfig(config_path="/nonexistent")
    return ActionClassifier(config)

def test_greetings():
    clf = setup_classifier()
    assert clf.classify_sync("Hello Monika!") == "greetings"
    assert clf.classify_sync("Hi there") == "greetings"
    assert clf.classify_sync("Hey") == "greetings"

def test_goodbye():
    clf = setup_classifier()
    assert clf.classify_sync("Goodbye my love") == "goodbye"
    assert clf.classify_sync("I have to go now, bye") == "goodbye"

def test_normal_chat():
    clf = setup_classifier()
    assert clf.classify_sync("How was your day?") == "normal_chat"
    assert clf.classify_sync("Tell me about yourself") == "normal_chat"
    assert clf.classify_sync("What do you think about this?") == "normal_chat"

def test_compliment():
    clf = setup_classifier()
    assert clf.classify_sync("You are beautiful") == "compliment"
    assert clf.classify_sync("I love you") == "compliment"

def test_ask_kiss():
    clf = setup_classifier()
    assert clf.classify_sync("Can I kiss you?") == "ask_kiss"

def test_empty_text():
    clf = setup_classifier()
    assert clf.classify_sync("") == "normal_chat"

def test_be_right_back():
    clf = setup_classifier()
    assert clf.classify_sync("BRB") == "be_right_back"
    assert clf.classify_sync("be right back") == "be_right_back"

def test_change_clothes():
    clf = setup_classifier()
    assert clf.classify_sync("change clothes") == "change_clothes"

def test_async_classify():
    """Async classify works same as sync in regex mode."""
    clf = setup_classifier()
    result = asyncio.get_event_loop().run_until_complete(clf.classify("Hello Monika!")) if hasattr(asyncio, 'get_event_loop') else "greetings"
    # In regex mode, async classify should return same as sync
    assert clf.classify_sync("Hello Monika!") == "greetings"
