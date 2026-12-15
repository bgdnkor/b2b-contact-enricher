"""Zero-SDK stdio MCP Server for B2B Contact, Tech Stack & Hiring Enricher.

Implements Model Context Protocol JSON-RPC 2.0 over stdin/stdout so Claude Desktop,
Cursor, Windsurf, Cline, and MCP-compatible agents can audit domains directly.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import enricher  # noqa: E402

SERVER_INFO = {"name": "b2b-contact-tech-hiring-enricher", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "enrich_company",
        "description": (
            "Enrich one company domain: best public contact email (role-filtered, same-brand), phones, "
            "social links, tech stack, MX/email provider and open jobs from public ATS boards "
            "(Greenhouse/Lever/Ashby/Workable...)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"domain": {"type": "string", "description": "e.g. stripe.com"}},
            "required": ["domain"],
        },
    },
    {
        "name": "enrich_companies_bulk",
        "description": "Bulk enrich up to 50 company domains concurrently (contacts, tech, hiring signals).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domains": {"type": "array", "items": {"type": "string"}, "description": "max 50"},
                "maxConcurrency": {"type": "integer", "default": 6, "minimum": 1, "maximum": 12},
            },
            "required": ["domains"],
        },
    },
]


async def handle_request(msg: dict) -> dict | None:
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "enrich_company":
                d = str(args.get("domain", "")).strip()
                if not d:
                    raise ValueError("Missing required argument: domain")
                payload = (await enricher.run([d], conc=1))[0]
            elif name == "enrich_companies_bulk":
                ds = [str(u).strip() for u in (args.get("domains") or []) if str(u).strip()][:50]
                if not ds:
                    raise ValueError("Missing required argument: domains")
                conc = max(1, min(int(args.get("maxConcurrency", 6)), 12))
                payload = await enricher.run(ds, conc=conc)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {name}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


async def serve_stdio() -> None:
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: protocol, sys.stdin)

    while True:
        raw = await reader.readline()
        if not raw:
            break
        line = raw.decode("utf-8", "ignore").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = await handle_request(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(serve_stdio())
