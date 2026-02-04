import asyncio
import base64
import json
import logging
from pathlib import Path

from flexus_client_kit import ckit_bot_install
from flexus_client_kit import ckit_client
from flexus_client_kit import ckit_cloudtool
from session_recap import session_recap_prompts

logger = logging.getLogger("session_recap_install")

BOT_DESCRIPTION = """
## Session Recap - F*ckUp Night Automation

Automates the process of turning F*ckUp Night session recordings into engaging Discord takeaway posts.

**Key Features:**
- **Automatic monitoring**: Watches Slack #community-solo for recording links
- **Smart transcription**: Uses OpenAI Whisper to transcribe recordings (up to 1.5 hours)
- **AI analysis**: Extracts key lessons, mistakes, and what worked
- **Discord-ready recaps**: Generates posts under 4000 characters with 6-7 takeaways
- **Approval workflow**: Sends drafts to Slack for review before posting
- **Feedback loop**: Regenerates based on reviewer feedback

**Workflow:**
1. User posts recording link in Slack #community-solo
2. Bot transcribes and analyzes recording
3. Bot generates recap draft and sends for approval
4. Reviewer approves (✅) or rejects (❌)
5. If approved, bot posts to Discord 🤘anonymous-series-lessons
6. If rejected, bot asks for feedback and regenerates

**Perfect for:**
- Community managers running recurring sessions
- Teams documenting lessons learned
- Automating post-event content creation
"""

SESSION_RECAP_SETUP_SCHEMA = [
    {
        "bs_name": "OPENAI_API_KEY",
        "bs_type": "string_long",
        "bs_default": "",
        "bs_group": "APIs",
        "bs_order": 1,
        "bs_importance": 0,
        "bs_description": "OpenAI API key for Whisper transcription and GPT-4 recap generation (starts with sk-)",
    },
    {
        "bs_name": "SLACK_BOT_TOKEN",
        "bs_type": "string_long",
        "bs_default": "",
        "bs_group": "Slack",
        "bs_order": 1,
        "bs_importance": 0,
        "bs_description": "Bot User OAuth Token from Slack app settings (starts with xoxb-)",
    },
    {
        "bs_name": "SLACK_APP_TOKEN",
        "bs_type": "string_long",
        "bs_default": "",
        "bs_group": "Slack",
        "bs_order": 2,
        "bs_importance": 0,
        "bs_description": "App-Level Token for Socket Mode from Slack app settings (starts with xapp-)",
    },
    {
        "bs_name": "slack_monitor_channel",
        "bs_type": "string_short",
        "bs_default": "community-solo",
        "bs_group": "Slack",
        "bs_order": 3,
        "bs_importance": 1,
        "bs_description": "Slack channel to monitor for recording links (without #)",
    },
    {
        "bs_name": "katia_slack_id",
        "bs_type": "string_short",
        "bs_default": "",
        "bs_group": "Slack",
        "bs_order": 4,
        "bs_importance": 1,
        "bs_description": "Slack member ID for Katia Bystrakova (e.g., U01234567)",
    },
    {
        "bs_name": "DISCORD_BOT_TOKEN",
        "bs_type": "string_long",
        "bs_default": "",
        "bs_group": "Discord",
        "bs_order": 1,
        "bs_importance": 0,
        "bs_description": "Discord bot token from Discord developer portal",
    },
    {
        "bs_name": "discord_channel_id",
        "bs_type": "string_short",
        "bs_default": "",
        "bs_group": "Discord",
        "bs_order": 2,
        "bs_importance": 1,
        "bs_description": "Discord channel ID for posting approved recaps (🤘anonymous-series-lessons)",
    },
]


async def install(
    client: ckit_client.FlexusClient,
    ws_id: str,
    bot_name: str,
    bot_version: str,
    tools: list[ckit_cloudtool.CloudTool],
):
    bot_internal_tools = json.dumps([t.openai_style_tool() for t in tools])

    pic_big_path = Path(__file__).with_name("session_recap-1024x1536.webp")
    pic_small_path = Path(__file__).with_name("session_recap-256x256.webp")

    if not pic_big_path.exists() or not pic_small_path.exists():
        logger.warning("Bot images not found, using placeholder")
        pic_big = ""
        pic_small = ""
    else:
        pic_big = base64.b64encode(open(pic_big_path, "rb").read()).decode("ascii")
        pic_small = base64.b64encode(open(pic_small_path, "rb").read()).decode("ascii")

    await ckit_bot_install.marketplace_upsert_dev_bot(
        client,
        ws_id=ws_id,
        marketable_name=bot_name,
        marketable_version=bot_version,
        marketable_accent_color="#7289DA",
        marketable_title1="Session Recap",
        marketable_title2="Automate F*ckUp Night recordings into Discord takeaway posts",
        marketable_author="Flexus",
        marketable_occupation="Community Content Automation",
        marketable_description=BOT_DESCRIPTION,
        marketable_typical_group="Community / Automation",
        marketable_github_repo="",
        marketable_run_this="python -m session_recap.session_recap_bot",
        marketable_setup_default=SESSION_RECAP_SETUP_SCHEMA,
        marketable_featured_actions=[
            {
                "feat_question": "Check status of pending recordings",
                "feat_expert": "default",
                "feat_depends_on_setup": [],
            },
            {
                "feat_question": "Show me the current queue",
                "feat_expert": "default",
                "feat_depends_on_setup": [],
            },
        ],
        marketable_intro_message="Hi! I'm Session Recap. I monitor Slack for F*ckUp Night recordings, transcribe them, and create Discord takeaway posts. Just post a recording link in the monitored channel and I'll handle the rest!",
        marketable_preferred_model_default="grok-4-1-fast-reasoning",
        marketable_daily_budget_default=200_000,
        marketable_default_inbox_default=10_000,
        marketable_experts=[
            ("default", ckit_bot_install.FMarketplaceExpertInput(
                fexp_system_prompt=session_recap_prompts.main_prompt,
                fexp_python_kernel="",
                fexp_block_tools="*setup*",
                fexp_allow_tools="",
                fexp_app_capture_tools=bot_internal_tools,
                fexp_description="Main expert that monitors Slack, manages processing queue, handles approval workflow, and posts to Discord.",
            )),
        ],
        marketable_tags=["Community", "Automation", "Discord", "Slack"],
        marketable_picture_big_b64=pic_big,
        marketable_picture_small_b64=pic_small,
        marketable_schedule=[],
    )


if __name__ == "__main__":
    from session_recap import session_recap_bot
    args = ckit_bot_install.bot_install_argparse()
    client = ckit_client.FlexusClient("session_recap_install")
    asyncio.run(install(
        client,
        ws_id=args.ws,
        bot_name=session_recap_bot.BOT_NAME,
        bot_version=session_recap_bot.BOT_VERSION,
        tools=session_recap_bot.TOOLS,
    ))
