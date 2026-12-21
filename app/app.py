from http.server import BaseHTTPRequestHandler, HTTPServer
import json

class InfraLabHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            data = {
                "application": "Infrastructure Lab",
                "message": "Hello from Python!",
                "status": "running"
            }
        elif self.path == "/health":
            data = {"status": "healthy"}
        else:
            self.send_error(404, "Not Found")
            return

        body = json.dumps(data).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

server = HTTPServer(("127.0.0.1", 8000), InfraLabHandler)

print("Infrastructure Lab app listening on port 8000", flush=True)
server.serve_forever()
