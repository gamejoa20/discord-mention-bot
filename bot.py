import os
import json
import random
import asyncio
import time
import discord

from discord import app_commands
from discord.ext import commands
from datetime import timedelta
from flask import Flask
from threading import Thread
from typing import Optional


# ==========================================
# 1. Render 웹 서버
# ==========================================

app = Flask("")

@app.route("/")
def home():
    return "봇이 정상적으로 작동 중입니다!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def keep_alive():
    Thread(target=run_web, daemon=True).start()


# ==========================================
# 2. 봇 기본 설정
# ==========================================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.presences = True
intents.voice_states = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

TARGET_ROLE_NAME = "기득권자"


# ==========================================
# 3. 타임아웃 투표 옵션
# ==========================================

VOTE_OPTIONS = {
    "1분": {
        "minutes": 1,
        "style": discord.ButtonStyle.primary
    },
    "5분": {
        "minutes": 5,
        "style": discord.ButtonStyle.primary
    },
    "10분": {
        "minutes": 10,
        "style": discord.ButtonStyle.primary
    },
    "1시간": {
        "minutes": 60,
        "style": discord.ButtonStyle.danger
    },
    "24시간": {
        "minutes": 1440,
        "style": discord.ButtonStyle.danger
    },
    "무죄": {
        "minutes": 0,
        "style": discord.ButtonStyle.success
    }
}


# ==========================================
# 4. 타임아웃 투표 View
# ==========================================

class TimeoutVoteView(discord.ui.View):

    def __init__(
        self,
        target,
        reason,
        role_mention,
        timeout=30
    ):
        super().__init__(timeout=None)

        self.target = target
        self.reason = reason
        self.role_mention = role_mention

        self.user_votes = {}
        self.message = None

        self.end_time = time.time() + timeout
        self.finished = False
        self.update_task = None

        for label, info in VOTE_OPTIONS.items():

            button = discord.ui.Button(
                label=label,
                style=info["style"],
                custom_id=f"vote_{label}"
            )

            button.callback = self.make_callback(label)
            self.add_item(button)

        self.timeout_task = asyncio.create_task(
            self.force_end(timeout)
        )

    def start_live_update(self):

        if self.update_task is None:
            self.update_task = asyncio.create_task(
                self.live_update()
            )

    async def live_update(self):

        while not self.finished and time.time() < self.end_time:

            await asyncio.sleep(1)

            if self.message and not self.finished:

                try:
                    await self.message.edit(
                        embed=self.build_embed()
                    )

                except Exception:
                    break

    async def force_end(self, delay):

        await asyncio.sleep(delay)

        if not self.finished:
            await self.on_timeout()

    def make_callback(self, choice):

        async def callback(interaction):

            if time.time() >= self.end_time or self.finished:

                await interaction.response.send_message(
                    "투표 시간이 종료되었습니다.",
                    ephemeral=True
                )

                return

            previous = self.user_votes.get(
                interaction.user.id
            )

            self.user_votes[interaction.user.id] = choice

            if previous == choice:

                message = f"이미 **{choice}**에 투표했습니다."

            elif previous:

                message = (
                    f"**{previous}**에서 "
                    f"**{choice}**로 변경했습니다."
                )

            else:

                message = f"**{choice}**에 투표했습니다!"

            await interaction.response.send_message(
                message,
                ephemeral=True
            )

            if self.message:

                await self.message.edit(
                    embed=self.build_embed()
                )

        return callback

    def build_embed(self):

        counts = {
            option: 0
            for option in VOTE_OPTIONS
        }

        for choice in self.user_votes.values():
            counts[choice] += 1

        status = "\n".join(
            f"• **{option}**: {counts[option]}표"
            for option in VOTE_OPTIONS
        )

        remaining = max(
            0,
            int(self.end_time - time.time())
        )

        embed = discord.Embed(
            title="⚖️ 타임아웃 처벌 투표 진행 중",
            description=(
                f"**대상:** {self.target.mention}\n"
                f"**사유:** {self.reason}\n\n"
                f"아래 버튼으로 투표하세요!\n"
                f"(1인 1표, 재투표 가능)\n\n"
                f"**남은 시간: {remaining}초**\n"
                f"**현재 투표 현황 ({len(self.user_votes)}명)**\n"
                f"{status}"
            ),
            color=discord.Color.orange()
        )

        embed.set_footer(
            text="투표는 30초 후 자동 종료됩니다."
        )

        return embed

    async def on_timeout(self):

        if self.finished:
            return

        self.finished = True

        if self.update_task and not self.update_task.done():
            self.update_task.cancel()

        for item in self.children:
            item.disabled = True

        if not self.message:
            return

        try:

            await self.message.edit(
                view=self,
                embed=self.build_embed()
            )

        except Exception:
            pass

        prefix = (
            f"{self.role_mention} "
            if self.role_mention else ""
        )

        if not self.user_votes:

            await self.message.channel.send(
                f"{prefix}투표 참여자가 없어 무효 처리되었습니다."
            )

            return

        counts = {
            option: 0
            for option in VOTE_OPTIONS
        }

        for choice in self.user_votes.values():
            counts[choice] += 1

        max_votes = max(counts.values())

        top_choices = [
            option
            for option, count in counts.items()
            if count == max_votes
        ]

        final_choice = random.choice(top_choices)

        minutes = VOTE_OPTIONS[final_choice]["minutes"]

        tie = (
            f" (동률 {top_choices} 중 랜덤 추첨)"
            if len(top_choices) > 1 else ""
        )

        if minutes == 0:

            await self.message.channel.send(
                f"{prefix}🕊️ 투표 결과 **무죄** "
                f"({max_votes}표){tie}로 "
                f"{self.target.mention}님은 타임아웃을 면했습니다!"
            )

        else:

            try:

                await self.target.timeout(
                    timedelta(minutes=minutes),
                    reason=f"투표 결과: {self.reason}"
                )

                await self.message.channel.send(
                    f"{prefix}🔨 투표 결과 **{final_choice}** "
                    f"({max_votes}표){tie}로 "
                    f"{self.target.mention}님이 타임아웃되었습니다!"
                )

            except discord.Forbidden:

                await self.message.channel.send(
                    "❌ 봇의 권한이 부족해 타임아웃할 수 없습니다."
                )


# ==========================================
# 5. 타임아웃 투표 명령어
# ==========================================

@bot.tree.command(
    name="타임아웃투표",
    description="특정 유저의 타임아웃 기간을 투표로 결정합니다."
)

@app_commands.describe(
    target="타임아웃할 유저",
    reason="투표 사유"
)

async def timeout_vote(
    interaction: discord.Interaction,
    target: discord.Member,
    reason: str = "사유 없음"
):

    if target.bot or target.guild_permissions.administrator:

        await interaction.response.send_message(
            "봇이나 관리자는 타임아웃할 수 없습니다.",
            ephemeral=True
        )

        return

    role = discord.utils.get(
        interaction.guild.roles,
        name=TARGET_ROLE_NAME
    )

    role_mention = role.mention if role else ""

    view = TimeoutVoteView(
        target,
        reason,
        role_mention
    )

    await interaction.response.send_message(
        content=(
            f"{role_mention} 🚨 "
            f"{target.mention}님 타임아웃 투표 시작! "
            f"(30초)"
        ),
        embed=view.build_embed(),
        view=view
    )

    view.message = await interaction.original_response()

    view.start_live_update()

# ==========================================
# 6. 랜덤 팀 뽑기
# ==========================================

def create_team_embed(
    mentions: list[str],
    team_count: int,
    reroll_count: int = 0
):

    shuffled = mentions.copy()
    random.shuffle(shuffled)

    teams = [
        shuffled[i::team_count]
        for i in range(team_count)
    ]

    title = (
        f"🎉 랜덤 팀 배정 결과 "
        f"({len(shuffled)}명 ➜ {team_count}팀)"
    )

    if reroll_count > 0:
        title += f" [다시 섞기 {reroll_count}회차]"

    embed = discord.Embed(
        title=title,
        color=discord.Color.gold()
    )

    for idx, team in enumerate(teams, start=1):

        team_list = "\n".join(
            f"• {member}"
            for member in team
        )

        embed.add_field(
            name=f"🏆 {idx}팀 ({len(team)}명)",
            value=team_list,
            inline=True
        )

    embed.set_footer(
        text="다시 섞기 버튼은 5분간 유효합니다."
    )

    return embed


class TeamResultView(discord.ui.View):

    def __init__(
        self,
        mentions,
        team_count,
        reroll_count=0
    ):

        super().__init__(timeout=300)

        self.mentions = mentions
        self.team_count = team_count
        self.reroll_count = reroll_count
        self.message = None

    @discord.ui.button(
        label="다시 섞기",
        style=discord.ButtonStyle.primary,
        emoji="🔄"
    )

    async def reroll_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        for item in self.children:
            item.disabled = True

        await interaction.response.edit_message(
            view=self
        )

        next_count = self.reroll_count + 1

        new_view = TeamResultView(
            self.mentions,
            self.team_count,
            next_count
        )

        new_message = await interaction.followup.send(
            content=(
                f"🔄 {interaction.user.mention}님이 "
                f"팀을 다시 섞었습니다!"
            ),
            embed=create_team_embed(
                self.mentions,
                self.team_count,
                next_count
            ),
            view=new_view,
            wait=True
        )

        new_view.message = new_message

    async def on_timeout(self):

        for item in self.children:
            item.disabled = True

        if self.message:

            try:
                await self.message.edit(view=self)

            except Exception:
                pass


# ==========================================
# 7. 팀 뽑기 명령어
# ==========================================

@bot.tree.command(
    name="팀뽑기",
    description="멘션한 사람들을 랜덤 팀으로 나눕니다."
)

@app_commands.describe(
    members="팀을 나눌 사람들을 멘션하세요",
    team_count="팀 개수 (2~10)"
)

async def team_draw(
    interaction: discord.Interaction,
    members: str,
    team_count: app_commands.Range[int, 2, 10] = 2
):

    raw_tokens = members.replace(">", "> ").split()

    mentions = []

    for token in raw_tokens:

        if token.startswith("<@") and token.endswith(">"):

            if not token.startswith("<@&") and token not in mentions:
                mentions.append(token)

    if len(mentions) < team_count:

        await interaction.response.send_message(
            f"❌ 최소 {team_count}명 이상의 유저를 멘션해야 합니다.",
            ephemeral=True
        )

        return

    view = TeamResultView(
        mentions,
        team_count
    )

    await interaction.response.send_message(
        embed=create_team_embed(
            mentions,
            team_count
        ),
        view=view
    )

    view.message = await interaction.original_response()


# ==========================================
# 8. 반복 멘션 중단 상태
# ==========================================

class SharedStop:

    def __init__(self):
        self.stopped = False


# ==========================================
# 9. 반복 멘션 중단 버튼
# ==========================================

class StopMentionView(discord.ui.View):

    def __init__(self, shared):

        super().__init__(timeout=None)

        self.shared = shared

    @discord.ui.button(
        label="중단하기",
        style=discord.ButtonStyle.danger,
        emoji="🛑"
    )

    async def stop_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        if self.shared.stopped:

            await interaction.response.send_message(
                "이미 중단되었습니다.",
                ephemeral=True
            )

            return

        self.shared.stopped = True

        button.disabled = True
        button.label = "중단됨"

        await interaction.response.edit_message(
            view=self
        )

        await interaction.followup.send(
            "🛑 반복 멘션이 중단되었습니다!",
            ephemeral=True
        )


# ==========================================
# 10. 반복 멘션 명령어
# ==========================================

@bot.tree.command(
    name="반복멘션",
    description="지정한 유저들을 반복해서 멘션합니다."
)

@app_commands.describe(
    times="반복 횟수 (1~250)",
    user1="멘션할 유저 1",
    user2="멘션할 유저 2",
    user3="멘션할 유저 3",
    user4="멘션할 유저 4",
    user5="멘션할 유저 5"
)

async def repeat_mention(
    interaction: discord.Interaction,
    times: app_commands.Range[int, 1, 250] = 30,
    user1: discord.Member = None,
    user2: Optional[discord.Member] = None,
    user3: Optional[discord.Member] = None,
    user4: Optional[discord.Member] = None,
    user5: Optional[discord.Member] = None
):

    targets = []

    for user in [
        user1,
        user2,
        user3,
        user4,
        user5
    ]:

        if user is not None and user not in targets:
            targets.append(user)

    if not targets:

        await interaction.response.send_message(
            "❌ 최소 한 명 이상의 유저를 지정해주세요.",
            ephemeral=True
        )

        return

    shared = SharedStop()

    mention_str = " ".join(
        member.mention
        for member in targets
    )

    start_view = StopMentionView(shared)

    await interaction.response.send_message(
        f"📢 **반복 멘션 시작!**\n"
        f"대상: {mention_str}\n"
        f"횟수: **{times}회**\n"
        f"간격: **1초**",
        view=start_view
    )

    for i in range(1, times + 1):

        if shared.stopped:

            await interaction.followup.send(
                f"🛑 **{i-1}회**에서 중단되었습니다."
            )

            return

        try:

            await interaction.followup.send(
                f"{mention_str} ({i}/{times})",
                view=StopMentionView(shared)
            )

        except discord.HTTPException:

            await asyncio.sleep(3)

            try:

                await interaction.followup.send(
                    f"{mention_str} ({i}/{times})",
                    view=StopMentionView(shared)
                )

            except discord.HTTPException:

                await interaction.followup.send(
                    f"❌ 오류로 인해 {i-1}회에서 중단되었습니다."
                )

                return

        await asyncio.sleep(1)

    await interaction.followup.send(
        f"✅ 반복 멘션 완료! 총 {times}회"
    )

# ==========================================
# 11. 통화방 설정 저장
# ==========================================

CONFIG_FILE = "voice_config.json"

voice_config = {
    "text_channel_id": None,
    "category_id": None,
    "panel_message_id": None,
    "rooms": {}
}


def save_voice_config():

    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(
            voice_config,
            f,
            ensure_ascii=False,
            indent=4
        )


def load_voice_config():

    global voice_config

    if os.path.exists(CONFIG_FILE):

        try:

            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)

            voice_config.update(saved)

        except Exception as e:

            print(f"설정 불러오기 오류: {e}")


# ==========================================
# 12. 통화방 생성 패널
# ==========================================

class VoicePanelView(discord.ui.View):

    def __init__(self):

        super().__init__(timeout=None)

    @discord.ui.button(
        label="통화방 만들기",
        style=discord.ButtonStyle.success,
        emoji="➕",
        custom_id="voice_panel_create"
    )

    async def create_room(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        category_id = voice_config.get("category_id")

        if not category_id:

            await interaction.response.send_message(
                "❌ 통화방 카테고리가 설정되지 않았습니다.",
                ephemeral=True
            )

            return

        category = interaction.guild.get_channel(category_id)

        if not isinstance(category, discord.CategoryChannel):

            await interaction.response.send_message(
                "❌ 설정된 카테고리를 찾을 수 없습니다.",
                ephemeral=True
            )

            return

        await interaction.response.send_modal(
            CreateRoomModal(category.id)
        )

    @discord.ui.button(
        label="통화방 목록",
        style=discord.ButtonStyle.primary,
        emoji="📋",
        custom_id="voice_panel_list"
    )

    async def show_rooms(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        category_id = voice_config.get("category_id")

        category = (
            interaction.guild.get_channel(category_id)
            if category_id else None
        )

        if not isinstance(category, discord.CategoryChannel):

            await interaction.response.send_message(
                "❌ 카테고리를 찾을 수 없습니다.",
                ephemeral=True
            )

            return

        rooms = [
            channel
            for channel in category.voice_channels
            if str(channel.id) in voice_config["rooms"]
        ]

        if not rooms:

            description = "현재 생성된 통화방이 없습니다."

        else:

            description = "\n".join(
                f"🔊 **{room.name}** "
                f"({len(room.members)}/{room.user_limit}명)"
                for room in rooms
            )

        embed = discord.Embed(
            title="🎧 현재 통화방 목록",
            description=description,
            color=discord.Color.blurple()
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )


# ==========================================
# 13. 통화방 생성 모달
# ==========================================

class CreateRoomModal(discord.ui.Modal):

    def __init__(self, category_id):

        super().__init__(
            title="통화방 만들기"
        )

        self.category_id = category_id

        self.room_name = discord.ui.TextInput(
            label="통화방 이름 (선택)",
            placeholder="비워두면 랜덤 이름으로 생성됩니다",
            max_length=90,
            required=False
        )

        self.max_users = discord.ui.TextInput(
            label="최대 인원수",
            placeholder="예: 8",
            max_length=2,
            required=True
        )

        self.add_item(self.room_name)
        self.add_item(self.max_users)

    async def on_submit(self, interaction):

        try:

            limit = int(str(self.max_users.value).strip())

            if limit < 1 or limit > 99:
                raise ValueError

        except ValueError:

            await interaction.response.send_message(
                "❌ 최대 인원은 1~99 사이 숫자로 입력해주세요.",
                ephemeral=True
            )

            return

        room_name = str(self.room_name.value or "").strip()

        if not room_name:
            room_name = random.choice([
                "감자들의 아지트", "구름 위 수다방", "와글와글 쉼터",
                "고양이 회의실", "초코우유 연구소", "우당탕탕 놀이터",
                "달빛 휴게소", "복작복작 라운지", "바나나 왕국",
                "잠자는 펭귄들", "오늘도 평화로운 방", "비밀 기지"
            ])

        view = InviteMembersView(
            category_id=self.category_id,
            owner_id=interaction.user.id,
            room_name=room_name,
            limit=limit
        )

        await interaction.response.send_message(
            f"🎧 **{room_name}**\n\n"
            f"최대 인원: **{limit}명**\n\n"
            "함께 입장할 사람을 선택하세요.\n"
            "최소 1명 이상 선택해야 통화방을 만들 수 있습니다.",
            view=view,
            ephemeral=True
        )


# ==========================================
# 14. 함께 입장할 유저 선택
# ==========================================

class InviteMembersView(discord.ui.View):

    def __init__(
        self,
        category_id,
        owner_id,
        room_name,
        limit
    ):

        super().__init__(timeout=180)

        self.category_id = category_id
        self.owner_id = owner_id
        self.room_name = room_name
        self.limit = limit

        self.selected_users = []

        self.user_select = discord.ui.UserSelect(
            placeholder="함께 입장할 유저 선택",
            min_values=0,
            max_values=min(limit, 25)
        )

        self.user_select.callback = self.select_users

        self.add_item(self.user_select)

    async def select_users(self, interaction):

        self.selected_users = list(
            self.user_select.values
        )

        await interaction.response.send_message(
            f"✅ {len(self.selected_users)}명을 선택했습니다.",
            ephemeral=True
        )

    @discord.ui.button(
        label="통화방 생성하기",
        style=discord.ButtonStyle.success,
        emoji="🎧"
    )

    async def create_button(
        self,
        interaction,
        button
    ):

        if interaction.user.id != self.owner_id:

            await interaction.response.send_message(
                "❌ 이 설정을 시작한 사람만 생성할 수 있습니다.",
                ephemeral=True
            )

            return

        if not self.selected_users:

            await interaction.response.send_message(
                "❌ 함께 입장할 사람을 최소 1명 이상 선택해야 통화방을 만들 수 있습니다.",
                ephemeral=True
            )

            return

        if len(self.selected_users) > self.limit:

            await interaction.response.send_message(
                "❌ 선택한 인원이 최대 인원을 초과했습니다.",
                ephemeral=True
            )

            return

        await interaction.response.defer(
            ephemeral=True
        )

        guild = interaction.guild

        category = guild.get_channel(
            self.category_id
        )

        if not isinstance(category, discord.CategoryChannel):

            await interaction.followup.send(
                "❌ 카테고리를 찾을 수 없습니다.",
                ephemeral=True
            )

            return

        # 선택된 유저 중 현재 음성 통화방에 접속한 유저만 추가 가능
        active_members = []
        inactive_members = []

        for user in self.selected_users:
            member = guild.get_member(user.id)

            if member and member.voice and member.voice.channel:
                active_members.append(member)
            else:
                inactive_members.append(member or user)

        # 유저를 선택했지만 모두 음성 통화방에 접속하지 않았다면 생성 취소
        if self.selected_users and not active_members:
            names = ", ".join(member.mention for member in inactive_members)
            await interaction.followup.send(
                "❌ 현재 활동 중인 통화방에 없으므로 추가할 수 없습니다.\n"
                f"선택한 유저: {names}\n"
                "통화방에 접속한 유저를 선택한 뒤 다시 시도해주세요.",
                ephemeral=True
            )
            return

        # 같은 생성자의 기존 통화방 정리

        old_room_ids = [
            int(room_id)
            for room_id, owner_id in voice_config["rooms"].items()
            if int(owner_id) == self.owner_id
        ]

        for room_id in old_room_ids:

            old_room = guild.get_channel(room_id)

            if old_room:

                try:

                    await old_room.delete(
                        reason="새 통화방 생성"
                    )

                except discord.HTTPException:
                    pass

            voice_config["rooms"].pop(
                str(room_id),
                None
            )

        save_voice_config()

        # 새 통화방 생성

        try:

            room = await guild.create_voice_channel(
                name=self.room_name,
                category=category,
                user_limit=self.limit,
                overwrites={
                    guild.default_role:
                        discord.PermissionOverwrite(
                            view_channel=True,
                            connect=True
                        )
                },
                reason=f"통화방 생성자: {self.owner_id}"
            )

        except discord.Forbidden:

            await interaction.followup.send(
                "❌ 봇에게 채널 관리 권한이 없습니다.",
                ephemeral=True
            )

            return

        except discord.HTTPException:

            await interaction.followup.send(
                "❌ 음성 채널 생성에 실패했습니다.",
                ephemeral=True
            )

            return

        voice_config["rooms"][str(room.id)] = {
            "owner_id": self.owner_id,
            "guild_id": guild.id
        }

        save_voice_config()

        # 선택된 유저 자동 이동

        moved = []
        not_connected = [member.mention for member in inactive_members]

        for member in active_members:

            try:

                await member.move_to(
                    room,
                    reason="새 통화방 초대"
                )

                moved.append(member.mention)

            except discord.HTTPException:

                not_connected.append(member.mention)

        embed = discord.Embed(
            title="🎉 통화방 생성 완료!",
            description=(
                f"**방 이름:** {room.name}\n"
                f"**최대 인원:** {self.limit}명\n"
                f"**채널:** {room.mention}\n\n"
                f"**자동 이동 완료:**\n"
                f"{', '.join(moved) if moved else '없음'}\n\n"
                f"**현재 통화방에 접속하지 않아 추가하지 못한 유저:**\n"
                f"{', '.join(not_connected) if not_connected else '없음'}\n\n"
                "다른 사람도 빈자리가 있으면 자유롭게 입장할 수 있습니다."
            ),
            color=discord.Color.green()
        )

        await interaction.followup.send(
            embed=embed,
            ephemeral=True
        )

        for item in self.children:
            item.disabled = True

        try:

            await interaction.message.edit(
                view=self
            )

        except Exception:
            pass

# ==========================================
# 15. 통화방 자동 삭제
# ==========================================

@bot.event
async def on_voice_state_update(
    member,
    before,
    after
):

    if before.channel is None:
        return

    channel = before.channel

    room_data = voice_config["rooms"].get(
        str(channel.id)
    )

    if room_data is None:
        return

    # 방에 사람이 남아 있으면 삭제하지 않음
    if len(channel.members) > 0:
        return

    try:

        await channel.delete(
            reason="마지막 사용자 퇴장"
        )

        voice_config["rooms"].pop(
            str(channel.id),
            None
        )

        save_voice_config()

        print(f"통화방 자동 삭제: {channel.name}")

    except discord.HTTPException as e:

        print(f"통화방 삭제 오류: {e}")


# ==========================================
# 16. 통화방 이동 세팅 명령어
# ==========================================

@bot.tree.command(
    name="통화방이동세팅",
    description="통화방 생성 패널을 설정합니다."
)

@app_commands.describe(
    text_channel="패널을 게시할 텍스트 채널",
    category="통화방이 생성될 카테고리"
)

async def voice_setup(
    interaction: discord.Interaction,
    text_channel: discord.TextChannel,
    category: discord.CategoryChannel
):

    if not interaction.user.guild_permissions.manage_channels:

        await interaction.response.send_message(
            "❌ 채널 관리 권한이 필요합니다.",
            ephemeral=True
        )

        return

    voice_config["text_channel_id"] = text_channel.id
    voice_config["category_id"] = category.id

    embed = discord.Embed(
        title="🎧 자유 통화방 생성 시스템",
        description=(
            "원하는 통화방을 자유롭게 만들어 보세요!\n\n"

            "➕ **통화방 만들기**\n"
            "버튼을 눌러 통화방 이름과 최대 인원을 설정하세요.\n\n"

            "👥 **여러 명 동시 초대**\n"
            "함께 입장할 사람을 여러 명 선택할 수 있습니다.\n\n"

            "🔓 **자유 입장**\n"
            "초대받지 않은 사람도 빈자리가 있으면 입장할 수 있습니다.\n\n"

            "📏 **최대 인원 직접 설정**\n"
            "원하는 최대 인원을 입력할 수 있습니다.\n\n"

            "🧹 **자동 삭제**\n"
            "마지막 사람이 나가면 통화방이 자동으로 삭제됩니다.\n\n"

            "📌 **이용 안내**\n"
            "방 생성자는 반드시 입장할 필요가 없습니다.\n"
            "다른 사람을 선택해 함께 입장시킬 수도 있습니다."
        ),
        color=discord.Color.blurple()
    )

    embed.set_footer(
        text="누구나 사용할 수 있는 통화방 생성 시스템"
    )

    try:

        message = await text_channel.send(
            embed=embed,
            view=VoicePanelView()
        )

    except discord.Forbidden:

        await interaction.response.send_message(
            "❌ 해당 채널에 메시지를 보낼 권한이 없습니다.",
            ephemeral=True
        )

        return

    voice_config["panel_message_id"] = message.id

    save_voice_config()

    await interaction.response.send_message(
        f"✅ 통화방 시스템 설정 완료!\n\n"
        f"📌 패널 채널: {text_channel.mention}\n"
        f"📂 생성 카테고리: **{category.name}**",
        ephemeral=True
    )


# ==========================================
# 17. 봇 시작 및 버튼 복구
# ==========================================

@bot.event
async def on_ready():
    print(f"로그인 완료: {bot.user}")
    print(f"현재 접속 서버 수: {len(bot.guilds)}")

    if not getattr(bot, "panel_registered", False):
        bot.add_view(VoicePanelView())
        bot.panel_registered = True

    # 서버별 명령어 동기화
    for guild in bot.guilds:
        try:
            print(f"[{guild.name}] 명령어 동기화 시작")

            bot.tree.copy_global_to(guild=guild)
            synced = await bot.tree.sync(guild=guild)

            print(
                f"[{guild.name}] "
                f"{len(synced)}개 명령어 동기화 완료!"
            )
            print(
                f"[{guild.name}] 등록된 명령어: "
                f"{[command.name for command in synced]}"
            )

        except Exception as e:
            print(f"[{guild.name}] 명령어 동기화 실패: {e}")

    # 존재하지 않는 통화방 설정 정리
    for room_id in list(voice_config["rooms"].keys()):
        room_exists = any(
            guild.get_channel(int(room_id))
            for guild in bot.guilds
        )

        if not room_exists:
            voice_config["rooms"].pop(room_id, None)

    save_voice_config()


# ==========================================
# 18. 봇 실행
# ==========================================

load_voice_config()

keep_alive()

TOKEN = os.environ.get("DISCORD_TOKEN")

if not TOKEN:

    raise RuntimeError(
        "DISCORD_TOKEN 환경변수가 설정되지 않았습니다!"
    )

bot.run(TOKEN)
