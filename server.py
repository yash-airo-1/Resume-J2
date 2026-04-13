import json
import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent
ALLOWED_TEMPLATES = {"resume.html", "resume2.html", "resume3.html"}


class ExportRequest(BaseModel):
    template: str
    resume_data: dict


app = FastAPI(title="Resume PDF Export API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _render_pdf_sync(template_url: str, resume_payload_json: str) -> bytes:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context()
        context.add_init_script(f"window.__RESUME_DATA__ = {resume_payload_json};")
        page = context.new_page()
        page.goto(template_url, wait_until="networkidle")
        page.emulate_media(media="print")
        pdf_bytes = page.pdf(format="A4", print_background=True)
        context.close()
        browser.close()
        return pdf_bytes


@app.get("/")
async def get_index() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.post("/api/export-pdf")
async def export_pdf(payload: ExportRequest, request: Request) -> Response:
    if payload.template not in ALLOWED_TEMPLATES:
        raise HTTPException(status_code=400, detail="Unsupported resume template.")

    template_path = BASE_DIR / payload.template
    if not template_path.exists():
        raise HTTPException(status_code=404, detail="Template file not found.")

    template_url = str(request.url_for("static", path=payload.template))
    resume_payload_json = json.dumps(payload.resume_data)

    try:
        pdf_bytes = await asyncio.to_thread(
            _render_pdf_sync, template_url, resume_payload_json
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {exc}") from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="resume.pdf"'},
    )


app.mount("/", StaticFiles(directory=BASE_DIR, html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
