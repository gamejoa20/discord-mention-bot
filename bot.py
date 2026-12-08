import discord
from discord import app_commands
from discord.ext import commands
import os
import asyncio
from flask import Flask
from threading import Thread
import requests
import time

import random
from datetime import timedelta

# 1. Render 무료 서버 유지용 + 자체 생존 신호(Self-Ping) 코드
app = Flask('')

@app.route('/')
def home():
    return "Bot is running at optimized speed!"

def run():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

# 봇이 자기 자신의 Render 주소로 5분마다 접속해 잠드는 것을 물리적으로 차단
def self_ping():
    # Render가 켜지고 30초 뒤 첫 신호 발송
    time.sleep(30)
    while True:
        try:
            # 본인의 Render 웹사이트 주소 (예: https://onrender.com)
            # 환경변수로 자동 주입되는 호스트 이름을 쓰거나, 안 되면 주소를 직접 적으셔도 됩니다.
            render_url = f"http://localhost:{os.environ.get('PORT', 8080)}/"
            requests.get(render_url)
            print("🔄 [자체 생존 신호] 봇이 잠들지 않도록 깨웠습니다.")
        except Exception as e:
            print(f"자체 신호 발송 실패 (정상 구동 중에는 무시 가능): {e}")
        
        # 5분(300초)마다 반복
        time.sleep(300)

def keep_alive():
    # 웹 서버 구동
    t1 = Thread(target=run, daemon=True)
    t1.start()
    
    # 자체 생존 스레드 구동
    t2 = Thread(target=self_ping, daemon=True)
    t2.start()

# 2. 디스코드 봇 설정
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self.is_mentioning = False 

    async def setup_hook(self):
        await self.tree.sync()
        print("슬래시 명령어 동기화 완료!")

bot = MyBot()

@bot.event
async def on_ready():
    print(f"📢 [{bot.user}] 봇이 성공적으로 온라인 상태가 되었습니다!")

def make_single_mention(users, count):
    mention_line = " ".join([u.mention for u in users if u is not None])
    return f"{mention_line} ({count}회째)"

# [기능 1] 채널 최적화 고속 무한 맨션 (최대 5명)
@bot.tree.command(name="맨션", description="선택한 유저들을 일반 글자 크기로 안정적인 최대 속도로 무한 호출합니다. (최대 5명)")
@app_commands.describe(
    유저1="첫 번째 유저를 선택하세요 (필수)",
    유저2="두 번째 유저를 선택하세요 (선택)",
    유저3="세 번째 유저를 선택하세요 (선택)",
    유저4="네 번째 유저를 선택하세요 (선택)",
    유저5="다섯 번째 유저를 선택하세요 (선택)"
)
async def mention(
    interaction: discord.Interaction, 
    유저1: discord.Member, 
    유저2: discord.Member = None, 
    유저3: discord.Member = None, 
    유저4: discord.Member = None, 
    유저5: discord.Member = None
):
    if bot.is_mentioning:
        await interaction.response.send_message("❌ 이미 멘션 명령어가 작동 중입니다. `/중지` 후 다시 시도하세요.", ephemeral=True)
        return

    user_list = [u for u in [유저1, 유저2, 유저3, 유저4, 유저5] if u is not None]

    try:
        bot.is_mentioning = True
        # [추가] 명령어 쓸 때 한 번만 누가 썼는지 표시
        await interaction.response.send_message(
            f"🚀 {interaction.user.display_name} 님이 무한 호출을 시작했습니다! (멈추려면 `/중지`)"
        )
        
        count = 1
        while bot.is_mentioning:
            single_text = make_single_mention(user_list, count)
            await interaction.channel.send(single_text)
            count += 1
            
            if count % 8 == 0:
                await asyncio.sleep(3.5)
            else:
                await asyncio.sleep(0.7)
                
            if not bot.is_mentioning:
                break
            
    except Exception as e:
        print(f"명령어 실행 오류: {e}")
    finally:
        bot.is_mentioning = False

# [기능 2] 개인 메시지(DM) 고속 무한 멘션 (최대 5명)
@bot.tree.command(name="갠디맨션", description="선택한 유저들의 DM으로 무한 메시지를 보냅니다. (최대 5명)")
@app_commands.describe(
    유저1="첫 번째 유저를 선택하세요 (필수)",
    유저2="두 번째 유저를 선택하세요 (선택)",
    유저3="세 번째 유저를 선택하세요 (선택)",
    유저4="네 번째 유저를 선택하세요 (선택)",
    유저5="다섯 번째 유저를 선택하세요 (선택)"
)
async def dm_mention(
    interaction: discord.Interaction, 
    유저1: discord.Member, 
    유저2: discord.Member = None, 
    유저3: discord.Member = None, 
    유저4: discord.Member = None, 
    유저5: discord.Member = None
):
    if bot.is_mentioning:
        await interaction.response.send_message("❌ 이미 멘션 명령어가 작동 중입니다. `/중지` 후 다시 시도하세요.", ephemeral=True)
        return

    user_list = [u for u in [유저1, 유저2, 유저3, 유저4, 유저5] if u is not None]
    await interaction.response.send_message("📬 DM 무한 전송을 시작합니다! (멈추려면 `/중지`)", ephemeral=True)

    try:
        bot.is_mentioning = True
        count = 1

        # [추가] 명령어 쓸 때 한 번만 누가 썼는지 DM으로 표시
        for target_user in user_list:
            try:
                await target_user.send(f"👤 {interaction.user.display_name} 님이 호출을 시작했습니다.")
            except discord.Forbidden:
                pass
        
        while bot.is_mentioning:
            for target_user in user_list:
                if not bot.is_mentioning:
                    break
                try:
                    await target_user.send(f"{target_user.mention} 호출되었습니다! ({count}회째)")
                except discord.Forbidden:
                    print(f"오류: {target_user.name} 님이 DM을 차단했습니다.")
                await asyncio.sleep(0.3)
            
            count += 1
            
            if count % 5 == 0:
                await asyncio.sleep(4.0)
            else:
                await asyncio.sleep(0.8)
                
            if not bot.is_mentioning:
                break
            
    except Exception as e:
        print(f"명령어 실행 오류: {e}")
    finally:
        bot.is_mentioning = False

# [기능 3] 무한 멘션 중지 명령어
@bot.tree.command(name="중지", description="현재 진행 중인 모든 멘션을 즉시 중단합니다.")
async def stop_mention(interaction: discord.Interaction):
    if not bot.is_mentioning:
        await interaction.response.send_message("❌ 현재 실행 중인 멘션 명령어가 없습니다.", ephemeral=True)
        return

    bot.is_mentioning = False
    # [추가] 누가 중지했는지 표시
    await interaction.response.send_message(
        f"🛑 {interaction.user.display_name} 님이 멘션 호출을 중지했습니다!"
    )

# 웹 서버 및 자체 생존 루프 가동 후 봇 실행
keep_alive()
token = os.environ.get("DISCORD_TOKEN")
if token:
    bot.run(token)
else:
    print("에러: DISCORD_TOKEN 환경 변수를 찾을 수 없습니다.")

# ==========================================
# 기능 4: 타임아웃 투표 시스템
# ==========================================

TIMEOUT_CHOICES = [
    ("타임아웃 안 걸기", None),
    ("1분", 60),
    ("3분", 180),
    ("5분", 300),
    ("10분", 600),
    ("30분", 1800),
    ("1시간", 3600),
    ("24시간", 86400)
]


class TimeoutVoteButton(discord.ui.Button):
    def __init__(self, view, label, seconds, row):
        super().__init__(
            label=label,
            style=discord.ButtonStyle.primary,
            row=row
        )
        self.vote_view = view
        self.seconds = seconds

    async def callback(self, interaction: discord.Interaction):
        view = self.vote_view

        if view.closed:
            await interaction.response.send_message(
                "❌ 이미 투표가 종료되었습니다.",
                ephemeral=True
            )
            return

        if interaction.user.id in view.votes:
            await interaction.response.send_message(
                "❌ 이미 투표하셨습니다. 한 사람당 한 표만 가능합니다.",
                ephemeral=True
            )
            return

        view.votes[interaction.user.id] = self.seconds

        await interaction.response.edit_message(
            embed=view.create_embed(),
            view=view
        )


class TimeoutVoteView(discord.ui.View):
    def __init__(self, target, creator):
        super().__init__(timeout=None)

        self.target = target
        self.creator = creator
        self.votes = {}
        self.closed = False
        self.message = None

        for index, (label, seconds) in enumerate(TIMEOUT_CHOICES):
            self.add_item(
                TimeoutVoteButton(
                    self,
                    label,
                    seconds,
                    index // 5
                )
            )

    def create_embed(self):
        embed = discord.Embed(
            title="⏳ 타임아웃 투표",
            description=(
                f"**대상:** {self.target.mention}\n"
                "원하는 시간을 선택하세요!\n\n"
                "⏰ 투표는 1분 30초 후 자동 종료됩니다."
            ),
            color=discord.Color.blue()
        )

        for label, seconds in TIMEOUT_CHOICES:
            count = sum(
                1 for vote in self.votes.values()
                if vote == seconds
            )

            embed.add_field(
                name=label,
                value=f"**{count}표**",
                inline=True
            )

        embed.set_footer(
            text=f"총 투표수: {len(self.votes)}명 | 1인 1표"
        )

        return embed

    async def start_timer(self):
        await asyncio.sleep(90)
        await self.finish_vote()

    async def finish_vote(self):
        if self.closed:
            return

        self.closed = True

        for item in self.children:
            item.disabled = True

        result_text = ""

        if not self.votes:
            result_text = "투표 참여자가 없어 타임아웃을 적용하지 않았습니다."

        else:
            counts = {}

            for seconds in self.votes.values():
                counts[seconds] = counts.get(seconds, 0) + 1

            max_votes = max(counts.values())

            winners = [
                seconds
                for seconds, count in counts.items()
                if count == max_votes
            ]

            # 동률이면 무작위 선택
            selected = random.choice(winners)

            if selected is None:
                result_text = (
                    "🟢 **최종 결과: 타임아웃 안 걸기**\n"
                    "타임아웃을 적용하지 않았습니다."
                )

            else:
                try:
                    if not self.target.guild.me.guild_permissions.moderate_members:
                        raise discord.Forbidden(
                            response=None,
                            message="봇에 타임아웃 권한이 없습니다."
                        )

                    await self.target.timeout(
                        timedelta(seconds=selected),
                        reason="타임아웃 투표 결과"
                    )

                    duration = next(
                        label for label, seconds in TIMEOUT_CHOICES
                        if seconds == selected
                    )

                    result_text = (
                        f"🔴 **최종 결과: {duration}**\n"
                        f"{self.target.mention} 님에게 "
                        f"타임아웃을 적용했습니다."
                    )

                except discord.Forbidden:
                    result_text = (
                        "❌ 타임아웃 적용 실패!\n"
                        "봇 권한 또는 역할 순서를 확인하세요."
                    )

                except discord.HTTPException as e:
                    result_text = f"❌ Discord 오류로 적용 실패: {e}"

        embed = self.create_embed()
        embed.title = "🏁 타임아웃 투표 종료"
        embed.description = (
            f"**대상:** {self.target.mention}\n\n"
            f"{result_text}"
        )
        embed.color = discord.Color.green()

        if len(self.votes) > 0:
            embed.add_field(
                name="투표 결과",
                value=f"총 {len(self.votes)}표",
                inline=False
            )

        if self.message:
            try:
                await self.message.edit(
                    embed=embed,
                    view=self
                )
            except discord.HTTPException:
                pass


class TimeoutModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="타임아웃 대상 입력")

        self.nickname = discord.ui.TextInput(
            label="타임아웃할 유저의 서버 닉네임",
            placeholder="정확한 닉네임을 입력하세요.",
            required=True,
            max_length=100
        )

        self.add_item(self.nickname)

    async def on_submit(self, interaction: discord.Interaction):

        guild = interaction.guild

        if guild is None:
            await interaction.response.send_message(
                "서버에서만 사용할 수 있습니다.",
                ephemeral=True
            )
            return

        if not interaction.user.guild_permissions.moderate_members:
            await interaction.response.send_message(
                "❌ 타임아웃 관리 권한이 필요합니다.",
                ephemeral=True
            )
            return

        if not guild.me.guild_permissions.moderate_members:
            await interaction.response.send_message(
                "❌ 봇에 멤버 타임아웃 권한을 부여하세요.",
                ephemeral=True
            )
            return

        nickname = str(self.nickname.value).strip().casefold()

        try:
            members = [
                member async for member in guild.fetch_members(limit=None)
            ]

            matches = [
                member for member in members
                if nickname in (
                    member.display_name.casefold(),
                    member.name.casefold()
                )
                and not member.bot
            ]

        except discord.HTTPException:
            await interaction.response.send_message(
                "❌ 서버 멤버 목록을 불러오지 못했습니다.",
                ephemeral=True
            )
            return

        if len(matches) == 0:
            await interaction.response.send_message(
                "❌ 해당 닉네임의 유저를 찾을 수 없습니다.",
                ephemeral=True
            )
            return

        if len(matches) > 1:
            await interaction.response.send_message(
                "❌ 같은 닉네임의 유저가 여러 명입니다. "
                "고유한 서버 닉네임을 사용하세요.",
                ephemeral=True
            )
            return

        target = matches[0]

        if target.id == guild.owner_id:
            await interaction.response.send_message(
                "❌ 서버 소유자는 타임아웃할 수 없습니다.",
                ephemeral=True
            )
            return

        if target.top_role >= guild.me.top_role:
            await interaction.response.send_message(
                "❌ 봇보다 높거나 같은 역할의 유저는 타임아웃할 수 없습니다.",
                ephemeral=True
            )
            return

        if (
            interaction.user.id != guild.owner_id
            and target.top_role >= interaction.user.top_role
        ):
            await interaction.response.send_message(
                "❌ 자신보다 높거나 같은 역할의 유저는 투표 대상으로 지정할 수 없습니다.",
                ephemeral=True
            )
            return

        view = TimeoutVoteView(target, interaction.user)

        await interaction.response.send_message(
            embed=view.create_embed(),
            view=view
        )

        view.message = await interaction.original_response()

        asyncio.create_task(view.start_timer())


@bot.tree.command(
    name="타임아웃",
    description="닉네임을 입력하고 타임아웃 시간을 투표합니다."
)
async def timeout_command(interaction: discord.Interaction):

    if interaction.guild is None:
        await interaction.response.send_message(
            "❌ 서버에서만 사용할 수 있습니다.",
            ephemeral=True
        )
        return

    if not interaction.user.guild_permissions.moderate_members:
        await interaction.response.send_message(
            "❌ 멤버 타임아웃 관리 권한이 필요합니다.",
            ephemeral=True
        )
        return

    await interaction.response.send_modal(TimeoutModal())
