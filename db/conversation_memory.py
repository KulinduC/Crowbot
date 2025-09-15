import sqlite3
import time
from typing import List, Optional
from dataclasses import dataclass
from .memory_config import *

@dataclass
class ConversationMessage:
    user_id: int
    username: str
    message: str
    response: str
    timestamp: float
    context_used: bool = False

class ConversationMemory:
    def __init__(self, db_path: str = MEMORY_DB_PATH, max_history_length: int = MAX_MEMORY_LENGTH,
                 memory_retention_days: int = MEMORY_RETENTION_DAYS):
        self.db_path = db_path
        self.max_history_length = max_history_length
        self.memory_retention_days = memory_retention_days
        self._init_database()

    def _init_database(self):
        """Initialize the SQLite database with conversation table"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    username TEXT NOT NULL,
                    message TEXT NOT NULL,
                    response TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    context_used BOOLEAN DEFAULT FALSE
                )
            ''')

            # Create index for faster queries
            cursor.execute('''
                CREATE INDEX IF NOT EXISTS idx_user_timestamp
                ON conversations(user_id, timestamp)
            ''')

            conn.commit()

    def add_conversation(self, user_id: int, username: str, message: str,
                        response: str, context_used: bool = False):
        """Add a new conversation exchange to memory"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO conversations
                (user_id, username, message, response, timestamp, context_used)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                user_id, username, message, response, time.time(), context_used
            ))
            conn.commit()

    def get_conversations(self, user_id: int, limit: Optional[int] = None) -> List[ConversationMessage]:
        """Get recent conversation history for a user"""
        if limit is None:
            limit = self.max_history_length

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT user_id, username, message, response, timestamp, context_used
                FROM conversations
                WHERE user_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            ''', (user_id, limit))

            conversations = []
            # row, column
            for row in cursor.fetchall():
                conversations.append(ConversationMessage(
                    user_id=row[0],
                    username=row[1],
                    message=row[2],
                    response=row[3],
                    timestamp=row[4],
                    context_used=bool(row[5])
                ))

            # Return in chronological order (oldest first)
            return list(reversed(conversations))

    def build_conversation_context(self, user_id: int, current_message: str) -> str:
        """Build conversation context for the LLM prompt"""
        conversations = self.get_conversations(user_id)

        if not conversations:
            return ""

        context_parts = []
        context_parts.append("Previous conversation context:")

        for conv in conversations:
            context_parts.append(f"User: {conv.message}")
            context_parts.append(f"Assistant: {conv.response}")

        # Limit context length
        context = "\n".join(context_parts)
        if len(context) > MAX_CONTEXT_LENGTH:
            # Truncate from the beginning (oldest conversations)
            context = "..." + context[-(MAX_CONTEXT_LENGTH-3):]

        return context

    def cleanup_old_conversations(self):
        """Remove conversations older than retention period"""
        cutoff_time = time.time() - (self.memory_retention_days * 24 * 3600)

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM conversations
                WHERE timestamp < ?
            ''', (cutoff_time,))
            # older conversations have smaller timestamps
            deleted_count = cursor.rowcount
            conn.commit()

        return deleted_count

    def clear_all_conversations(self) -> int:
        """Clear all conversations from the database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM conversations')
            total_count = cursor.fetchone()[0]

            cursor.execute('DELETE FROM conversations')
            conn.commit()

        return total_count