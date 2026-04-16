import pdfplumber
import json
import time
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from openai import OpenAI
import os

# =========================
# OPENAI CLIENT (ENV ONLY)
# =========================
client = OpenAI(api_key="")

# ✅ GLOBAL MEMORY (NO SESSION)
GLOBAL_DATA = []


# =========================
# INDEX
# =========================
def index(request):
    return render(request, "index.html")


# =========================
# SAFE JSON PARSE
# =========================
def safe_json_parse(content):
    try:
        return json.loads(content)
    except:
        content = re.sub(r"```json|```", "", content).strip()
        match = re.search(r"\[.*\]", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except:
                pass
    print("❌ JSON PARSE FAILED")
    return []


# =========================
# EXTRACT PDF TEXT
# =========================
def extract_pdf(file):
    print(f"\n📄 Processing: {file.name}")
    text_data = ""

    with pdfplumber.open(file) as pdf:
        for i, page in enumerate(pdf.pages):
            print(f"➡️ Page {i+1}")
            text = page.extract_text()
            if text:
                text_data += text + "\n"

    print(f"✅ Done: {file.name}")
    return text_data


# =========================
# CHUNK TEXT
# =========================
def chunk_text(text, size=6000):
    return [text[i:i+size] for i in range(0, len(text), size)]


# =========================
# GPT PROCESS CHUNK
# =========================
def process_chunk(chunk, index):
    print(f"🚀 START GPT Chunk {index}")

    prompt = f"""
You are a HIGH-PRECISION financial data extraction engine specialized in pharma transparency reports (EFPIA format).

========================
STRICT OUTPUT FORMAT
========================

Return ONLY valid JSON array:

[
  {{
    "company": "",
    "name": "",
    "amount": 0,
    "currency": "",
    "year": ""
  }}
]

❌ No explanation
❌ No text
❌ No markdown
✅ ONLY JSON

========================
CRITICAL EXTRACTION LOGIC
========================

1. EACH ROW = ONE RECORD
2. NAME from Full Name / Vollständiger Name / Nom complet
3. COMPANY from document header (same for all rows)
4. YEAR from document (same for all rows)

5. AMOUNT:
- Use TOTAL / Gesamt if exists
- Else SUM all numeric columns
- Ignore "-", "N/A", empty
- Only include amount > 0

6. CURRENCY:
- CHF / EUR / USD
- Infer if missing

7. IGNORE:
- headers, totals, %, aggregate rows

8. MULTI LANGUAGE:
- Honorar = Fees
- Reise = Travel
- Gesamt = Total

9. CLEAN:
- "1,250.00 CHF" → 1250.00
- "3.000,50" → 3000.50

10. MULTI PAGE:
- Continue tables
- No duplicates

11. NO HALLUCINATION

========================
TEXT:
{chunk}
"""

    try:
        res = client.chat.completions.create(
            model="gpt-5",
            messages=[
                {"role": "system", "content": "Strict JSON financial extractor"},
                {"role": "user", "content": prompt}
            ]
        )

        data = safe_json_parse(res.choices[0].message.content)
        print(f"✅ DONE Chunk {index} | rows: {len(data)}")
        return data

    except Exception as e:
        print(f"❌ ERROR Chunk {index}:", e)
        return []


# =========================
# UPLOAD PDFs
# =========================
@csrf_exempt
def upload_pdfs(request):
    global GLOBAL_DATA

    if request.method == "POST":
        try:
            files = request.FILES.getlist("pdfs")

            if not files:
                return JsonResponse({"error": "No files uploaded"})

            # ✅ Validate PDF
            for f in files:
                if not f.name.lower().endswith(".pdf"):
                    return JsonResponse({"error": "Only PDF allowed"})

            print("\n🔥 NEW PROCESS START")
            start_time = time.time()

            GLOBAL_DATA = []

            # =========================
            # PARALLEL PDF EXTRACTION
            # =========================
            texts = []
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = [executor.submit(extract_pdf, f) for f in files]

                for future in as_completed(futures):
                    texts.append(future.result())

            full_text = "\n".join(texts)
            print(f"\n📦 Total text size: {len(full_text)}")

            # =========================
            # CHUNKING
            # =========================
            chunks = chunk_text(full_text, 6000)
            print(f"📦 Total chunks: {len(chunks)}")

            # =========================
            # PARALLEL GPT
            # =========================
            results = []

            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = [
                    executor.submit(process_chunk, chunk, i+1)
                    for i, chunk in enumerate(chunks)
                ]

                for future in as_completed(futures):
                    results.extend(future.result())

            # =========================
            # DEDUPLICATION
            # =========================
            unique = {}
            for row in results:
                key = (
                    row.get("name"),
                    row.get("company"),
                    row.get("amount"),
                    row.get("year")
                )
                unique[key] = row

            GLOBAL_DATA = list(unique.values())

            print(f"\n📊 Final rows: {len(GLOBAL_DATA)}")
            print(f"⏱ Total Time: {round(time.time()-start_time,2)} sec\n")

            return JsonResponse({
                "message": "Processing complete",
                "rows": len(GLOBAL_DATA)
            })

        except Exception as e:
            return JsonResponse({"error": str(e)})

    return JsonResponse({"error": "Invalid request"})


# =========================
# ASK (GPT BASED)
# =========================
@csrf_exempt
def ask_pdf(request):
    global GLOBAL_DATA

    if request.method == "POST":
        try:
            question = request.POST.get("question", "").strip()

            if not question:
                return JsonResponse({"answer": "Enter question"})

            if not GLOBAL_DATA:
                return JsonResponse({"answer": "Upload PDFs first"})

            print("\n🔥 GPT QUESTION:", question)

            # 🔥 Reduce size for speed
            data_str = json.dumps(GLOBAL_DATA[:4000])

            prompt = f"""
You are a financial analyst.

Answer ONLY from the given structured data.

DATA:
{data_str}

QUESTION:
{question}

RULES:
- Be precise
- No hallucination
- If not found → say "No data found"
- Keep answer short
"""

            res = client.chat.completions.create(
                model="gpt-5",
                messages=[
                    {"role": "system", "content": "Financial QA"},
                    {"role": "user", "content": prompt}
                ]
            )

            answer = res.choices[0].message.content

            return JsonResponse({"answer": answer})

        except Exception as e:
            return JsonResponse({"error": str(e)})

    return JsonResponse({"error": "Invalid request"})