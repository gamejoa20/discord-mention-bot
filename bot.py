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

    # 서버별로 명령어를 따로 동기화하고, 한 서버의 오류가
    # 다른 서버의 동기화를 막지 않도록 처리합니다.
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
            print(f"[{guild.name}] 동기화 실패: {type(e).__name__}: {e}")

    # 존재하지 않는 통화방 설정 정리
    try:
        for room_id in list(voice_config["rooms"].keys()):
            room_exists = any(
                guild.get_channel(int(room_id))
                for guild in bot.guilds
            )

            if not room_exists:
                voice_config["rooms"].pop(room_id, None)

        save_voice_config()

    except Exception as e:
        print(f"통화방 설정 정리 오류: {type(e).__name__}: {e}")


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
