import os
import socket

from werkzeug.serving import ThreadedWSGIServer

from app import create_app

app = create_app()


class LocalServer(ThreadedWSGIServer):
    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


if __name__ == "__main__":
    port = int(os.environ.get("STUDYSPARK_PORT", "5000"))
    with LocalServer("127.0.0.1", port, app) as server:
        server.log_startup()
        server.serve_forever()
