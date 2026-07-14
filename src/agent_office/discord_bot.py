from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional, Tuple

import discord
from discord import app_commands

from .db import Database
from .events import EventBroker
from .orchestrator import Orchestrator
from .settings import Settings


AGENT_EMOJI = {
    "chief": "🧑‍💼",
    "finance": "📊",
    "pm": "🗂️",
    "system": "🖥️",
    "agency": "📡",
    "subpm": "📝",
    "codex": "🛠️",
    "reviewer": "🔎",
    "qa": "🧪",
    "archive": "📚",
}

LOCAL_COMPONENT_NAMES = {
    "qa": "Local QA Runner",
    "archive": "Local Archive",
}

# These are infrastructure components, not office employees. Their reports are
# deliberately relayed by the staff member responsible for that component.
LOCAL_COMPONENT_SPEAKERS = {
    "qa": "system",
    "archive": "chief",
}


class DiscordOffice:
    """Run one real Discord bot client for every configured office agent."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        broker: EventBroker,
        orchestrator: Orchestrator,
        agents: list,
    ):
        self.settings = settings
        self.db = db
        self.broker = broker
        self.orchestrator = orchestrator
        self.agents = {str(agent["id"]): agent for agent in agents}
        tokens = dict(settings.discord_agent_tokens)
        if settings.discord_bot_token and "chief" not in tokens:
            tokens["chief"] = settings.discord_bot_token

        self.tokens: Dict[str, str] = {}
        self.clients: Dict[str, discord.Client] = {}
        self.trees: Dict[str, app_commands.CommandTree] = {}
        self._client_tasks: Dict[str, asyncio.Task] = {}
        self._publisher_task: Optional[asyncio.Task] = None
        self._ready_agents: set[str] = set()
        self._errors: Dict[str, str] = {}
        self._commands_synced = False
        self._origin_channels: Dict[Tuple[str, str], Any] = {}
        self._unrouted_events = 0

        token_owners: Dict[str, str] = {}
        for agent_id in self.agents:
            token = tokens.get(agent_id, "").strip()
            if not token:
                continue
            if token in token_owners:
                self._errors[agent_id] = (
                    f"Discord token is already assigned to {token_owners[token]}"
                )
                continue
            token_owners[token] = agent_id
            self.tokens[agent_id] = token
            self._build_client(agent_id)

        unknown_ids = sorted(set(tokens) - set(self.agents))
        if unknown_ids:
            self._errors["configuration"] = (
                "Unknown Discord agent IDs: " + ", ".join(unknown_ids)
            )

    @property
    def enabled(self) -> bool:
        return bool(self.clients)

    def runtime_snapshot(self) -> Dict[str, Any]:
        return {
            "mode": "per-agent-bots",
            "configured_agent_ids": sorted(self.clients),
            "ready_agent_ids": sorted(self._ready_agents),
            "missing_agent_ids": sorted(set(self.agents) - set(self.clients)),
            "relay_unconfigured_agents": self.settings.discord_relay_unconfigured_agents,
            "unrouted_events": self._unrouted_events,
            "errors": dict(self._errors),
        }

    def _owner_allowed(self, user_id: int) -> bool:
        owner = self.settings.discord_owner_user_id
        return not owner or str(user_id) == owner

    def _new_intents(self) -> discord.Intents:
        intents = discord.Intents.default()
        intents.message_content = True
        return intents

    def _build_client(self, agent_id: str) -> None:
        client = discord.Client(intents=self._new_intents())
        self.clients[agent_id] = client

        if agent_id == "chief":
            tree = app_commands.CommandTree(client)
            self.trees[agent_id] = tree
            self._register_commands(tree)

        @client.event
        async def on_ready() -> None:
            self._ready_agents.add(agent_id)
            self._errors.pop(agent_id, None)
            await self._configure_identity(agent_id, client)
            if agent_id == "chief" and not self._commands_synced:
                await self._sync_commands()

        @client.event
        async def on_resumed() -> None:
            self._ready_agents.add(agent_id)

        @client.event
        async def on_disconnect() -> None:
            self._ready_agents.discard(agent_id)

        @client.event
        async def on_message(message: discord.Message) -> None:
            await self._handle_message(agent_id, client, message)

    def _register_commands(self, tree: app_commands.CommandTree) -> None:
        @tree.command(name="office_task", description="Agent Office에 새 업무를 지시합니다.")
        @app_commands.describe(project="등록된 프로젝트 이름", request="시키고 싶은 업무")
        async def office_task(
            interaction: discord.Interaction, project: str, request: str
        ) -> None:
            if not self._owner_allowed(interaction.user.id):
                await interaction.response.send_message(
                    "이 사무실의 대표만 업무를 지시할 수 있습니다.", ephemeral=True
                )
                return
            selected = next(
                (p for p in self.db.list_projects() if p.name == project), None
            )
            if selected is None:
                await interaction.response.send_message(
                    "등록되지 않은 프로젝트입니다.", ephemeral=True
                )
                return
            await interaction.response.defer(ephemeral=True)
            task = await self.orchestrator.submit(
                title=request[:80], request=request, project_id=selected.id
            )
            await interaction.followup.send(
                f"업무를 접수했습니다. 작업 번호: `{task.id[:8]}`", ephemeral=True
            )

        @tree.command(name="office_status", description="최근 업무와 에이전트 상태를 확인합니다.")
        async def office_status(interaction: discord.Interaction) -> None:
            if not self._owner_allowed(interaction.user.id):
                await interaction.response.send_message(
                    "이 사무실의 대표만 상태를 확인할 수 있습니다.", ephemeral=True
                )
                return
            tasks = self.db.list_tasks(5)
            lines = [f"• `{task.id[:8]}` {task.status} — {task.title}" for task in tasks]
            await interaction.response.send_message(
                "최근 업무\n" + ("\n".join(lines) if lines else "아직 업무가 없습니다."),
                ephemeral=True,
            )

        @tree.command(name="office_approve", description="대기 중인 작업 실행을 승인합니다.")
        @app_commands.describe(approval_id="대시보드나 메시지에 표시된 승인 ID")
        async def office_approve(
            interaction: discord.Interaction, approval_id: str
        ) -> None:
            if not self._owner_allowed(interaction.user.id):
                await interaction.response.send_message(
                    "대표만 승인할 수 있습니다.", ephemeral=True
                )
                return
            try:
                await self.orchestrator.resolve_approval(
                    approval_id, "approved", f"discord:{interaction.user.id}"
                )
            except ValueError as exc:
                await interaction.response.send_message(str(exc), ephemeral=True)
                return
            await interaction.response.send_message("실행을 승인했습니다.", ephemeral=True)

    async def _sync_commands(self) -> None:
        tree = self.trees.get("chief")
        if tree is None:
            return
        if self.settings.discord_guild_id:
            guild = discord.Object(id=int(self.settings.discord_guild_id))
            tree.copy_global_to(guild=guild)
            await tree.sync(guild=guild)
        else:
            await tree.sync()
        self._commands_synced = True

    async def _configure_identity(
        self, agent_id: str, client: discord.Client
    ) -> None:
        agent = self.agents[agent_id]
        status = (
            discord.Status.idle
            if agent.get("residency") == "resident"
            else discord.Status.invisible
        )
        await client.change_presence(
            status=status,
            activity=discord.Game(name=str(agent.get("role", "업무 대기"))[:120]),
        )
        if not self.settings.discord_guild_id:
            return
        guild = client.get_guild(int(self.settings.discord_guild_id))
        member = guild.me if guild is not None else None
        if member is None or member.display_name == agent["name"]:
            return
        try:
            await member.edit(nick=str(agent["name"])[:32])
        except discord.Forbidden:
            self._errors[agent_id] = "Bot cannot update its server nickname"
        except discord.HTTPException as exc:
            self._errors[agent_id] = f"Nickname update failed: {exc}"

    async def _handle_message(
        self,
        agent_id: str,
        client: discord.Client,
        message: discord.Message,
    ) -> None:
        if message.author.bot or not message.content.strip():
            return
        if not self._owner_allowed(message.author.id):
            return

        is_dm = message.guild is None
        mentioned = client.user is not None and client.user in message.mentions
        if not is_dm and not mentioned:
            if agent_id != "chief":
                return
            if (
                self.settings.discord_channel_id
                and str(message.channel.id) != self.settings.discord_channel_id
            ):
                return
            await self._submit_task_from_message(message)
            return

        content = self._strip_own_mention(client, message.content).strip()
        if not content or content.startswith(("/", "!")):
            return
        channel_id = str(message.channel.id)
        self._origin_channels[(agent_id, channel_id)] = message.channel
        delivery = {
            "discord_agent_id": agent_id,
            "discord_channel_id": channel_id,
            "discord_message_id": str(message.id),
        }
        async with message.channel.typing():
            await self.orchestrator.direct_message(
                agent_id, content, delivery=delivery
            )

    @staticmethod
    def _strip_own_mention(client: discord.Client, content: str) -> str:
        if client.user is None:
            return content
        return content.replace(f"<@{client.user.id}>", "").replace(
            f"<@!{client.user.id}>", ""
        )

    async def _submit_task_from_message(self, message: discord.Message) -> None:
        content = message.content.strip()
        if content.startswith(("/", "!")):
            return
        projects = self.db.list_projects()
        selected = next(
            (
                project
                for project in projects
                if content.startswith(f"{project.name}:")
                or content.startswith(f"[{project.name}]")
            ),
            None,
        )
        if selected:
            content = (
                content.split(":", 1)[-1].strip()
                if ":" in content
                else content[len(selected.name) + 2 :].strip()
            )
        elif len(projects) == 1:
            selected = projects[0]
        task = await self.orchestrator.submit(
            title=content[:80],
            request=content,
            project_id=selected.id if selected else None,
        )
        project_note = selected.name if selected else "일반 업무"
        await message.add_reaction("✅")
        await message.reply(
            f"접수했습니다. `{project_note}` · 작업 `{task.id[:8]}`\n"
            "PM과 담당자가 범위를 확인하면 각자 이 채널에서 보고할게요.",
            mention_author=False,
        )

    async def start(self) -> None:
        if not self.enabled:
            return
        self._publisher_task = asyncio.create_task(self._publish_events())
        for agent_id, client in self.clients.items():
            self._client_tasks[agent_id] = asyncio.create_task(
                self._run_client(agent_id, client, self.tokens[agent_id])
            )

    async def _run_client(
        self, agent_id: str, client: discord.Client, token: str
    ) -> None:
        try:
            await client.start(token)
        except asyncio.CancelledError:
            raise
        except discord.LoginFailure:
            self._errors[agent_id] = "Discord rejected this bot token"
        except Exception as exc:  # isolate one identity from the rest of the office
            self._errors[agent_id] = f"{type(exc).__name__}: {exc}"
        finally:
            self._ready_agents.discard(agent_id)

    async def stop(self) -> None:
        if self._publisher_task:
            self._publisher_task.cancel()
        await asyncio.gather(
            *(
                client.close()
                for client in self.clients.values()
                if not client.is_closed()
            ),
            return_exceptions=True,
        )
        if self._publisher_task:
            await asyncio.gather(self._publisher_task, return_exceptions=True)
        if self._client_tasks:
            await asyncio.gather(*self._client_tasks.values(), return_exceptions=True)

    async def _publish_events(self) -> None:
        queue = self.broker.subscribe()
        try:
            while True:
                event = await queue.get()
                await self._send_event(event)
        finally:
            self.broker.unsubscribe(queue)

    def _speaker_for_event(self, event: Dict[str, Any]) -> Tuple[Optional[str], bool]:
        metadata = event.get("metadata") or {}
        requested = str(metadata.get("discord_agent_id") or event["agent_id"])
        if requested in self.clients:
            return requested, False
        if requested in LOCAL_COMPONENT_SPEAKERS:
            responsible = LOCAL_COMPONENT_SPEAKERS[requested]
            if responsible in self.clients:
                return responsible, True
        if self.settings.discord_relay_unconfigured_agents and "chief" in self.clients:
            return "chief", True
        return None, False

    async def _send_event(self, event: Dict[str, Any]) -> None:
        if (event.get("metadata") or {}).get("discord_silent"):
            return
        speaker_id, relayed = self._speaker_for_event(event)
        if speaker_id is None:
            self._unrouted_events += 1
            return
        client = self.clients[speaker_id]
        if not await self._wait_until_ready(speaker_id):
            self._unrouted_events += 1
            return

        channel = await self._event_channel(speaker_id, client, event)
        if channel is None:
            self._unrouted_events += 1
            return

        await self._update_presence(speaker_id, client, event)
        event_agent_id = str(event["agent_id"])
        agent = self.agents.get(
            event_agent_id,
            {"name": LOCAL_COMPONENT_NAMES.get(event_agent_id, event_agent_id)},
        )
        emoji = AGENT_EMOJI.get(
            event_agent_id,
            AGENT_EMOJI.get(str(agent.get("kind", "")), "🤖"),
        )
        prefix = f"**{agent['name']}**\n" if relayed else ""
        content = f"{prefix}{emoji} {event['message']}"

        if event.get("kind") != "direct_reply":
            async with channel.typing():
                await asyncio.sleep(0.45)
        for chunk in self._message_chunks(content):
            await channel.send(chunk)

    async def _wait_until_ready(self, agent_id: str, timeout: float = 8.0) -> bool:
        if agent_id in self._ready_agents:
            return True
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if agent_id in self._ready_agents:
                return True
            task = self._client_tasks.get(agent_id)
            if task is not None and task.done():
                return False
            await asyncio.sleep(0.1)
        return False

    async def _event_channel(
        self,
        speaker_id: str,
        client: discord.Client,
        event: Dict[str, Any],
    ) -> Optional[Any]:
        metadata = event.get("metadata") or {}
        channel_id = str(
            metadata.get("discord_channel_id")
            or self.settings.discord_channel_id
            or ""
        )
        if not channel_id:
            return None
        cached = self._origin_channels.get((speaker_id, channel_id))
        if cached is not None:
            return cached
        channel = client.get_channel(int(channel_id))
        if channel is not None:
            return channel
        try:
            return await client.fetch_channel(int(channel_id))
        except (discord.Forbidden, discord.HTTPException, discord.InvalidData):
            return None

    async def _update_presence(
        self,
        speaker_id: str,
        client: discord.Client,
        event: Dict[str, Any],
    ) -> None:
        agent = self.agents[speaker_id]
        metadata = event.get("metadata") or {}
        event_status = str(metadata.get("status", "working"))
        if agent.get("residency") == "on_demand" and (
            event.get("kind") == "agent_departed" or event_status == "idle"
        ):
            status = discord.Status.invisible
        elif event_status in {"idle", "waiting", "parked"}:
            status = discord.Status.idle
        else:
            status = discord.Status.online
        await client.change_presence(
            status=status,
            activity=discord.Game(name=str(event["message"])[:120]),
        )

    @staticmethod
    def _message_chunks(content: str, limit: int = 1950) -> list[str]:
        chunks: list[str] = []
        remaining = content.strip()
        while len(remaining) > limit:
            split_at = remaining.rfind("\n", 0, limit)
            if split_at < limit // 2:
                split_at = remaining.rfind(" ", 0, limit)
            if split_at < limit // 2:
                split_at = limit
            chunks.append(remaining[:split_at].rstrip())
            remaining = remaining[split_at:].lstrip()
        if remaining:
            chunks.append(remaining)
        return chunks
