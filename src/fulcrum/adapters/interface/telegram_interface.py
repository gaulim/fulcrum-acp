"""Telegram Bot interface adapter."""

import io
import logging
import os

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from fulcrum.ports.interface_port import InterfacePort
from fulcrum.use_cases.dispatch import DispatchCommand

logger = logging.getLogger(__name__)

# Telegram message length limit
_MAX_MESSAGE_LENGTH = 4096


class TelegramInterface(InterfacePort):
    """InterfacePort implementation backed by python-telegram-bot.

    Receives user messages via Telegram, routes commands through Dispatch,
    and sends results back. Long results are sent as file attachments.
    """

    def __init__(self, config: dict, dispatch: DispatchCommand) -> None:
        token_env = config.get("token_env", "FULCRUM_TELEGRAM_TOKEN")
        token = os.environ.get(token_env, "")
        if not token:
            raise ValueError(f"Telegram token not found in env var '{token_env}'")

        self._dispatch = dispatch
        self._allowed_chat_ids: set[int] = set(config.get("allowed_chat_ids", []))
        self._app = Application.builder().token(token).build()
        self._pending_commands: dict[str, int] = {}  # command_id -> chat_id
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Register command and message handlers."""
        self._app.add_handler(CommandHandler("status", self._cmd_status))
        self._app.add_handler(CommandHandler("agents", self._cmd_agents))
        self._app.add_handler(CommandHandler("help", self._cmd_help))
        self._app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_message))

    def _is_allowed(self, chat_id: int) -> bool:
        """Check if a chat is allowed. Empty set = allow all (dev mode)."""
        if not self._allowed_chat_ids:
            return True
        return chat_id in self._allowed_chat_ids

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /status — report system health."""
        if not self._is_allowed(update.effective_chat.id):
            return
        await update.message.reply_text("Fulcrum ACP: running")

    async def _cmd_agents(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /agents — list registered agents."""
        if not self._is_allowed(update.effective_chat.id):
            return
        await update.message.reply_text("Agent list: (not connected to persistence yet)")

    async def _cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle /help — show available commands."""
        if not self._is_allowed(update.effective_chat.id):
            return
        text = (
            "Fulcrum ACP Commands:\n"
            "/status  - System health\n"
            "/agents  - List agents\n"
            "/help    - This message\n\n"
            "Send a command:\n"
            "  #agent_name your instruction\n"
            "  (bare text routes to default agent)"
        )
        await update.message.reply_text(text)

    async def _on_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Handle plain text — dispatch as a command."""
        if not self._is_allowed(update.effective_chat.id):
            return

        msg = update.message or update.edited_message
        if msg is None or msg.text is None:
            return

        text = msg.text
        logger.info("telegram message from chat=%d", update.effective_chat.id)

        try:
            command = await self._dispatch.handle(text)
            self._pending_commands[command.id] = update.effective_chat.id
            reply = (
                f"Dispatched to agent '{command.target_agent}'\n"
                f"command_id: {command.id}\n"
                f"trace_id: {command.trace_id}"
            )
            await self._send_response(update, reply)
        except ValueError as exc:
            await msg.reply_text(f"Error: {exc}")

    async def _send_response(self, update: Update, text: str) -> None:
        """Send a response, using file attachment if too long."""
        msg = update.message or update.edited_message
        if len(text) <= _MAX_MESSAGE_LENGTH:
            await msg.reply_text(text)
        else:
            buf = io.BytesIO(text.encode("utf-8"))
            buf.name = "result.txt"
            await msg.reply_document(
                document=buf,
                caption="Result too long — see attached file.",
            )

    async def deliver_result(self, command_id: str, result: str) -> None:
        """Send execution result back to the chat that originated the command.

        Args:
            command_id: The command ID to look up the originating chat.
            result: The execution result or error message.
        """
        chat_id = self._pending_commands.pop(command_id, None)
        if chat_id is None:
            return
        text = f"Result for {command_id[:8]}:\n{result}"
        if len(text) <= _MAX_MESSAGE_LENGTH:
            await self._app.bot.send_message(chat_id=chat_id, text=text)
        else:
            buf = io.BytesIO(text.encode("utf-8"))
            buf.name = "result.txt"
            await self._app.bot.send_document(
                chat_id=chat_id,
                document=buf,
                caption=f"Result for {command_id[:8]} — see attached file.",
            )

    async def start(self) -> None:
        """Start the Telegram bot polling loop."""
        logger.info("starting Telegram interface")
        await self._app.initialize()
        await self._app.start()
        await self._app.updater.start_polling(
            allowed_updates=Update.ALL_TYPES,
        )

    async def stop(self) -> None:
        """Stop the Telegram bot gracefully."""
        logger.info("stopping Telegram interface")
        await self._app.updater.stop()
        await self._app.stop()
        await self._app.shutdown()

    async def receive(self) -> str:
        """Not used — Telegram uses event-driven receive."""
        raise NotImplementedError("Telegram interface uses event-driven receive")

    async def respond(self, message: str) -> None:
        """Not used — Telegram uses event-driven respond."""
        raise NotImplementedError("Telegram interface uses event-driven respond")
