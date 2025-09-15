# CrowBot

A Discord bot with AI-powered conversation capabilities, built with local language models and intelligent memory management.

## Features

- **AI Chatbot**: Powered by Ollama with local language model inference
- **Conversation Memory**: Persistent user conversation history with automatic cleanup
- **RAG Integration**: Retrieval-Augmented Generation for context-aware responses
- **Discord Integration**: Full Discord.py bot with slash commands and event handling
- **Modular Architecture**: Clean separation of concerns with dedicated modules

## Project Structure

```
Crowbot/
├── main.py                 # Application entry point
├── server/                 # Discord bot and handlers
│   ├── server_bot.py      # Main Discord bot implementation
│   ├── chatbot_handler.py # AI conversation management
│   ├── flux_handler.py    # Additional bot features
│   └── r34.py            # Image processing utilities
├── db/                    # Database functionality
│   ├── conversation_memory.py # User conversation storage
│   └── memory_config.py   # Memory system configuration
├── rag/                   # Retrieval-Augmented Generation
│   ├── semantic_router.py # Context retrieval system
│   └── data/             # Document storage for RAG
├── finetune/             # Model fine-tuning utilities
└── flux/                 # Additional bot features
```

## Setup

### Prerequisites

- Python 3.8+
- Ollama installed and running locally
- Discord bot token

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd Crowbot
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Environment setup**
   ```bash
   # Create .env file with your Discord token
   echo "token=YOUR_DISCORD_BOT_TOKEN" > .env
   ```

4. **Start Ollama**
   ```bash
   # Ensure Ollama is running with your preferred model
   ollama serve
   ```

### Running the Bot

```bash
python main.py
```

## Configuration

### Memory System
- **Retention**: 30 days (configurable in `db/memory_config.py`)
- **Cleanup**: Automatic daily cleanup of old conversations
- **Context Length**: 2000 characters maximum per conversation context

### RAG System
- **Document Storage**: PDF and document files in `rag/data/`
- **Embedding**: ChromaDB for semantic search
- **Context Integration**: Automatic document retrieval for relevant responses

## Usage

### Discord Commands
- **@mention**: Chat with the AI bot

### Conversation Memory
- Conversations are automatically stored and retrieved
- Context from previous conversations is included in responses
- Old conversations are automatically cleaned up after 30 days

## Development

### Key Components

- **ChatbotHandler**: Manages AI conversations and RAG integration
- **ConversationMemory**: SQLite-based conversation storage
- **SemanticRouter**: Document retrieval for context enhancement
- **FluxHandler**: Manages image generation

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