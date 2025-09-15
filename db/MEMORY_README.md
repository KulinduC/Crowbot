# Conversation Memory System

A lightweight conversation memory system for the CrowBot Discord bot that enables persistent conversation history using SQLite.

## Overview

The memory system automatically remembers previous conversations with users and includes this context in LLM prompts, providing more coherent and personalized responses. It's designed to be simple, efficient, and privacy-focused.

## Features

- **Persistent Memory**: Stores user-bot conversations in SQLite database
- **Context Integration**: Includes recent conversation history in LLM prompts
- **User Isolation**: Each user's memory is completely separate
- **Automatic Cleanup**: Removes old conversations based on retention settings
- **Lightweight**: Minimal overhead with automatic database management

## How It Works

### 1. Conversation Storage
When a user interacts with the bot, the conversation is automatically stored:
- User message and bot response
- User ID and username
- Timestamp
- Whether RAG context was used

### 2. Context Building
For each new interaction, the system:
- Retrieves the user's recent conversation history
- Formats it as context for the LLM prompt
- Limits context length to prevent token overflow

### 3. Automatic Management
- Old conversations are automatically cleaned up (30 days default)
- Database is indexed for fast queries
- No manual intervention required

## Technical Implementation

### Database Schema
```sql
CREATE TABLE conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    username TEXT NOT NULL,
    message TEXT NOT NULL,
    response TEXT NOT NULL,
    timestamp REAL NOT NULL,
    context_used BOOLEAN DEFAULT FALSE
);
```

### Core Components

1. **ConversationMemory Class** (`db/conversation_memory.py`)
   - Database operations (add, retrieve, cleanup)
   - Conversation context building
   - Automatic memory management

2. **ChatbotHandler Integration** (`server/chatbot_handler.py`)
   - Integrates with existing RAG system
   - Automatically stores conversations
   - Includes conversation context in prompts

3. **Configuration** (`db/memory_config.py`)
   - Memory settings and limits
   - Database path and retention settings

### Context Format
The LLM prompt includes conversation history like this:
```
Previous conversation context:
User: What's the weather like?
Assistant: It's currently sunny and 75°F.
User: Will it rain tomorrow?
Assistant: There's a 30% chance of rain tomorrow.

USER: @CrowBot what's the weather like?
```

## Configuration

Edit `db/memory_config.py` to customize the system:

```python
# Memory system settings
MEMORY_ENABLED = True
MAX_MEMORY_LENGTH = 10  # Recent conversations to include
MEMORY_RETENTION_DAYS = 30  # How long to keep conversations

# Database settings
MEMORY_DB_PATH = "db/conversation_memory.db"

# Context settings
MAX_CONTEXT_LENGTH = 2000  # Max characters for context

# Cleanup settings
CLEANUP_INTERVAL_HOURS = 24  # How often to run cleanup
```

## Usage Example

1. **User**: "@CrowBot what's the weather like?"
2. **Bot**: "It's currently sunny and 75°F."
3. **User**: "Will it rain tomorrow?"
4. **Bot**: "There's a 30% chance of rain tomorrow." (with context from previous weather conversation)

The bot automatically remembers the weather conversation and provides a more contextual response.

## Troubleshooting

### Common Issues

1. **Memory not working**: Check `MEMORY_ENABLED = True` in config
2. **Database errors**: Ensure write permissions in bot directory
3. **Context too long**: Reduce `MAX_CONTEXT_LENGTH` or `MAX_MEMORY_LENGTH`
4. **Performance issues**: Reduce `MAX_MEMORY_LENGTH`

### Database Location
The conversation database is stored at `db/conversation_memory.db`
