import asyncio
import subprocess
import time
from dataclasses import dataclass
from typing import Dict, List
import discord
from rag.semantic_router import SemanticRouter
from db.conversation_memory import ConversationMemory

@dataclass
class QueryRequest:
    message: discord.Message
    prompt: str
    timestamp: float
    user_id: int

class ChatbotHandler:
    def __init__(self, ollama_url: str, ollama_model: str, query_timeout: int = 30,
                 max_workers: int = 3, max_queries_per_user: int = 5,
                 rate_limit_window: int = 60, chroma_path: str = None,
                 memory_enabled: bool = True, max_memory_length: int = 10):

        self.query_queue = asyncio.Queue()
        self.ollama_url = ollama_url
        self.ollama_model = ollama_model
        self.query_timeout = query_timeout
        self.max_workers = max_workers
        self.max_queries_per_user = max_queries_per_user
        self.rate_limit_window = rate_limit_window
        self.user_query_timestamps: Dict[int, List[float]] = {}

        # Memory system
        self.memory_enabled = memory_enabled
        self.memory = ConversationMemory(max_history_length=max_memory_length) if memory_enabled else None

        # Initialize RAG router if chroma_path is provided
        self.router = None
        if chroma_path:
            self.router = SemanticRouter(
                chroma_path=chroma_path,
                collection_name="crowbot",
                ollama_base_url=ollama_url,
                embed_model="nomic-embed-text",
                topic_threshold=0.35,
                topic_high_conf=0.45,
                k_default=6,
                k_when_high=10,
                max_ctx_tokens=4000,
            )

    def rate_limited(self, user_id: int) -> bool:
        now = time.time()
        if user_id not in self.user_query_timestamps:
            self.user_query_timestamps[user_id] = []
        # keep only events in window
        self.user_query_timestamps[user_id] = [
            ts for ts in self.user_query_timestamps[user_id] if now - ts < self.rate_limit_window
        ]
        return len(self.user_query_timestamps[user_id]) >= self.max_queries_per_user

    def add_query_timestamp(self, user_id: int):
        now = time.time()
        if user_id not in self.user_query_timestamps:
            self.user_query_timestamps[user_id] = []
        self.user_query_timestamps[user_id].append(now)

    def prepare_rag(self, user_text: str, user_id: int = None, username: str = None):
        # Get conversation memory if enabled
        conversation_context = ""
        if self.memory_enabled and self.memory and user_id:
            conversation_context = self.memory.build_conversation_context(user_id, user_text)

        if self.router:
            result = self.router.route(user_text, username=username)
            final_prompt = result.prompt

            # Add conversation context if available
            if conversation_context:
                # Insert conversation context before the user's current message
                if "USER:\n" in final_prompt:
                    parts = final_prompt.split("USER:\n")
                    final_prompt = parts[0] + "CONVERSATION HISTORY:\n" + conversation_context + "\n\nUSER:\n" + parts[1]
                else:
                    final_prompt = "CONVERSATION HISTORY:\n" + conversation_context + "\n\n" + final_prompt

            return {
                "prompt": final_prompt,
                "used_context": "true" if result.used_context else "false",
            }
        else:
            # Fallback if no RAG router is available
            final_prompt = user_text
            if conversation_context:
                final_prompt = "CONVERSATION HISTORY:\n" + conversation_context + "\n\nUSER:\n" + user_text + "\n\nASSISTANT:"

            return {
                "prompt": final_prompt,
                "used_context": "false",
            }

    def query_chatbot_sync(self, prompt: str, user_id: int = None, username: str = None) -> str:
        """Query the AI chatbot using Ollama (synchronous version for workers)"""
        # Use RAG router to prepare the prompt
        rag_result = self.prepare_rag(prompt, user_id, username)
        final_prompt = rag_result["prompt"]

        # Use the fine-tuned model with proper escaping
        command = ["ollama", "run", self.ollama_model]

        try:
            result = subprocess.run(
                command,
                input=final_prompt,
                capture_output=True,
                text=True,
                check=True,
                timeout=self.query_timeout
            )
            response = result.stdout.strip()

            # Store conversation in memory if enabled
            if self.memory_enabled and self.memory and user_id and username:
                self.memory.add_conversation(
                    user_id=user_id,
                    username=username,
                    message=prompt,
                    response=response,
                    context_used=rag_result["used_context"] == "true"
                )

            return response
        except subprocess.TimeoutExpired:
            return "Error: Query timed out. Please try again."
        except subprocess.CalledProcessError as e:
            return f"Error: {e.stderr}"
        except Exception as e:
            return f"Error: {str(e)}"

    async def enqueue_query(self, message: discord.Message) -> bool:
        """Add a query to the processing queue with rate limiting"""
        user_id = message.author.id

        # Check rate limiting
        if self.rate_limited(user_id):
            await message.reply(
                f"You're sending too many requests. Please wait {self.rate_limit_window} seconds between requests.",
                mention_author=False
            )
            return False

        # Extract query from message
        text = message.content
        # Get bot mention dynamically - you'll need to pass the bot user ID
        mention = f'<@{message.guild.me.id if message.guild else 0}>'
        if mention in text:
            query = text.replace(mention, '').strip()
            if not query:
                await message.reply("Please provide a query after mentioning me.", mention_author=False)
                return False

            # Create query request
            query_request = QueryRequest(
                message=message,
                prompt=query,
                timestamp=time.time(),
                user_id=user_id
            )

            # Add to queue
            await self.query_queue.put(query_request)

            # Add timestamp for rate limiting
            self.add_query_timestamp(user_id)

            return True

        return False

    async def process_queries(self):
        """Process queries from the queue with multiple workers"""
        workers = []
        for i in range(self.max_workers):
            worker = asyncio.create_task(self.query_worker(f"Worker-{i+1}"))
            workers.append(worker)

        # Wait for all workers
        await asyncio.gather(*workers, return_exceptions=True)

    async def query_worker(self, worker_name: str):
        """Individual worker to process queries"""
        print(f"{worker_name} started")
        while True:
            try:
                # Get query from queue with timeout
                query_request = await asyncio.wait_for(
                    self.query_queue.get(),
                    timeout=1.0
                )

                print(f"{worker_name} processing query from {query_request.message.author.name}")

                # Process the query
                response = await asyncio.get_running_loop().run_in_executor(
                    None,
                    self.query_chatbot_sync,
                    query_request.prompt,
                    query_request.user_id,
                    query_request.message.author.name
                )

                # Truncate response if too long
                if len(response) > 2000:
                    response = response[:1997] + "..."

                # Send response
                try:
                    await query_request.message.reply(response, mention_author=False)
                except discord.NotFound:
                    print(f"{worker_name}: Message not found (deleted)")
                except Exception as e:
                    print(f"{worker_name}: Error sending response: {e}")

                # Mark task as done
                self.query_queue.task_done()

            except asyncio.TimeoutError:
                # No queries in queue, continue
                continue
            except Exception as e:
                print(f"{worker_name} error: {e}")
                # Mark task as done even if there was an error
                if 'query_request' in locals():
                    self.query_queue.task_done()