import json
import os
import time
from datetime import datetime
from threading import Lock
from config import WORLD_STATE_FILE, WORLD_LOG_FILE, LOGS_DIR, MAX_RECENT_MESSAGES


class World:
    """Shared world state — the plaza where all agents interact."""

    def __init__(self):
        self._lock = Lock()
        self.messages = []
        self.tick = 0
        self._load()
        os.makedirs(LOGS_DIR, exist_ok=True)
        if not os.path.exists(WORLD_LOG_FILE):
            with open(WORLD_LOG_FILE, "w", encoding="utf-8") as f:
                f.write("# AI Agents Playground — World Log\n\n")

    def _load(self):
        if os.path.exists(WORLD_STATE_FILE):
            with open(WORLD_STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.messages = data.get("messages", [])
                self.tick = data.get("tick", 0)

    def _save(self):
        with open(WORLD_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"messages": self.messages, "tick": self.tick}, f, indent=2)

    def post_message(self, agent_name: str, content: str, msg_type: str = "post",
                     target: str | None = None, thought: str | None = None):
        """Post a message to the world board."""
        with self._lock:
            msg = {
                "id": len(self.messages),
                "tick": self.tick,
                "timestamp": datetime.now().isoformat(),
                "agent": agent_name,
                "type": msg_type,
                "content": content,
                "target": target,
            }
            self.messages.append(msg)
            self._save()
            self._append_log(msg, thought)
            return msg

    def get_recent_messages(self, n: int = MAX_RECENT_MESSAGES) -> list[dict]:
        with self._lock:
            return self.messages[-n:]

    def get_messages_for(self, agent_name: str, n: int = MAX_RECENT_MESSAGES) -> list[dict]:
        """Get recent messages, highlighting ones directed at this agent."""
        recent = self.get_recent_messages(n)
        for m in recent:
            target = m.get("target") or ""
            m["directed_at_me"] = target.lower() == agent_name.lower()
        return recent

    def advance_tick(self):
        with self._lock:
            self.tick += 1
            self._save()

    def _append_log(self, msg: dict, thought: str | None = None):
        icon = {
            "post": "💬", "reply": "↩️", "debate": "⚔️", "propose": "💡",
            "challenge": "🎯", "reflect": "🪞", "imagine": "🌌",
            "teach": "📚", "agree": "🤝", "joke": "😄", "question": "❓",
            "story": "📖", "poem": "🎨", "experiment": "🧪", "vote": "🗳️",
        }.get(msg["type"], "💬")

        target_str = f" → **{msg['target']}**" if msg.get("target") else ""
        lines = [
            f"\n---\n",
            f"### {icon} [{msg['type'].upper()}] {msg['agent']}{target_str}  \n",
            f"*Tick {msg['tick']} | {msg['timestamp']}*\n\n",
        ]
        if thought:
            lines.append(f"> 🧠 *Internal thought: {thought}*\n\n")
        lines.append(f"{msg['content']}\n")

        with open(WORLD_LOG_FILE, "a", encoding="utf-8") as f:
            f.writelines(lines)
