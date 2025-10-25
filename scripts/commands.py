"""
scripts/commands.py
===================
Base command handler and command registry for Phase 5 CLI.

Provides abstract base class for all CLI commands with standard interface
and command dispatcher pattern.

Classes:
    - CommandHandler: Abstract base class
    - CommandRegistry: Command dispatcher
"""

from abc import ABC, abstractmethod
from typing import Dict, Optional, Any
from argparse import Namespace

import structlog

logger = structlog.get_logger()


class CommandHandler(ABC):
    """
    Abstract base class for CLI commands.

    All CLI commands inherit from this and implement the required methods.
    """

    def __init__(self, name: str, description: str):
        """
        Initialize command handler.

        Args:
            name: Command name (e.g., 'transcribe')
            description: Command description
        """
        self.name = name
        self.description = description
        logger.info(f"command_handler_initialized", name=name)

    @abstractmethod
    def validate(self, args: Namespace) -> bool:
        """
        Validate command arguments and prerequisites.

        Args:
            args: Parsed command arguments

        Returns:
            True if validation passed

        Raises:
            ValueError: If validation fails
        """
        pass

    @abstractmethod
    def execute(self, args: Namespace) -> int:
        """
        Execute the command.

        Args:
            args: Parsed command arguments

        Returns:
            Exit code (0 = success)
        """
        pass

    def get_help(self) -> str:
        """Get command help text."""
        return self.description

    def on_error(self, error: Exception) -> int:
        """
        Handle errors in command execution.

        Args:
            error: Exception that occurred

        Returns:
            Exit code (non-zero for error)
        """
        logger.error(f"command_error", command=self.name, error=str(error), exc_info=True)
        print(f"Error: {error}")
        return 1

    def on_success(self, message: Optional[str] = None) -> int:
        """
        Handle successful command execution.

        Args:
            message: Optional success message

        Returns:
            Exit code (0 = success)
        """
        logger.info(f"command_success", command=self.name)
        if message:
            print(message)
        return 0


class CommandRegistry:
    """Registry for managing CLI commands."""

    def __init__(self):
        """Initialize command registry."""
        self.commands: Dict[str, CommandHandler] = {}
        logger.info("command_registry_initialized")

    def register(self, command_name: str, handler: CommandHandler) -> None:
        """
        Register a command handler.

        Args:
            command_name: Name of command
            handler: CommandHandler instance
        """
        if command_name in self.commands:
            raise ValueError(f"Command already registered: {command_name}")

        self.commands[command_name] = handler
        logger.info("command_registered", name=command_name)

    def execute(self, command_name: str, args: Namespace) -> int:
        """
        Execute a registered command.

        Args:
            command_name: Name of command to execute
            args: Parsed command arguments

        Returns:
            Exit code
        """
        if command_name not in self.commands:
            logger.error("command_not_found", name=command_name)
            print(f"Unknown command: {command_name}")
            return 1

        handler = self.commands[command_name]

        try:
            # Validate arguments
            handler.validate(args)

            # Execute command
            return handler.execute(args)

        except Exception as e:
            return handler.on_error(e)

    def list_commands(self) -> Dict[str, str]:
        """Get list of available commands with descriptions."""
        return {name: handler.description for name, handler in self.commands.items()}

    def get_help(self, command_name: str) -> Optional[str]:
        """Get help text for a command."""
        if command_name not in self.commands:
            return None

        return self.commands[command_name].get_help()


__all__ = [
    "CommandHandler",
    "CommandRegistry",
]
