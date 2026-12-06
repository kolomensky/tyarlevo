"""Minimal stdio MCP client for Roblox StudioMCP proxy."""
import json, subprocess, sys, threading, queue, time

BIN = "/Applications/RobloxStudio.app/Contents/MacOS/StudioMCP"


class Studio:
    def __init__(self):
        self.p = subprocess.Popen([BIN, "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.q = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        self.nid = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "tyarlevo-builder", "version": "0"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.studio_id = None

    def _reader(self):
        for line in self.p.stdout:
            try:
                self.q.put(json.loads(line))
            except Exception:
                pass

    def _send(self, m):
        self.p.stdin.write(json.dumps(m) + "\n")
        self.p.stdin.flush()

    def rpc(self, method, params, timeout=600):
        self.nid += 1
        mid = self.nid
        self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params})
        end = time.time() + timeout
        while time.time() < end:
            try:
                m = self.q.get(timeout=1)
            except queue.Empty:
                continue
            if m.get("id") == mid:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]
        raise TimeoutError(method)

    def tools(self):
        return self.rpc("tools/list", {})["tools"]

    def call(self, name, args=None, timeout=600):
        args = dict(args or {})
        if name != "list_roblox_studios" and "studio_id" not in args:
            args["studio_id"] = self.sid()
        r = self.rpc("tools/call", {"name": name, "arguments": args}, timeout)
        out = []
        for c in r.get("content", []):
            if c.get("type") == "text":
                out.append(c["text"])
            else:
                out.append(c)
        return r.get("isError", False), out

    def sid(self):
        if not self.studio_id:
            _, out = self.call("list_roblox_studios")
            studios = [st for st in json.loads(out[0])["studios"] if st.get("mode") not in (None, "Unavailable")]
            studios.sort(key=lambda st: not st.get("persistedToCloud"))  # prefer the Roblox-linked place
            self.studio_id = studios[0]["id"]
        return self.studio_id

    def luau(self, code, timeout=600):
        return self.call("execute_luau", {"code": code, "datamodel_type": "Edit"}, timeout)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.terminate()
        except Exception:
            pass
