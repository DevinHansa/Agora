"""
Vector Database for AI Agents Playground
=========================================
Stores all playground events (messages, learnings, discoveries, evolutions)
in a ChromaDB vector database for semantic search and long-term memory.
"""

import json
import os
from datetime import datetime

import chromadb
from chromadb.config import Settings

DB_DIR = "vector_db"


class PlaygroundVectorDB:
    """Persistent vector database for the entire playground."""

    def __init__(self):
        os.makedirs(DB_DIR, exist_ok=True)
        self.client = chromadb.PersistentClient(path=DB_DIR)

        # Collection for all world messages
        self.messages = self.client.get_or_create_collection(
            name="messages",
            metadata={"description": "All messages posted to the world board"},
        )

        # Collection for agent learnings/skills
        self.learnings = self.client.get_or_create_collection(
            name="learnings",
            metadata={"description": "Skills and insights agents have learned"},
        )

        # Collection for personality evolutions
        self.evolutions = self.client.get_or_create_collection(
            name="evolutions",
            metadata={"description": "How agents evolved over time"},
        )

        # Collection for outside knowledge discovered
        self.knowledge = self.client.get_or_create_collection(
            name="knowledge",
            metadata={"description": "Knowledge discovered from the outside world"},
        )

    def store_message(self, agent: str, content: str, action: str,
                      target: str | None, thought: str | None, tick: int):
        """Store a world message."""
        doc_id = f"msg-{tick}-{agent}-{self.messages.count()}"
        metadata = {
            "agent": agent,
            "action": action,
            "target": target or "",
            "tick": tick,
            "timestamp": datetime.now().isoformat(),
        }
        # Include thought in the searchable document
        full_text = content
        if thought:
            full_text = f"[Thought: {thought}] {content}"

        self.messages.add(
            documents=[full_text],
            metadatas=[metadata],
            ids=[doc_id],
        )

    def store_learning(self, agent: str, learning: str, tick: int):
        """Store an agent's learning."""
        doc_id = f"learn-{tick}-{agent}-{self.learnings.count()}"
        self.learnings.add(
            documents=[learning],
            metadatas=[{
                "agent": agent,
                "tick": tick,
                "timestamp": datetime.now().isoformat(),
            }],
            ids=[doc_id],
        )

    def store_evolution(self, agent: str, evolution: str, tick: int):
        """Store a personality evolution."""
        doc_id = f"evo-{tick}-{agent}-{self.evolutions.count()}"
        self.evolutions.add(
            documents=[evolution],
            metadatas=[{
                "agent": agent,
                "tick": tick,
                "timestamp": datetime.now().isoformat(),
            }],
            ids=[doc_id],
        )

    def store_knowledge(self, agent: str, knowledge_text: str,
                        knowledge_type: str, tick: int):
        """Store outside knowledge discovered by an agent."""
        doc_id = f"know-{tick}-{agent}-{self.knowledge.count()}"
        self.knowledge.add(
            documents=[knowledge_text],
            metadatas=[{
                "agent": agent,
                "knowledge_type": knowledge_type,
                "tick": tick,
                "timestamp": datetime.now().isoformat(),
            }],
            ids=[doc_id],
        )

    def search_messages(self, query: str, n: int = 5, agent: str | None = None) -> list[dict]:
        """Semantic search across all messages."""
        where = {"agent": agent} if agent else None
        results = self.messages.query(
            query_texts=[query],
            n_results=n,
            where=where,
        )
        return self._format_results(results)

    def search_learnings(self, query: str, n: int = 5, agent: str | None = None) -> list[dict]:
        """Search agent learnings."""
        where = {"agent": agent} if agent else None
        results = self.learnings.query(
            query_texts=[query],
            n_results=n,
            where=where,
        )
        return self._format_results(results)

    def search_knowledge(self, query: str, n: int = 5) -> list[dict]:
        """Search outside knowledge."""
        results = self.knowledge.query(
            query_texts=[query],
            n_results=n,
        )
        return self._format_results(results)

    def get_agent_history(self, agent: str, n: int = 20) -> list[dict]:
        """Get all history for a specific agent."""
        results = self.messages.query(
            query_texts=[""],
            n_results=n,
            where={"agent": agent},
        )
        return self._format_results(results)

    def get_stats(self) -> dict:
        """Get database statistics."""
        return {
            "total_messages": self.messages.count(),
            "total_learnings": self.learnings.count(),
            "total_evolutions": self.evolutions.count(),
            "total_knowledge": self.knowledge.count(),
        }

    def _format_results(self, results) -> list[dict]:
        """Format ChromaDB results into readable dicts."""
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]
        formatted = []
        for i, doc in enumerate(docs):
            item = {"content": doc}
            if i < len(metas):
                item.update(metas[i])
            if i < len(distances):
                item["relevance"] = 1 - distances[i]  # Convert distance to similarity
            formatted.append(item)
        return formatted
