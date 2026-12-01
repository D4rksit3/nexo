"""Docker/TrueNAS health check: a bare socket, without loading asyncssh or aiohttp (starts in milliseconds).

  python -m nexo_server.health
"""
import os
import socket
import sys


def main():
    port = int(os.environ.get("NEXO_HTTP_PORT", "8080"))
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=4) as s:
            s.sendall(b"GET /healthz HTTP/1.0\r\nHost: localhost\r\n\r\n")
            head = s.recv(64)
        ok = head.split(b"\r\n", 1)[0].split()[1:2] == [b"200"]
    except OSError as e:
        print(f"healthcheck: {e}", file=sys.stderr)
        ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
