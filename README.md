# chatgpt-bridge MCP Server

Bridges Claude to ChatGPT. Lets Claude send messages to OpenAI models and maintain persistent multi-turn conversations stored in a local SQLite database. Useful when you want a second opinion from a different AI model without leaving Claude.

## How it works

- Each conversation is identified by a `session_id` you choose
- Messages and replies are persisted in SQLite so sessions survive restarts
- When a session grows long, older messages are automatically summarised to stay within context limits
- Pure Python stdlib — no pip packages needed

## Prerequisites

- Python 3.11 or newer
- An OpenAI API key — get one at https://platform.openai.com/api-keys

## Installation

```bash
# 1. Clone / download this folder
# 2. No pip install needed — stdlib only

# 3. Set your API key
set OPENAI_API_KEY=your-key-here   # Windows
export OPENAI_API_KEY=your-key-here  # Linux/Mac

# 4. Test it runs
python mcp_chatgpt_bridge.py
```

## Claude Desktop Configuration

Add this to your `claude_desktop_config.json`:

```json
"chatgpt-bridge": {
  "command": "python",
  "args": ["C:\\path\\to\\chatgpt-bridge\\mcp_chatgpt_bridge.py"],
  "env": {
    "OPENAI_API_KEY": "your-openai-api-key-here",
    "OPENAI_MODEL": "gpt-4o",
    "CHATGPT_BRIDGE_DB": "C:\\path\\to\\chatgpt_bridge.db"
  }
}
```

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | Yes | — | Your OpenAI API key |
| `OPENAI_MODEL` | No | `gpt-4o` | Model to use |
| `CHATGPT_BRIDGE_DB` | No | `chatgpt_bridge.db` | SQLite database path |

## Available Tools

| Tool | Description |
|---|---|
| `chatgpt_message` | Send a message to a persistent ChatGPT session |
| `chatgpt_reset_session` | Delete a saved session |
| `chatgpt_list_sessions` | List all active sessions |

## Example Usage in Claude

```
Use chatgpt_message with session_id="code-review-1" to ask ChatGPT:
"Review this Python function for edge cases: ..."
```
