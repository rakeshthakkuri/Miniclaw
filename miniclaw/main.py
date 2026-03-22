"""Interactive CLI / Telegram entry point for MiniClaw.

Usage:
    python -m miniclaw.main              # CLI mode (default)
    python -m miniclaw.main --telegram   # Telegram bot mode
"""

from __future__ import annotations

import argparse
import json
import sys

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown

from miniclaw.config import load_config
from miniclaw.event_bus import EventBus, ToolEvent
from miniclaw.agent import Agent
from miniclaw.gateway import Gateway

console = Console()


def _on_tool_start(event: ToolEvent) -> None:
    args = ", ".join(f'{k}="{v}"' for k, v in event.tool_input.items()
                     if k != "path_validator")
    console.print(f"   [bold cyan]🔧 Calling {event.tool_name}({args})...[/]")


def _on_tool_end(event: ToolEvent) -> None:
    summary = _summarize_result(event.tool_name, event.result)
    console.print(f"   [bold green]✅ Done ({event.duration_ms:.0f}ms)[/] — {summary}")


def _on_tool_error(event: ToolEvent) -> None:
    console.print(f"   [bold red]❌ {event.tool_name} failed: {event.error}[/]")


def _summarize_result(tool_name: str, result_json: str | None) -> str:
    if not result_json:
        return "no result"
    try:
        data = json.loads(result_json)
    except json.JSONDecodeError:
        return "result received"

    if "error" in data:
        return data["error"]

    if tool_name == "list_folder":
        return f"{data.get('total_count', 0)} files found ({data.get('excel_count', 0)} Excel)"
    if tool_name == "read_excel":
        return f"{data.get('total_rows', 0)} rows × {data.get('total_columns', 0)} columns"
    if tool_name == "search_files":
        return f"{data.get('total_matches', 0)} matches in {len(data.get('matches', []))} file(s)"
    return "done"


def _print_banner() -> None:
    banner = (
        "[bold]🦞 MiniClaw v0.1.0[/]\n"
        "Your local AI file assistant\n"
        "Type [bold]/help[/] for commands"
    )
    console.print(Panel(banner, border_style="bright_cyan"))


def _print_skills(agent: Agent) -> None:
    names = [s.name for s in agent.skills]
    console.print(f"Loaded {len(names)} skills: [bold]{', '.join(names)}[/]")


def _run_cli(gateway: Gateway, config: "Config") -> None:
    """Run the interactive CLI REPL."""
    _print_skills(gateway.agent)
    console.print(f"Session: [bold]new ({gateway.session_id})[/]")
    console.print(f"Sandbox: [bold]{config.allowed_folder}[/]\n")

    while True:
        try:
            user_input = console.input("[bold]🦞 You > [/]")
        except (EOFError, KeyboardInterrupt):
            console.print("\n[dim]👋 Goodbye! Session saved.[/]")
            break

        if not user_input.strip():
            continue

        result = gateway.process_input(user_input)

        if result.is_command:
            if result.text:
                console.print(f"   {result.text}")
            if result.should_quit:
                console.print("[dim]👋[/]")
                break
        else:
            if result.text:
                console.print()
                console.print(Markdown(f"**🤖 MiniClaw >** {result.text}"))
                console.print()


def main() -> None:
    """Entry point — CLI or Telegram mode."""
    parser = argparse.ArgumentParser(description="MiniClaw AI File Assistant")
    parser.add_argument(
        "--telegram", action="store_true",
        help="Run as a Telegram bot instead of CLI",
    )
    args = parser.parse_args()

    if not args.telegram:
        _print_banner()

    try:
        config = load_config()
    except ValueError as e:
        console.print(f"[bold red]Configuration error:[/] {e}")
        sys.exit(1)

    event_bus = EventBus()
    if not args.telegram:
        event_bus.subscribe("tool_start", _on_tool_start)
        event_bus.subscribe("tool_end", _on_tool_end)
        event_bus.subscribe("tool_error", _on_tool_error)

    agent = Agent(config, event_bus=event_bus)
    gateway = Gateway(agent)

    if args.telegram:
        from miniclaw.channels.telegram_channel import TelegramChannel
        channel = TelegramChannel(config, agent, gateway)
        channel.run()
    else:
        _run_cli(gateway, config)


if __name__ == "__main__":
    main()
