"""PDF Ingestion Plugin"""
from typing import Dict, Any, List
import io
import asyncio

from app.plugins.interface import PluginInterface


class PDFIngestionPlugin(PluginInterface):
    """Extract text from PDF files"""
    
    id = "pdf_ingestion"
    name = "PDF Ingestion"
    version = "1.0.0"
    description = "Extract text from PDF documents"
    author = "SovereignAI"
    
    async def initialize(self) -> bool:
        """Initialize plugin"""
        try:
            import pypdf
            self.pypdf = pypdf
            return True
        except ImportError:
            print("pypdf not installed, PDF plugin disabled")
            self.enabled = False
            return False
    
    async def cleanup(self):
        """Cleanup"""
        pass
    
    def get_actions(self) -> List[str]:
        """Get available actions"""
        return ["extract_text", "get_metadata", "get_page_count"]
    
    async def execute(self, action: str, params: Dict[str, Any]) -> Any:
        """Execute action"""
        if action == "extract_text":
            return await self.extract_text(params.get("content"))
        elif action == "get_metadata":
            return await self.get_metadata(params.get("content"))
        elif action == "get_page_count":
            return await self.get_page_count(params.get("content"))
        else:
            raise ValueError(f"Unknown action: {action}")
    
    async def extract_text(self, content: bytes) -> str:
        """Extract text from PDF"""
        if not content:
            return ""
        return await asyncio.to_thread(self._extract_text, content)

    def _extract_text(self, content: bytes) -> str:
        reader = self.pypdf.PdfReader(io.BytesIO(content))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("Password-protected PDFs are not supported")
        if len(reader.pages) > 1000:
            raise ValueError("PDFs with more than 1000 pages are not supported")
        text_parts = []
        scanned_pages = []
        for n, page in enumerate(reader.pages, 1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                text_parts.append(f"[Page {n}]\n{page_text}")
            else:
                scanned_pages.append(n - 1)
        text_parts.extend(self._ocr(content, scanned_pages))
        return "\n\n".join(text_parts)

    @staticmethod
    def _ocr(content: bytes, page_indices: list[int]) -> list[str]:
        """Use optional pypdfium2 + pytesseract for up to 20 scanned pages."""
        try:
            import pypdfium2
            import pytesseract
        except ImportError:
            return []

        pages = []
        try:
            with pypdfium2.PdfDocument(content) as document:
                for index in page_indices[:20]:
                    image = document[index].render(scale=1.5, rev_byteorder=True).to_pil()
                    if image.width * image.height > 20_000_000:
                        image.thumbnail((4000, 4000))
                    text = pytesseract.image_to_string(image, timeout=8).strip()
                    if text:
                        pages.append(f"[Page {index + 1}]\n{text}")
        except Exception:
            # Optional OCR unavailable (e.g. Tesseract executable missing) —
            # let the caller report "no text could be extracted" (422).
            return pages
        return pages
    
    async def get_metadata(self, content: bytes) -> Dict[str, Any]:
        """Get PDF metadata"""
        if not content:
            return {}
        
        reader = self.pypdf.PdfReader(io.BytesIO(content))
        
        metadata = reader.metadata
        if metadata:
            return {
                "title": metadata.get("/Title", ""),
                "author": metadata.get("/Author", ""),
                "subject": metadata.get("/Subject", ""),
                "creator": metadata.get("/Creator", ""),
                "pages": len(reader.pages)
            }
        return {"pages": len(reader.pages)}
    
    async def get_page_count(self, content: bytes) -> int:
        """Get page count"""
        if not content:
            return 0
        
        reader = self.pypdf.PdfReader(io.BytesIO(content))
        return len(reader.pages)