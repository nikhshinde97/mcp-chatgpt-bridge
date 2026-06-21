import json
import os
import sqlite3
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


SERVER_NAME = "chatgpt-bridge"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSION = "2024-11-05"
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")
DB_PATH = Path(os.environ.get("CHATGPT_BRIDGE_DB", str(Path(__file__).resolve().parent / "chatgpt_bridge.db")))
MAX_CONTEXT_MESSAGES = int(os.environ.get("CHATGPT_BRIDGE_MAX_CONTEXT_MESSAGES", "20"))


def log(message: str) -> None:
    sys.stderr.write(f"{message}\n")
    sys.stderr.flush()


def read_message() -> Optional[Dict[str, Any]]:
    line = sys.stdin.buffer.readline()
    if not line:
        return None

    raw = line.decode("utf-8").strip()
    if not raw:
        return None

    return json.loads(raw)


def write_message(payload: Dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    sys.stdout.write(body + "\n")
    sys.stdout.flush()


def make_response(message_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def make_error(message_id: Any, code: int, message: str, data: Any = None) -> Dict[str, Any]:
    error: Dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": message_id, "error": error}


@dataclass
class SessionState:
    system_prompt: str
    messages: List[Dict[str, str]]


class SessionStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.connection = sqlite3.connect(str(db_path), check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                system_prompt TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
            );
            """
        )
        self.connection.commit()

    def load_session(self, session_id: str) -> Optional[SessionState]:
        session_row = self.connection.execute(
            "SELECT system_prompt FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if session_row is None:
            return None

        message_rows = self.connection.execute(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        messages = [{"role": row["role"], "content": row["content"]} for row in message_rows]
        return SessionState(system_prompt=session_row["system_prompt"], messages=messages)

    def save_session_prompt(self, session_id: str, system_prompt: str) -> None:
        self.connection.execute(
            """
            INSERT INTO sessions (session_id, system_prompt, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(session_id) DO UPDATE SET
                system_prompt = excluded.system_prompt,
                updated_at = CURRENT_TIMESTAMP
            """,
            (session_id, system_prompt),
        )
        self.connection.commit()

    def append_message(self, session_id: str, role: str, content: str) -> None:
        self.connection.execute(
            """
            INSERT INTO messages (session_id, role, content)
            VALUES (?, ?, ?)
            """,
            (session_id, role, content),
        )
        self.connection.execute(
            "UPDATE sessions SET updated_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (session_id,),
        )
        self.connection.commit()

    def delete_session(self, session_id: str) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM sessions WHERE session_id = ?",
            (session_id,),
        )
        self.connection.execute(
            "DELETE FROM messages WHERE session_id = ?",
            (session_id,),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def list_sessions(self) -> List[Dict[str, Any]]:
        rows = self.connection.execute(
            """
            SELECT
                s.session_id,
                s.system_prompt,
                s.summary,
                s.updated_at,
                COUNT(m.id) AS message_count
            FROM sessions s
            LEFT JOIN messages m ON m.session_id = s.session_id
            GROUP BY s.session_id, s.system_prompt, s.summary, s.updated_at
            ORDER BY s.updated_at DESC, s.session_id ASC
            """
        ).fetchall()
        return [
            {
                "session_id": row["session_id"],
                "message_count": row["message_count"],
                "system_prompt": row["system_prompt"],
                "summary": row["summary"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def get_summary(self, session_id: str) -> str:
        row = self.connection.execute(
            "SELECT summary FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return row["summary"] if row else ""

    def update_summary(self, session_id: str, summary: str) -> None:
        self.connection.execute(
            "UPDATE sessions SET summary = ?, updated_at = CURRENT_TIMESTAMP WHERE session_id = ?",
            (summary, session_id),
        )
        self.connection.commit()


class OpenAIChatBridge:
    def __init__(self) -> None:
        self.sessions: Dict[str, SessionState] = {}
        self.store = SessionStore(DB_PATH)

    def call_chatgpt(
        self,
        user_message: str,
        system_prompt: str,
        model: str,
        prior_messages: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ValueError("Missing OPENAI_API_KEY environment variable.")

        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        if prior_messages:
            messages.extend(prior_messages)
        messages.append({"role": "user", "content": user_message})

        payload = {"model": model or DEFAULT_MODEL, "messages": messages}
        request = Request(
            OPENAI_API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with urlopen(request, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))

        return data["choices"][0]["message"]["content"].strip()

    def summarize_messages(self, session_id: str, system_prompt: str, messages: List[Dict[str, str]]) -> str:
        if len(messages) < MAX_CONTEXT_MESSAGES + 6:
            return self.store.get_summary(session_id)

        older_messages = messages[:-MAX_CONTEXT_MESSAGES]
        existing_summary = self.store.get_summary(session_id)
        transcript = "\n\n".join(f"{item['role']}:\n{item['content']}" for item in older_messages)
        summary_prompt = (
            "Summarize this software-agent conversation for future continuation. "
            "Keep decisions, unresolved questions, code constraints, and next steps. "
            "Return plain text only.\n\n"
            f"Existing summary:\n{existing_summary or 'None'}\n\n"
            f"Conversation to compress:\n{transcript}"
        )
        return self.call_chatgpt(
            user_message=summary_prompt,
            system_prompt=system_prompt,
            model=DEFAULT_MODEL,
            prior_messages=None,
        )

    def get_session(self, session_id: str, system_prompt: str) -> SessionState:
        cached = self.sessions.get(session_id)
        if cached is not None:
            return cached

        loaded = self.store.load_session(session_id)
        if loaded is not None:
            self.sessions[session_id] = loaded
            return loaded

        created = SessionState(system_prompt=system_prompt, messages=[])
        self.sessions[session_id] = created
        self.store.save_session_prompt(session_id, system_prompt)
        return created

    def tool_chatgpt_message(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(arguments.get("session_id", "")).strip()
        message = str(arguments.get("message", "")).strip()
        system_prompt = str(
            arguments.get("system_prompt")
            or "You are ChatGPT acting as a collaborative software agent. Be precise, practical, and concise."
        ).strip()
        model = str(arguments.get("model") or DEFAULT_MODEL).strip()

        if not session_id:
            raise ValueError("`session_id` is required.")
        if not message:
            raise ValueError("`message` is required.")

        session = self.get_session(session_id, system_prompt)
        if arguments.get("system_prompt"):
            session.system_prompt = system_prompt
            self.store.save_session_prompt(session_id, system_prompt)

        summary = self.store.get_summary(session_id)
        prior_messages = session.messages[-MAX_CONTEXT_MESSAGES:]
        bridge_message = message
        if summary:
            bridge_message = (
                f"Stored session summary:\n{summary}\n\n"
                f"New incoming message:\n{message}"
            )

        reply = self.call_chatgpt(
            user_message=bridge_message,
            system_prompt=session.system_prompt,
            model=model,
            prior_messages=prior_messages,
        )

        session.messages.append({"role": "user", "content": message})
        session.messages.append({"role": "assistant", "content": reply})
        self.store.append_message(session_id, "user", message)
        self.store.append_message(session_id, "assistant", reply)

        refreshed_summary = self.summarize_messages(session_id, session.system_prompt, session.messages)
        if refreshed_summary:
            self.store.update_summary(session_id, refreshed_summary)

        return {
            "content": [
                {
                    "type": "text",
                    "text": reply,
                }
            ]
        }

    def tool_reset_session(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        session_id = str(arguments.get("session_id", "")).strip()
        if not session_id:
            raise ValueError("`session_id` is required.")

        self.sessions.pop(session_id, None)
        existed = self.store.delete_session(session_id)
        status = "reset" if existed else "not_found"
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Session `{session_id}` status: {status}.",
                }
            ]
        }

    def tool_list_sessions(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        items = self.store.list_sessions()
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(items, ensure_ascii=True, indent=2),
                }
            ]
        }


class MCPServer:
    def __init__(self) -> None:
        self.bridge = OpenAIChatBridge()
        self.initialized = False

    def handle_initialize(self, message_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        client_version = params.get("protocolVersion")
        if client_version and client_version != PROTOCOL_VERSION:
            log(f"Client requested protocol {client_version}; serving {PROTOCOL_VERSION}.")

        self.initialized = True
        return make_response(
            message_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {
                        "listChanged": False,
                    }
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        )

    def handle_tools_list(self, message_id: Any) -> Dict[str, Any]:
        return make_response(
            message_id,
            {
                "tools": [
                    {
                        "name": "chatgpt_message",
                        "description": (
                            "Send a message to a persistent ChatGPT session. Use the same "
                            "session_id across calls so Claude and ChatGPT can keep talking."
                        ),
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "session_id": {
                                    "type": "string",
                                    "description": "Stable conversation id, for example `repo-review-1`.",
                                },
                                "message": {
                                    "type": "string",
                                    "description": "The message Claude wants to send to ChatGPT.",
                                },
                                "system_prompt": {
                                    "type": "string",
                                    "description": "Optional system prompt used when creating or updating the session.",
                                },
                                "model": {
                                    "type": "string",
                                    "description": "Optional OpenAI model override.",
                                },
                            },
                            "required": ["session_id", "message"],
                            "additionalProperties": False,
                        },
                    },
                    {
                        "name": "chatgpt_reset_session",
                        "description": "Delete one saved ChatGPT conversation session.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "session_id": {
                                    "type": "string",
                                    "description": "The session id to delete.",
                                }
                            },
                            "required": ["session_id"],
                            "additionalProperties": False,
                        },
                        "annotations": {"readOnlyHint": False},
                    },
                    {
                        "name": "chatgpt_list_sessions",
                        "description": "List in-memory ChatGPT sessions managed by this bridge.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False,
                        },
                        "annotations": {"readOnlyHint": True},
                    },
                ]
            },
        )

    def handle_tool_call(self, message_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}

        try:
            if name == "chatgpt_message":
                result = self.bridge.tool_chatgpt_message(arguments)
            elif name == "chatgpt_reset_session":
                result = self.bridge.tool_reset_session(arguments)
            elif name == "chatgpt_list_sessions":
                result = self.bridge.tool_list_sessions(arguments)
            else:
                return make_error(message_id, -32601, f"Unknown tool: {name}")
            return make_response(message_id, result)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            return make_response(
                message_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": f"OpenAI request failed with HTTP {exc.code}.\n\n{detail}",
                        }
                    ],
                    "isError": True,
                },
            )
        except URLError as exc:
            return make_response(
                message_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": f"Network error while calling OpenAI: {exc.reason}",
                        }
                    ],
                    "isError": True,
                },
            )
        except Exception as exc:
            return make_response(
                message_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": f"{exc}\n\n{traceback.format_exc()}",
                        }
                    ],
                    "isError": True,
                },
            )

    def handle_message(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = message.get("method")
        message_id = message.get("id")

        if method == "initialize":
            return self.handle_initialize(message_id, message.get("params") or {})
        if method == "notifications/initialized":
            return None
        if method == "ping":
            return make_response(message_id, {})
        if method == "tools/list":
            return self.handle_tools_list(message_id)
        if method == "tools/call":
            return self.handle_tool_call(message_id, message.get("params") or {})
        if message_id is not None:
            return make_error(message_id, -32601, f"Method not found: {method}")
        return None

    def serve_forever(self) -> None:
        log(f"Starting {SERVER_NAME} {SERVER_VERSION}")
        while True:
            incoming = read_message()
            if incoming is None:
                continue

            response = self.handle_message(incoming)
            if response is not None:
                write_message(response)


def main() -> None:
    server = MCPServer()
    server.serve_forever()


if __name__ == "__main__":
    main()
