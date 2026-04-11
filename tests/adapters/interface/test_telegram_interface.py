"""Tests for TelegramInterface adapter."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from fulcrum.ports.message_port import MessagePort
from fulcrum.ports.persistence_port import PersistencePort
from fulcrum.use_cases.dispatch import DispatchCommand


@pytest.fixture
def dispatch() -> DispatchCommand:
    msg = AsyncMock(spec=MessagePort)
    per = AsyncMock(spec=PersistencePort)
    return DispatchCommand(msg, per)


def _make_update(text: str, chat_id: int = 100) -> MagicMock:
    """Create a fake telegram Update with a text message."""
    update = MagicMock()
    update.effective_chat.id = chat_id
    update.message.text = text
    update.message.reply_text = AsyncMock()
    update.message.reply_document = AsyncMock()
    return update


def _make_context() -> MagicMock:
    """Create a fake ContextTypes.DEFAULT_TYPE."""
    return MagicMock()


class TestChatACL:
    def test_empty_allowed_ids_permits_all(self, dispatch: DispatchCommand) -> None:
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with patch.dict("os.environ", {"FULCRUM_TELEGRAM_TOKEN": "fake:token"}):
            tg = TelegramInterface(
                {"token_env": "FULCRUM_TELEGRAM_TOKEN", "allowed_chat_ids": []},
                dispatch,
            )
        assert tg._is_allowed(999)
        assert tg._is_allowed(1)

    def test_allowed_ids_restrict_access(self, dispatch: DispatchCommand) -> None:
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with patch.dict("os.environ", {"FULCRUM_TELEGRAM_TOKEN": "fake:token"}):
            tg = TelegramInterface(
                {"token_env": "FULCRUM_TELEGRAM_TOKEN", "allowed_chat_ids": [100, 200]},
                dispatch,
            )
        assert tg._is_allowed(100)
        assert tg._is_allowed(200)
        assert not tg._is_allowed(300)


class TestTokenValidation:
    def test_missing_token_raises_value_error(self, dispatch: DispatchCommand) -> None:
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with (
            patch.dict("os.environ", {}, clear=True),
            pytest.raises(ValueError, match="not found"),
        ):
            TelegramInterface(
                {"token_env": "MISSING_TOKEN_VAR", "allowed_chat_ids": []},
                dispatch,
            )


class TestCommandHandlers:
    @pytest.fixture
    def tg(self, dispatch: DispatchCommand):
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with patch.dict("os.environ", {"FULCRUM_TELEGRAM_TOKEN": "fake:token"}):
            return TelegramInterface(
                {"token_env": "FULCRUM_TELEGRAM_TOKEN", "allowed_chat_ids": []},
                dispatch,
            )

    @pytest.mark.asyncio
    async def test_cmd_status_replies(self, tg) -> None:
        update = _make_update("/status")
        await tg._cmd_status(update, _make_context())
        update.message.reply_text.assert_called_once()
        assert "running" in update.message.reply_text.call_args[0][0]

    @pytest.mark.asyncio
    async def test_cmd_help_replies(self, tg) -> None:
        update = _make_update("/help")
        await tg._cmd_help(update, _make_context())
        reply = update.message.reply_text.call_args[0][0]
        assert "/status" in reply
        assert "/agents" in reply
        assert "#agent_name" in reply

    @pytest.mark.asyncio
    async def test_cmd_agents_replies(self, tg) -> None:
        update = _make_update("/agents")
        await tg._cmd_agents(update, _make_context())
        update.message.reply_text.assert_called_once()

    @pytest.mark.asyncio
    async def test_blocked_chat_gets_no_response(self, dispatch: DispatchCommand) -> None:
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with patch.dict("os.environ", {"FULCRUM_TELEGRAM_TOKEN": "fake:token"}):
            tg = TelegramInterface(
                {"token_env": "FULCRUM_TELEGRAM_TOKEN", "allowed_chat_ids": [100]},
                dispatch,
            )
        update = _make_update("/status", chat_id=999)
        await tg._cmd_status(update, _make_context())
        update.message.reply_text.assert_not_called()


class TestMessageDispatch:
    @pytest.fixture
    def tg(self, dispatch: DispatchCommand):
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with patch.dict("os.environ", {"FULCRUM_TELEGRAM_TOKEN": "fake:token"}):
            return TelegramInterface(
                {"token_env": "FULCRUM_TELEGRAM_TOKEN", "allowed_chat_ids": []},
                dispatch,
            )

    @pytest.mark.asyncio
    async def test_text_message_dispatches_command(self, tg) -> None:
        update = _make_update("#coder fix the bug")
        await tg._on_message(update, _make_context())
        reply = update.message.reply_text.call_args[0][0]
        assert "coder" in reply
        assert "command_id" in reply

    @pytest.mark.asyncio
    async def test_bare_text_dispatches_to_default(self, tg) -> None:
        update = _make_update("analyze this")
        await tg._on_message(update, _make_context())
        reply = update.message.reply_text.call_args[0][0]
        assert "command_id" in reply

    @pytest.mark.asyncio
    async def test_empty_text_returns_error(self, tg) -> None:
        update = _make_update("   ")
        await tg._on_message(update, _make_context())
        reply = update.message.reply_text.call_args[0][0]
        assert "Error" in reply


class TestLongResultAttachment:
    @pytest.fixture
    def tg(self, dispatch: DispatchCommand):
        from fulcrum.adapters.interface.telegram_interface import TelegramInterface

        with patch.dict("os.environ", {"FULCRUM_TELEGRAM_TOKEN": "fake:token"}):
            return TelegramInterface(
                {"token_env": "FULCRUM_TELEGRAM_TOKEN", "allowed_chat_ids": []},
                dispatch,
            )

    @pytest.mark.asyncio
    async def test_short_text_sent_as_message(self, tg) -> None:
        update = _make_update("test")
        await tg._send_response(update, "short reply")
        update.message.reply_text.assert_called_once_with("short reply")
        update.message.reply_document.assert_not_called()

    @pytest.mark.asyncio
    async def test_long_text_sent_as_file(self, tg) -> None:
        update = _make_update("test")
        long_text = "x" * 5000
        await tg._send_response(update, long_text)
        update.message.reply_text.assert_not_called()
        update.message.reply_document.assert_called_once()
        call_kwargs = update.message.reply_document.call_args[1]
        assert "caption" in call_kwargs

    @pytest.mark.asyncio
    async def test_boundary_length_sent_as_message(self, tg) -> None:
        update = _make_update("test")
        exact_text = "x" * 4096
        await tg._send_response(update, exact_text)
        update.message.reply_text.assert_called_once()
        update.message.reply_document.assert_not_called()
