"""
Server package for CrowBot
Contains the main Discord bot server and related handlers
"""

from .server_bot import CrowBot
from .chatbot_handler import ChatbotHandler
# from .flux_handler import FluxHandler  # Disabled to save VRAM
# __all__ = ['CrowBot', 'ChatbotHandler', 'FluxHandler']
__all__ = ['CrowBot', 'ChatbotHandler']