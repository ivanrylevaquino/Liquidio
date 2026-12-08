"""
OCR engine adapters (REQ-201, REQ-205).

Engines are optional and loaded lazily:
  * RapidOCR (pip install -r backend/requirements-ocr.txt): PaddleOCR models on
    ONNX Runtime, no system packages needed.
  * Tesseract (pytesseract + the tesseract binary): the baseline engine the
    evaluation compares against (REQ-406).
  * None: no engine installed or OCR_ENGINE=none. Upload still works; staff
    type the fields by hand (manual fallback, SRS §3.4 Reliability).
"""
import io
import logging
import shutil
import statistics
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

from PIL import Image, ImageFilter, ImageOps

from backend.app.core.config import settings

logger = logging.getLogger("liquidio.ocr")


class OcrUnavailableError(Exception):
    """Raised when the selected OCR engine cannot run."""


@dataclass
class OcrResult:
    text: str
    engine: str
    mean_confidence: Optional[float]
    elapsed_ms: int


# ---------------------------------------------------------------------------
# Image preprocessing (SDD ImagePreprocessingService)
# ---------------------------------------------------------------------------
def load_image(file_bytes: bytes) -> Image.Image:
    """Open an uploaded image, apply the camera's EXIF rotation and convert to RGB."""
    img = Image.open(io.BytesIO(file_bytes))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def _limit_size(img: Image.Image, max_side: int = 2000, min_width: int = 900) -> Image.Image:
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    elif w < min_width:
        scale = min_width / w
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    return img


def _otsu_threshold(gray: Image.Image) -> int:
    hist = gray.histogram()[:256]
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    sum_b = weight_b = 0
    best_t, best_var = 127, -1.0
    for t in range(256):
        weight_b += hist[t]
        if weight_b == 0:
            continue
        weight_f = total - weight_b
        if weight_f == 0:
            break
        sum_b += t * hist[t]
        mean_b = sum_b / weight_b
        mean_f = (sum_all - sum_b) / weight_f
        var = weight_b * weight_f * (mean_b - mean_f) ** 2
        if var > best_var:
            best_var, best_t = var, t
    return best_t


def preprocess_for_neural_ocr(img: Image.Image) -> Image.Image:
    """Grayscale + contrast stretch; neural detectors work best without hard binarization."""
    img = _limit_size(img, max_side=settings.OCR_MAX_SIDE)
    gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
    return gray.convert("RGB")


def preprocess_for_tesseract(img: Image.Image) -> Image.Image:
    """Grayscale, contrast stretch, denoise and Otsu binarization for Tesseract."""
    img = _limit_size(img, max_side=2600, min_width=1200)
    gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
    gray = gray.filter(ImageFilter.MedianFilter(3))
    threshold = _otsu_threshold(gray)
    return gray.point(lambda p: 255 if p > threshold else 0, mode="1").convert("L")


# ---------------------------------------------------------------------------
# Engines
# ---------------------------------------------------------------------------
class OcrEngine(ABC):
    name = "none"

    @abstractmethod
    def available(self) -> bool:
        ...

    @abstractmethod
    def extract_text(self, img: Image.Image) -> OcrResult:
        ...


class NullOcrEngine(OcrEngine):
    name = "none"

    def available(self) -> bool:
        return False

    def extract_text(self, img: Image.Image) -> OcrResult:
        raise OcrUnavailableError("No OCR engine is installed; enter the receipt fields manually.")


def _group_boxes_into_lines(detections) -> List[str]:
    """
    RapidOCR returns one text box per word group. Receipts put a label and its
    value on the same row ("TOTAL ..... 303.00"), so boxes are grouped into rows
    by vertical centre and read left to right.
    """
    boxes = []
    for box, text, _score in detections:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        top, bottom = min(ys), max(ys)
        boxes.append({"cy": (top + bottom) / 2, "h": max(bottom - top, 1), "x": min(xs), "text": text})
    if not boxes:
        return []
    median_h = statistics.median(b["h"] for b in boxes)
    boxes.sort(key=lambda b: b["cy"])
    rows: List[List[dict]] = []
    for b in boxes:
        if rows and abs(b["cy"] - statistics.mean(x["cy"] for x in rows[-1])) <= median_h * 0.5:
            rows[-1].append(b)
        else:
            rows.append([b])
    return [" ".join(x["text"] for x in sorted(row, key=lambda x: x["x"])) for row in rows]


class RapidOcrEngine(OcrEngine):
    name = "rapidocr"
    _lock = threading.Lock()
    _engine = None
    _import_failed = False

    def _load(self):
        if RapidOcrEngine._engine is None and not RapidOcrEngine._import_failed:
            with RapidOcrEngine._lock:
                if RapidOcrEngine._engine is None and not RapidOcrEngine._import_failed:
                    try:
                        from rapidocr_onnxruntime import RapidOCR  # type: ignore
                        import importlib
                        options = {}
                        if settings.OCR_DET_LIMIT > 0:
                            # Detect on a smaller copy: much less memory, crops still read at full size
                            options = dict(det_model_path=None, det_limit_side_len=settings.OCR_DET_LIMIT,
                                           det_limit_type="max")
                        # RapidOCR has no thread option; cap ONNX Runtime threads while its sessions
                        # are created (one thread pool per CPU core otherwise ~doubles peak memory).
                        # Written for rapidocr-onnxruntime 1.2.3; skipped if the internals differ.
                        rapid_utils, original = None, None
                        for module_name in ("rapidocr_onnxruntime.utils", "rapidocr_onnxruntime.utils.infer_engine"):
                            try:
                                candidate = importlib.import_module(module_name)
                            except ImportError:
                                continue
                            if hasattr(candidate, "SessionOptions"):
                                rapid_utils, original = candidate, candidate.SessionOptions
                                break
                        if rapid_utils is None:
                            logger.warning("RapidOCR thread cap not applied (unexpected package layout)")

                        def limited_session_options():
                            opts = original()
                            opts.intra_op_num_threads = settings.OCR_THREADS
                            opts.inter_op_num_threads = 1
                            return opts

                        if rapid_utils is not None:
                            rapid_utils.SessionOptions = limited_session_options
                        try:
                            RapidOcrEngine._engine = RapidOCR(**options)
                        finally:
                            if rapid_utils is not None:
                                rapid_utils.SessionOptions = original
                    except Exception as exc:  # ImportError or model load failure
                        # WARNING so the reason shows in the hosting logs (e.g. Render)
                        logger.warning("RapidOCR could not be loaded: %r", exc, exc_info=True)
                        RapidOcrEngine._import_failed = True
        return RapidOcrEngine._engine

    def available(self) -> bool:
        try:
            import importlib.util
            return importlib.util.find_spec("rapidocr_onnxruntime") is not None and not RapidOcrEngine._import_failed
        except Exception:
            return False

    def extract_text(self, img: Image.Image) -> OcrResult:
        engine = self._load()
        if engine is None:
            raise OcrUnavailableError("RapidOCR could not be loaded.")
        import numpy as np  # installed with rapidocr

        start = time.perf_counter()
        prepared = preprocess_for_neural_ocr(img)
        array = np.array(prepared)[:, :, ::-1]  # RGB -> BGR as expected by OpenCV-based engines
        with RapidOcrEngine._lock:
            result, _ = engine(array)
        detections = result or []
        lines = _group_boxes_into_lines(detections)
        scores = [float(d[2]) for d in detections]
        return OcrResult(
            text="\n".join(lines),
            engine=self.name,
            mean_confidence=round(sum(scores) / len(scores), 3) if scores else None,
            elapsed_ms=int((time.perf_counter() - start) * 1000),
        )


class TesseractOcrEngine(OcrEngine):
    name = "tesseract"

    def _cmd(self) -> Optional[str]:
        return settings.TESSERACT_CMD or shutil.which("tesseract")

    def available(self) -> bool:
        try:
            import importlib.util
            return importlib.util.find_spec("pytesseract") is not None and self._cmd() is not None
        except Exception:
            return False

    def extract_text(self, img: Image.Image) -> OcrResult:
        if not self.available():
            raise OcrUnavailableError("Tesseract is not installed.")
        import pytesseract  # type: ignore

        pytesseract.pytesseract.tesseract_cmd = self._cmd()
        start = time.perf_counter()
        prepared = preprocess_for_tesseract(img)
        # psm 4: a single column of text of variable sizes, which suits receipts
        data = pytesseract.image_to_data(prepared, config="--oem 3 --psm 4", output_type=pytesseract.Output.DICT)
        lines: dict = {}
        confs = []
        for i, word in enumerate(data["text"]):
            if not word.strip():
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
            try:
                conf = float(data["conf"][i])
                if conf >= 0:
                    confs.append(conf / 100)
            except (TypeError, ValueError):
                pass
        text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
        return OcrResult(
            text=text,
            engine=self.name,
            mean_confidence=round(sum(confs) / len(confs), 3) if confs else None,
            elapsed_ms=int((time.perf_counter() - start) * 1000),
        )


def get_ocr_engine(choice: str | None = None) -> OcrEngine:
    """Return the configured engine; 'auto' prefers RapidOCR, then Tesseract, then none."""
    choice = (choice or settings.OCR_ENGINE).lower()
    if choice == "none":
        return NullOcrEngine()
    if choice == "rapidocr":
        return RapidOcrEngine()
    if choice == "tesseract":
        return TesseractOcrEngine()
    for engine in (RapidOcrEngine(), TesseractOcrEngine()):
        if engine.available():
            return engine
    return NullOcrEngine()


def extract_pdf_text(file_bytes: bytes) -> str:
    """Digital PDF receipts (e-invoices) carry a text layer that can be read without OCR."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        return "\n".join((page.extract_text() or "") for page in reader.pages[:5]).strip()
    except Exception as exc:
        logger.info("PDF text extraction failed: %s", exc)
        return ""
