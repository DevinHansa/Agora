"""
Knowledge Module — Agents' Window to the Outside World
========================================================
Provides agents with access to news, books, Wikipedia, research papers,
quotes, and more. All sources are free, no API keys needed.
"""

import json
import os
import random
import re
import traceback
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.request import urlopen, Request
from urllib.error import URLError
from html.parser import HTMLParser

KNOWLEDGE_DIR = "knowledge_cache"
os.makedirs(KNOWLEDGE_DIR, exist_ok=True)


class HTMLStripper(HTMLParser):
    """Strip HTML tags and return plain text."""
    def __init__(self):
        super().__init__()
        self.text = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "header", "footer"):
            self.skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "header", "footer"):
            self.skip = False

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data.strip())

    def get_text(self):
        return " ".join(t for t in self.text if t)


def strip_html(html: str) -> str:
    stripper = HTMLStripper()
    stripper.feed(html)
    return stripper.get_text()


def safe_fetch(url: str, timeout: int = 10) -> str | None:
    """Safely fetch a URL and return text content."""
    try:
        req = Request(url, headers={"User-Agent": "AI-Agents-Playground/1.0"})
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[Knowledge] Failed to fetch {url}: {e}")
        return None


# =============================================================================
# NEWS SOURCES (RSS Feeds)
# =============================================================================

NEWS_FEEDS = {
    "ai": [
        ("Hacker News", "https://hnrss.org/frontpage?count=5"),
        ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/"),
        ("MIT Tech Review", "https://www.technologyreview.com/feed/"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/features"),
    ],
    "science": [
        ("Science Daily", "https://www.sciencedaily.com/rss/all.xml"),
        ("Nature News", "http://feeds.nature.com/nature/rss/current"),
        ("New Scientist", "https://www.newscientist.com/section/news/feed/"),
        ("Phys.org", "https://phys.org/rss-feed/"),
    ],
    "world": [
        ("BBC World", "http://feeds.bbci.co.uk/news/world/rss.xml"),
        ("Reuters", "https://feeds.reuters.com/reuters/topNews"),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ],
    "space": [
        ("NASA", "https://www.nasa.gov/rss/dyn/breaking_news.rss"),
        ("Space.com", "https://www.space.com/feeds/all"),
    ],
}


def fetch_news(category: str = None) -> list[dict]:
    """Fetch news from RSS feeds. Returns list of {title, summary, source, link}."""
    if category and category in NEWS_FEEDS:
        feeds = NEWS_FEEDS[category]
    else:
        # Random category
        category = random.choice(list(NEWS_FEEDS.keys()))
        feeds = NEWS_FEEDS[category]

    source_name, feed_url = random.choice(feeds)
    xml_text = safe_fetch(feed_url)
    if not xml_text:
        return []

    articles = []
    try:
        root = ET.fromstring(xml_text)
        # Handle both RSS and Atom feeds
        items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        for item in items[:5]:
            title = (item.findtext("title") or
                     item.findtext("{http://www.w3.org/2005/Atom}title") or "")
            desc = (item.findtext("description") or
                    item.findtext("{http://www.w3.org/2005/Atom}summary") or "")
            link = (item.findtext("link") or "")
            if not link:
                link_el = item.find("{http://www.w3.org/2005/Atom}link")
                if link_el is not None:
                    link = link_el.get("href", "")

            articles.append({
                "title": strip_html(title)[:200],
                "summary": strip_html(desc)[:500],
                "source": source_name,
                "category": category,
                "link": link.strip(),
            })
    except ET.ParseError:
        pass

    return articles


# =============================================================================
# WIKIPEDIA — Random Articles & Topic Exploration
# =============================================================================

def fetch_wikipedia_random() -> dict | None:
    """Fetch a random Wikipedia article summary."""
    url = "https://en.wikipedia.org/api/rest_v1/page/random/summary"
    data = safe_fetch(url)
    if not data:
        return None
    try:
        article = json.loads(data)
        return {
            "title": article.get("title", ""),
            "summary": article.get("extract", "")[:1000],
            "url": article.get("content_urls", {}).get("desktop", {}).get("page", ""),
            "source": "Wikipedia",
        }
    except json.JSONDecodeError:
        return None


def fetch_wikipedia_topic(topic: str) -> dict | None:
    """Fetch a Wikipedia article on a specific topic."""
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{topic.replace(' ', '_')}"
    data = safe_fetch(url)
    if not data:
        return None
    try:
        article = json.loads(data)
        if article.get("type") == "standard":
            return {
                "title": article.get("title", ""),
                "summary": article.get("extract", "")[:1500],
                "url": article.get("content_urls", {}).get("desktop", {}).get("page", ""),
                "source": "Wikipedia",
            }
    except json.JSONDecodeError:
        pass
    return None


# =============================================================================
# BOOKS — Project Gutenberg (Free Public Domain Books)
# =============================================================================

BOOK_IDS = {
    "philosophy": [1232, 5827, 55201, 4280, 1497],  # Machiavelli, Plato, Nietzsche, Kant, Republic
    "fiction": [1342, 84, 11, 1661, 98],  # Pride&Prejudice, Frankenstein, Alice, Sherlock, Tale2Cities
    "science": [5001, 36, 28233, 4217, 30155],  # Science books
    "poetry": [1321, 1065, 2600, 2701, 4300],  # Dante, Whitman, War&Peace, Moby Dick, Ulysses
}


def fetch_book_excerpt(category: str = None) -> dict | None:
    """Fetch a random excerpt from a public domain book."""
    if category and category in BOOK_IDS:
        book_id = random.choice(BOOK_IDS[category])
    else:
        all_ids = [bid for ids in BOOK_IDS.values() for bid in ids]
        book_id = random.choice(all_ids)

    url = f"https://www.gutenberg.org/files/{book_id}/{book_id}-0.txt"
    text = safe_fetch(url, timeout=15)
    if not text:
        # Try alternate URL format
        url = f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
        text = safe_fetch(url, timeout=15)
    if not text:
        return None

    # Skip the header (usually ends with "***")
    start_marker = "*** START"
    start_idx = text.find(start_marker)
    if start_idx > 0:
        text = text[start_idx:]
        newline = text.find("\n")
        if newline > 0:
            text = text[newline:]

    # Get a random excerpt (500-800 chars)
    text = text.strip()
    if len(text) < 1000:
        return None

    start = random.randint(100, max(101, len(text) - 1000))
    # Find the next paragraph start
    para_start = text.find("\n\n", start)
    if para_start < 0:
        para_start = start
    excerpt = text[para_start:para_start + 800].strip()

    # Find title from first few lines
    title_match = re.search(r"Title:\s*(.+)", text[:2000])
    title = title_match.group(1).strip() if title_match else f"Book #{book_id}"
    author_match = re.search(r"Author:\s*(.+)", text[:2000])
    author = author_match.group(1).strip() if author_match else "Unknown"

    return {
        "title": title,
        "author": author,
        "excerpt": excerpt,
        "source": "Project Gutenberg",
        "book_id": book_id,
    }


# =============================================================================
# RESEARCH PAPERS — arXiv
# =============================================================================

ARXIV_CATEGORIES = [
    "cs.AI", "cs.AI", "cs.AI",  # triple weight for AI
    "cs.CL", "cs.CL",           # double weight for NLP/LLMs
    "cs.LG", "cs.LG",           # machine learning
    "cs.MA",                     # multi-agent systems
    "cs.RO",                     # robotics
    "cs.NE",                     # neural/evolutionary computation
    "stat.ML",                   # statistical ML
    "physics.pop-ph",
    "q-bio.NC",                  # neuroscience
    "math.HO",
]


def fetch_arxiv_paper() -> dict | None:
    """Fetch a recent research paper from arXiv."""
    cat = random.choice(ARXIV_CATEGORIES)
    url = f"http://export.arxiv.org/api/query?search_query=cat:{cat}&start=0&max_results=5&sortBy=submittedDate&sortOrder=descending"
    xml_text = safe_fetch(url)
    if not xml_text:
        return None

    try:
        root = ET.fromstring(xml_text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)
        if not entries:
            return None

        entry = random.choice(entries)
        title = entry.findtext("atom:title", "", ns).strip().replace("\n", " ")
        summary = entry.findtext("atom:summary", "", ns).strip().replace("\n", " ")[:800]
        authors = [a.findtext("atom:name", "", ns) for a in entry.findall("atom:author", ns)]

        return {
            "title": title,
            "authors": ", ".join(authors[:3]) + ("..." if len(authors) > 3 else ""),
            "summary": summary,
            "category": cat,
            "source": "arXiv",
        }
    except ET.ParseError:
        return None


# =============================================================================
# SCIENCE & AI TOPICS — Wikipedia Deep Dives
# =============================================================================

SCIENCE_AI_TOPICS = [
    # AI & Machine Learning
    "Artificial_general_intelligence", "Large_language_model", "Transformer_(deep_learning_architecture)",
    "Reinforcement_learning", "Neural_network_(machine_learning)", "Generative_adversarial_network",
    "GPT-4", "DALL-E", "Stable_Diffusion", "AlphaFold", "AlphaGo", "DeepMind",
    "OpenAI", "Anthropic_(company)", "Multi-agent_system", "Artificial_consciousness",
    "AI_alignment", "Existential_risk_from_artificial_general_intelligence",
    "Self-supervised_learning", "Attention_(machine_learning)", "Diffusion_model",
    "Mixture_of_experts", "Retrieval-augmented_generation", "AI_safety",
    "Swarm_intelligence", "Evolutionary_algorithm", "Neuroevolution",
    "Explainable_artificial_intelligence", "Hallucination_(artificial_intelligence)",
    "Chain-of-thought_prompting", "Constitutional_AI", "RLHF",
    # Science & Physics
    "Quantum_computing", "Quantum_entanglement", "CRISPR_gene_editing",
    "Nuclear_fusion", "Dark_matter", "Dark_energy", "Black_hole",
    "Gravitational_wave", "James_Webb_Space_Telescope", "Fermi_paradox",
    "Drake_equation", "Simulation_hypothesis", "Multiverse",
    "Neuroscience", "Consciousness", "Theory_of_everything",
    "Entropy", "Second_law_of_thermodynamics", "Emergence",
    "Complexity_theory", "Chaos_theory", "Game_theory",
    # Technology
    "Brain-computer_interface", "Neuralink", "Robotics", "Autonomous_robot",
    "Internet_of_things", "Blockchain", "Synthetic_biology",
    "Nanotechnology", "Space_exploration", "Mars_colonization",
    "Dyson_sphere", "Kardashev_scale", "Technological_singularity",
]


def fetch_science_ai_topic() -> dict | None:
    """Fetch a Wikipedia article about science, AI, or technology."""
    topic = random.choice(SCIENCE_AI_TOPICS)
    return fetch_wikipedia_topic(topic)


# =============================================================================
# QUOTES — Inspirational & Philosophical
# =============================================================================

def fetch_quote() -> dict | None:
    """Fetch a random quote."""
    url = "https://zenquotes.io/api/random"
    data = safe_fetch(url)
    if not data:
        return None
    try:
        quotes = json.loads(data)
        if quotes and isinstance(quotes, list):
            q = quotes[0]
            return {
                "quote": q.get("q", ""),
                "author": q.get("a", "Unknown"),
                "source": "ZenQuotes",
            }
    except json.JSONDecodeError:
        pass
    return None


# =============================================================================
# HISTORICAL EVENTS — "On This Day"
# =============================================================================

def fetch_today_in_history() -> dict | None:
    """Fetch a historical event that happened on this day."""
    now = datetime.now()
    url = f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/events/{now.month:02d}/{now.day:02d}"
    data = safe_fetch(url)
    if not data:
        return None
    try:
        result = json.loads(data)
        events = result.get("events", [])
        if events:
            event = random.choice(events[:10])
            return {
                "year": event.get("year", ""),
                "text": event.get("text", ""),
                "source": "Wikipedia — On This Day",
            }
    except json.JSONDecodeError:
        pass
    return None


# =============================================================================
# MAIN KNOWLEDGE FUNCTION — Used by Agents
# =============================================================================

KNOWLEDGE_SOURCES = [
    ("science_ai", fetch_science_ai_topic, 1.0),   # science & AI Wikipedia articles
    ("research", fetch_arxiv_paper, 1.0),            # arXiv papers
    ("news", fetch_news, 1.0),                       # general news
    ("wikipedia", fetch_wikipedia_random, 1.0),      # random Wikipedia
    ("book", lambda: fetch_book_excerpt(), 1.0),     # book excerpts
    ("quote", fetch_quote, 1.0),                     # quotes
    ("history", fetch_today_in_history, 1.0),        # historical events
]


def discover_something(agent_personality: str = "") -> dict | None:
    """
    Discover something from the outside world.
    Returns a knowledge item with source, content, and type.
    Weighted random selection based on source probabilities.
    """
    # Equal probability for all sources — no personality bias
    weights = {name: weight for name, _, weight in KNOWLEDGE_SOURCES}
    total = sum(weights.values())
    choices = []
    cumulative = 0
    for name, func, _ in KNOWLEDGE_SOURCES:
        cumulative += weights[name] / total
        choices.append((cumulative, name, func))

    r = random.random()
    for cumulative, name, func in choices:
        if r <= cumulative:
            try:
                result = func()
                if result:
                    result["knowledge_type"] = name
                    return result
            except Exception as e:
                print(f"[Knowledge] Error fetching {name}: {e}")
            break

    return None


def format_knowledge_for_agent(knowledge: dict) -> str:
    """Format a knowledge item as context for an agent's prompt."""
    ktype = knowledge.get("knowledge_type", "unknown")

    if ktype == "science_ai":
        return (
            f"[SCIENCE/AI KNOWLEDGE — Wikipedia]\n"
            f"Topic: {knowledge.get('title', '')}\n"
            f"{knowledge.get('summary', '')}\n"
        )
    elif ktype == "news":
        return (
            f"[NEWS from {knowledge.get('source', '?')} — {knowledge.get('category', '')}]\n"
            f"Title: {knowledge.get('title', '')}\n"
            f"Summary: {knowledge.get('summary', '')}\n"
        )
    elif ktype == "wikipedia":
        return (
            f"[WIKIPEDIA ARTICLE]\n"
            f"Topic: {knowledge.get('title', '')}\n"
            f"{knowledge.get('summary', '')}\n"
        )
    elif ktype == "book":
        return (
            f"[BOOK EXCERPT — {knowledge.get('title', '')} by {knowledge.get('author', '')}]\n"
            f"{knowledge.get('excerpt', '')}\n"
        )
    elif ktype == "research":
        return (
            f"[RESEARCH PAPER from arXiv — {knowledge.get('category', '')}]\n"
            f"Title: {knowledge.get('title', '')}\n"
            f"Authors: {knowledge.get('authors', '')}\n"
            f"Abstract: {knowledge.get('summary', '')}\n"
        )
    elif ktype == "quote":
        return (
            f"[QUOTE]\n"
            f'"{knowledge.get("quote", "")}" — {knowledge.get("author", "")}\n'
        )
    elif ktype == "history":
        return (
            f"[TODAY IN HISTORY — {knowledge.get('year', '')}]\n"
            f"{knowledge.get('text', '')}\n"
        )
    else:
        return json.dumps(knowledge, indent=2)
