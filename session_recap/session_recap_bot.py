import asyncio
import base64
import json
import logging
import re
import time
from typing import Any, Dict, Optional

import httpx
from openai import AsyncOpenAI

from flexus_client_kit import ckit_ask_model
from flexus_client_kit import ckit_bot_exec
from flexus_client_kit import ckit_client
from flexus_client_kit import ckit_cloudtool
from flexus_client_kit import ckit_shutdown
from flexus_client_kit.integrations import fi_discord2
from flexus_client_kit.integrations import fi_pdoc
from flexus_client_kit.integrations import fi_slack
from session_recap import session_recap_install

logger = logging.getLogger("bot_session_recap")

BOT_NAME = "session_recap"
BOT_VERSION = "0.1.0"

TRANSCRIBE_AUDIO_TOOL = ckit_cloudtool.CloudTool(
    strict=True,
    name="transcribe_audio",
    description="Transcribe audio file using OpenAI Whisper API. Returns transcript text.",
    parameters={
        "type": "object",
        "properties": {
            "file_url": {"type": "string", "description": "URL of audio file to transcribe"},
            "file_name": {"type": "string", "description": "Filename for the audio file"},
        },
        "required": ["file_url", "file_name"],
        "additionalProperties": False,
    },
)

GENERATE_RECAP_TOOL = ckit_cloudtool.CloudTool(
    strict=True,
    name="generate_recap",
    description="Generate Discord recap from transcript. Returns formatted recap text under 4000 characters.",
    parameters={
        "type": "object",
        "properties": {
            "transcript": {"type": "string", "description": "Full transcript text from Whisper"},
        },
        "required": ["transcript"],
        "additionalProperties": False,
    },
)

TOOLS = [
    TRANSCRIBE_AUDIO_TOOL,
    GENERATE_RECAP_TOOL,
    fi_slack.SLACK_TOOL,
    fi_discord2.DISCORD_TOOL,
    fi_pdoc.POLICY_DOCUMENT_TOOL,
]


async def session_recap_main_loop(fclient: ckit_client.FlexusClient, rcx: ckit_bot_exec.RobotContext) -> None:
    setup = ckit_bot_exec.official_setup_mixing_procedure(
        session_recap_install.SESSION_RECAP_SETUP_SCHEMA,
        rcx.persona.persona_setup,
    )

    openai_client = AsyncOpenAI(api_key=setup.get("OPENAI_API_KEY", ""))

    slack = None
    if setup.get("SLACK_BOT_TOKEN"):
        slack = fi_slack.IntegrationSlack(
            fclient=fclient,
            rcx=rcx,
            SLACK_BOT_TOKEN=setup["SLACK_BOT_TOKEN"],
            SLACK_APP_TOKEN=setup["SLACK_APP_TOKEN"],
            should_join=setup.get("slack_monitor_channel", "community-solo"),
        )

    discord = None
    if setup.get("DISCORD_BOT_TOKEN"):
        discord = fi_discord2.IntegrationDiscord(
            fclient=fclient,
            rcx=rcx,
            DISCORD_BOT_TOKEN=setup["DISCORD_BOT_TOKEN"],
            watch_channels="",
        )

    pdoc_integration = fi_pdoc.IntegrationPdoc(rcx, rcx.persona.ws_root_group_id)

    recording_extensions = {".mp3", ".mp4", ".wav", ".m4a"}

    @rcx.on_updated_message
    async def updated_message_in_db(msg: ckit_ask_model.FThreadMessageOutput):
        if slack:
            await slack.look_assistant_might_have_posted_something(msg)
        if discord:
            await discord.look_assistant_might_have_posted_something(msg)

    @rcx.on_updated_thread
    async def updated_thread_in_db(th: ckit_ask_model.FThreadOutput):
        pass

    @rcx.on_tool_call(TRANSCRIBE_AUDIO_TOOL.name)
    async def toolcall_transcribe_audio(toolcall: ckit_cloudtool.FCloudtoolCall, model_produced_args: Dict[str, Any]) -> str:
        if not setup.get("OPENAI_API_KEY"):
            return "ERROR: OPENAI_API_KEY not configured in bot setup."

        file_url = model_produced_args["file_url"]
        file_name = model_produced_args["file_name"]

        try:
            logger.info(f"Downloading audio file: {file_url}")
            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.get(file_url)
                response.raise_for_status()
                audio_data = response.content

            logger.info(f"Audio file size: {len(audio_data)} bytes")

            if len(audio_data) > 25 * 1024 * 1024:
                return f"ERROR: File too large ({len(audio_data)} bytes). Maximum 25MB for Whisper API."

            logger.info("Sending to Whisper API...")
            transcript_response = await openai_client.audio.transcriptions.create(
                model="whisper-1",
                file=(file_name, audio_data),
                response_format="text",
            )

            transcript = str(transcript_response)
            logger.info(f"Transcription complete: {len(transcript)} characters")

            return f"SUCCESS: Transcribed {len(transcript)} characters.\n\nTranscript:\n{transcript}"

        except httpx.HTTPError as e:
            logger.error(f"HTTP error downloading file: {e}")
            return f"ERROR: Could not download file: {e}"
        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return f"ERROR: Transcription failed: {e}"

    @rcx.on_tool_call(GENERATE_RECAP_TOOL.name)
    async def toolcall_generate_recap(toolcall: ckit_cloudtool.FCloudtoolCall, model_produced_args: Dict[str, Any]) -> str:
        if not setup.get("OPENAI_API_KEY"):
            return "ERROR: OPENAI_API_KEY not configured in bot setup."

        transcript = model_produced_args["transcript"]

        system_prompt = """You are creating a Discord post for a F*ckUp Night session recap.

Extract 6-7 key takeaways from the transcript. Each takeaway should:
- Start with a bold principle/lesson
- Follow with concrete details from the story
- Be written in a supportive, conversational tone

Also identify any books or podcasts explicitly mentioned.

Format:
Hey @everyone 👋

[Opening: 1-2 sentences about session themes]

Here are the key takeaways:

[Takeaway 1 with bold opener]

[Takeaway 2 with bold opener]

...

[If resources mentioned:]
Books & podcasts mentioned:
- [Resource]

[End with 1 thought-provoking discussion question]

IMPORTANT: Total length under 4000 characters. Be concise but meaningful."""

        try:
            logger.info("Generating recap with GPT-4...")
            response = await openai_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Create a recap from this transcript:\n\n{transcript}"},
                ],
                temperature=0.7,
                max_tokens=2000,
            )

            recap = response.choices[0].message.content
            logger.info(f"Generated recap: {len(recap)} characters")

            if len(recap) > 4000:
                logger.warning(f"Recap too long ({len(recap)} chars), truncating...")
                recap = recap[:3997] + "..."

            return recap

        except Exception as e:
            logger.error(f"Recap generation error: {e}")
            return f"ERROR: Recap generation failed: {e}"

    @rcx.on_tool_call(fi_slack.SLACK_TOOL.name)
    async def toolcall_slack(toolcall: ckit_cloudtool.FCloudtoolCall, model_produced_args: Dict[str, Any]) -> str:
        if not slack:
            return "ERROR: Slack not configured. Set SLACK_BOT_TOKEN and SLACK_APP_TOKEN in bot setup."
        return await slack.called_by_model(toolcall, model_produced_args)

    @rcx.on_tool_call(fi_discord2.DISCORD_TOOL.name)
    async def toolcall_discord(toolcall: ckit_cloudtool.FCloudtoolCall, model_produced_args: Dict[str, Any]) -> str:
        if not discord:
            return "ERROR: Discord not configured. Set DISCORD_BOT_TOKEN in bot setup."
        return await discord.called_by_model(toolcall, model_produced_args)

    @rcx.on_tool_call(fi_pdoc.POLICY_DOCUMENT_TOOL.name)
    async def toolcall_pdoc(toolcall: ckit_cloudtool.FCloudtoolCall, model_produced_args: Dict[str, Any]) -> str:
        return await pdoc_integration.called_by_model(toolcall, model_produced_args)

    async def slack_activity_callback(a: fi_slack.ActivitySlack, already_posted_to_captured_thread: bool):
        if already_posted_to_captured_thread:
            return

        monitor_channel = setup.get("slack_monitor_channel", "community-solo")
        if a.channel_name != monitor_channel:
            return

        message_lower = a.message_text.lower()
        has_recording = any(ext in message_lower for ext in recording_extensions)

        has_url = "http://" in a.message_text or "https://" in a.message_text

        if has_recording or (has_url and any(ext in message_lower for ext in recording_extensions)):
            logger.info(f"Detected recording link in {a.channel_name}: {a.message_text[:100]}")

            title = f"New F*ckUp Night recording in #{a.channel_name}"
            details = {
                "message_text": a.message_text,
                "channel_name": a.channel_name,
                "thread_ts": a.thread_ts,
                "message_ts": a.message_ts,
                "author": a.message_author_name,
            }

            from flexus_client_kit import ckit_kanban
            await ckit_kanban.bot_kanban_post_into_inbox(
                fclient,
                rcx.persona.persona_id,
                title=title,
                details_json=json.dumps(details),
                provenance_message="session_recap_recording_detected",
            )

        if a.what_happened == "reaction_added":
            logger.info(f"Reaction detected: {a.message_text} on message {a.message_ts}")

    if slack:
        slack.set_activity_callback(slack_activity_callback)
        await slack.join_channels()

    try:
        if slack:
            await slack.start_reactive()
        if discord:
            await discord.start_reactive()

        while not ckit_shutdown.shutdown_event.is_set():
            await rcx.unpark_collected_events(sleep_if_no_work=10.0)

    finally:
        if slack:
            await slack.close()
        if discord:
            await discord.close()
        logger.info(f"{rcx.persona.persona_id} exit")


def main():
    scenario_fn = ckit_bot_exec.parse_bot_args()
    fclient = ckit_client.FlexusClient(
        ckit_client.bot_service_name(BOT_NAME, BOT_VERSION),
        endpoint="/v1/jailed-bot",
    )

    asyncio.run(ckit_bot_exec.run_bots_in_this_group(
        fclient,
        marketable_name=BOT_NAME,
        marketable_version_str=BOT_VERSION,
        bot_main_loop=session_recap_main_loop,
        inprocess_tools=TOOLS,
        scenario_fn=scenario_fn,
        install_func=session_recap_install.install,
    ))


if __name__ == "__main__":
    main()
