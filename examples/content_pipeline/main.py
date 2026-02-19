#!/usr/bin/env python3
"""
Multi-Agent Content Pipeline — OpenForgeAI + MiniMax M2.5

3 agents. 1 EventBus. Any LLM provider. ~120 lines of real code.

Pipeline:
    TopicSubmitted → ResearchAgent → ResearchCompleted
                                   → WriterAgent → ContentDrafted
                                                  → ReviewerAgent → ContentReviewed

Works with MiniMax M2.5, OpenAI, Anthropic, or any OpenAI-compatible API.
Just change BASE_URL and MODEL.

Usage:
    # MiniMax M2.5 (free tier)
    export MINIMAX_API_KEY=your_key
    python main.py "Why AI agents need event-driven architecture"

    # Or use OpenAI
    export OPENAI_API_KEY=your_key
    python main.py --provider openai "Your topic here"

Requirements:
    pip install openforgeai openai
"""

import asyncio
import os
import sys
from uuid import uuid4

from openai import AsyncOpenAI

from openforgeai import EventBus, EventBuilder, DomainEvent, ContractValidator
from pydantic import Field


# ============================================================
# Configuration — swap provider in one place
# ============================================================

PROVIDERS = {
    "minimax": {
        "base_url": "https://api.minimax.io/v1",
        "api_key_env": "MINIMAX_API_KEY",
        "model": "MiniMax-M2.5",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_API_KEY",
        "model": "gpt-4o-mini",
    },
    "together": {
        "base_url": "https://api.together.xyz/v1",
        "api_key_env": "TOGETHER_API_KEY",
        "model": "MiniMaxAI/MiniMax-M2.5",
    },
}


def get_llm_client(provider: str = "minimax") -> tuple[AsyncOpenAI, str]:
    """Create LLM client for the chosen provider."""
    config = PROVIDERS.get(provider)
    if not config:
        raise ValueError(f"Unknown provider: {provider}. Choose from: {list(PROVIDERS.keys())}")

    api_key = os.getenv(config["api_key_env"], "")
    if not api_key:
        print(f"Set {config['api_key_env']} environment variable.")
        print(f"  For MiniMax: Sign up at https://platform.minimax.io")
        sys.exit(1)

    client = AsyncOpenAI(base_url=config["base_url"], api_key=api_key)
    return client, config["model"]


async def ask_llm(client: AsyncOpenAI, model: str, prompt: str, system: str = "You are a helpful assistant.") -> str:
    """Send a prompt to the LLM and return the response."""
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        max_tokens=1024,
    )
    return response.choices[0].message.content or ""


# ============================================================
# Events — each carries a data dict
# ============================================================

class TopicSubmitted(DomainEvent):
    """User submits a topic for content creation."""
    data: dict = Field(default_factory=dict)

class ResearchCompleted(DomainEvent):
    """Research agent produced key insights."""
    data: dict = Field(default_factory=dict)

class ContentDrafted(DomainEvent):
    """Writer agent produced platform-specific drafts."""
    data: dict = Field(default_factory=dict)

class ContentReviewed(DomainEvent):
    """Reviewer agent scored and critiqued the drafts."""
    data: dict = Field(default_factory=dict)


# ============================================================
# Agents — each declares what it consumes and produces
# ============================================================

class ResearchAgent:
    """Researches a topic and extracts key insights."""
    agent_id = "research_agent"

    def __init__(self, client: AsyncOpenAI, model: str):
        self.client = client
        self.model = model

    class contract:
        consumes_events = ["TopicSubmitted"]
        produces_events = ["ResearchCompleted"]

    async def on_topic_submitted(self, event: TopicSubmitted):
        topic = event.data["topic"]
        print(f"\n{'='*60}")
        print(f"  RESEARCH AGENT — Researching: {topic}")
        print(f"{'='*60}")

        insights = await ask_llm(
            self.client, self.model,
            f"Research this topic and provide 5 key insights with supporting evidence:\n\n{topic}",
            system="You are a research analyst. Be specific and cite reasoning.",
        )
        print(f"\n{insights[:500]}{'...' if len(insights) > 500 else ''}")

        await EventBus().publish(
            EventBuilder(ResearchCompleted)
                .for_tenant("demo-tenant")
                .aggregate_id(str(event.aggregate_id))
                .data({"topic": topic, "insights": insights})
                .build()
        )


class WriterAgent:
    """Transforms research into platform-specific content."""
    agent_id = "writer_agent"

    def __init__(self, client: AsyncOpenAI, model: str):
        self.client = client
        self.model = model

    class contract:
        consumes_events = ["ResearchCompleted"]
        produces_events = ["ContentDrafted"]

    async def on_research_completed(self, event: ResearchCompleted):
        topic = event.data["topic"]
        insights = event.data["insights"]
        print(f"\n{'='*60}")
        print(f"  WRITER AGENT — Creating content for: {topic}")
        print(f"{'='*60}")

        twitter_thread = await ask_llm(
            self.client, self.model,
            f"Create a 5-tweet Twitter thread.\n\nTopic: {topic}\nInsights:\n{insights}\n\nFormat as: 1/ ... 2/ ... Each under 280 chars. Make tweet 1 a hook.",
            system="You are a viral social media writer. Be punchy and specific.",
        )
        print(f"\n--- Twitter Thread ---\n{twitter_thread[:400]}")

        linkedin_post = await ask_llm(
            self.client, self.model,
            f"Write a LinkedIn post (under 1500 chars).\n\nTopic: {topic}\nInsights:\n{insights}\n\nProfessional tone. Start with a bold statement.",
            system="You are a LinkedIn thought leader in AI engineering.",
        )
        print(f"\n--- LinkedIn Post ---\n{linkedin_post[:400]}")

        await EventBus().publish(
            EventBuilder(ContentDrafted)
                .for_tenant("demo-tenant")
                .aggregate_id(str(event.aggregate_id))
                .data({"topic": topic, "twitter_thread": twitter_thread, "linkedin_post": linkedin_post})
                .build()
        )


class ReviewerAgent:
    """Reviews content quality and provides scoring."""
    agent_id = "reviewer_agent"

    def __init__(self, client: AsyncOpenAI, model: str):
        self.client = client
        self.model = model

    class contract:
        consumes_events = ["ContentDrafted"]
        produces_events = ["ContentReviewed"]

    async def on_content_drafted(self, event: ContentDrafted):
        print(f"\n{'='*60}")
        print(f"  REVIEWER AGENT — Scoring content quality")
        print(f"{'='*60}")

        review = await ask_llm(
            self.client, self.model,
            f"Score this content 1-10 on: clarity, engagement, accuracy.\n\n"
            f"Twitter Thread:\n{event.data['twitter_thread']}\n\n"
            f"LinkedIn Post:\n{event.data['linkedin_post']}\n\n"
            f"Format: Score: X/10 for each. Then 2-3 specific improvement suggestions.",
            system="You are a content quality reviewer. Be constructive and specific.",
        )
        print(f"\n{review}")

        await EventBus().publish(
            EventBuilder(ContentReviewed)
                .for_tenant("demo-tenant")
                .aggregate_id(str(event.aggregate_id))
                .data({"topic": event.data["topic"], "review": review})
                .build()
        )


# ============================================================
# Main — wire up and run
# ============================================================

async def main():
    # Parse args
    provider = "minimax"
    topic = "Why AI agents need event-driven architecture"

    args = sys.argv[1:]
    if "--provider" in args:
        idx = args.index("--provider")
        provider = args[idx + 1]
        args = args[:idx] + args[idx + 2:]
    if args:
        topic = " ".join(args)

    # Setup LLM
    client, model = get_llm_client(provider)
    print(f"\nUsing: {provider} ({model})")
    print(f"Topic: {topic}\n")

    # Reset EventBus singleton (clean state)
    EventBus.reset()
    bus = EventBus()

    # Create and register agents
    research = ResearchAgent(client, model)
    writer = WriterAgent(client, model)
    reviewer = ReviewerAgent(client, model)

    bus.register_agent(research)
    bus.register_agent(writer)
    bus.register_agent(reviewer)

    # Validate contracts BEFORE running (catches errors at build time)
    validator = ContractValidator(agents=[research, writer, reviewer])
    result = validator.validate()

    if not result.passed:
        for error in result.errors:
            print(f"CONTRACT ERROR: {error}")
        sys.exit(1)

    for warning in result.warnings:
        print(f"Warning: {warning}")

    print("All contracts valid\n")

    # Start the pipeline — one event triggers the entire chain
    await bus.publish(
        EventBuilder(TopicSubmitted)
            .for_tenant("demo-tenant")
            .aggregate_id(str(uuid4()))
            .data({"topic": topic})
            .build()
    )

    print(f"\n{'='*60}")
    print(f"  Pipeline complete!")
    print(f"{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())
