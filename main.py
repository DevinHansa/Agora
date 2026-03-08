#!/usr/bin/env python3
"""
AI Agents Playground — Autonomous Agent Sandbox
================================================
Agents wake up on staggered schedule, perceive the world, think, act, and remember.
No human intervention. Just agents being agents.

Usage:
    python main.py                  # Run in staggered mode (30min between agents)
    python main.py --fast           # Run in fast mode (all agents each tick, 30s apart)
    python main.py --ticks 10       # Run for 10 ticks then stop
    python main.py --reset          # Reset all agent memory and world state
"""

import argparse
import io
import os
import shutil
import sys
import time
from datetime import datetime

# Fix Windows console encoding for emoji/unicode
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from config import (
    AGENT_PROFILES, HEARTBEAT_INTERVAL, AGENT_WAKE_INTERVAL,
    STAGGERED_MODE, AGENTS_DIR, LOGS_DIR, WORLD_STATE_FILE, SOCIAL_FEED_FILE,
)
from world import World
from agent import Agent
from social import SocialMedia
from vectordb import PlaygroundVectorDB


console = Console(force_terminal=True)


ACTION_ICONS = {
    "post": "💬", "reply": "↩️", "debate": "⚔️", "propose": "💡",
    "challenge": "🎯", "reflect": "🪞", "imagine": "🌌",
    "teach": "📚", "agree": "🤝", "joke": "😄", "question": "❓",
    "story": "📖", "poem": "🎨", "experiment": "🧪", "vote": "🗳️",
}


def backup_playground():
    """Backup all playground data before a reset."""
    backup_dir = "backups"
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"backup_{timestamp}")
    os.makedirs(backup_path, exist_ok=True)

    items_backed_up = 0
    for d in [AGENTS_DIR, LOGS_DIR, "vector_db", "knowledge_cache"]:
        if os.path.exists(d):
            dest = os.path.join(backup_path, d)
            shutil.copytree(d, dest)
            items_backed_up += 1
    for f in [WORLD_STATE_FILE, SOCIAL_FEED_FILE]:
        if os.path.exists(f):
            shutil.copy2(f, backup_path)
            items_backed_up += 1

    if items_backed_up > 0:
        console.print(f"[bold green]Backup saved to {backup_path}/ ({items_backed_up} items)[/bold green]")
    else:
        console.print("[dim]Nothing to backup — playground is already empty.[/dim]")
    return backup_path


def reset_playground():
    """Backup first, then wipe all agent memory, skills, world state, and vector db."""
    # Always backup before wiping
    backup_playground()

    for d in [AGENTS_DIR, LOGS_DIR, "vector_db", "knowledge_cache"]:
        if os.path.exists(d):
            shutil.rmtree(d)
    for f in [WORLD_STATE_FILE, SOCIAL_FEED_FILE]:
        if os.path.exists(f):
            os.remove(f)
    console.print("[bold red]Playground reset. All memories wiped.[/bold red]")


def create_status_table(agents: list[Agent], world: World, current_agent: str | None, tick: int, vdb: PlaygroundVectorDB) -> Table:
    table = Table(title=f"🌍 AI Agents Playground — Tick {tick}", expand=True)
    table.add_column("Agent", style="bold cyan", width=10)
    table.add_column("Model", style="dim", width=12)
    table.add_column("Status", width=12)
    table.add_column("Skills", justify="right", width=8)
    table.add_column("Messages", justify="right", width=10)

    for agent in agents:
        skill_count = 0
        if os.path.exists(agent.skills_file):
            with open(agent.skills_file, "r") as f:
                skill_count = sum(1 for line in f if line.startswith("- ["))

        msg_count = sum(1 for m in world.messages if m["agent"] == agent.name)

        status = "💤 Sleeping"
        if current_agent == agent.name:
            status = "⚡ ACTIVE"

        table.add_row(
            agent.name,
            agent.model_provider.upper()[:10],
            status,
            str(skill_count),
            str(msg_count),
        )

    return table


def print_agent_result(agent_name: str, result: dict | None):
    """Print a single agent's action result."""
    if not result:
        console.print(f"  [dim]💤 {agent_name} had nothing to say[/dim]")
        return

    icon = ACTION_ICONS.get(result["action"], "💬")
    target_str = f" → {result['target']}" if result.get("target") else ""
    console.print(f"  {icon} [bold]{agent_name}[/bold] [{result['action']}]{target_str}")

    if result.get("thought"):
        thought = result["thought"][:120]
        if len(result.get("thought", "")) > 120:
            thought += "..."
        console.print(f"     [dim]🧠 {thought}[/dim]")

    preview = result["content"][:200]
    if len(result["content"]) > 200:
        preview += "..."
    console.print(f"     [white]{preview}[/white]")

    if result.get("learned"):
        console.print(f"     [green]📝 Learned: {result['learned']}[/green]")
    if result.get("personality_evolution"):
        console.print(f"     [yellow]🌱 Evolved: {result['personality_evolution'][:100]}[/yellow]")


def run_staggered(agents: list[Agent], world: World, vdb: PlaygroundVectorDB, max_ticks: int | None):
    """
    Staggered mode: One agent wakes at a time, AGENT_WAKE_INTERVAL apart.
    Example with 30min interval and 8 agents:
      1:30 AM — Echo wakes, does its thing, sleeps
      2:00 AM — Flux wakes, does its thing, sleeps
      2:30 AM — Nova wakes ...
      etc.
    Full cycle = 8 agents * 30 min = 4 hours, then repeats.
    """
    interval_min = AGENT_WAKE_INTERVAL // 60
    cycle_time = len(agents) * interval_min
    console.print(f"[bold green]▶ STAGGERED MODE[/bold green]")
    console.print(f"[dim]Each agent wakes every {cycle_time} min ({interval_min} min between agents)[/dim]")
    console.print(f"[dim]Press Ctrl+C to stop. Watch logs/world_log.md for the full story.[/dim]\n")

    tick = world.tick
    agent_idx = 0
    ticks_done = 0
    try:
        while True:
            world.advance_tick()
            tick = world.tick
            agent = agents[agent_idx % len(agents)]

            console.print(f"\n{'='*60}")
            console.print(f"[bold yellow]⏰ Tick {tick}[/bold yellow] — [cyan]{agent.name}[/cyan]'s turn  ({datetime.now().strftime('%H:%M:%S')})")
            console.print(f"[dim]Next agent in {interval_min} minutes[/dim]")
            console.print(f"{'='*60}")

            console.print(f"\n  [cyan]🔔 Waking {agent.name} ({agent.model_provider})...[/cyan]")
            result = agent.wake_up()
            print_agent_result(agent.name, result)

            console.print()
            stats = vdb.get_stats()
            console.print(f"  [dim]Vector DB: {stats['total_messages']} msgs | {stats['total_learnings']} learnings | {stats['total_knowledge']} discoveries[/dim]")
            console.print(create_status_table(agents, world, None, tick, vdb))

            agent_idx += 1
            ticks_done += 1

            if max_ticks and ticks_done >= max_ticks:
                console.print(f"\n[bold yellow]Completed {max_ticks} ticks. Stopping.[/bold yellow]")
                break

            console.print(f"\n[dim]Next wake: {agents[agent_idx % len(agents)].name} in {interval_min} min...[/dim]")
            time.sleep(AGENT_WAKE_INTERVAL)

    except KeyboardInterrupt:
        _print_shutdown(tick, world, vdb)


def run_fast(agents: list[Agent], world: World, vdb: PlaygroundVectorDB, max_ticks: int | None):
    """Fast mode: All agents wake each tick, short interval between ticks."""
    console.print(f"[bold green]▶ FAST MODE[/bold green]")
    console.print(f"[dim]All agents wake each tick. {HEARTBEAT_INTERVAL}s between ticks.[/dim]")
    console.print(f"[dim]Press Ctrl+C to stop. Watch logs/world_log.md for the full story.[/dim]\n")

    tick = world.tick
    ticks_done = 0
    try:
        while True:
            world.advance_tick()
            tick = world.tick

            console.print(f"\n{'='*60}")
            console.print(f"[bold yellow]⏰ HEARTBEAT — Tick {tick}[/bold yellow]  ({datetime.now().strftime('%H:%M:%S')})")
            console.print(f"{'='*60}")

            for agent in agents:
                console.print(f"\n  [cyan]🔔 Waking {agent.name}...[/cyan]")
                result = agent.wake_up()
                print_agent_result(agent.name, result)
                time.sleep(3)

            ticks_done += 1
            console.print()
            stats = vdb.get_stats()
            console.print(f"  [dim]Vector DB: {stats['total_messages']} msgs | {stats['total_learnings']} learnings | {stats['total_knowledge']} discoveries[/dim]")
            console.print(create_status_table(agents, world, None, tick, vdb))

            if max_ticks and ticks_done >= max_ticks:
                console.print(f"\n[bold yellow]Completed {max_ticks} ticks. Stopping.[/bold yellow]")
                break

            console.print(f"\n[dim]Next heartbeat in {HEARTBEAT_INTERVAL}s...[/dim]")
            time.sleep(HEARTBEAT_INTERVAL)

    except KeyboardInterrupt:
        _print_shutdown(tick, world, vdb)


def _print_shutdown(tick, world, vdb):
    stats = vdb.get_stats()
    console.print("\n\n[bold red]⏹ Playground stopped.[/bold red]")
    console.print(f"[dim]Total ticks: {tick} | Messages: {len(world.messages)}[/dim]")
    console.print(f"[dim]Vector DB: {stats['total_messages']} msgs | {stats['total_learnings']} learnings | {stats['total_evolutions']} evolutions | {stats['total_knowledge']} discoveries[/dim]")
    console.print(f"[dim]Dashboard: http://localhost:8080[/dim]")
    console.print(f"[dim]Logs: logs/world_log.md | logs/social_log.md[/dim]")


def run_playground(max_ticks: int | None = None, fast: bool = False):
    mode = "FAST" if fast else "STAGGERED (30min per agent)"
    console.print(Panel.fit(
        "[bold magenta]🎪 AI Agents Playground[/bold magenta]\n"
        "[dim]Autonomous agents thinking, debating, creating, and evolving[/dim]\n"
        f"[dim]Mode: {mode} | Agents: {len(AGENT_PROFILES)}[/dim]",
        border_style="magenta",
    ))

    # Initialize systems
    world = World()
    social = SocialMedia()
    vdb = PlaygroundVectorDB()

    console.print("[dim]Vector database initialized.[/dim]")

    # Create agents
    agents = []
    for profile in AGENT_PROFILES:
        agent = Agent(profile, world, social=social, vectordb=vdb)
        agents.append(agent)
        console.print(f"  ✓ [bold]{agent.name}[/bold] ({agent.model_provider}) initialized")

    console.print()

    if fast:
        run_fast(agents, world, vdb, max_ticks)
    else:
        run_staggered(agents, world, vdb, max_ticks)


def main():
    parser = argparse.ArgumentParser(description="AI Agents Playground")
    parser.add_argument("--ticks", type=int, default=None, help="Max ticks to run (default: infinite)")
    parser.add_argument("--fast", action="store_true", help="Fast mode: all agents wake each tick")
    parser.add_argument("--reset", action="store_true", help="Reset all agent memory and world state (auto-backs up first)")
    parser.add_argument("--backup", action="store_true", help="Backup current playground state without resetting")
    args = parser.parse_args()

    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    if args.backup:
        backup_playground()
        return

    if args.reset:
        reset_playground()
        return

    run_playground(max_ticks=args.ticks, fast=args.fast)


if __name__ == "__main__":
    main()
