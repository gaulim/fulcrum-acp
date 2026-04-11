"""Abstract interface for user communication."""

from abc import ABC, abstractmethod


class InterfacePort(ABC):
    """Communicate with users. Which channel is not our concern."""

    @abstractmethod
    async def receive(self) -> str:
        """Receive a message from the user."""
        ...

    @abstractmethod
    async def respond(self, message: str) -> None:
        """Send a response to the user."""
        ...
