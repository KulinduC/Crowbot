import os
import asyncio
import signal
import sys
#import random
import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
from typing import Optional, Dict, List
import subprocess
#from .flux_handler import FluxHandler
from .chatbot_handler import ChatbotHandler
from db.memory_config import *


class CrowBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(command_prefix='/', intents=intents)

        # Initialize data structures
        self.messages = []
        self.grocery_lists = {}
        self.late_chows = {i: [] for i in range(7)}
        self.auto_skull_tasks = {}
        self.silenced_users = set()
        self.tasks = {}

        # Ollama configuration
        self.OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
        self.OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "kcjby/crowbot:latest")

        # Initialize handlers
        # self.flux_handler = FluxHandler()  # Disabled to save VRAM
        self.chatbot_handler = ChatbotHandler(
            ollama_url=self.OLLAMA_URL,
            ollama_model=self.OLLAMA_MODEL,
            chroma_path=os.path.join(os.path.dirname(os.path.dirname(__file__)), "rag", "chroma"),
            memory_enabled=True,
            max_memory_length=10
        )

        # Load data from files
        #self.random_message()
        self.grocery_list()

        # Day mapping
        self.day_num = {
            0: "Sunday:",
            1: "Monday:",
            2: "Tuesday:",
            3: "Wednesday:",
            4: "Thursday:",
            5: "Friday:",
            6: "Saturday:"
        }

        # Setup event handlers
        self.setup_events()
        self.setup_commands()

    # def random_message(self):
    #     """Load random messages from phrases.txt"""
    #     try:
    #         with open('phrases.txt', 'r') as file:
    #             self.messages = [line.strip() for line in file.readlines()]
    #     except FileNotFoundError:
    #         print("phrases.txt file not found.")

    def grocery_list(self):
        """Load grocery lists from stewards.txt"""
        try:
            week = self.calc_week()
            year = datetime.now().year
            date = self.get_sunday_date(week/year)
            found_date = False

            with open('server/stewards.txt', 'r') as file:
                for line in file.readlines():
                    clean_line = line.strip()
                    if found_date:
                        if clean_line == "" or clean_line[0].isnumeric():
                            break
                        if week not in self.grocery_lists:
                            self.grocery_lists[week] = []
                        self.grocery_lists[week].append(clean_line)
                    elif clean_line == date:
                        found_date = True
        except FileNotFoundError:
            print("stewards.txt file not found.")

    def calc_week(self) -> int:
        """Calculate current week number"""
        year = datetime.now().year
        week_num = datetime.now().isocalendar()[1]
        return year * week_num

    def get_sunday_date(self, week: int) -> datetime:
        """Get Sunday date for a given week"""
        week_num = int(week)
        year = datetime.now().year
        first_day_monday = datetime.fromisocalendar(year, week_num, 1)
        sunday_date = first_day_monday - timedelta(days=1)
        return sunday_date

    def has_perms(self):
        """Permission check decorator"""
        async def predicate(interaction: discord.Interaction):
            if interaction.user.id == 226797418618945537:
                return True
            user_roles = [role.name for role in interaction.user.roles]
            if "President" or "Vice President" or "admin" in user_roles:
                return True
            return False
        return app_commands.check(predicate)

    async def skull_listener(self, username) -> None:
        """Add skull reactions to messages from a user"""
        while True:
            try:
                message = await self.wait_for('message', check=lambda msg: msg.author == username, timeout=60)
                await message.add_reaction('💀')
            except asyncio.TimeoutError:
                break

    async def clear_chows(self):
        """Clear late chows weekly"""
        while True:
            current_day = datetime.now().weekday()
            clear_this_week = False
            if current_day == 0 and not clear_this_week:
                for day in self.late_chows:
                    self.late_chows[day] = [item for item in self.late_chows[day] if isinstance(item, list)]
                print("Cleared non permanent entries for the week")
                clear_this_week = True
            elif current_day != 0:
                clear_this_week = False
            await asyncio.sleep(3600)

    async def cleanup_memory(self):
        """Clean up old conversation memory periodically"""
        while True:
            try:
                if self.chatbot_handler.memory_enabled and self.chatbot_handler.memory:
                    deleted_count = self.chatbot_handler.memory.cleanup_old_conversations()
                    if deleted_count > 0:
                        print(f"Cleaned up {deleted_count} old conversations from memory")
            except Exception as e:
                print(f"Error during memory cleanup: {e}")

            # Run cleanup based on configuration
            await asyncio.sleep(CLEANUP_INTERVAL_HOURS * 3600)

    async def clear_all_memory(self):
        """Clear all conversation memory"""
        try:
            if self.chatbot_handler.memory_enabled and self.chatbot_handler.memory:
                cleared_count = self.chatbot_handler.memory.clear_all_conversations()
                print(f"Cleared {cleared_count} conversations from memory")
                return cleared_count
        except Exception as e:
            print(f"Error clearing memory: {e}")
        return 0

    def setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        def signal_handler(signum, frame):
            print(f"\nReceived signal {signum}. Clearing memory and shutting down...")
            # Run the clear memory function synchronously
            try:
                if self.chatbot_handler.memory_enabled and self.chatbot_handler.memory:
                    cleared_count = self.chatbot_handler.memory.clear_all_conversations()
                    print(f"Cleared {cleared_count} conversations from memory")
            except Exception as e:
                print(f"Error clearing memory: {e}")
            sys.exit(0)

        signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
        signal.signal(signal.SIGTERM, signal_handler)  # Termination signal

    # async def send_random_message(self):
    #     """Send random messages periodically based on date"""
    #     while True:
    #         now = datetime.now()

    #         # Calculate next send time (same time each day)
    #         next_send_time = (now + timedelta(days=1)).replace(
    #             hour=12,  # Send at noon each day
    #             minute=0,
    #             second=0
    #         )
    #         wait_seconds = (next_send_time - now).total_seconds()
    #         await asyncio.sleep(wait_seconds)

    #         if self.messages:
    #             # Use current time as seed for truly random selection each day
    #             random.seed()
    #             message = random.choice(self.messages)

    #             channel = discord.utils.get(self.get_all_channels(), name='supersecretshit')
    #             if channel:
    #                 await channel.send(message)
    #         else:
    #             print("No messages available to send.")

    def setup_events(self):
        """Setup bot event handlers"""
        @self.event
        async def on_ready():
            print(f'{self.user} is now running!')
            # Setup signal handlers for graceful shutdown
            self.setup_signal_handlers()
            try:
                synced = await self.tree.sync()
                print(f"Synced {len(synced)} command(s)")
            except Exception as e:
                print(e)
            game = discord.Game("Mitches Mom")
            await self.change_presence(activity=game)
            #self.loop.create_task(self.send_random_message())
            self.loop.create_task(self.chatbot_handler.process_queries())
            # self.loop.create_task(self.flux_handler.process_flux_requests())  # Disabled to save VRAM
            self.loop.create_task(self.clear_chows())
            self.loop.create_task(self.cleanup_memory())

        @self.event
        async def on_message(message):
            if message.author == self.user:
                return
            if self.user.mentioned_in(message):
                await self.chatbot_handler.enqueue_query(message)
            if message.author.id in self.silenced_users:
                try:
                    await message.delete()
                except discord.errors.Forbidden:
                    print(f"Failed to delete a message from {message.author.name} - I might lack permissions.")
            await self.process_commands(message)

        @self.tree.error
        async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
            if isinstance(error, app_commands.MissingPermissions):
                await interaction.response.send_message("You don't have the necessary permissions to use this command.", ephemeral=True)
            elif isinstance(error, app_commands.MissingRole) or isinstance(error, app_commands.MissingAnyRole):
                await interaction.response.send_message("You don't have the required role(s) to use this command.", ephemeral=True)
            else:
                await interaction.response.send_message(f"{error}", ephemeral=True)

    def setup_commands(self):
        """Setup bot slash commands"""

        @self.tree.command(name="skull", description="Add skull reactions to messages sent by a user")
        @self.has_perms()
        async def skull(interaction: discord.Interaction, username: discord.Member):
            self.auto_skull_tasks[username] = self.loop.create_task(self.skull_listener(username))
            await interaction.response.defer(ephemeral=True)

        @self.tree.command(name="stop_skull", description="Stop the auto skull function for a user")
        @self.has_perms()
        async def stop_skull(interaction: discord.Interaction, username: discord.Member):
            if username in self.auto_skull_tasks:
                self.auto_skull_tasks[username].cancel()
                del self.auto_skull_tasks[username]
                await interaction.response.send_message(f"Auto skull function stopped for {username}.", ephemeral=True)
            else:
                await interaction.response.send_message(f"Auto skull function is not active for {username}.", ephemeral=True)


        @self.tree.command(name="ping", description="Shows bot's latency in ms")
        @self.has_perms()
        async def ping(interaction: discord.Interaction):
            lat = round(self.latency * 1000)
            await interaction.response.send_message(f"Pong! {lat} ms.", ephemeral=True)

        @self.tree.command(name="bug", description="Adds to a bug list")
        async def bug(interaction: discord.Interaction, description: str):
            try:
                with open('server/bugs.txt', 'a') as file:
                    file.write(description)
                await interaction.response.send_message(f"Bug added to the list.", ephemeral=True)
            except FileNotFoundError:
                print("bugs.txt file not found.")
                await interaction.response.send_message(f"Could not add bug to the list", ephemeral=True)

        @self.tree.command(name="shutdown", description="Shuts down the bot")
        @self.has_perms()
        async def shutdown(interaction: discord.Interaction):
            await interaction.response.send_message("Shutting down the bot and clearing memory", ephemeral=True)
            # Clear all conversation memory before shutting down
            cleared_count = await self.clear_all_memory()
            if cleared_count > 0:
                print(f"Cleared {cleared_count} conversations from memory during shutdown")
            await self.close()

        @self.tree.command(name="restart", description="Restarts the bot")
        @self.has_perms()
        async def restart(interaction: discord.Interaction):
            await interaction.response.send_message("Restarting the bot...", ephemeral=True)
            try:
                subprocess.Popen(['bash', '-c', 'sleep 1; python3 ~/CrowBot/main.py &'])
                await self.close()
            except Exception as e:
                await interaction.followup.send(f"Failed to restart the bot: {str(e)}", ephemeral=True)

        @self.tree.command(name="waiting", description="Add items to the late chow list")
        @discord.app_commands.checks.has_role("Brother")
        @app_commands.choices(days=[
            app_commands.Choice(name="Sunday", value=0),
            app_commands.Choice(name="Monday", value=1),
            app_commands.Choice(name="Tuesday", value=2),
            app_commands.Choice(name="Wednesday", value=3),
            app_commands.Choice(name="Thursday", value=4),
            app_commands.Choice(name="Friday", value=5),
            app_commands.Choice(name="Saturday", value=6),
        ])
        async def waiting(interaction: discord.Interaction, days: app_commands.Choice[int], name: str, tag: Optional[str] = None):
            name = name.strip()
            day_values = self.late_chows[days.value]
            day_name = days.name

            permanent = (tag is not None and tag.lower() == 'p')
            if tag and tag.lower() != 'p':
                await interaction.response.send_message("Invalid tag, correct tag is p", ephemeral=True)
                return

            def add_name(item_list, item, permanent):
                if permanent:
                    if not item_list or not isinstance(item_list[-1], list):
                        item_list.append([])
                    if item in item_list[-1]:
                        return f"{item} was already added permanently to the {day_name} list."
                    else:
                        item_list[-1].append(item)
                else:
                    if item in item_list:
                        return f"{item} was already added for {day_name} list."
                    else:
                        item_list.append(item)
                item_list = sorted(item_list, key=lambda x: (isinstance(x, list), x))
                return f"{item} added {'permanently ' if permanent else ''}to the late chow list for {day_name}."

            result_message = add_name(day_values, name, permanent)
            await interaction.response.send_message(result_message, ephemeral=True)

        @self.tree.command(name="steward", description="Add items to the steward run list")
        @discord.app_commands.checks.has_role("Brother")
        async def steward(interaction: discord.Interaction, items: str):
            item_list = items.split(",")
            item_list = [item.strip() for item in item_list]
            curr_week = self.calc_week()
            if curr_week not in self.grocery_lists:
                self.grocery_lists[curr_week] = []
            for item in item_list:
                self.grocery_lists[curr_week].append(item)
            year = datetime.now().year

            content_to_write = f"{self.get_sunday_date(curr_week/year)}\n" + "\n".join(item_list) + "\n"
            with open("server/stewards.txt", "a") as file:
                file.write(content_to_write)
            await interaction.response.send_message(f"Item(s) '{', '.join(item_list)}' added to the grocery list.", ephemeral=True)

        @self.tree.command(name="remove", description="Remove items from both the grocery list and late chow list")
        @discord.app_commands.checks.has_role("Brother")
        @app_commands.choices(choice=[
            app_commands.Choice(name="Steward Run", value=0),
            app_commands.Choice(name="Late Chow", value=1),
        ])
        async def remove(interaction: discord.Interaction, choice: app_commands.Choice[int], indices: str, tag: Optional[str] = None):
            index_list = [int(index.strip()) for index in indices.split(",")]
            removed_items = []

            if choice.value == 0:
                current_week = self.calc_week()
                grocery_list = self.grocery_lists.get(current_week, [])
                removed_items = [grocery_list.pop(index - 1) for index in sorted(index_list, reverse=True) if 0 < index <= len(grocery_list)]

                if removed_items:
                    await interaction.response.send_message(f"Items {', '.join(removed_items)} removed from the grocery list.")
                else:
                    await interaction.response.send_message("No valid indices provided for removal.")
            else:
                current_day = datetime.now().weekday() + 1
                if current_day == 7:
                    current_day = 0
                late_chow = self.late_chows.get(current_day, [])

                if tag and tag.lower() != "p":
                    await interaction.response.send_message("Invalid tag, correct tag is p", ephemeral=True)
                    return
                elif tag and tag.lower() == "p":
                    for index in sorted(index_list):
                        if isinstance(late_chow[index-1], list):
                            await interaction.response.send_message("Cannot delete the permanent list, choose a different index", ephemeral=True)
                            return
                    removed_items = [late_chow[-1].pop(index - 1) for index in sorted(index_list, reverse=True) if 0 < index <= len(late_chow[-1])]
                else:
                    for index in sorted(index_list):
                        if isinstance(late_chow[index-1], list):
                            await interaction.response.send_message("Cannot delete the permanent list, choose a different index", ephemeral=True)
                            return
                    removed_items = [late_chow.pop(index - 1) for index in sorted(index_list, reverse=True) if 0 < index <= len(late_chow)]
                if removed_items:
                    await interaction.response.send_message(f"Names {', '.join(removed_items)} removed from the late chow list")
                else:
                    await interaction.response.send_message(f"No valid indices provided for removal for {self.day_num[current_day]}.")

        @self.tree.command(name="show", description="Show grocery lists")
        @discord.app_commands.checks.has_role("Brother")
        @app_commands.choices(choice=[
            app_commands.Choice(name="Steward Run", value=0),
            app_commands.Choice(name="Late Chow", value=1),
        ])
        async def show(interaction: discord.Interaction, choice: app_commands.Choice[int]):
            if choice.value == 0:
                curr_week = self.calc_week()
                if curr_week in self.grocery_lists:
                    week = curr_week / datetime.now().year
                    sunday_date = self.get_sunday_date(week)
                    formatted_sunday_date = sunday_date.strftime("%B %d, %Y")

                    response = f"Grocery List for the week of {formatted_sunday_date}:\n"
                    for index, item in enumerate(self.grocery_lists[curr_week], start=1):
                        response += f"{index}. {item}\n"
                    await interaction.response.send_message("```" + response + "```")
                else:
                    await interaction.response.send_message("No items in the grocery list for this week.")
            elif choice.value == 1:
                day = datetime.now().weekday()
                response = "Late chows the week:\n"
                for a in range(7):
                    if self.late_chows[a]:
                        response += f"**{self.day_num[a]}**\n"
                    for i, name in enumerate(self.late_chows[a]):
                        try:
                            string = max(self.late_chows[a], key=len)
                            size = len(string)
                            if self.late_chows[a][-1]:
                                size2 = len(max(self.late_chows[a][-1], key=len))
                                if size2 > size:
                                    size = size2
                            size += 3
                        except ValueError:
                            string = ""
                            size = 0
                        if isinstance(name, list) and name:
                            response += "-"*size + "\n"
                            if name:
                                for j, val in enumerate(name):
                                    response += f"{j}. {val}\n"
                        elif not isinstance(name, list):
                            response += f"{i}. {name}\n"
                await interaction.response.send_message(response)

        @self.tree.command(description="Shows the help menu")
        @discord.app_commands.checks.has_any_role("Brother", "Grads")
        async def help(interaction: discord.Interaction):
            await interaction.response.defer()

            embed = discord.Embed(title="Command Help Menu", color=discord.Color.blue())

            embed.add_field(name="waiting", value="/waiting `day` `name` `Optional: tag` ", inline=False)
            embed.add_field(name="steward", value="/steward `items`", inline=False)
            embed.add_field(name="remove", value="/remove `choice` `index` `Optional: tag`", inline=False)
            embed.add_field(name="show", value="/show `choice`", inline=False)
            embed.add_field(name="Tag Usage", value="`items` are separated by comma, `Optional tag` for `waiting` and `remove` is `p`")

            await interaction.followup.send(embed=embed)

        # @self.tree.command(name="add_message", description="Add a message to the random message pool")
        # @discord.app_commands.checks.has_role("Brother")
        # async def add_message(interaction: discord.Interaction, phrase: str):
        #     with open('phrases.txt', 'a') as file:
        #         file.write(f"{phrase}\n")

        #     self.messages.append(phrase)

        #     await interaction.response.send_message("Message added to the pool.", ephemeral=True)


        @self.tree.command(name="silence", description="delete someones message every time they try and send one")
        @self.has_perms()
        async def silence(interaction: discord.Interaction, user: discord.Member, duration: Optional[int] = None):
            self.silenced_users.add(user.id)
            response_message = f"{user.display_name} has been silenced"

            if duration:
                await interaction.response.send_message(f"{response_message} for {duration} seconds", ephemeral=True)
                await asyncio.sleep(duration)
                if user.id in self.silenced_users:
                    self.silenced_users.remove(user.id)
            else:
                await interaction.response.send_message(response_message, ephemeral=True)

        @self.tree.command(name="unsilence", description="Allow a previously silenced user to send messages again")
        @self.has_perms()
        async def unsilence(interaction: discord.Interaction, user: discord.Member):
            if user.id in self.silenced_users:
                self.silenced_users.remove(user.id)
                await interaction.response.send_message(f"{user.display_name} has been unsilenced.", ephemeral=True)
            else:
                await interaction.response.send_message(f"{user.display_name} is not currently silenced.", ephemeral=True)

        # @self.tree.command(name="flux", description="Generate an image using Flux")
        # @discord.app_commands.checks.has_any_role("Brother", "Grads")
        # @app_commands.checks.cooldown(1, 30.0)  # 30 second cooldown
        # async def flux(interaction: discord.Interaction, prompt: str):
        #     # Use the flux handler to process the request
        #     await self.flux_handler.enqueue_flux_request(interaction, prompt)