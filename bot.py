import asyncio
import os
import random
from datetime import timedelta
from typing import Dict, List, Optional, Set, Tuple

import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.getenv("DISCORD_TOKEN", "")
MENTION_INTERVAL_SEC = 0.45  # 초당 약 2.2회 속도 (과도한 429 방지용)

VOTE_OPTIONS: List[Tuple[str, str, Optional[int]]] = [
    ("1m", "1분", 60),
    ("3m", "3분", 3 * 60),
    ("5m", "5분", 5 * 60),
    ("10m", "10분", 10 * 60),
    ("30m", "30분", 30 * 60),
    ("1h", "1시간", 60 * 60),
    ("24h", "24시간", 24 * 60 * 60),
    ("innocent", "무죄", None),
]

intents = discord.Intents.default()
intents.members = True


class MentionVoteBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(command_prefix="!", intents=intents)
        self.active_tasks: Set[asyncio.Task] = set()

    async def setup_hook(self) -> None:
        await self.tree.sync()

    def register_task(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.active_tasks.add(task)
        task.add_done_callback(self.active_tasks.discard)
        return task

    def stop_all_mentions(self) -> int:
        count = 0
        for task in list(self.active_tasks):
            if not task.done():
                task.cancel()
                count += 1
        return count


bot = MentionVoteBot()


def collect_targets(
    u1: discord.Member,
    u2: Optional[discord.Member],
    u3: Optional[discord.Member],
    u4: Optional[discord.Member],
    u5: Optional[discord.Member],
) -> List[discord.Member]:
    raw = [u1, u2, u3, u4, u5]
    unique: List[discord.Member] = []
    seen = set()
    for user in raw:
        if user is not None and user.id not in seen:
            seen.add(user.id)
            unique.append(user)
    return unique


async def channel_mention_loop(channel: discord.abc.Messageable, targets: List[discord.Member]) -> None:
    mentions_text = " ".join(m.mention for m in targets)
    try:
        while True:
            await channel.send(mentions_text)
            await asyncio.sleep(MENTION_INTERVAL_SEC)
    except asyncio.CancelledError:
        return
    except discord.Forbidden:
        return


async def dm_mention_loop(targets: List[discord.Member]) -> None:
    try:
        while True:
            for member in targets:
                try:
                    await member.send(f"{member.mention} 갠뎀 멘션!")
                except (discord.Forbidden, discord.HTTPException):
                    pass
            await asyncio.sleep(MENTION_INTERVAL_SEC)
    except asyncio.CancelledError:
        return


class TimeoutVoteView(discord.ui.View):
    def __init__(
        self,
        target: discord.Member,
        duration_seconds: int = 30,
        timeout: Optional[float] = 35.0,
    ) -> None:
        super().__init__(timeout=timeout)
        self.target = target
        self.duration_seconds = duration_seconds
        # user_id -> option_key
        self.votes: Dict[int, str] = {}
        self.finished = False
        self.message: Optional[discord.Message] = None

        for key, label, _ in VOTE_OPTIONS:
            btn = discord.ui.Button(
                label=label,
                style=discord.ButtonStyle.secondary if key != "innocent" else discord.ButtonStyle.success,
                custom_id=f"vote_{key}",
            )
            btn.callback = self._make_callback(key)
            self.add_item(btn)

    def _make_callback(self, option_key: str):
        async def callback(interaction: discord.Interaction) -> None:
            if self.finished:
                await interaction.response.send_message("이미 종료된 투표입니다.", ephemeral=True)
                return

            user_id = interaction.user.id
            if user_id in self.votes:
                await interaction.response.send_message("이미 투표하셨습니다. (1인 1표)", ephemeral=True)
                return

            self.votes[user_id] = option_key
            label_map = {k: lbl for k, lbl, _ in VOTE_OPTIONS}
            await interaction.response.send_message(
                f"**{self.target.display_name}** 대상 투표에서 **{label_map[option_key]}**에 투표했습니다.",
                ephemeral=True,
            )
            if self.message:
                await self.message.edit(content=self._build_status_text(ended=False), view=self)

        return callback

    def _build_status_text(self, ended: bool) -> str:
        counts = {k: 0 for k, _, _ in VOTE_OPTIONS}
        for chosen in self.votes.values():
            counts[chosen] += 1

        lines = [
            f"### 🚨 타임아웃 투표: {self.target.mention}",
            f"상태: {'종료됨' if ended else f'진행 중 ({self.duration_seconds}초 후 집계)'} | 총 참여: **{len(self.votes)}명**",
            "",
        ]
        for key, label, _ in VOTE_OPTIONS:
            lines.append(f"- **{label}**: {counts[key]}표")
        return "\n".join(lines)

    async def on_timeout(self) -> None:
        if self.finished or self.message is None:
            return
        self.finished = True

        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True

        counts = {k: 0 for k, _, _ in VOTE_OPTIONS}
        for chosen in self.votes.values():
            counts[chosen] += 1

        max_votes = max(counts.values())
        if max_votes == 0:
            await self.message.edit(
                content=f"{self._build_status_text(ended=True)}\n\n투표가 없어 타임아웃이 취소되었습니다.",
                view=self,
            )
            return

        tied_keys = [k for k, cnt in counts.items() if cnt == max_votes]
        winner_key = random.choice(tied_keys)
        tie_note = " (동률로 랜덤 선정)" if len(tied_keys) > 1 else ""

        option_lookup = {k: (lbl, secs) for k, lbl, secs in VOTE_OPTIONS}
        winner_label, timeout_secs = option_lookup[winner_key]

        result_msg = (
            f"{self._build_status_text(ended=True)}\n\n"
            f"🏆 최종 결과: **{winner_label}**{tie_note}"
        )

        if timeout_secs is not None:
            try:
                until = discord.utils.utcnow() + timedelta(seconds=timeout_secs)
                await self.target.timeout(until, reason=f"타임아웃 투표 선정 ({winner_label})")
                result_msg += f"\n🔇 {self.target.mention} 님에게 **{winner_label}** 타임아웃을 적용했습니다."
            except discord.Forbidden:
                result_msg += f"\n⚠️ 권한 부족으로 {self.target.mention} 님을 타임아웃하지 못했습니다. (봇 역할 위치 및 `멤버 타임아웃` 권한 확인 필요)"
            except discord.HTTPException as e:
                result_msg += f"\n⚠️ 타임아웃 처리 중 오류가 발생했습니다: `{e}`"
        else:
            result_msg += f"\n✅ {self.target.mention} 님은 **무죄**로 판정되어 타임아웃되지 않았습니다."

        await self.message.edit(content=result_msg, view=self)


@bot.tree.command(name="멘션", description="지정한 유저(1~5명)를 채널에 반복 멘션합니다.")
@app_commands.describe(
    유저1="멘션할 첫 번째 유저 (필수)",
    유저2="멘션할 두 번째 유저 (선택)",
    유저3="멘션할 세 번째 유저 (선택)",
    유저4="멘션할 네 번째 유저 (선택)",
    유저5="멘션할 다섯 번째 유저 (선택)",
)
async def mention_cmd(
    interaction: discord.Interaction,
    유저1: discord.Member,
    유저2: Optional[discord.Member] = None,
    유저3: Optional[discord.Member] = None,
    유저4: Optional[discord.Member] = None,
    유저5: Optional[discord.Member] = None,
) -> None:
    targets = collect_targets(유저1, 유저2, 유저3, 유저4, 유저5)
    if interaction.channel is None:
        await interaction.response.send_message("채널 정보를 찾을 수 없습니다.", ephemeral=True)
        return

    bot.register_task(channel_mention_loop(interaction.channel, targets))
    names = ", ".join(m.display_name for m in targets)
    await interaction.response.send_message(f"채널 멘션 시작: **{names}** (`/중지`로 멈출 수 있습니다.)")


@bot.tree.command(name="갠뎀멘션", description="지정한 유저(1~5명)에게 DM으로 반복 멘션합니다.")
@app_commands.describe(
    유저1="DM 멘션할 첫 번째 유저 (필수)",
    유저2="DM 멘션할 두 번째 유저 (선택)",
    유저3="DM 멘션할 세 번째 유저 (선택)",
    유저4="DM 멘션할 네 번째 유저 (선택)",
    유저5="DM 멘션할 다섯 번째 유저 (선택)",
)
async def dm_mention_cmd(
    interaction: discord.Interaction,
    유저1: discord.Member,
    유저2: Optional[discord.Member] = None,
    유저3: Optional[discord.Member] = None,
    유저4: Optional[discord.Member] = None,
    유저5: Optional[discord.Member] = None,
) -> None:
    targets = collect_targets(유저1, 유저2, 유저3, 유저4, 유저5)
    bot.register_task(dm_mention_loop(targets))
    names = ", ".join(m.display_name for m in targets)
    await interaction.response.send_message(f"갠뎀 멘션 시작: **{names}** (`/중지`로 멈출 수 있습니다.)")


@bot.tree.command(name="중지", description="진행 중인 모든 멘션 및 갠뎀멘션을 중지합니다.")
async def stop_cmd(interaction: discord.Interaction) -> None:
    stopped = bot.stop_all_mentions()
    await interaction.response.send_message(f"총 **{stopped}개**의 멘션 작업을 중지했습니다.")


@bot.tree.command(name="타임아웃투표", description="대상 유저의 타임아웃 여부를 투표로 결정합니다.")
@app_commands.describe(
    대상="투표 대상 유저",
    투표시간="투표 진행 시간(초, 기본 30초)",
)
async def timeout_vote_cmd(
    interaction: discord.Interaction,
    대상: discord.Member,
    투표시간: app_commands.Range[int, 10, 300] = 30,
) -> None:
    view = TimeoutVoteView(target=대상, duration_seconds=투표시간, timeout=float(투표시간))
    await interaction.response.send_message(content=view._build_status_text(ended=False), view=view)
    view.message = await interaction.original_response()


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN 환경 변수가 설정되지 않았습니다.")
    bot.run(TOKEN)
