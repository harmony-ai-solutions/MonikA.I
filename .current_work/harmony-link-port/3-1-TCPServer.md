# Phase 3: TCP Server (RenPy-facing, Backward-Compatible)

## Objective

Implement a TCP server that listens on port 12346 and speaks the exact same raw-text protocol as the existing [`main.py`](../../main.py:309) backend. This ensures **zero changes** are required to the RenPy MAS submod for basic operation.

## Validated Protocol Details

The TCP protocol was validated by reading [`main.py`](../../main.py) and [`monikai_chat.rpy`](../../game/Submods/AI_submod/monikai_chat.rpy):

### RenPy → Backend (Client sends)
1. **Chat initiation**: `"chatbot/m"` — sent as prefix before each message exchange
2. **Text message**: `"<user_text>/g<step_number>"` — e.g. `"Hello Monika/g0"`
3. **Voice trigger**: `"begin_record/g<step>"` — triggers STT recording
4. **Quit**: `"QUIT/g<step>"` — ends conversation

### Backend → RenPy (Server sends)
1. **AI response**: `"<sentence1>|||<emotion1>&&&<sentence2>|||<emotion2>/g<action_name>"`
   - Chunks separated by `&&&`
   - Within each chunk: text and emotion separated by `|||`
   - Action suffix after `/g`
2. **STT ready**: `"yes"` — microphone is ready
3. **STT unavailable**: `"no"` — STT disabled
4. **Error**: `"server_error"` — backend failure

### Connection Flow
```mermaid
sequenceDiagram
    participant R as RenPy Client
    participant B as Bridge TCP Server

    R->>B: Connect to 127.0.0.1:12346
    Note over R,B: For each conversation turn:
    R->>B: chatbot/m
    R->>B: Hello Monika/g0
    Note over B: Bridge translates to HL,<br/>waits for AI response,<br/>maps emotions + actions
    B->>R: Hello there!|||happy&&&How are you?|||affectionate/gnormal_chat
    Note over R,B: Next turn:
    R->>B: chatbot/m
    R->>B: Im doing great/g1
    B->>R: Thats wonderful!|||ecstatic/gcompliment
```

## Detailed Implementation Steps

### 3.1 TCP Server Implementation

Create `harmony_bridge/tcp_server.py`:

```python
"""
TCP Server for RenPy MAS Submod Communication.
Drop-in replacement for the TCP server in main.py.
Listens on 127.0.0.1:12346 and speaks the same raw-text protocol.
"""
import asyncio
import logging
import os
from socket import AF_INET, SOCK_STREAM, socket

logger = logging.getLogger(__name__)


class TCPServer:
    """
    Async TCP server that maintains backward compatibility with
    the existing RenPy MAS submod protocol.
    """
    
    def __init__(self, config, on_message_callback):
        """
        Args:
            config: BridgeConfig instance
            on_message_callback: Async callback invoked with parsed message dict.
                Callback receives: {
                    'type': 'text' | 'voice' | 'quit',
                    'text': str,           # user text (for 'text' type)
                    'step': int,           # conversation step number
                    'client': client_id,   # client identifier
                }
                Callback should return the response string to send back.
        """
        self.host = config.tcp_server.get("host", "127.0.0.1")
        self.port = config.tcp_server.get("port", 12346)
        self.buffer_size = config.tcp_server.get("buffer_size", 8096)
        self.max_clients = config.tcp_server.get("max_clients", 1)
        
        self._on_message = on_message_callback
        self._running = False
        self._clients = {}
        self._server_socket = None
    
    async def start(self):
        """Start the TCP server."""
        self._server_socket = socket(AF_INET, SOCK_STREAM)
        self._server_socket.setsockopt(
            socket.SOL_SOCKET, socket.SO_REUSEADDR, 1
        )
        self._server_socket.bind((self.host, self.port))
        self._server_socket.listen(self.max_clients)
        self._server_socket.setblocking(False)
        self._running = True
        
        logger.info("TCP server listening on %s:%d", self.host, self.port)
        
        # Accept connections in a loop
        while self._running:
            try:
                # Use asyncio to wait for incoming connection
                loop = asyncio.get_event_loop()
                client_socket, address = await loop.sock_accept(self._server_socket)
                logger.info("RenPy client connected from %s:%s", *address)
                
                # Handle client in separate task
                asyncio.create_task(self._handle_client(client_socket))
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error accepting connection: %s", e)
    
    async def stop(self):
        """Stop the TCP server."""
        self._running = False
        for client_id, client_socket in self._clients.items():
            try:
                client_socket.close()
            except Exception:
                pass
        if self._server_socket:
            self._server_socket.close()
        logger.info("TCP server stopped.")
    
    async def send_to_client(self, client_id, message: str):
        """Send a raw text message to a specific RenPy client."""
        client_socket = self._clients.get(client_id)
        if client_socket:
            try:
                loop = asyncio.get_event_loop()
                await loop.sock_sendall(
                    client_socket,
                    message.encode("utf-8")
                )
                logger.debug("Sent to RenPy: %s", message[:100])
            except Exception as e:
                logger.error("Error sending to client: %s", e)
    
    async def _handle_client(self, client_socket):
        """Handle a single RenPy client connection."""
        client_socket.setblocking(False)
        client_id = id(client_socket)
        self._clients[client_id] = client_socket
        
        try:
            while self._running:
                # Receive data
                loop = asyncio.get_event_loop()
                try:
                    data = await loop.sock_recv(client_socket, self.buffer_size)
                except ConnectionResetError:
                    logger.info("RenPy client disconnected")
                    break
                
                if not data:
                    logger.info("RenPy client closed connection")
                    break
                
                raw_data = data.decode("utf-8")
                logger.debug("Received from RenPy: %s", raw_data[:200])
                
                # Parse the protocol
                message = self._parse_message(raw_data, client_id)
                if message is None:
                    continue
                
                # Invoke the callback and get response
                try:
                    response = await self._on_message(message)
                    if response:
                        await self.send_to_client(client_id, response)
                except Exception as e:
                    logger.error("Error processing message: %s", e)
                    await self.send_to_client(client_id, "server_error")
                    
        except Exception as e:
            logger.error("Client handler error: %s", e)
        finally:
            client_socket.close()
            if client_id in self._clients:
                del self._clients[client_id]
    
    def _parse_message(self, raw_data, client_id):
        """
        Parse the raw TCP protocol from RenPy.
        
        Protocol:
        1. First recv: "chatbot/m" (initiation prefix)
        2. Second recv: "<user_text>/g<step>" or "begin_record/g<step>"
        
        Returns message dict or None if just a prefix.
        """
        # Split on /m to separate the chatbot prefix
        message_parts = raw_data.split("/m", 1)
        prefix = message_parts[0]
        rest = message_parts[1] if len(message_parts) > 1 else ""
        
        if prefix == "chatbot":
            # This is the initiation prefix; the actual message follows
            if rest:
                # Message came in same packet
                return self._parse_body(rest, client_id)
            else:
                # Just the prefix, wait for next recv with actual message
                # Return a sentinel - the next recv will have the body
                return None
        
        # Direct message without prefix (shouldn't happen normally)
        return self._parse_body(raw_data, client_id)
    
    def _parse_body(self, body, client_id):
        """Parse the message body containing user text and step number."""
        # Split on /g to separate text from step
        if "/g" in body:
            text, step_str = body.split("/g", 1)
            step = int("".join(filter(str.isdigit, step_str))) if step_str else 0
        else:
            text = body
            step = 0
        
        text = text.strip()
        
        # Determine message type
        if text == "begin_record":
            return {
                "type": "voice",
                "text": "",
                "step": step,
                "client": client_id,
            }
        elif text in ("QUIT", "EXIT", "STOP", "END", "LEAVE"):
            return {
                "type": "quit",
                "text": text,
                "step": step,
                "client": client_id,
            }
        else:
            return {
                "type": "text",
                "text": text,
                "step": step,
                "client": client_id,
            }
```

### 3.2 Handling the Two-Recv Pattern

The RenPy submod sends `"chatbot/m"` and the user message as **separate sends** (see [`monikai_chat.rpy:429-475`](../../game/Submods/AI_submod/monikai_chat.rpy:429)). The TCP server needs to handle this by:

1. Receiving `"chatbot/m"` → acknowledging internally, waiting for next recv
2. Receiving `"<user_text>/g<step>"` → processing the actual message

The implementation above handles this via `_parse_message()` returning `None` for the prefix-only case. The `_handle_client()` loop will naturally wait for the next recv.

**Important**: The existing [`main.py:378-399`](../../main.py:378) also has a loop waiting for the `/g` part:
```python
while "/g" not in main_message_body:
    main_message_body = client.recv(BUFSIZE).decode("utf-8")
```
The bridge should replicate this behavior for robustness:

```python
# Add to _handle_client, after _parse_message returns None for prefix:
# If we got the prefix but no body yet, wait for the body
if message is None:
    # Wait for the actual message body
    while self._running:
        try:
            data = await loop.sock_recv(client_socket, self.buffer_size)
        except ConnectionResetError:
            break
        if not data:
            break
        raw_body = data.decode("utf-8")
        message = self._parse_body(raw_body, client_id)
        if message:
            break
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/tcp_server.py` | Create | Backward-compatible TCP server |

## Codebase Mapping Documents Consulted

- [`main.py`](../../main.py:306) — Original TCP server: port 12346, buffer 1024, `listen()`/`call()`/`listenToClient()` pattern
- [`monikai_chat.rpy`](../../game/Submods/AI_submod/monikai_chat.rpy:386) — RenPy TCP client: port 12346, buffer 8096, `send_simple("chatbot/m")` then `sendMessage(text, step)` pattern
- [`voicing.py`](../../voicing.py:35) — Separate voice server on port 12344 (not replaced by bridge)

## Progress Checklist

- [ ] Implement `TCPServer` class with async socket handling
- [ ] Implement `_parse_message()` for `chatbot/m` prefix handling
- [ ] Implement `_parse_body()` for `/g` step separator
- [ ] Implement two-recv pattern (prefix then body)
- [ ] Implement `send_to_client()` for raw text responses
- [ ] Handle `begin_record` (voice), `QUIT`, and text message types
- [ ] Handle `server_error` response on failures
- [ ] Test: RenPy submod connects without errors
- [ ] Test: Message parsing matches existing protocol exactly
