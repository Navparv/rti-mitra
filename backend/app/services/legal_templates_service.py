"""
Legal Draft Templates Service

Provides a library of common legal document templates with
AI-assisted generation for Indian lawyers — bail applications,
written statements, affidavits, agreements, and more.

This service now uses the unified document_types_registry.py for template definitions.
Generation can use either the simplified AI response or the full structured document generator.
"""

import json
import logging
from openai import AsyncOpenAI
from app.config import settings
from app.services.document_types_registry import (
    DOCUMENT_CATEGORIES,
    DOCUMENT_TYPES as DOC_TYPES_REGISTRY,
    get_all_templates_by_category,
    get_template_by_id,
    get_document_type_fields,
)
from app.services.generation_quality import (
    QualityMode,
    get_preset,
    get_generation_params,
    get_all_presets,
)
from app.services.document_prompts import (
    build_generation_prompt,
    get_document_prompt,
    ALL_SUPPORTED_DOCUMENT_TYPES,
)

logger = logging.getLogger(__name__)

client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)


def get_all_templates() -> dict:
    """Return all template categories and templates from the unified registry."""
    return get_all_templates_by_category()


def get_template(template_id: str) -> dict | None:
    """Find a specific template by its id from the unified registry."""
    return get_template_by_id(template_id)


def get_template_fields(template_id: str) -> list[dict]:
    """Get the full field definitions for a template."""
    return get_document_type_fields(template_id)


# Language-specific instructions for document generation
LANGUAGE_INSTRUCTIONS = {
    "English": "Write the document in formal legal English.",
    "Hindi": "दस्तावेज़ को औपचारिक कानूनी हिंदी में लिखें। कानूनी शब्दावली का सही उपयोग करें। Write the document in formal legal Hindi. Keep legal citations and case names in English.",
    "Bengali": "নথিটি আইনি বাংলায় লিখুন। Write the document in formal legal Bengali. Keep legal citations in English.",
    "Marathi": "दस्तऐवज औपचारिक कायदेशीर मराठीत लिहा। Write the document in formal legal Marathi. Keep legal citations in English.",
    "Tamil": "ஆவணத்தை முறையான சட்ட தமிழில் எழுதுங்கள். Write the document in formal legal Tamil. Keep legal citations in English.",
    "Telugu": "పత్రాన్ని అధికారిక న్యాయ తెలుగులో వ్రాయండి. Write the document in formal legal Telugu. Keep legal citations in English.",
    "Gujarati": "દસ્તાવેજને ઔપચારિક કાનૂની ગુજરાતીમાં લખો. Write the document in formal legal Gujarati. Keep legal citations in English.",
    "Kannada": "ಡಾಕ್ಯುಮೆಂಟ್ ಅನ್ನು ಔಪಚಾರಿಕ ಕಾನೂನು ಕನ್ನಡದಲ್ಲಿ ಬರೆಯಿರಿ. Write the document in formal legal Kannada. Keep legal citations in English.",
    "Malayalam": "രേഖ ഔപചാരിക നിയമ മലയാളത്തിൽ എഴുതുക. Write the document in formal legal Malayalam. Keep legal citations in English.",
    "Punjabi": "ਦਸਤਾਵੇਜ਼ ਨੂੰ ਕਾਨੂੰਨੀ ਪੰਜਾਬੀ ਵਿੱਚ ਲਿਖੋ। Write the document in formal legal Punjabi. Keep legal citations in English.",
}


async def generate_template_draft(
    template_id: str,
    field_values: dict,
    language: str = "English",
    quality_mode: QualityMode = "standard",
) -> dict:
    """
    Use AI to generate a filled-in legal draft based on the template and user-provided values.
    Returns the generated text and metadata.
    
    Args:
        template_id: The template identifier
        field_values: Dictionary of field values filled by the user
        language: Output language (English, Hindi, Bengali, etc.)
        quality_mode: Generation quality - 'quick', 'standard', 'professional', or 'premium'
    """
    template = get_template(template_id)
    if not template:
        return {"error": f"Template '{template_id}' not found"}

    # Use specialized document-specific prompt from document_prompts module
    combined_prompt = build_generation_prompt(
        document_type=template_id,
        title=template['title'],
        description=template['description'],
        field_values=field_values,
        language=language
    )
    
    # Add extra context for court type if available
    court_type = template.get('court_type')
    if court_type and court_type != 'N/A':
        combined_prompt += f"\n\n**Court/Forum Type:** {court_type}"

    # Get generation parameters based on quality mode
    gen_params = get_generation_params(quality_mode)
    preset = get_preset(quality_mode)
    
    try:
        response = await client.chat.completions.create(
            messages=[
                {"role": "user", "content": combined_prompt},
            ],
            **gen_params,  # model, temperature, max_tokens from preset
        )

        draft_text = response.choices[0].message.content or ""
        
        # Handle reasoning models that might wrap in thinking tags
        if "<think>" in draft_text and "</think>" in draft_text:
            # Extract content after thinking section
            parts = draft_text.split("</think>")
            if len(parts) > 1:
                draft_text = parts[-1].strip()
        
        input_tokens = response.usage.prompt_tokens if response.usage else 0
        output_tokens = response.usage.completion_tokens if response.usage else 0
        model_used = gen_params.get("model", "gpt-4o")

        return {
            "template_id": template_id,
            "template_title": template["title"],
            "draft_text": draft_text,
            "quality_mode": quality_mode,
            "quality_name": preset.name,
            "tokens_used": {
                "model": model_used,
                "input": input_tokens,
                "output": output_tokens,
                "total": input_tokens + output_tokens,
            },
            "disclaimer": "This is an AI-generated draft for reference purposes. Please review with a qualified advocate before filing.",
        }

    except Exception as e:
        logger.error("Template draft generation failed: %s", e)
        return {"error": f"Draft generation failed: {str(e)}"}
