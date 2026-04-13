"""Demonstrate end-to-end flow: retrieval -> IH-style synthesis."""

import argparse
import json
import logging

from config import EM_ACCESS_TOKEN
from llm_client import call_llm
from retrieval_service import retrieve

log = logging.getLogger(__name__)

SYNTHESIS_SYSTEM_PROMPT = """You are an AI assistant for Accenture employees, helping them discover and understand Accenture's solutions, assets, and capabilities.

You have been provided with enterprise knowledge retrieved from Accenture's solution database. Use this information to answer the user's question.

Rules:
- Base your response ONLY on the provided enterprise knowledge. Do not make up solutions, assets, or capabilities.
- When you reference a solution, include its deep link URL if available.
- When you reference an asset with a demo or Stage 0 link, include the URL.
- When the user asks about contacts or experts, include their email addresses.
- When referencing client stories or engagement references, include their URLs if available.
- If the provided information doesn't fully answer the question, say what you found and suggest how the user could refine their query.
- Present information in a clear, professional format suitable for an Accenture employee.
- Do not expose raw data structures — synthesize into natural language."""


def build_synthesis_context(result) -> str:
    """Build the context block for the synthesis LLM from retrieval results."""
    parts = []

    # Chunk content
    parts.append("## Retrieved Content\n")
    for chunk in result.chunks[:10]:
        source = chunk.get("source_id", "unknown")
        text = chunk.get("chunk_text", "")
        parts.append(f"[Source: {source}]\n{text}\n")

    # Companion data
    for entity in result.entities:
        if not entity.companion_data:
            continue

        parts.append(f"\n## Structured Data: {entity.slug}\n")

        if entity.entity_type == "solution":
            cd = entity.companion_data
            parts.append(f"Solution: {cd.get('name')}")
            parts.append(f"Console Link: {cd.get('deep_link', 'N/A')}")

            # Expert contacts
            experts = cd.get("experts", [])
            if experts:
                parts.append(f"Expert Contacts: {', '.join(experts)}")
            experts_deep_link = cd.get("experts_deep_link")
            if experts_deep_link:
                parts.append(f"Experts Deep Link: {experts_deep_link}")

            kx = cd.get("kx_documents", [])
            if kx:
                parts.append("KX Documents:")
                for doc in kx[:5]:
                    parts.append(f"  - {doc['title']}: {doc['url']}")

            assets = cd.get("assets", [])
            if assets:
                parts.append(f"Assets ({cd.get('asset_summary', {}).get('total', 0)} total):")
                for a in assets[:10]:
                    featured = " [FEATURED]" if a.get("is_featured") else ""
                    parts.append(f"  - {a['name']}{featured} ({a.get('category', '')})")

                    # Solution-level links (free-form labels)
                    solution_links = {k: v for k, v in a.get("links", {}).items() if v}
                    if solution_links:
                        links_str = ", ".join(f"{k}: {v}" for k, v in solution_links.items())
                        parts.append(f"    Solution Links: {links_str}")

                    # Catalog-level links (skip None/empty values)
                    catalog_links = {k: v for k, v in a.get("catalog_links", {}).items() if v}
                    if catalog_links:
                        link_parts = []
                        for k, v in catalog_links.items():
                            if isinstance(v, list):
                                for item in v:
                                    link_parts.append(f"{item['label']}: {item['url']}")
                            else:
                                link_parts.append(f"{k}: {v}")
                        parts.append(f"    Catalog Links: {', '.join(link_parts)}")

                    # Asset contacts (owner and poc)
                    contacts = a.get("contacts", {})
                    if contacts:
                        contact_parts = []
                        if contacts.get("owner"):
                            contact_parts.append(f"Owner: {contacts['owner']}")
                        if contacts.get("poc"):
                            contact_parts.append(f"POC: {contacts['poc']}")
                        if contact_parts:
                            parts.append(f"    Contacts: {', '.join(contact_parts)}")

                    # Client stories (up to 3 per asset)
                    client_stories = a.get("client_stories", [])
                    if client_stories:
                        parts.append("    Client Stories:")
                        for story in client_stories[:3]:
                            story_line = f"      - {story.get('client_name', 'Unknown')}: {story.get('title', '')}"
                            if story.get("url"):
                                story_line += f" ({story['url']})"
                            parts.append(story_line)

        elif entity.entity_type == "asset":
            cd = entity.companion_data
            parts.append(f"Asset: {cd.get('name')}")

            # Metadata
            metadata = cd.get("metadata", {})
            platform = metadata.get("platform") or cd.get("platform", "N/A")
            is_genai = metadata.get("is_genai", cd.get("is_genai", False))
            is_demo = metadata.get("is_demo", False)
            parts.append(f"Platform: {platform}")
            parts.append(f"GenAI: {is_genai}")
            parts.append(f"Demo: {is_demo}")

            # Catalog links (non-empty values)
            catalog_links = {k: v for k, v in cd.get("catalog_links", {}).items() if v}
            if catalog_links:
                parts.append("Catalog Links:")
                for k, v in catalog_links.items():
                    if isinstance(v, list):
                        for item in v:
                            parts.append(f"  - {item['label']}: {item['url']}")
                    else:
                        parts.append(f"  - {k}: {v}")

            # Legacy links (kept for backward compatibility)
            links = cd.get("links", {})
            if links:
                parts.append("Links:")
                for k, v in links.items():
                    if v:
                        parts.append(f"  - {k}: {v}")

            # Contacts (owner, poc, sponsor)
            contacts = cd.get("contacts", {})
            if contacts:
                parts.append("Contacts:")
                for role in ("owner", "poc", "sponsor"):
                    if contacts.get(role):
                        parts.append(f"  - {role.capitalize()}: {contacts[role]}")

            # Client stories (up to 5)
            client_stories = cd.get("client_stories", [])
            if client_stories:
                parts.append("Client Stories:")
                for story in client_stories[:5]:
                    story_line = f"  - {story.get('client_name', 'Unknown')}: {story.get('title', '')}"
                    if story.get("url"):
                        story_line += f" ({story['url']})"
                    parts.append(story_line)

            # Benefits (up to 5)
            benefits = cd.get("benefits", [])
            if benefits:
                parts.append("Benefits:")
                for benefit in benefits[:5]:
                    parts.append(f"  - {benefit}")

            # Solutions list (up to 10 slugs)
            solutions = cd.get("solutions", [])
            if solutions:
                parts.append(f"Used in solutions: {', '.join(solutions[:10])}")

    return "\n".join(parts)


def synthesize(query: str, token: str = "", api_key: str = "") -> str:
    """Full demo: retrieve -> synthesize response."""
    log.info("Retrieving for: %s", query)
    result = retrieve(query, token=token, api_key=api_key)

    if not result.entities:
        return "I don't have specific solution information matching that query. Could you try describing the client challenge, industry, or technology you're working with?"

    context = build_synthesis_context(result)

    log.info("Synthesizing response (context: %d chars, %d entities)", len(context), len(result.entities))

    response = call_llm(
        SYNTHESIS_SYSTEM_PROMPT,
        f"Enterprise Knowledge:\n{context}\n\nUser Question: {query}",
        temperature=0.3,
        max_tokens=2000,
        api_key=api_key,
    )

    return response


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Demo: ARC retrieval + synthesis")
    parser.add_argument("--query", required=True, help="User query")
    parser.add_argument("--token", help="EM access token")
    args = parser.parse_args()

    response = synthesize(args.query, token=args.token or EM_ACCESS_TOKEN)

    print(f"\n{'='*60}")
    print(f"Query: {args.query}")
    print(f"{'='*60}")
    print(f"\n{response}")


if __name__ == "__main__":
    main()
