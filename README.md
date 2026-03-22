# MiniClaw

A simplified, educational clone of **OpenClaw** — the open-source AI agent framework with 100k+ GitHub stars. MiniClaw demonstrates every core architectural pattern used in the real system: gateway architecture, the ReAct agent loop, skill-based tool systems, context assembly, session management, and event-driven observability.

Your first milestone: a working agent that can "open a folder" containing Excel files, intelligently select one, and summarize it using an LLM — entirely through natural language.

## Architecture Overview

MiniClaw mirrors OpenClaw's real architecture at a simplified scale:

```
USER INPUT (CLI)
      |
      v
+--------------------------+
|       GATEWAY            |  <- Session manager, message router
|  (gateway.py)            |
+-----------+--------------+
            |
            v
+--------------------------+
|     AGENT RUNTIME        |  <- ReAct loop: reason -> act -> observe
|  (agent.py)              |
|                          |
|  +--------------------+  |
|  | Context Assembly   |  |  <- SOUL.md + SKILLS + memory + history
|  +--------------------+  |
|  +--------------------+  |
|  | LLM Provider       |  |  <- Anthropic Claude API (tool use)
|  +--------------------+  |
|  +--------------------+  |
|  | Tool Executor      |  |  <- Runs tool calls from LLM
|  +--------------------+  |
+-----------+--------------+
            |
            v
+--------------------------+
|        SKILLS            |  <- Modular capabilities (SKILL.md files)
|                          |
|  list_folder/SKILL.md    |
|  read_excel/SKILL.md     |
|  search_files/SKILL.md   |
+--------------------------+
```

### Component Mapping to OpenClaw

| MiniClaw Component       | OpenClaw Equivalent                  | Purpose                                      |
|--------------------------|--------------------------------------|----------------------------------------------|
| `gateway.py`             | Gateway daemon (port 18789)          | Session state, message routing                |
| `agent.py`               | PiEmbeddedRunner                     | ReAct loop, context assembly, tool dispatch   |
| `skills/*/SKILL.md`      | AgentSkills (`SKILL.md` + scripts)   | Modular tool definitions with instructions    |
| `workspace/SOUL.md`      | `SOUL.md`                            | Agent identity, tone, behavioral rules        |
| `workspace/MEMORY.md`    | `MEMORY.md`                          | Persistent facts across sessions              |
| `workspace/USER.md`      | `USER.md`                            | User preferences and context                  |
| `session_store/`         | Session history on disk              | Conversation persistence                      |
| `tool_registry.py`       | Tool layer (browser, shell, etc.)    | Maps skill names to executable Python funcs   |
| `event_bus.py`           | Gateway event system                 | Decouples tool execution from display/logging |

## Prerequisites

- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com/)

## Setup

```bash
# Clone the repository
git clone <repo-url> && cd MiniClaw

# Create virtual environment and install
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Configure your API key
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=sk-ant-...

# Generate sample test data (if not already present)
python3 scripts/create_test_data.py
```

## Usage

```bash
python -m miniclaw.main
```

### Example Prompts

**Open a folder and summarize a file:**
```
Open the test_data folder and summarize one of the Excel files
```
The agent will list the folder, pick a file, read it, and produce a structured summary with key metrics.

**Search across files:**
```
Which file in test_data mentions "Warehouse B"?
```
The agent calls `search_files` to scan every cell across all Excel files and reports which files matched.

**Direct file read:**
```
Read and summarize test_data/budget_2025.xlsx
```
The agent reads the specific file and provides a breakdown of the data.

**Multi-turn conversation:**
```
> Open test_data
> Which file has the most rows?
> Summarize that one
```
The agent maintains context across turns, referencing earlier results.

### Slash Commands

| Command   | Description                          |
|-----------|--------------------------------------|
| `/status` | Show session info (model, messages)  |
| `/clear`  | Clear current session history        |
| `/skills` | List all loaded skills               |
| `/memory` | Show contents of MEMORY.md           |
| `/help`   | Show available commands              |
| `/quit`   | Exit MiniClaw                        |

## Architecture Walkthrough

**`miniclaw/config.py`** — Loads `.env` for API keys, parses workspace Markdown files (`SOUL.md`, `USER.md`, `MEMORY.md`), and extracts YAML frontmatter. Exposes a `Config` dataclass consumed by all other components.

**`miniclaw/skill_loader.py`** — Walks the `skills/` directory, discovers `SKILL.md` files, parses their YAML frontmatter (name, description, parameters) and Markdown body (LLM instructions). Returns structured `Skill` objects and can format them as XML for prompt injection.

**`miniclaw/tool_registry.py`** — Maps skill names to executable Python functions. Converts SKILL.md parameter definitions into Anthropic tool-use JSON schema via `to_anthropic_tools()`. Wraps every execution with EventBus lifecycle events (`tool_start`, `tool_end`, `tool_error`) and returns JSON results.

**`miniclaw/event_bus.py`** — Simple pub/sub system that decouples tool execution from display. The agent fires events; the CLI subscribes and renders them with `rich`. Tests subscribe and assert on event sequences. A future Telegram bot would subscribe and send status messages — the agent logic stays clean either way.

**`miniclaw/llm_provider.py`** — Wraps the Anthropic API for multi-turn tool-use conversations. Implements the ReAct loop: send messages to Claude, detect `tool_use` responses, execute tools, append results, repeat until Claude responds with text. Includes a max-iterations guard and handles API errors (auth, rate limits, network).

**`miniclaw/agent.py`** — The central orchestrator. Assembles a system prompt from SOUL.md + USER.md + skills list + MEMORY.md + current time. Loads/saves session history as JSON files. Delegates the ReAct loop to `LLMProvider` and tool execution to `ToolRegistry`.

**`miniclaw/gateway.py`** — Session manager and message router. Creates/loads sessions, dispatches slash commands, routes natural language input to the Agent, and catches errors to keep the REPL alive.

**`miniclaw/main.py`** — Interactive CLI using `rich`. Subscribes EventBus callbacks for tool progress display (spinner on start, checkmark on end, red X on error). Runs the REPL loop: prompt -> gateway -> display response.

**`miniclaw/tools/`** — Actual tool implementations. `folder_tools.py` lists directories. `excel_tools.py` reads xlsx files via openpyxl. `search_tools.py` performs brute-force keyword search across xlsx/csv/txt files.

## How to Add a New Skill

1. **Create the skill folder:**
   ```bash
   mkdir skills/my_new_skill
   ```

2. **Write the SKILL.md:**
   ```markdown
   ---
   name: my_new_skill
   description: Brief description of what it does.
   parameters:
     - name: param1
       type: string
       description: What this parameter is for
       required: true
   ---

   # Instructions
   When the user asks to [trigger phrase]:
   1. Call my_new_skill with the provided parameters
   2. Present the results clearly
   ```

3. **Implement the tool function** in `miniclaw/tools/`:
   ```python
   # miniclaw/tools/my_tools.py
   def my_new_skill(param1: str) -> dict:
       # Do the actual work
       return {"result": "data"}
   ```

4. **Register it** in `miniclaw/agent.py`:
   ```python
   from miniclaw.tools.my_tools import my_new_skill

   _TOOL_IMPLEMENTATIONS["my_new_skill"] = my_new_skill
   ```

5. **Restart MiniClaw** — the skill loader auto-discovers the new SKILL.md, the registry generates the Anthropic tool schema, and the LLM can immediately call it.

## How the EventBus Works

The EventBus separates "what happened" from "how to display it":

```python
from miniclaw.event_bus import EventBus, ToolEvent

bus = EventBus()

# Subscribe to events
bus.subscribe("tool_start", lambda e: print(f"Calling {e.tool_name}..."))
bus.subscribe("tool_end",   lambda e: print(f"Done in {e.duration_ms:.0f}ms"))
bus.subscribe("tool_error", lambda e: print(f"Failed: {e.error}"))

# Pass the bus to ToolRegistry — it emits events automatically
registry = ToolRegistry(event_bus=bus)
```

Every `ToolRegistry.execute()` call emits:
- `tool_start` — before execution (includes tool name and input)
- `tool_end` — after success (includes result JSON and duration)
- `tool_error` — after failure (includes error message and duration)

## Running Tests

```bash
# Unit tests (no API key needed)
pytest tests/ -k "not integration" -v

# Integration tests (requires API key)
ANTHROPIC_API_KEY=sk-ant-... pytest tests/test_integration.py -v --timeout=60

# All tests
ANTHROPIC_API_KEY=sk-ant-... pytest tests/ -v
```

## Design Principles

- **Tools do what the LLM cannot.** `list_folder` reads the filesystem. `read_excel` parses binary xlsx. `search_files` greps across files. The LLM handles reasoning, summarization, and natural language.
- **Events decouple concerns.** The agent fires lifecycle events. The CLI renders them with `rich`. A future Telegram bot would render them differently. The agent doesn't know or care.
- **Synchronous by default.** No async complexity. A CLI REPL has no concurrency to exploit.
- **Workspace-driven personality.** The agent's identity, rules, and memory come from plain Markdown files — inspectable and versionable.
