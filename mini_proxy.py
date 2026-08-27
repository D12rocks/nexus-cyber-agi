#!/usr/bin/env python3
"""
mini_proxy.py — Tiny HTTP CONNECT proxy.
Run this on the server (140.245.9.0).
It relays all HTTPS traffic through the server's IP.
"""
import socket, threading, select, sys

PORT = 8899

def relay(src, dst):
    try:
        while True:
            r, _, _ = select.select([src, dst], [], [], 10)
            if not r:
                break
            for s in r:
                data = s.recv(8192)
                if not data:
                    return
                (dst if s is src else src).sendall(data)
    except:
        pass
    finally:
        for s in (src, dst):
            try: s.close()
            except: pass

def handle(client):
    try:
        req = b""
        while b"\r\n\r\n" not in req:
            chunk = client.recv(4096)
            if not chunk:
                return
            req += chunk

        first_line = req.split(b"\r\n")[0].decode()
        method, target, _ = first_line.split()

        if method == "CONNECT":
            host, port = target.split(":")
            port = int(port)
        else:
            return

        remote = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        remote.connect((host, port))
        client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        relay(client, remote)
    except Exception as e:
        try: client.close()
        except: pass

server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", PORT))
server.listen(50)
print(f"✅ Mini HTTP Proxy listening on 127.0.0.1:{PORT}")

while True:
    client, _ = server.accept()
    threading.Thread(target=handle, args=(client,), daemon=True).start()
