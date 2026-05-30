"""
Harmony Link WebSocket Client
Connects to Harmony Link Event Server via WebSocket protocol.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import uuid
from typing import TYPE_CHECKING

import websockets

if TYPE_CHECKING:
    from websockets.asyncio.client import ClientConnection as WebSocketConnection

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_STATE_SUCCESS,
    EVENT_TYPE_CONNECTION_PING,
    EVENT_TYPE_CONNECTION_PONG,
    EVENT_TYPE_INIT_ENTITY,
    EVENT_TYPE_FETCH_CONFIGURED_ENTITIES,
)

logger = logging.getLogger(__name__)


class HarmonyLinkClient:
    """Async WebSocket client for Harmony Link Event Server."""
    
    def __init__(self, config, event_registry=None):
        self.config = config
        self.ws_endpoint = config.harmony_link.get("ws_endpoint", "ws://127.0.0.1:28080")
        self.entity_id = config.harmony_link.get("entity_id", "monika")
        self.user_entity_id = config.harmony_link.get("user_entity_id", "user")
        self.buffer_size = config.harmony_link.get("ws_buffer_size", 8192000)
        self.max_reconnect_attempts = config.harmony_link.get("reconnect_attempts", 5)
        self.reconnect_delay = config.harmony_link.get("reconnect_delay_seconds", 2)
        
        self._ws: WebSocketConnection | None = None
        self._running = False
        self._connected = False
        self._handlers: list = []  # List of event handler callbacks
        self._registry = event_registry
        self._recv_task: asyncio.Task | None = None
        self._ping_task: asyncio.Task | None = None
        self._session_id: str = ""
        self._reconnect_callbacks: list = []  # Async callbacks on successful reconnect

        # Register INIT_ENTITY response handler to capture session_id
        if self._registry is not None:
            self._registry.register(EVENT_TYPE_INIT_ENTITY, self._on_init_entity_response)
    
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

    def register_reconnect_callback(self, callback):
        """Register an async callback to fire on successful reconnect."""
        if callback not in self._reconnect_callbacks:
            self._reconnect_callbacks.append(callback)
    
    async def start(self):
        """Start the client: connect and begin receiving events."""
        self._running = True
        await self._connect_with_retries(is_reconnect=False)
    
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
        ws = self._ws
        if not self._connected or ws is None:
            logger.error("Cannot send event: not connected to Harmony Link")
            return False
        
        try:
            message = event.to_json()
            await ws.send(message)
            logger.debug("Sent event: %s", event.event_type)
            return True
        except websockets.exceptions.ConnectionClosed:
            logger.warning("Connection lost while sending event")
            self._connected = False
            return False
        except Exception as e:
            logger.error("Error sending event: %s", e)
            return False
    
    async def _connect_with_retries(self, is_reconnect=False):
        """Attempt to connect with retries (exponential backoff + jitter)."""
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
                
                # Fire reconnect callbacks (for RAG re-sync etc.)
                if is_reconnect:
                    for cb in self._reconnect_callbacks:
                        try:
                            await cb()
                        except Exception as e:
                            logger.error("Reconnect callback error: %s", e)
                
                return True
                
            except Exception as e:
                logger.warning("Connection attempt %d failed: %s", attempt + 1, e)
                if attempt < self.max_reconnect_attempts - 1:
                    # Exponential backoff with jitter: 2^attempt * base_delay + random(0,1)
                    delay = (2 ** attempt) * self.reconnect_delay + random.uniform(0, 1)
                    delay = min(delay, 30)  # Cap at 30 seconds
                    logger.info("Retrying in %.1f seconds...", delay)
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

    def _on_init_entity_response(self, event: HarmonyLinkEvent):
        """Capture session_id from INIT_ENTITY response."""
        if event.status == EVENT_STATE_SUCCESS:
            payload = event.payload
            if isinstance(payload, dict):
                session_id = payload.get("session_id", "")
                if session_id:
                    self._session_id = session_id
                    logger.info("Captured session_id: %s", session_id)
    
    async def _receive_loop(self):
        """Main loop for receiving events from Harmony Link."""
        while self._running and self._connected:
            ws = self._ws
            if ws is None:
                break
            try:
                message = await ws.recv()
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
                if self._registry:
                    self._registry.dispatch(event)
                else:
                    # Fallback to direct handlers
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
        await self._connect_with_retries(is_reconnect=True)
