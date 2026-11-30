"""Local-only fixture for manual ego verification; no project or production dependency."""
import http.server
import json

HTML = b'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Delivery fixture</title></head><body><main id="app"><h1>Delivery fixture ready</h1><button onclick="document.querySelector('#result').textContent='Action complete'">Run fixture action</button><p id="result">Waiting</p></main></body></html>'''


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(HTML)

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    print(json.dumps({'url': f'http://127.0.0.1:{server.server_port}/'}), flush=True)
    server.serve_forever()
