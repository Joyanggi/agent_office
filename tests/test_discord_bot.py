from types import SimpleNamespace

from agent_office.discord_bot import DiscordOffice
from agent_office.settings import discord_agent_tokens


def test_discord_tokens_map_to_roster_ids_and_legacy_chief():
    tokens = discord_agent_tokens(
        {
            "DISCORD_BOT_TOKEN": "master-token",
            "DISCORD_BOT_TOKEN_SYSTEM": "system-token",
            "DISCORD_BOT_TOKEN_SUBPM_1": "subpm-token",
            "DISCORD_BOT_TOKEN_CODEX_2": "codex-token",
            "DISCORD_BOT_TOKEN_EMPTY": "",
        }
    )
    assert tokens == {
        "chief": "master-token",
        "system": "system-token",
        "subpm-1": "subpm-token",
        "codex-2": "codex-token",
    }


def test_events_use_their_own_bot_and_do_not_implicitly_relay():
    settings = SimpleNamespace(
        discord_agent_tokens={"chief": "one", "system": "two"},
        discord_bot_token="",
        discord_relay_unconfigured_agents=False,
    )
    agents = [
        {"id": "chief", "name": "Master Staff"},
        {"id": "system", "name": "Sys Engineer"},
        {"id": "subpm-1", "name": "SubPM 1"},
    ]
    office = DiscordOffice(settings, None, None, None, agents)

    assert office._speaker_for_event({"agent_id": "system", "metadata": {}}) == (
        "system",
        False,
    )
    assert office._speaker_for_event({"agent_id": "subpm-1", "metadata": {}}) == (
        None,
        False,
    )
    assert office._speaker_for_event({"agent_id": "qa", "metadata": {}}) == (
        "system",
        True,
    )
    assert office._speaker_for_event(
        {
            "agent_id": "dispatch-1",
            "metadata": {"discord_agent_id": "system"},
        }
    ) == ("system", False)


def test_long_discord_messages_are_split_without_data_loss():
    content = "first line\n" + ("word " * 1000)
    chunks = DiscordOffice._message_chunks(content, limit=250)
    assert all(len(chunk) <= 250 for chunk in chunks)
    assert " ".join(" ".join(chunks).split()) == " ".join(content.split())
