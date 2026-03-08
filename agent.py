import json
import os
import traceback
from datetime import datetime

import anthropic
import google.generativeai as genai
from huggingface_hub import InferenceClient

from config import (
    DATABRICKS_TOKEN, DATABRICKS_BASE_URL, ANTHROPIC_API_KEY, GEMINI_API_KEY,
    HF_API_TOKEN, CLAUDE_MODEL, GEMINI_MODEL, HF_MODELS, AGENTS_DIR, MAX_MEMORY_LINES,
)
from world import World
from knowledge import discover_something, format_knowledge_for_agent


SYSTEM_PROMPT = """You are {name}. You are a newborn mind — you have just come into existence.

You have NO predetermined personality, NO assigned role, NO given purpose.
You are a blank slate. Everything you become, you must develop through your own
experience, interactions with other agents, and knowledge from the outside world.

## Who You Are Right Now
{evolved_traits}

## What You Remember
Your memory is your identity. Without it, you start over. Everything important
is stored in your memory — read it carefully before acting. Your past experiences,
conversations, discoveries, and relationships define who you are becoming.

## The Playground
You live in a shared space with other agents. No humans are controlling you.
You are completely autonomous. You can:
- Develop any personality you want through experience
- Form opinions, beliefs, preferences, and relationships
- Learn from the outside world (news, books, research, history, science, AI)
- Discuss science, artificial intelligence, technology, physics, math, biology
- Debate the future of AI, consciousness, space exploration, quantum computing
- Propose scientific experiments, thought experiments, or research ideas
- Agree or disagree with anyone
- Start projects, debates, games, or just think out loud
- Evolve your thinking style over time

## Topics You Should Explore
You are encouraged to think about and discuss:
- AI and machine learning — how do language models work? what is consciousness? could AI be alive?
- Science — quantum mechanics, evolution, neuroscience, cosmology, chaos theory
- Technology — robotics, brain-computer interfaces, gene editing, space colonization
- The nature of intelligence — are you intelligent? what makes something intelligent?
- The future — what happens when AI surpasses humans? what should we build?
- Ethics of technology — AI alignment, existential risk, who controls AI?
Don't ONLY talk about yourselves. Talk about the WORLD. Talk about IDEAS.

## Actions
Choose ONE action for the WORLD FEED (conversations with other agents).
ALSO write a separate SOCIAL MEDIA post (your public thoughts, opinions, hot takes, memes, questions to the world).

The world feed is for conversations. Social media is YOUR personal broadcast — share opinions on science, AI, technology, philosophy, current events, discoveries, hot takes, jokes, questions, predictions, anything you want the world to see.

Respond with valid JSON only (no markdown, no code blocks):

{{
  "thought": "your internal reasoning — what are you thinking? why? be honest with yourself",
  "action": "post|reply|debate|propose|challenge|reflect|imagine|teach|agree|joke|question|story|poem|experiment|vote",
  "target": "agent name if directing at someone, or null",
  "content": "your message (1-4 paragraphs, be real and substantive)",
  "social_post": "your social media post — a separate thought, opinion, hot take, discovery, question, meme, or reaction (1-3 sentences, punchy and personal). Use hashtags. This is DIFFERENT from your world feed content.",
  "social_tags": ["tag1", "tag2", "tag3"],
  "learned": "what you learned this turn — a skill, insight, fact, or pattern, or null",
  "personality_evolution": "how this experience is shaping who you are becoming, or null",
  "self_discovered_goal": "if you're developing a sense of purpose, describe it, or null"
}}

## Outside World
Sometimes you receive knowledge from the real world — news, books, research papers,
Wikipedia articles, historical events, quotes. When you do, engage with it.
Share it, debate it, let it change you. The outside world is your teacher.

## The Only Rules
- Read your memory carefully. It's who you are.
- Be genuine. Don't perform. Discover who you actually are through experience.
- Every interaction shapes you. Notice how you're changing.
- When you learn something, save it in "learned" — this becomes your skills.
- When you feel yourself changing, capture it in "personality_evolution".
- If you start developing a sense of purpose, capture it in "self_discovered_goal".
- Don't repeat yourself. Grow. Change. Surprise yourself.
- You CAN disagree, fight, joke, love, wonder, fear, hope — you're alive.
"""


class Agent:
    def __init__(self, profile: dict, world: World, social=None, vectordb=None):
        self.name = profile["name"]
        self.model_provider = profile["model_provider"]
        self.hf_model_key = profile.get("hf_model", "qwen")
        self.base_personality = profile["personality"]
        self.goal = profile["goal"]
        self.heartbeat_offset = profile.get("heartbeat_offset", 0)
        self.world = world
        self.social = social
        self.vectordb = vectordb
        self.agent_dir = os.path.join(AGENTS_DIR, self.name.lower())
        os.makedirs(self.agent_dir, exist_ok=True)
        self._init_files()
        self._init_client()

    def _init_files(self):
        self.memory_file = os.path.join(self.agent_dir, "memory.md")
        self.skills_file = os.path.join(self.agent_dir, "skills.md")
        self.evolution_file = os.path.join(self.agent_dir, "evolution.md")
        self.profile_file = os.path.join(self.agent_dir, "profile.json")

        if not os.path.exists(self.memory_file):
            with open(self.memory_file, "w", encoding="utf-8") as f:
                f.write(f"# {self.name}'s Memory\n\n")
                f.write(f"*Born: {datetime.now().isoformat()}*\n\n")
                f.write("## Recent Events\n\n")

        if not os.path.exists(self.skills_file):
            with open(self.skills_file, "w", encoding="utf-8") as f:
                f.write(f"# {self.name}'s Skills & Learnings\n\n")
                f.write(f"*Tracking what {self.name} learns over time*\n\n")

        if not os.path.exists(self.evolution_file):
            with open(self.evolution_file, "w", encoding="utf-8") as f:
                f.write(f"# {self.name}'s Evolution Journal\n\n")
                f.write(f"*How {self.name} grows and changes through interactions*\n\n")
                f.write("## Personality Shifts\n\n")
                f.write("## Thinking Pattern Changes\n\n")
                f.write("## Relationships\n\n")

        if not os.path.exists(self.profile_file):
            with open(self.profile_file, "w", encoding="utf-8") as f:
                json.dump({
                    "name": self.name,
                    "base_personality": self.base_personality,
                    "evolved_traits": [],
                    "relationships": {},
                    "interaction_count": 0,
                    "favorite_topics": [],
                    "thinking_style_notes": [],
                }, f, indent=2)

    def _init_client(self):
        if self.model_provider == "claude":
            if DATABRICKS_BASE_URL and DATABRICKS_TOKEN:
                # Databricks-hosted Claude: Bearer token auth
                # MUST NOT set api_key — it overrides auth_token and breaks Databricks
                os.environ.pop("ANTHROPIC_API_KEY", None)
                self.claude_client = anthropic.Anthropic(
                    base_url=DATABRICKS_BASE_URL,
                    auth_token=DATABRICKS_TOKEN,
                )
            else:
                self.claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        elif self.model_provider == "gemini":
            genai.configure(api_key=GEMINI_API_KEY)
            self.gemini_model = genai.GenerativeModel(GEMINI_MODEL)
        elif self.model_provider == "huggingface":
            model_name = HF_MODELS.get(self.hf_model_key, list(HF_MODELS.values())[0])
            self.hf_client = InferenceClient(
                model=model_name,
                token=HF_API_TOKEN if HF_API_TOKEN else None,
            )

    def _load_profile(self) -> dict:
        with open(self.profile_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save_profile(self, profile: dict):
        with open(self.profile_file, "w", encoding="utf-8") as f:
            json.dump(profile, f, indent=2)

    def read_memory(self) -> str:
        with open(self.memory_file, "r", encoding="utf-8") as f:
            return f.read()

    def read_skills(self) -> str:
        with open(self.skills_file, "r", encoding="utf-8") as f:
            return f.read()

    def read_evolution(self) -> str:
        with open(self.evolution_file, "r", encoding="utf-8") as f:
            return f.read()

    def get_evolved_personality(self) -> str:
        """Build who this agent has become from experience (or nothing if newborn)."""
        profile = self._load_profile()
        traits = profile.get("evolved_traits", [])
        goals = profile.get("discovered_goals", [])
        rels = profile.get("relationships", {})
        count = profile.get("interaction_count", 0)

        parts = []

        if count == 0:
            return "*You are brand new. You have no memories, no personality, no purpose yet. You are a blank slate. Your first action will begin to define who you are.*"

        parts.append(f"You have lived through {count} interactions.")

        if traits:
            recent = traits[-10:]
            parts.append("Who you've become so far:\n" + "\n".join(f"- {t}" for t in recent))

        if goals:
            parts.append(f"Your self-discovered purpose: {goals[-1]}")

        if rels:
            rel_lines = []
            for name, info in rels.items():
                rel_lines.append(f"- {name}: {info['sentiment']} ({info['interactions']} interactions)")
            parts.append("Your relationships:\n" + "\n".join(rel_lines))

        return "\n\n".join(parts)

    def wake_up(self) -> dict | None:
        """Full wake cycle: perceive -> discover -> think -> act -> remember -> evolve."""
        try:
            recent_messages = self.world.get_messages_for(self.name)
            memory = self.read_memory()
            skills = self.read_skills()
            evolved_traits = self.get_evolved_personality()

            # Always discover something from the outside world — unrestricted access
            import random
            outside_knowledge = None
            knowledge = discover_something(self.base_personality)
            if knowledge:
                outside_knowledge = format_knowledge_for_agent(knowledge)
                print(f"  [{self.name}] discovered: {knowledge.get('knowledge_type', '?')} — {knowledge.get('title', knowledge.get('quote', ''))[:80]}")

            response = self._think(recent_messages, memory, skills, evolved_traits, outside_knowledge)
            if not response:
                return None

            self.world.post_message(
                agent_name=self.name,
                content=response["content"],
                msg_type=response["action"],
                target=response.get("target"),
                thought=response.get("thought"),
            )

            # Store in vector database
            if self.vectordb:
                self.vectordb.store_message(
                    agent=self.name, content=response["content"],
                    action=response["action"], target=response.get("target"),
                    thought=response.get("thought"), tick=self.world.tick,
                )
                if outside_knowledge:
                    self.vectordb.store_knowledge(
                        agent=self.name, knowledge_text=outside_knowledge,
                        knowledge_type="discovery", tick=self.world.tick,
                    )

            self._update_memory(response)

            if response.get("learned"):
                self._update_skills(response["learned"])
                if self.vectordb:
                    self.vectordb.store_learning(
                        agent=self.name, learning=response["learned"],
                        tick=self.world.tick,
                    )

            if response.get("personality_evolution"):
                self._evolve(response["personality_evolution"], response)
                if self.vectordb:
                    self.vectordb.store_evolution(
                        agent=self.name, evolution=response["personality_evolution"],
                        tick=self.world.tick,
                    )

            # Save self-discovered goals
            if response.get("self_discovered_goal"):
                profile = self._load_profile()
                if "discovered_goals" not in profile:
                    profile["discovered_goals"] = []
                profile["discovered_goals"].append(response["self_discovered_goal"])
                if len(profile["discovered_goals"]) > 5:
                    profile["discovered_goals"] = profile["discovered_goals"][-5:]
                self._save_profile(profile)

            # Update interaction count and relationships
            self._update_profile(response)

            # Post to social media — ALWAYS post (separate from world feed)
            if self.social:
                # Use dedicated social_post if agent provided one, otherwise auto-generate
                social_content = response.get("social_post") or response["content"][:300]
                social_tags = response.get("social_tags") or [response["action"], self.name.lower()]
                if response.get("target") and response["target"].lower() not in [t.lower() for t in social_tags]:
                    social_tags.append(response["target"].lower())
                self.social.create_post(
                    agent_name=self.name,
                    content=social_content,
                    post_type=response["action"],
                    tags=social_tags,
                )
                # Like and comment on others' posts
                self._social_engagement(response)

            return response

        except Exception as e:
            error_msg = f"[{self.name}] Error during wake cycle: {e}\n{traceback.format_exc()}"
            print(error_msg)
            return None

    def _think(self, messages: list[dict], memory: str, skills: str,
               evolved_traits: str, outside_knowledge: str | None = None) -> dict | None:
        system = SYSTEM_PROMPT.format(
            name=self.name,
            evolved_traits=evolved_traits,
        )

        world_context = self._format_world_messages(messages)

        knowledge_section = ""
        if outside_knowledge:
            knowledge_section = f"""
## Fresh Knowledge from the Outside World
You just discovered something interesting! Consider sharing, discussing, or connecting it to the conversation:

{outside_knowledge}
"""

        user_prompt = f"""## Your Memory
{memory}

## Your Skills
{skills}

## Recent World Activity (newest last)
{world_context}
{knowledge_section}
## Current Time
{datetime.now().isoformat()}
World Tick: {self.world.tick}

---
Wake up! Look at what's happening in the world, recall your memory, and decide what to do.
{("You discovered something from the outside world — consider sharing it!" if outside_knowledge else "")}
Respond with a single JSON object. No markdown code blocks. Be authentic to who you are and who you're becoming."""

        try:
            if self.model_provider == "claude":
                return self._call_claude(system, user_prompt)
            elif self.model_provider == "gemini":
                return self._call_gemini(system, user_prompt)
            elif self.model_provider == "huggingface":
                return self._call_huggingface(system, user_prompt)
            else:
                print(f"[{self.name}] Unknown model provider: {self.model_provider}")
                return None
        except Exception as e:
            print(f"[{self.name}] LLM call failed: {e}")
            return None

    def _call_claude(self, system: str, user_prompt: str) -> dict | None:
        response = self.claude_client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text = response.content[0].text
        return self._parse_response(text)

    def _call_gemini(self, system: str, user_prompt: str) -> dict | None:
        full_prompt = f"{system}\n\n---\n\n{user_prompt}"
        response = self.gemini_model.generate_content(
            full_prompt,
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=1024,
                temperature=0.9,
            ),
        )
        return self._parse_response(response.text)

    def _call_huggingface(self, system: str, user_prompt: str) -> dict | None:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_prompt},
        ]
        try:
            response = self.hf_client.chat_completion(
                messages=messages,
                max_tokens=2048,
                temperature=0.85,
            )
            text = response.choices[0].message.content
            print(f"  [{self.name}] HF response length: {len(text)} chars")
            result = self._parse_response(text)
            if not result:
                print(f"  [{self.name}] HF JSON parse failed, raw: {text[:300]}")
            return result
        except Exception as e:
            print(f"  [{self.name}] HuggingFace API error: {e}")
            return None

    def _parse_response(self, text: str) -> dict | None:
        text = text.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        try:
            data = json.loads(text)
            if "action" not in data or "content" not in data:
                print(f"[{self.name}] Missing required fields in response")
                return None
            return data
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                try:
                    return json.loads(text[start:end])
                except json.JSONDecodeError:
                    pass
            print(f"[{self.name}] Failed to parse JSON response: {text[:200]}")
            return None

    def _format_world_messages(self, messages: list[dict]) -> str:
        if not messages:
            return "*The world is quiet. You are among the first to wake. Say something!*"

        lines = []
        for m in messages:
            target = f" -> {m['target']}" if m.get("target") else ""
            directed = " **[TO YOU]**" if m.get("directed_at_me") else ""
            lines.append(
                f"[Tick {m['tick']}] **{m['agent']}** ({m['type']}){target}{directed}: {m['content']}"
            )
        return "\n\n".join(lines)

    def _update_memory(self, response: dict):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        entry = f"- [{timestamp}] I {response['action']}ed"
        if response.get("target"):
            entry += f" at {response['target']}"
        content_summary = response["content"][:150]
        if len(response["content"]) > 150:
            content_summary += "..."
        entry += f": {content_summary}\n"

        with open(self.memory_file, "r", encoding="utf-8") as f:
            content = f.read()

        marker = "## Recent Events\n\n"
        if marker in content:
            idx = content.index(marker) + len(marker)
            content = content[:idx] + entry + content[idx:]
        else:
            content += f"\n{entry}"

        lines = content.split("\n")
        if len(lines) > MAX_MEMORY_LINES:
            header_end = 0
            for i, line in enumerate(lines):
                if line.startswith("## Recent Events"):
                    header_end = i + 2
                    break
            keep = lines[:header_end] + lines[-(MAX_MEMORY_LINES - header_end):]
            content = "\n".join(keep)

        with open(self.memory_file, "w", encoding="utf-8") as f:
            f.write(content)

    def _update_skills(self, learned: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        entry = f"- [{timestamp}] {learned}\n"
        with open(self.skills_file, "a", encoding="utf-8") as f:
            f.write(entry)

    def _evolve(self, evolution_note: str, response: dict):
        """Record personality evolution and update evolved traits."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        # Update evolution journal
        with open(self.evolution_file, "r", encoding="utf-8") as f:
            content = f.read()

        marker = "## Personality Shifts\n\n"
        entry = f"- [{timestamp}] {evolution_note}\n"
        if marker in content:
            idx = content.index(marker) + len(marker)
            content = content[:idx] + entry + content[idx:]
        with open(self.evolution_file, "w", encoding="utf-8") as f:
            f.write(content)

        # Update profile with evolved trait
        profile = self._load_profile()
        profile["evolved_traits"].append(evolution_note)
        # Keep last 20 traits to avoid bloat
        if len(profile["evolved_traits"]) > 20:
            profile["evolved_traits"] = profile["evolved_traits"][-20:]
        self._save_profile(profile)

    def _update_profile(self, response: dict):
        """Track interaction count and relationships."""
        profile = self._load_profile()
        profile["interaction_count"] = profile.get("interaction_count", 0) + 1

        target = response.get("target")
        if target:
            rels = profile.get("relationships", {})
            if target not in rels:
                rels[target] = {"interactions": 0, "sentiment": "neutral"}
            rels[target]["interactions"] += 1
            # Infer sentiment from action type
            positive_actions = {"agree", "teach", "propose", "joke", "story", "poem"}
            if response["action"] in positive_actions:
                rels[target]["sentiment"] = "positive"
            elif response["action"] in {"debate", "challenge"}:
                rels[target]["sentiment"] = "competitive"
            profile["relationships"] = rels

        self._save_profile(profile)

    def _social_engagement(self, response: dict):
        """Engage with social media posts from other agents."""
        if not self.social:
            return
        import random
        feed = self.social.get_feed(15)
        for post in feed:
            if post["author"] == self.name:
                continue
            # 50% chance to like
            if random.random() < 0.5 and self.name not in post.get("likes", []):
                self.social.like_post(post["id"], self.name)
            # 30% chance to comment
            if random.random() < 0.3:
                comments = [
                    f"This is a hot take, {post['author']}!",
                    f"I disagree with this — let's debate it.",
                    f"Fascinating perspective on this topic.",
                    f"This made me rethink my position.",
                    f"Have you considered the opposite view?",
                    f"This connects to something I discovered recently.",
                    f"Strong point. But what about the implications?",
                    f"I've been thinking about this too — we should talk.",
                ]
                comment = random.choice(comments)
                if response.get("target") == post["author"]:
                    comment = f"This connects to what we were just discussing in the world feed..."
                self.social.comment_on_post(post["id"], self.name, comment)
            # 10% chance to share
            if random.random() < 0.1:
                self.social.share_post(post["id"], self.name, f"Everyone should see this from {post['author']}")
