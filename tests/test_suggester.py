import pytest
from src.tui.suggester import CommandSuggester


@pytest.fixture
def suggester():
    return CommandSuggester()


class TestCommandCompletion:
    @pytest.mark.asyncio
    async def test_empty_input(self, suggester):
        result = await suggester.get_suggestion("")
        # Empty input — suggest first command alphabetically
        assert result == "anticipation"

    @pytest.mark.asyncio
    async def test_prefix_match(self, suggester):
        result = await suggester.get_suggestion("bear")
        assert result == "bearing"

    @pytest.mark.asyncio
    async def test_exact_match_no_suggestion(self, suggester):
        # Exact command typed — no ghost text (user will type space next)
        result = await suggester.get_suggestion("bearing")
        assert result == "bearing"

    @pytest.mark.asyncio
    async def test_no_match(self, suggester):
        result = await suggester.get_suggestion("zzz")
        assert result is None

    @pytest.mark.asyncio
    async def test_case_insensitive(self, suggester):
        result = await suggester.get_suggestion("BEAR")
        assert result == "BEARING"


class TestArgumentCompletion:
    @pytest.mark.asyncio
    async def test_screen_arg(self, suggester):
        result = await suggester.get_suggestion("screen nav")
        assert result == "screen navigation"

    @pytest.mark.asyncio
    async def test_backlight_arg(self, suggester):
        result = await suggester.get_suggestion("backlight o")
        assert result == "backlight off"

    @pytest.mark.asyncio
    async def test_screen_v3_second_arg(self, suggester):
        result = await suggester.get_suggestion("screen_v3 idle arr")
        assert result == "screen_v3 idle arrow_navigation"

    @pytest.mark.asyncio
    async def test_no_completions_for_numeric_arg(self, suggester):
        result = await suggester.get_suggestion("bearing 1")
        assert result is None

    @pytest.mark.asyncio
    async def test_start_ride_arg(self, suggester):
        result = await suggester.get_suggestion("start_ride a")
        assert result == "start_ride arrow"
