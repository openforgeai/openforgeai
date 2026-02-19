# Multi-Agent Content Pipeline

Build a content creation pipeline with 3 AI agents that communicate through events — works with **any LLM provider**.

```
TopicSubmitted → ResearchAgent → ResearchCompleted
                                → WriterAgent → ContentDrafted
                                               → ReviewerAgent → ContentReviewed
```

One event triggers the entire chain. No hardcoded calls between agents.

## Quick Start

```bash
pip install openforgeai openai

# Option 1: MiniMax M2.5 (free tier)
export MINIMAX_API_KEY=your_key_from_platform.minimax.io
python main.py "Why AI agents need event-driven architecture"

# Option 2: OpenAI
export OPENAI_API_KEY=your_key
python main.py --provider openai "Why AI agents need event-driven architecture"

# Option 3: Together AI (MiniMax M2.5 hosted)
export TOGETHER_API_KEY=your_key
python main.py --provider together "Why AI agents need event-driven architecture"
```

## What It Demonstrates

| Concept | How It's Used |
|---------|---------------|
| **EventBus** | Singleton pub/sub — agents never call each other directly |
| **Contracts** | Each agent declares what events it consumes and produces |
| **Auto-wiring** | `ResearchCompleted` → automatically calls `on_research_completed()` |
| **ContractValidator** | Catches missing handlers before runtime |
| **Model-agnostic** | Swap LLM provider with one env var — zero code changes |

## The Agents

### ResearchAgent
- **Consumes:** `TopicSubmitted`
- **Produces:** `ResearchCompleted`
- Uses the LLM to research a topic and extract 5 key insights

### WriterAgent
- **Consumes:** `ResearchCompleted`
- **Produces:** `ContentDrafted`
- Transforms research into a Twitter thread + LinkedIn post

### ReviewerAgent
- **Consumes:** `ContentDrafted`
- **Produces:** `ContentReviewed`
- Scores content on clarity, engagement, and accuracy

## Why This Architecture?

**Without EventBus** (typical approach):
```python
research = await research_agent.run(topic)
content = await writer_agent.run(research)  # tightly coupled
review = await reviewer_agent.run(content)  # can't swap agents
```

**With EventBus** (OpenForgeAI):
```python
await bus.publish(TopicSubmitted(topic=topic))
# Everything else happens automatically via events
```

Benefits:
- **Add agents without changing existing code** — just subscribe to events
- **Swap implementations** — replace WriterAgent without touching ResearchAgent
- **Catch errors before runtime** — ContractValidator finds missing handlers at build time
- **Parallel execution** — multiple agents can react to the same event concurrently

## Get a Free API Key

### MiniMax M2.5 (Recommended — Free Tier)
1. Go to [platform.minimax.io](https://platform.minimax.io)
2. Sign up and verify email
3. Get your API key from the dashboard
4. `export MINIMAX_API_KEY=your_key`

MiniMax M2.5: 230B MoE model, 10B active params, $0.15/M input tokens (or free on their promotional tier).
