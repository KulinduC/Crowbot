"""
Configuration for the conversation memory system
"""

# Memory system settings
MEMORY_ENABLED = True
MEMORY_DB_PATH = "db/conversation_memory.db"

MAX_CONTEXT_LENGTH = 2000  # Maximum characters for conversation context in prompts
MAX_MEMORY_LENGTH = 15  # Number of recent conversations to include in context
MEMORY_RETENTION_DAYS = 30  # How long to keep conversations in database

# Cleanup settings
CLEANUP_INTERVAL_HOURS = 24  # How often to run cleanup (in hours)