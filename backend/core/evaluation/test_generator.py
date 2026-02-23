"""Generate synthetic Q&A pairs from chunks for evaluation."""

import structlog
from openai import AsyncOpenAI

from config import settings

logger = structlog.get_logger(__name__)

GENERATION_PROMPT = """Given the following text from a document, generate exactly one question-answer pair.
The question should be specific and answerable from the text alone.
The answer should be concise and directly supported by the text.

Text:
{chunk_text}

Respond in this exact format:
Q: <your question>
A: <your answer>"""


async def generate_qa_pairs(
    chunks: list[dict],
) -> list[dict]:
    """Generate synthetic Q&A pairs from sampled chunks.

    Args:
        chunks: List of {"text": str, "doc_id": str, "page_number": int, ...}

    Returns:
        List of {"question": str, "ground_truth": str, "context": str}
    """
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    qa_pairs: list[dict] = []

    try:
        for chunk in chunks:
            prompt = GENERATION_PROMPT.format(chunk_text=chunk["text"])
            response = await client.chat.completions.create(
                model="gpt-5.2-mini",
                temperature=0.7,
                messages=[{"role": "user", "content": prompt}],
            )

            content = response.choices[0].message.content or ""
            q, a = _parse_qa(content)
            if q and a:
                qa_pairs.append({
                    "question": q,
                    "ground_truth": a,
                    "context": chunk["text"],
                })
            else:
                logger.warning("qa_parse_failed", chunk_text=chunk["text"][:50])
    finally:
        await client.close()

    logger.info("qa_generation_complete", count=len(qa_pairs))
    return qa_pairs


def _parse_qa(text: str) -> tuple[str, str]:
    """Parse Q: and A: lines from LLM output."""
    question = ""
    answer = ""
    for line in text.strip().split("\n"):
        line = line.strip()
        if line.startswith("Q:"):
            question = line[2:].strip()
        elif line.startswith("A:"):
            answer = line[2:].strip()
    return question, answer
