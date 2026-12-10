import os
import discord
from discord import app_commands
from discord.ext import commands
import asyncio
from datetime import timedelta
from flask import Flask
from threading import Thread

# --- Render 포트 바인딩 및 24시간 유지용 미니 웹 서버 ---
app = Flask('')

@app.route('/')
def home():
    return "봇이 정상적으로 작동 중입니다!"

def run_web():
    # Render가 자동으로 할당하는 PORT 번호를 사용
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.start()
# --------------------------------------------------------

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f'로그인 완료: {bot.user}')
    try:
        synced = await bot.tree.sync()
        print(f'{len(synced)}개의 슬래시 커맨드 동기화 완료')
    except Exception as e:
        print(e)

@bot.tree.command(name="타임아웃투표", description="특정 유저의 타임아웃 투표를 시작합니다.")
@app_commands.describe(target="타임아웃할 유저를 멘션하세요", reason="투표 사유")
async def timeout_vote(interaction: discord.Interaction, target: discord.Member, reason: str = "사유 없음"):
    if target.bot or target.guild_permissions.administrator:
        await interaction.response.send_message("봇이나 관리자는 타임아웃할 수 없습니다.", ephemeral=True)
        return

    embed = discord.Embed(
        title="🚨 타임아웃 투표 시작",
        description=f"**대상:** {target.mention}\n**사유:** {reason}\n\n30초 안에 ⭕ 반응이 **3개 이상** 모이면 1분간 타임아웃됩니다.",
        color=discord.Color.red()
    )
    await interaction.response.send_message(content=f"{target.mention}님에 대한 투표가 시작되었습니다!", embed=embed)
    
    vote_msg = await interaction.original_response()
    await vote_msg.add_reaction("⭕")
    await vote_msg.add_reaction("❌")

    await asyncio.sleep(30)

    updated_msg = await interaction.channel.fetch_message(vote_msg.id)
    yes_votes = 0

    for reaction in updated_msg.reactions:
        if str(reaction.emoji) == "⭕":
            yes_votes = reaction.count - 1
            break

    if yes_votes >= 3:
        try:
            await target.timeout(timedelta(minutes=1), reason=f"투표 가결: {reason}")
            await interaction.followup.send(f"🔨 찬성 {yes_votes}표로 {target.mention}님이 1분간 타임아웃되었습니다.")
        except discord.Forbidden:
            await interaction.followup.send("❌ 권한이 부족하여 타임아웃할 수 없습니다.")
    else:
        await interaction.followup.send(f"투표가 부결되었습니다. (찬성: {yes_votes}표)")

# 웹 서버 먼저 가동 후 디스코드 봇 실행
keep_alive()
TOKEN = os.environ.get("DISCORD_TOKEN")
bot.run(TOKEN)
