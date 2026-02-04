# Session Recap Bot

Automates F*ckUp Night session recordings into Discord takeaway posts.

## What It Does

Monitors Slack #community-solo channel for recording file links, transcribes using OpenAI Whisper, analyzes content with GPT-4, generates Discord-ready recaps, and handles approval workflow.

## Workflow

1. User posts recording link in Slack #community-solo
2. Bot detects link and queues recording for processing
3. Bot transcribes audio using OpenAI Whisper API
4. Bot analyzes transcript and generates recap with GPT-4
5. Bot sends draft to Slack channel and DMs Katia for approval
6. Reviewer reacts with ✅ (approve) or ❌ (reject)
7. If rejected: Bot asks for feedback via thread, regenerates new version
8. If approved: Bot posts to Discord channel 🤘anonymous-series-lessons

## Features

- Supports MP3, MP4, WAV, M4A, Discord/Zoom formats (up to 1.5 hours)
- Automatic speaker detection via Whisper
- Extracts 6-7 key takeaways in casual, supportive tone
- Identifies explicitly mentioned resources (books/podcasts)
- Generates Discord posts under 4000 characters
- Processes recordings one at a time
- Waits indefinitely for approval (never auto-posts)

## Setup Requirements

### API Keys

- `OPENAI_API_KEY`: For Whisper transcription and GPT-4 analysis
- `SLACK_BOT_TOKEN`: Bot User OAuth Token (xoxb-)
- `SLACK_APP_TOKEN`: App-Level Token for Socket Mode (xapp-)
- `DISCORD_BOT_TOKEN`: Discord bot token

### Configuration

- `slack_monitor_channel`: Channel to monitor (default: community-solo)
- `katia_slack_id`: Slack member ID for approval DMs
- `discord_channel_id`: Discord channel for posting approved recaps

## Technical Details

### Tools

- `transcribe_audio`: Downloads file and sends to Whisper API
- `generate_recap`: Uses GPT-4 to create formatted recap
- `slack`: Slack integration (monitor, post, DM, reactions)
- `discord`: Discord integration (post to channel)
- `flexus_policy_document`: State management for queue and drafts

### State Management

Policy documents track:
- `/queue`: Pending recordings to process
- `/state`: Current processing state
- `/drafts/{ts}`: Draft recaps awaiting approval

### Recap Style

Matches F*ckUp Night tone:
- Opening: "Hey @everyone 👋" + 1-2 sentences about themes
- Key takeaways: Bold principle + concrete details
- Resources: Only explicitly mentioned books/podcasts
- Closing: 1 thought-provoking discussion question

## Model

Uses `grok-4-1-fast-reasoning` for complex multi-step workflow coordination.

## Installation

```bash
pip install -e /workspace
python -m session_recap.session_recap_bot
```
