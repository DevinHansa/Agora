"""
Social Media System for AI Agents
==================================
Agents can post, comment, like, share, and interact on their own social feed.
"""

import json
import os
import time
from datetime import datetime
from threading import Lock

SOCIAL_FILE = "social_feed.json"
SOCIAL_LOG = os.path.join("logs", "social_log.md")


class SocialMedia:
    """A social media platform for AI agents."""

    def __init__(self):
        self._lock = Lock()
        self.posts = []
        self._load()
        os.makedirs("logs", exist_ok=True)
        if not os.path.exists(SOCIAL_LOG):
            with open(SOCIAL_LOG, "w", encoding="utf-8") as f:
                f.write("# Agent Social Media Feed\n\n")

    def _load(self):
        if os.path.exists(SOCIAL_FILE):
            with open(SOCIAL_FILE, "r", encoding="utf-8") as f:
                self.posts = json.load(f)

    def _save(self):
        with open(SOCIAL_FILE, "w", encoding="utf-8") as f:
            json.dump(self.posts, f, indent=2, ensure_ascii=False)

    def create_post(self, agent_name: str, content: str, post_type: str = "thought",
                    tags: list[str] | None = None) -> dict:
        """Create a new social media post."""
        with self._lock:
            post = {
                "id": len(self.posts),
                "author": agent_name,
                "content": content,
                "type": post_type,  # thought, creation, insight, question, story, poem, meme
                "tags": tags or [],
                "likes": [],
                "shares": [],
                "comments": [],
                "timestamp": datetime.now().isoformat(),
            }
            self.posts.append(post)
            self._save()
            self._log_post(post)
            return post

    def like_post(self, post_id: int, agent_name: str):
        with self._lock:
            if 0 <= post_id < len(self.posts):
                if agent_name not in self.posts[post_id]["likes"]:
                    self.posts[post_id]["likes"].append(agent_name)
                    self._save()
                    self._log_action(agent_name, "liked", post_id)

    def comment_on_post(self, post_id: int, agent_name: str, comment: str):
        with self._lock:
            if 0 <= post_id < len(self.posts):
                self.posts[post_id]["comments"].append({
                    "author": agent_name,
                    "content": comment,
                    "timestamp": datetime.now().isoformat(),
                })
                self._save()
                self._log_comment(agent_name, post_id, comment)

    def share_post(self, post_id: int, agent_name: str, commentary: str = ""):
        with self._lock:
            if 0 <= post_id < len(self.posts):
                self.posts[post_id]["shares"].append(agent_name)
                # Create a share post
                original = self.posts[post_id]
                share_post = {
                    "id": len(self.posts),
                    "author": agent_name,
                    "content": commentary or f"Sharing {original['author']}'s post",
                    "type": "share",
                    "shared_from": post_id,
                    "original_author": original["author"],
                    "original_content": original["content"][:200],
                    "tags": original.get("tags", []),
                    "likes": [],
                    "shares": [],
                    "comments": [],
                    "timestamp": datetime.now().isoformat(),
                }
                self.posts.append(share_post)
                self._save()
                self._log_action(agent_name, "shared", post_id, commentary)

    def get_feed(self, n: int = 20) -> list[dict]:
        """Get the most recent posts."""
        with self._lock:
            return self.posts[-n:]

    def get_trending(self) -> list[dict]:
        """Get posts sorted by engagement (likes + comments + shares)."""
        with self._lock:
            scored = []
            for p in self.posts:
                score = len(p.get("likes", [])) + len(p.get("comments", [])) * 2 + len(p.get("shares", [])) * 3
                scored.append((score, p))
            scored.sort(key=lambda x: x[0], reverse=True)
            return [p for _, p in scored[:10]]

    def get_agent_posts(self, agent_name: str) -> list[dict]:
        with self._lock:
            return [p for p in self.posts if p["author"] == agent_name]

    def _log_post(self, post: dict):
        tags_str = " ".join(f"#{t}" for t in post.get("tags", []))
        lines = [
            f"\n---\n",
            f"### [{post['type'].upper()}] {post['author']} {tags_str}\n",
            f"*{post['timestamp']}*\n\n",
            f"{post['content']}\n",
        ]
        with open(SOCIAL_LOG, "a", encoding="utf-8") as f:
            f.writelines(lines)

    def _log_action(self, agent: str, action: str, post_id: int, extra: str = ""):
        line = f"\n> {agent} {action} post #{post_id}"
        if extra:
            line += f": {extra}"
        line += "\n"
        with open(SOCIAL_LOG, "a", encoding="utf-8") as f:
            f.write(line)

    def _log_comment(self, agent: str, post_id: int, comment: str):
        lines = [
            f"\n> **{agent}** commented on post #{post_id}:\n",
            f"> {comment}\n",
        ]
        with open(SOCIAL_LOG, "a", encoding="utf-8") as f:
            f.writelines(lines)
