# Phase 2-1: WebSocket Client Core

## Objective

Implement the Harmony Link WebSocket client that connects to the Event Server, handles the connection lifecycle (connect, reconnect, ping/pong keepalive), sends events, and dispatches received events to registered handlers.

## Detailed Implementation Steps

### 2.1 WebSocket Client

Create `harmony_bridge/hl_client.py` — the core WebSocket client for communicating with Harmony Link.

**Key design decisions:**
- Use Python `websockets` library (asyncio-based)
- Implement automatic reconnection with exponential backoff
- Ping/pong keepalive via `CONNECTION_PING`/`CONNECTION_PONG` events (not WebSocket protocol-level pings)
- Thread-safe event dispatching to handler callbacks

```python
"""
Harmony Link WebSocket Client
Connects to Harmony Link Event Server via WebSocket protocol.
"""
import asyncio
import json
import logging
import time
import uuid

import websockets

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_TYPE_CONNECTION_PING,
    EVENT_TYPE_CONNECTION_PONG,
    EVENT_TYPE_INIT_ENTITY,
    EVENT_TYPE_FETCH_CONFIGURED_ENTITIES,
)

logger = logging.getLogger(__name__)


class HarmonyLinkClient:
    """Async WebSocket client for Harmony Link Event Server."""
    
    def __init__(self, config):
        self.config = config
        self.ws_endpoint = config.harmony_link.get("ws_endpoint", "ws://127.0.0.1:28080")
        self.entity_id = config.harmony_link.get("entity_id", "monika")
        self.user_entity_id = config.harmony_link.get("user_entity_id", "user")
        self.buffer_size = config.harmony_link.get("ws_buffer_size", 8192000)
        self.max_reconnect_attempts = config.harmony_link.get("reconnect_attempts", 5)
        self.reconnect_delay = config.harmony_link.get("reconnect_delay_seconds", 2)
        
        self._ws = None
        self._running = False
        self._connected = False
        self._handlers = []  # List of event handler callbacks
        self._recv_task = None
        self._ping_task = None
        self._session_id = ""
    
    @property
    def connected(self):
        return self._connected
    
    def register_handler(self, handler):
        """Register an event handler callback. Handler receives HarmonyLinkEvent."""
        if handler not in self._handlers:
            self._handlers.append(handler)
    
    def unregister_handler(self, handler):
        """Unregister an event handler callback."""
        if handler in self._handlers:
            self._handlers.remove(handler)
    
    async def start(self):
        """Start the client: connect and begin receiving events."""
        self._running = True
        await self._connect_with_retries()
    
    async def stop(self):
        """Gracefully stop the client."""
        self._running = False
        if self._recv_task:
            self._recv_task.cancel()
        if self._ping_task:
            self._ping_task.cancel()
        if self._ws:
            await self._ws.close()
        self._connected = False
        logger.info("Harmony Link client stopped.")
    
    async def send_event(self, event):
        """Send a HarmonyLinkEvent to the server."""
        if not self._connected or not self._ws:
            logger.error("Cannot send event: not connected to Harmony Link")
            return False
        
        try:
            message = event.to_json()
            await self._ws.send(message)
            logger.debug("Sent event: %s", event.event_type)
            return True
        except websockets.exceptions.ConnectionClosed:
            logger.warning("Connection lost while sending event")
            self._connected = False
            return False
        except Exception as e:
            logger.error("Error sending event: %s", e)
            return False
    
    async def _connect_with_retries(self):
        """Attempt to connect with retries."""
        for attempt in range(self.max_reconnect_attempts):
            try:
                logger.info(
                    "Connecting to Harmony Link at %s (attempt %d/%d)...",
                    self.ws_endpoint, attempt + 1, self.max_reconnect_attempts
                )
                self._ws = await websockets.connect(
                    self.ws_endpoint,
                    max_size=self.buffer_size,
                    ping_interval=None,  # We handle keepalive at event level
                )
                self._connected = True
                logger.info("Connected to Harmony Link successfully")
                
                # Send INIT_ENTITY to register this client
                await self._send_init_entity()
                
                # Start receive loop and ping loop
                self._recv_task = asyncio.create_task(self._receive_loop())
                self._ping_task = asyncio.create_task(self._ping_loop())
                return True
                
            except Exception as e:
                logger.warning("Connection attempt %d failed: %s", attempt + 1, e)
                if attempt < self.max_reconnect_attempts - 1:
                    delay = self.reconnect_delay * (attempt + 1)
                    logger.info("Retrying in %d seconds...", delay)
                    await asyncio.sleep(delay)
        
        logger.error("Failed to connect after %d attempts", self.max_reconnect_attempts)
        return False
    
    async def _send_init_entity(self):
        """Send INIT_ENTITY event to register with Harmony Link."""
        init_event = HarmonyLinkEvent(
            event_id=str(uuid.uuid4()),
            event_type=EVENT_TYPE_INIT_ENTITY,
            status=EVENT_STATE_NEW,
            payload={
                "entity_id": self.entity_id,
                "participant_ids": [self.entity_id, self.user_entity_id],
            }
        )
        await self.send_event(init_event)
        logger.info("Sent INIT_ENTITY for entity: %s", self.entity_id)
    
    async def _receive_loop(self):
        """Main loop for receiving events from Harmony Link."""
        while self._running and self._connected:
            try:
                message = await self._ws.recv()
                event = HarmonyLinkEvent.from_json(message)
                logger.debug("Received event: %s (status: %s)", event.event_type, event.status)
                
                # Handle ping internally
                if event.event_type == EVENT_TYPE_CONNECTION_PING:
                    pong = HarmonyLinkEvent(
                        event_id=event.event_id,
                        event_type=EVENT_TYPE_CONNECTION_PONG,
                        status=EVENT_STATE_NEW,
                        payload={}
                    )
                    await self.send_event(pong)
                    continue
                
                # Dispatch to registered handlers
                for handler in self._handlers:
                    try:
                        handler(event)
                    except Exception as e:
                        logger.error("Handler error for event %s: %s", event.event_type, e)
                        
            except websockets.exceptions.ConnectionClosed:
                logger.warning("WebSocket connection closed")
                self._connected = False
                if self._running:
                    await self._reconnect()
                break
            except Exception as e:
                logger.error("Error in receive loop: %s", e)
                self._connected = False
                if self._running:
                    await self._reconnect()
                break
    
    async def _ping_loop(self):
        """Send periodic CONNECTION_PING to keep connection alive."""
        while self._running and self._connected:
            await asyncio.sleep(30)  # Ping every 30 seconds
            if self._connected:
                ping = HarmonyLinkEvent(
                    event_id=str(uuid.uuid4()),
                    event_type=EVENT_TYPE_CONNECTION_PING,
                    status=EVENT_STATE_NEW,
                    payload={}
                )
                await self.send_event(ping)
    
    async def _reconnect(self):
        """Attempt to reconnect after connection loss."""
        logger.info("Attempting to reconnect...")
        await self._connect_with_retries()
```

### 2.2 HTTP Fallback Client

Create `harmony_bridge/hl_http_client.py` — HTTP fallback when WebSocket is unavailable.

```python
"""
Harmony Link HTTP Fallback Client
Uses HTTP POST for event delivery when WebSocket is not available.
Modeled after the VNGE plugin's HTTP fallback pattern.
"""
import json
import logging
import urllib.request
import uuid

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_TYPE_INIT_ENTITY,
)

logger = logging.getLogger(__name__)


class HarmonyLinkHTTPClient:
    """HTTP-based client for Harmony Link Event Server."""
    
    def __init__(self, config, listen_port=28099):
        self.http_endpoint = config.harmony_link.get(
            "http_endpoint", "http://127.0.0.1:28080"
        )
        self.entity_id = config.harmony_link.get("entity_id", "monika")
        self.user_entity_id = config.harmony_link.get("user_entity_id", "user")
        self.listen_port = listen_port
        self.session_id = ""
        self._handlers = []
    
    def register_handler(self, handler):
        if handler not in self._handlers:
            self._handlers.append(handler)
    
    def send_event(self, event):
        """Send event via HTTP POST. Response events come to our HTTP listener."""
        try:
            data = event.to_json().encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "Harmony-Result-Port": str(self.listen_port),
            }
            if self.session_id:
                headers["Harmony-Session-Id"] = self.session_id
            
            req = urllib.request.Request(
                self.http_endpoint,
                data=data,
                headers=headers,
                method="POST"
            )
            
            with urllib.request.urlopen(req, timeout=30) as response:
                # Update session ID from response
                new_session = response.headers.get("Harmony-Session-Id", "")
                if new_session:
                    self.session_id = new_session
                
                response_data = response.read().decode("utf-8")
                if response_data:
                    response_event = HarmonyLinkEvent.from_json(response_data)
                    for handler in self._handlers:
                        handler(response_event)
                
                return True
                
        except Exception as e:
            logger.error("HTTP event send failed: %s", e)
            return False
    
    def send_init_entity(self):
        """Send INIT_ENTITY via HTTP."""
        init_event = HarmonyLinkEvent(
            event_id=str(uuid.uuid4()),
            event_type=EVENT_TYPE_INIT_ENTITY,
            status=EVENT_STATE_NEW,
            payload={
                "entity_id": self.entity_id,
                "participant_ids": [self.entity_id, self.user_entity_id],
            }
        )
        return self.send_event(init_event)
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/hl_client.py` | Create | WebSocket client with reconnection |
| `harmony_bridge/hl_http_client.py` | Create | HTTP fallback client |

## Codebase Mapping Documents Consulted

- VNGE plugin `harmony_modules/connector.py` — WebSocket connection pattern, reconnection logic, event dispatch
- Harmony Link `eventserver/handler_websocket.go` — WebSocket upgrade and handler lifecycle
- Harmony Link `eventserver/request.go` — HTTP request handling, session management
- Harmony Link `eventserver/handler_http.go` — HTTP session handler, response port pattern

## Progress Checklist

- [ ] Implement `HarmonyLinkClient` with WebSocket connect/disconnect
- [ ] Implement reconnection with exponential backoff
- [ ] Implement ping/pong keepalive
- [ ] Implement event dispatch to registered handlers
- [ ] Implement INIT_ENTITY handshake
- [ ] Implement `HarmonyLinkHTTPClient` fallback
- [ ] Test: Client connects to running Harmony Link instance
- [ ] Test: Client reconnects after server restart
