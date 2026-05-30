"""
TCP Server for RenPy MAS Submod Communication.
Drop-in replacement for the TCP server in main.py.
Listens on 127.0.0.1:12346 and speaks the same raw-text protocol.

Protocol (mirrors main.py exactly):
  1. Client connects over TCP.
  2. Client sends: "chatbot/m" followed by the message body.
  3. Message body format: "<user_text>/g<step_number>"
     - Special body "begin_record" triggers voice-input mode.
  4. Server responds with raw UTF-8 text (AI reply or control signal).

Both parts MAY arrive in a single recv or in separate recv calls.
The parser handles either case.
"""
import asyncio
import logging
from collections.abc import Callable, Coroutine
from socket import AF_INET, SOCK_STREAM, SOL_SOCKET, SO_REUSEADDR, socket
from typing import Any

logger = logging.getLogger(__name__)


class TCPServer:
    """
    Async TCP server that maintains backward compatibility with
    the existing RenPy MAS submod protocol used in main.py.
    """

    # Async callback: receives a parsed message dict, returns response string or None
    _on_message: Callable[[dict], Coroutine[Any, Any, str | None]] | None

    def __init__(self, config, on_message_callback: Callable[[dict], Coroutine[Any, Any, str | None]] | None):
        """
        Args:
            config: BridgeConfig instance with a ``tcp_server`` dict
                containing host, port, buffer_size, max_clients.
            on_message_callback: Async callback invoked with a parsed
                message dict.  Callback receives::

                    {
                        'type': 'text' | 'voice' | 'quit',
                        'text': str,           # user text (for 'text' type)
                        'step': int,           # conversation step number
                        'client': client_id,   # opaque client identifier
                    }

                Callback should return the response string to send back,
                or ``None`` to send nothing.
        """
        self.host = config.tcp_server.get("host", "127.0.0.1")
        self.port = config.tcp_server.get("port", 12346)
        self.buffer_size = config.tcp_server.get("buffer_size", 8096)
        self.max_clients = config.tcp_server.get("max_clients", 1)

        self._on_message = on_message_callback
        self._running = False
        self._clients: dict[int, socket] = {}
        self._server_socket: socket | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self):
        """Start listening for RenPy client connections."""
        self._server_socket = socket(AF_INET, SOCK_STREAM)
        self._server_socket.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        self._server_socket.bind((self.host, self.port))
        self._server_socket.listen(self.max_clients)
        self._server_socket.setblocking(False)
        self._running = True

        logger.info("TCP server listening on %s:%d", self.host, self.port)

        loop = asyncio.get_event_loop()

        while self._running:
            try:
                client_socket, address = await loop.sock_accept(
                    self._server_socket
                )
                logger.info(
                    "RenPy client connected from %s:%s", *address
                )
                asyncio.create_task(self._handle_client(client_socket))
            except asyncio.CancelledError:
                break
            except Exception:
                if self._running:
                    logger.exception("Error accepting connection")

    async def stop(self):
        """Gracefully shut down the server and disconnect all clients."""
        self._running = False

        for client_id, client_socket in list(self._clients.items()):
            try:
                client_socket.close()
            except Exception:  # noqa: BLE001
                pass
        self._clients.clear()

        if self._server_socket is not None:
            self._server_socket.close()
            self._server_socket = None

        logger.info("TCP server stopped.")

    # ------------------------------------------------------------------
    # Outbound
    # ------------------------------------------------------------------

    async def send_to_client(self, client_id: int, message: str):
        """Send a raw UTF-8 text message to a specific RenPy client."""
        client_socket = self._clients.get(client_id)
        if client_socket is None:
            logger.warning("send_to_client: unknown client %s", client_id)
            return

        try:
            loop = asyncio.get_event_loop()
            await loop.sock_sendall(
                client_socket, message.encode("utf-8")
            )
            logger.debug("Sent to RenPy: %s", message[:100])
        except Exception:
            logger.exception("Error sending to client %s", client_id)

    # ------------------------------------------------------------------
    # Client handler
    # ------------------------------------------------------------------

    async def _handle_client(self, client_socket: socket):
        """Handle a single RenPy client connection for its lifetime."""
        client_socket.setblocking(False)
        client_id = id(client_socket)
        self._clients[client_id] = client_socket
        loop = asyncio.get_event_loop()

        try:
            while self._running:
                # ---- receive raw bytes ----
                try:
                    data = await loop.sock_recv(
                        client_socket, self.buffer_size
                    )
                except ConnectionResetError:
                    logger.info("RenPy client disconnected (reset)")
                    break

                if not data:
                    logger.info("RenPy client closed connection")
                    break

                raw_data = data.decode("utf-8")
                logger.debug("Received from RenPy: %s", raw_data[:200])

                # ---- parse protocol ----
                message = self._parse_message(raw_data, client_id)

                if message is None:
                    # Received only the "chatbot/m" prefix without a body.
                    # Keep receiving until we get a part containing "/g"
                    # (mirrors the while-loop in main.py).
                    # Limit iterations to prevent infinite loop from a misbehaving client.
                    body_read_attempts = 0
                    max_body_read_attempts = 10
                    while self._running and body_read_attempts < max_body_read_attempts:
                        body_read_attempts += 1
                        try:
                            body_data = await loop.sock_recv(
                                client_socket, self.buffer_size
                            )
                        except ConnectionResetError:
                            break
                        if not body_data:
                            break
                        raw_body = body_data.decode("utf-8")
                        if "/g" in raw_body:
                            message = self._parse_body(
                                raw_body, client_id
                            )
                            break
                        # Still no "/g" — keep waiting.

                    if body_read_attempts >= max_body_read_attempts:
                        logger.warning(
                            "Client %s sent %d fragments without /g separator, "
                            "closing connection as malformed",
                            client_id, body_read_attempts
                        )
                        break

                    if message is None:
                        continue

                # ---- dispatch to callback ----
                on_message = self._on_message
                if on_message is None:
                    logger.error("No message callback configured")
                    continue

                try:
                    response = await on_message(message)
                    if response:
                        await self.send_to_client(client_id, response)
                except Exception:
                    logger.exception("Error processing message")
                    await self.send_to_client(client_id, "server_error")

        except Exception:
            logger.exception("Client handler error")
        finally:
            client_socket.close()
            self._clients.pop(client_id, None)

    # ------------------------------------------------------------------
    # Protocol parsing (mirrors main.py listenToClient)
    # ------------------------------------------------------------------

    def _parse_message(self, raw_data: str, client_id: int):
        """
        Parse the initial raw TCP payload.

        The RenPy submod sends ``"chatbot/m"`` as an identifier prefix,
        optionally followed immediately by the message body.

        Returns a message dict, or ``None`` if only the prefix arrived
        (the body will be read in the next recv).
        """
        message_parts = raw_data.split("/m", 1)
        prefix = message_parts[0]
        rest = message_parts[1] if len(message_parts) > 1 else ""

        if prefix == "chatbot":
            # "chatbot/m" identifier found — same logic as main.py.
            if rest:
                # Body arrived in the same packet.
                return self._parse_body(rest, client_id)
            # Just the prefix; caller will wait for the body recv.
            return None

        # Direct message without "chatbot/m" prefix (unlikely but safe).
        return self._parse_body(raw_data, client_id)

    def _parse_body(self, body: str, client_id: int):
        """
        Parse the message body: ``"<user_text>/g<step>"``.

        Special bodies:
        * ``"begin_record"`` → voice-input request.
        * ``"QUIT"`` / ``"EXIT"`` / … → client disconnecting.

        Returns a message dict.
        """
        if "/g" in body:
            text, step_str = body.split("/g", 1)
            numeric_step = "".join(filter(str.isdigit, step_str))
            step = int(numeric_step) if numeric_step else 0
        else:
            text = body
            step = 0

        text = text.strip()

        if text == "begin_record":
            return {
                "type": "voice",
                "text": "",
                "step": step,
                "client": client_id,
            }

        if text in ("QUIT", "EXIT", "STOP", "END", "LEAVE"):
            return {
                "type": "quit",
                "text": text,
                "step": step,
                "client": client_id,
            }

        return {
            "type": "text",
            "text": text,
            "step": step,
            "client": client_id,
        }
