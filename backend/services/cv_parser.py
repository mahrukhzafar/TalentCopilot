"""CV Parser — extract structured profile from PDF/DOCX using OpenAI."""
import json
import re
from openai import AsyncOpenAI
import pdfplumber
from docx import Document
import io

from ..config import get_settings


EXTRACTION_PROMPT = """You are a CV/resume parser. Extract the following structured information from the resume text below.
Return ONLY valid JSON with these exact keys:
{
  "name": "candidate full name or null",
  "contact_info": {"email": "...", "phone": "...", "linkedin": "...", "location": "..."},
  "skills": ["skill1", "skill2", ...],
  "experience": [
    {"role": "...", "company": "...", "start_date": "...", "end_date": "...", "description": "..."}
  ],
  "projects": [
    {"name": "...", "description": "...", "technologies": ["..."]}
  ],
  "education": [
    {"degree": "...", "institution": "...", "year": "..."}
  ]
}

If any field cannot be determined, use null or empty list.

Resume text:
---
{resume_text}
---
"""


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from a PDF file."""
    text_parts = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    return "\n".join(text_parts)


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract text from a DOCX file."""
    doc = Document(io.BytesIO(file_bytes))
    return "\n".join(para.text for para in doc.paragraphs if para.text.strip())


def extract_text(file_bytes: bytes, filename: str) -> str:
    """Route to correct extractor based on file extension."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return extract_text_from_pdf(file_bytes)
    elif lower.endswith(".docx"):
        return extract_text_from_docx(file_bytes)
    else:
        raise ValueError(f"Unsupported file type: {filename}. Only PDF and DOCX are supported.")


async def parse_cv_with_llm(raw_text: str) -> dict:
    """Send extracted text to OpenAI and get structured profile."""
    settings = get_settings()
    
    # If no valid API key, use basic extraction
    if not settings.OPENAI_API_KEY or settings.OPENAI_API_KEY.startswith("sk-..."):
        return _basic_extract(raw_text)
    
    client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    try:
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a precise CV parser. Return only valid JSON."},
                {"role": "user", "content": EXTRACTION_PROMPT.format(resume_text=raw_text[:8000])},
            ],
            temperature=0.0,
            response_format={"type": "json_object"},
        )

        content = response.choices[0].message.content
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return _basic_extract(raw_text)
    except Exception:
        # Fallback to basic extraction if OpenAI call fails
        return _basic_extract(raw_text)


def _basic_extract(raw_text: str) -> dict:
    """Regex-based fallback extraction when OpenAI is unavailable."""
    lines = [l.strip() for l in raw_text.split("\n") if l.strip()]
    name = lines[0] if lines else None
    
    # Email
    email_match = re.search(r'[\w.-]+@[\w.-]+\.\w+', raw_text)
    email = email_match.group() if email_match else None
    
    # Phone
    phone_match = re.search(r'[\+]?[\d\-\(\)\s]{7,15}', raw_text)
    phone = phone_match.group().strip() if phone_match else None
    
    # Skills — look for line after "SKILLS"
    skills = []
    for i, line in enumerate(lines):
        if "SKILL" in line.upper() and i + 1 < len(lines):
            skills = [s.strip() for s in lines[i + 1].split(",")]
            break
    
    return {
        "name": name,
        "contact_info": {"email": email, "phone": phone},
        "skills": skills,
        "experience": [],
        "projects": [],
        "education": [],
    }


async def parse_cv(file_bytes: bytes, filename: str) -> dict:
    """Full pipeline: extract text → LLM structuring → return profile + raw text."""
    raw_text = extract_text(file_bytes, filename)
    if not raw_text.strip():
        raise ValueError("Could not extract any text from the uploaded file.")

    profile = await parse_cv_with_llm(raw_text)
    profile["_raw_text"] = raw_text
    return profile
