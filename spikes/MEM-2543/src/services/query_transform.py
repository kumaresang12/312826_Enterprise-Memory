"""HyDE (Hypothetical Document Embedding) query transformation.

Generates hypothetical method descriptions matching the stored `what_is_it`
chunk format, bridging the semantic gap between how users describe engagements
and how Method One content describes methodology activities.

Usage:
    from src.services.query_transform import generate_method_hypotheticals

    hypotheticals = generate_method_hypotheticals("Plan an SAP S/4HANA migration")
    # Returns 5-8 short method-definition-style descriptions
"""

import logging

from src.services.llm_service import complete

logger = logging.getLogger(__name__)


def generate_method_hypotheticals(query: str) -> str:
    """Generate hypothetical method descriptions matching what_is_it format.

    Produces 5-8 short (50-100 word) descriptions in the third-person style
    used by Method One's what_is_it sections. These are concatenated with
    the original query for dense embedding, bridging the semantic gap between
    engagement-context queries and method-definition stored content.

    Args:
        query: User's raw engagement query.

    Returns:
        Concatenated hypothetical descriptions, or empty string on failure.
    """
    messages = [
        {
            "role": "system",
            "content": (
                "You are a methodology expert. Given a client engagement description, "
                "generate 5-8 hypothetical method descriptions. Each should be 50-100 "
                "words in third person, describing what the method does and produces.\n\n"
                "Format each as: \"This method [verb] [what it does], [producing/enabling "
                "what].\"\n\n"
                "Examples of real method descriptions:\n"
                "- \"This method captures, documents, and validates engagement requirements, "
                "assessing them against the engagement scope, contractual obligations and "
                "solution feasibility.\"\n"
                "- \"This method designs and documents the technical solution architecture, "
                "including infrastructure, integration patterns, and security controls.\"\n"
                "- \"This method defines and documents the data migration strategy, including "
                "extraction rules, transformation logic, and loading procedures.\"\n\n"
                "Cover different phases of the engagement (discovery, design, build, test, "
                "deploy, manage). Do NOT use proprietary method names — describe activities "
                "generically."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Generate hypothetical method descriptions for this engagement:\n\n{query}"
            ),
        },
    ]

    try:
        result = complete(
            messages=messages,
            temperature=0.3,
            max_tokens=1200,
        )
        hypotheticals = result.strip()
        if len(hypotheticals) < 100:
            logger.warning(
                "HyDE hypotheticals too short (%d chars), returning empty",
                len(hypotheticals),
            )
            return ""

        logger.info(
            "HyDE: generated %d chars of method hypotheticals for %d char query",
            len(hypotheticals),
            len(query),
        )
        return hypotheticals

    except Exception:
        logger.warning("HyDE hypothetical generation failed, returning empty")
        return ""


def transform_query_hyde(query: str) -> str:
    """Legacy HyDE: generate a hypothetical ideal methodology description.

    Kept for backward compatibility. New code should use
    generate_method_hypotheticals() instead.
    """
    messages = [
        {
            "role": "system",
            "content": (
                "You are a methodology expert. Given a client engagement description, "
                "write a detailed hypothetical description of what methodology activities, "
                "deliverables, and approaches would be relevant.\n\n"
                "Your description should:\n"
                "- Use standard consulting and methodology vocabulary\n"
                "- Describe the types of activities needed (assessment, design, build, "
                "test, deploy, etc.)\n"
                "- Mention specific deliverable types (strategy documents, blueprints, "
                "test plans, migration plans, etc.)\n"
                "- Reference relevant domains (data migration, change management, "
                "quality engineering, security, etc.)\n"
                "- Be 200-400 words\n\n"
                "Do NOT name specific proprietary method names. Use generic methodology "
                "terminology that would match against stored methodology content."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Describe the methodology activities and deliverables needed for "
                f"this engagement:\n\n{query}"
            ),
        },
    ]

    try:
        result = complete(
            messages=messages,
            temperature=0.3,
            max_tokens=800,
        )
        transformed = result.strip()
        if len(transformed) < 50:
            logger.warning(
                "HyDE response too short (%d chars), using original query",
                len(transformed),
            )
            return query

        logger.info(
            "HyDE transformation: %d chars query -> %d chars hypothetical",
            len(query),
            len(transformed),
        )
        return transformed

    except Exception:
        logger.warning("HyDE transformation failed, using original query")
        return query


def augment_query_with_hyde(query: str) -> str:
    """Augment the original query with HyDE-generated context.

    Returns the original query followed by the hypothetical, separated by
    a clear delimiter. This preserves the original intent while adding
    methodology vocabulary for better retrieval.

    Used by non-RAG endpoints. RAG pipeline uses generate_method_hypotheticals()
    instead.
    """
    hypothetical = transform_query_hyde(query)
    if hypothetical == query:
        return query

    return f"{query}\n\n--- Methodology context ---\n{hypothetical}"
