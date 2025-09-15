#!/usr/bin/env python3
from dataclasses import dataclass
from typing import Optional, List
import os
import re
import tiktoken
from langchain_chroma import Chroma
from langchain.schema import Document
from .get_embedding_function import get_embedding_function, OLLAMA_BASE_URL, EMBED_MODEL

# Unified configuration
DEFAULT_CHROMA_PATH = os.path.join(os.path.dirname(__file__), "chroma")
DEFAULT_COLLECTION = os.getenv("CHROMA_COLLECTION", "crowbot")

@dataclass
class RouterResult:
    used_context: bool
    prompt: str

class SemanticRouter:
    def __init__(
        self,
        chroma_path: str = DEFAULT_CHROMA_PATH,
        collection_name: str = DEFAULT_COLLECTION,
        ollama_base_url: str = None,
        embed_model: str = None,
        always_rag_keywords: Optional[list[str]] = None,
        never_rag_keywords: Optional[list[str]] = None,
        topic_threshold: float = 0.35,      # "maybe RAG"
        topic_high_conf: float = 0.45,      # "definitely RAG"
        k_default: int = 6,
        k_when_high: int = 10,
        max_ctx_tokens: int = 4000,         # Token-based instead of char-based
    ) -> None:
        self.chroma_path = chroma_path
        self.collection_name = collection_name
        self.ollama_base_url = ollama_base_url or OLLAMA_BASE_URL
        self.embed_model = embed_model or EMBED_MODEL

        self.topic_threshold = topic_threshold
        self.topic_high_conf = topic_high_conf
        self.k_default = k_default
        self.k_when_high = k_when_high
        self.max_ctx_tokens = max_ctx_tokens

        # Initialize tokenizer for token-aware formatting
        try:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        except:
            self.tokenizer = None
            print("Warning: tiktoken not available, falling back to character-based truncation")

        # Keyword guards (pure text-based)
        self.always_rag_keywords = set(always_rag_keywords or [
            "bylaw", "bylaws", "exoteric", "landmark", "amici",
            "postulant", "raid", "raid rules", "paddle", "requirements",
            "policy", "policies", "house policy", "fine", "quiz", "exam",
            "constitution", "national", "chapter", "ritual",
            "address", "location", "where", "house", "front", "taylor", "snyder",
        ])
        self.never_rag_keywords = set(never_rag_keywords or [
            "meme", "joke", "tier", "tierlist", "gif", "nsfw",
            "anime", "shitpost", "cope", "ratio", "lmao", "lol",
            "haha", "hehe", "bruh", "banter",
        ])

        # nitialize embeddings and vector store
        self._init_embeddings_and_db()

    def _init_embeddings_and_db(self):
        """initialize embeddings and chroma database with error handling."""
        try:
            self.embed = get_embedding_function()
            self.db = Chroma(
                collection_name=self.collection_name,
                embedding_function=self.embed,
                persist_directory=self.chroma_path,
            )

            # check if database is empty
            try:
                count = self.db._collection.count()
                if count == 0:
                    print(f"warning: chroma collection '{self.collection_name}' is empty")
            except Exception as e:
                print(f"warning: could not check database count: {e}")

        except Exception as e:
            print(f"error initializing embeddings/database: {e}")
            self.embed = None
            self.db = None

    def _count_tokens(self, text: str) -> int:
        """count tokens in text using tiktoken."""
        if self.tokenizer:
            return len(self.tokenizer.encode(text))
        return len(text)  # fallback to character count

    def _truncate_by_tokens(self, text: str, max_tokens: int) -> str:
        """truncate text to max_tokens, avoiding mid-token cuts."""
        if not self.tokenizer:
            return text[:max_tokens * 4]  # rough estimate: 1 token ≈ 4 chars

        tokens = self.tokenizer.encode(text)
        if len(tokens) <= max_tokens:
            return text

        truncated_tokens = tokens[:max_tokens]
        return self.tokenizer.decode(truncated_tokens)

    # ---------- heuristics ----------
    def _tokenize(self, t_lower: str) -> set[str]:
        return set(re.findall(r"[a-z][a-z0-9']*", t_lower))

    def _kw_hits(self, t_lower: str) -> tuple[int, int]:
        toks = self._tokenize(t_lower)
        def hit(k: str) -> bool:
            return (k in t_lower) if (" " in k) else (k in toks)
        aw = sum(hit(k) for k in self.always_rag_keywords)
        nw = sum(hit(k) for k in self.never_rag_keywords)
        return aw, nw

    def _is_interrogative(self, t_lower: str) -> bool:
        return any(t_lower.startswith(w) for w in (
            "who", "what", "when", "where", "why", "how", "which", "whom"
        )) or "?" in t_lower

    def _overrides(self, t_lower: str) -> tuple[bool, bool, bool]:
        """Return (force_rag, force_no_rag, mixed) from text-only signals."""
        aw, nw = self._kw_hits(t_lower)
        if aw and not nw:  return True,  False, False
        if nw and not aw:  return False, True,  False
        if aw and nw:      return False, False, True
        return False, False, False

    def _semantic_confidence(self, q: str) -> float:
        """How much does the question look like the docs can answer it? (0..1)"""
        if not self.db:
            return 0.0

        try:
            hits = self.db.similarity_search_with_relevance_scores(q, k=2)
            if not hits:
                return 0.0
            best = max(score for _, score in hits if score is not None)
            return float(max(0.0, min(1.0, best)))
        except Exception as e:
            print(f"Error in semantic confidence: {e}")
            return 0.0

    def _retrieve(self, q: str, k: int) -> List[Document]:
        """Retrieve documents from vector store."""
        if not self.db:
            return []

        try:
            return self.db.similarity_search(q, k=k)
        except Exception as e:
            print(f"Error in retrieval: {e}")
            return []

    def _format_context(self, docs: List[Document], max_tokens: int) -> str:
        """Format context with token-aware truncation."""
        if not docs:
            return ""

        parts = []
        total_tokens = 0

        for d in docs:
            meta = d.metadata or {}
            label = meta.get("source", "")
            page = meta.get("page", None)

            tag = f"[{os.path.basename(label)}"
            if isinstance(page, int):
                tag += f" p.{page+1}"
            tag += "] "

            content = d.page_content.strip()
            full_chunk = tag + content

            chunk_tokens = self._count_tokens(full_chunk)
            if total_tokens + chunk_tokens > max_tokens:
                remaining_tokens = max_tokens - total_tokens
                if remaining_tokens > 100:
                    partial_content = self._truncate_by_tokens(content, remaining_tokens - self._count_tokens(tag))
                    parts.append(tag + partial_content)
                break

            parts.append(full_chunk)
            total_tokens += chunk_tokens

        return "\n\n---\n\n".join(parts)

    # ---------- prompt building ----------
    def build_prompt(self, user_text: str, context: str, username: str = None) -> str:
        guides = (
            "Answer the user's question using the information in the CONTEXT block. "
            "If the answer is in the CONTEXT, provide it directly and concisely."
            "Do NOT include citations or source names in your answer."
            "Do NOT make up information or say you don't know if the answer is in the CONTEXT. "
            "Be brief and to the point."
        )
        user_label = f"USER ({username})" if username else "USER"

        if context:
            return f"{guides}\n\nCONTEXT:\n{context}\n\n{user_label}:\n{user_text.strip()}\n\nASSISTANT:"
        else:
            return f"{guides}\n\n{user_label}:\n{user_text.strip()}\n\nASSISTANT:"

    # ---------- public API ----------
    def route(self, user_text: str, username: str = None) -> RouterResult:
        """Main routing logic with improved error handling."""
        if not self.db:
            prompt = self.build_prompt(user_text, context="", username=username)
            return RouterResult(False, prompt)

        t_lower = user_text.strip().lower()

        force_rag, force_no_rag, mixed = self._overrides(t_lower)

        if mixed:
            if self._is_interrogative(t_lower):
                force_rag, force_no_rag = True, False
            else:
                force_rag, force_no_rag = False, False

        if force_no_rag and not force_rag:
            prompt = self.build_prompt(user_text, context="", username=username)
            return RouterResult(False, prompt)

        conf = self._semantic_confidence(user_text)
        high = conf >= self.topic_high_conf
        mid  = conf >= self.topic_threshold

        should_rag = False
        if force_rag or high:
            should_rag = True
        elif mid and (self._is_interrogative(t_lower) or len(user_text) > 80):
            should_rag = True

        if not should_rag:
            prompt = self.build_prompt(user_text, context="", username=username)
            return RouterResult(False, prompt)

        k = self.k_when_high if high else self.k_default
        docs = self._retrieve(user_text, k=k)

        if not docs:
            prompt = self.build_prompt(user_text, context="", username=username)
            return RouterResult(False, prompt)

        ctx = self._format_context(docs, self.max_ctx_tokens)
        prompt = self.build_prompt(user_text, context=ctx, username=username)
        return RouterResult(True, prompt)