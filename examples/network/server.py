#!/usr/bin/env python3
"""What the network test talks to: server.py <address> <file to write "address port port" to> <file to make when done>

HTTP answers with what it was sent. TCP sends everything back, and hangs up after "bye".
"""
import http.server
import socketserver
import sys
import threading

address, ports_file, done_file = sys.argv[1:]

class Echo(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        h = self.headers
        reply = f"{self.command} {self.path} [{h.get('X-Blood', '')}] [{h.get('Range', '')}] [{body}]".encode()
        self.send_response(206 if "Range" in h else 201 if self.command == "POST" else 200)
        if self.path != "/unsized":
            self.send_header("Content-Length", str(len(reply)))
        if self.path in ("/close", "/unsized"):
            self.send_header("Connection", "close")  # Which also makes this class hang up.
        self.end_headers()
        self.wfile.write(reply)
        if self.path == "/done":
            open(done_file, "w").close()

    do_GET = do_POST = do_PUT = answer

class Tcp(socketserver.BaseRequestHandler):
    def handle(self):
        while data := self.request.recv(1024):
            print("tcp:", data, flush=True)
            self.request.sendall(data)
            if data.endswith(b"bye"):
                return

class TcpServer(socketserver.ThreadingTCPServer):
    daemon_threads = True

web = http.server.ThreadingHTTPServer((address, 0), Echo)
tcp = TcpServer((address, 0), Tcp)
threading.Thread(target=tcp.serve_forever, daemon=True).start()
with open(ports_file, "w") as f:
    f.write(f"{address} {web.server_address[1]} {tcp.server_address[1]} ")
web.serve_forever()
