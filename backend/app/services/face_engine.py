from __future__ import annotations

import base64
import logging
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
import onnxruntime as ort

from app.config import settings

logger = logging.getLogger(__name__)

# Official InsightFace buffalo_l model pack (SCRFD det_10g + ArcFace w600k_r50)
BUFFALO_L_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"

# Canonical 5-point ArcFace alignment template (112x112)
ARCFACE_DST = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


@dataclass
class DetectedFace:
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2
    det_score: float
    landmarks: np.ndarray  # (5, 2)
    embedding: np.ndarray  # (512,) L2-normalized float32
    quality: float  # 0.0 - 1.0 composite quality metric
    crop_bgr: np.ndarray | None = None


def _distance2bbox(points: np.ndarray, distance: np.ndarray) -> np.ndarray:
    x1 = points[:, 0] - distance[:, 0]
    y1 = points[:, 1] - distance[:, 1]
    x2 = points[:, 0] + distance[:, 2]
    y2 = points[:, 1] + distance[:, 3]
    return np.stack([x1, y1, x2, y2], axis=-1)


def _distance2kps(points: np.ndarray, distance: np.ndarray) -> np.ndarray:
    preds = []
    for i in range(0, distance.shape[1], 2):
        px = points[:, 0] + distance[:, i]
        py = points[:, 1] + distance[:, i + 1]
        preds.append(px)
        preds.append(py)
    return np.stack(preds, axis=-1)


def _nms(dets: np.ndarray, thresh: float = 0.4) -> list[int]:
    x1 = dets[:, 0]
    y1 = dets[:, 1]
    x2 = dets[:, 2]
    y2 = dets[:, 3]
    scores = dets[:, 4]

    areas = (x2 - x1 + 1.0) * (y2 - y1 + 1.0)
    order = scores.argsort()[::-1]

    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])

        w = np.maximum(0.0, xx2 - xx1 + 1.0)
        h = np.maximum(0.0, yy2 - yy1 + 1.0)
        inter = w * h
        ovr = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)

        inds = np.where(ovr <= thresh)[0]
        order = order[inds + 1]
    return keep


def _align_face(image_bgr: np.ndarray, landmarks: np.ndarray, image_size: int = 112) -> np.ndarray:
    """Warp detected face into canonical ArcFace orientation using 5 facial landmarks."""
    dst = ARCFACE_DST.copy()
    if image_size != 112:
        dst *= image_size / 112.0
    m, _ = cv2.estimateAffinePartial2D(landmarks.astype(np.float32), dst, method=cv2.LMEDS)
    if m is None:
        # Fallback to bounding crop around landmarks
        xs, ys = landmarks[:, 0], landmarks[:, 1]
        pad = max(xs.max() - xs.min(), ys.max() - ys.min()) * 0.6
        h, w = image_bgr.shape[:2]
        x1 = int(max(0, xs.min() - pad))
        y1 = int(max(0, ys.min() - pad))
        x2 = int(min(w, xs.max() + pad))
        y2 = int(min(h, ys.max() + pad))
        crop = image_bgr[y1:y2, x1:x2]
        if crop.size == 0:
            crop = image_bgr
        return cv2.resize(crop, (image_size, image_size), interpolation=cv2.INTER_LINEAR)
    return cv2.warpAffine(image_bgr, m, (image_size, image_size), borderValue=0.0)


def _compute_quality(det_score: float, bbox: tuple[float, float, float, float], aligned_bgr: np.ndarray) -> float:
    """Estimate face detection quality from confidence, resolution, and sharpness."""
    x1, y1, x2, y2 = bbox
    face_min_dim = max(1.0, min(x2 - x1, y2 - y1))
    size_score = float(np.clip((face_min_dim - 24.0) / 140.0, 0.0, 1.0))

    gray = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2GRAY)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    sharp_score = float(np.clip(lap_var / 250.0, 0.0, 1.0))

    quality = 0.50 * float(det_score) + 0.30 * size_score + 0.20 * sharp_score
    return round(float(np.clip(quality, 0.0, 1.0)), 4)


def decode_image_bytes(image_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes into BGR numpy array, respecting EXIF orientation."""
    if not image_bytes:
        raise ValueError("Empty image payload.")
    try:
        from io import BytesIO
        from PIL import Image, ImageOps

        pil_img = Image.open(BytesIO(image_bytes))
        pil_img = ImageOps.exif_transpose(pil_img)
        if pil_img.mode != "RGB":
            pil_img = pil_img.convert("RGB")
        rgb = np.array(pil_img)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Unable to decode image. Supported formats: JPEG, PNG, WebP.")
        return img


def encode_crop_data_url(image_bgr: np.ndarray, bbox: tuple[float, float, float, float], size: int = 128) -> str:
    h, w = image_bgr.shape[:2]
    x1, y1, x2, y2 = bbox
    bw, bh = x2 - x1, y2 - y1
    pad_x, pad_y = bw * 0.22, bh * 0.22
    cx1 = int(max(0, x1 - pad_x))
    cy1 = int(max(0, y1 - pad_y))
    cx2 = int(min(w, x2 + pad_x))
    cy2 = int(min(h, y2 + pad_y))
    crop = image_bgr[cy1:cy2, cx1:cx2]
    if crop.size == 0:
        crop = image_bgr
    crop_resized = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", crop_resized, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        return ""
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    na = np.linalg.norm(a)
    nb = np.linalg.norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class FaceEngine:
    """SCRFD face detector + 5-point landmark aligner + ArcFace 512-d embedder via ONNXRuntime."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._initialized = False
        self._det_session: ort.InferenceSession | None = None
        self._rec_session: ort.InferenceSession | None = None
        self._det_input_name: str = ""
        self._rec_input_name: str = ""
        self._det_input_size: tuple[int, int] = (640, 640)
        self._fmc: int = 3
        self._feat_stride_fpn: list[int] = [8, 16, 32]
        self._num_anchors: int = 2
        self._use_kps: bool = True
        self._center_cache: dict[tuple[int, int, int], np.ndarray] = {}
        self.model_name: str = f"InsightFace/{settings.FACE_MODEL_PACK} (SCRFD + ArcFace R50)"

    @property
    def is_ready(self) -> bool:
        return self._initialized

    def ensure_models_downloaded(self) -> tuple[Path, Path]:
        models_root = Path(settings.MODELS_DIR) / settings.FACE_MODEL_PACK
        models_root.mkdir(parents=True, exist_ok=True)
        det_path = models_root / settings.FACE_DET_MODEL_NAME
        rec_path = models_root / settings.FACE_REC_MODEL_NAME

        if det_path.exists() and rec_path.exists():
            return det_path, rec_path

        zip_path = Path(settings.MODELS_DIR) / f"{settings.FACE_MODEL_PACK}.zip"
        part_path = Path(settings.MODELS_DIR) / f"{settings.FACE_MODEL_PACK}.zip.part"
        logger.info("Downloading InsightFace %s ONNX models from %s ...", settings.FACE_MODEL_PACK, BUFFALO_L_URL)
        if part_path.exists():
            part_path.unlink(missing_ok=True)
        urllib.request.urlretrieve(BUFFALO_L_URL, str(part_path))
        part_path.replace(zip_path)

        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.namelist():
                base = Path(member).name
                if base in {settings.FACE_DET_MODEL_NAME, settings.FACE_REC_MODEL_NAME}:
                    target = models_root / base
                    with zf.open(member) as src, open(target, "wb") as dst:
                        dst.write(src.read())

        try:
            zip_path.unlink(missing_ok=True)
        except OSError:
            pass

        if not (det_path.exists() and rec_path.exists()):
            raise RuntimeError(
                f"Failed to locate {settings.FACE_DET_MODEL_NAME} and {settings.FACE_REC_MODEL_NAME} "
                f"after extracting {settings.FACE_MODEL_PACK}.zip"
            )
        logger.info("InsightFace models ready at %s", models_root)
        return det_path, rec_path

    def initialize(self) -> None:
        if self._initialized:
            return
        with self._lock:
            if self._initialized:
                return
            det_path, rec_path = self.ensure_models_downloaded()
            providers = ["CPUExecutionProvider"]
            available = ort.get_available_providers()
            if "CUDAExecutionProvider" in available:
                providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]

            opts = ort.SessionOptions()
            opts.log_severity_level = 3

            self._det_session = ort.InferenceSession(str(det_path), sess_options=opts, providers=providers)
            self._rec_session = ort.InferenceSession(str(rec_path), sess_options=opts, providers=providers)

            self._det_input_name = self._det_session.get_inputs()[0].name
            self._rec_input_name = self._rec_session.get_inputs()[0].name

            num_outputs = len(self._det_session.get_outputs())
            if num_outputs == 6:
                self._fmc = 3
                self._feat_stride_fpn = [8, 16, 32]
                self._num_anchors = 2
                self._use_kps = False
            elif num_outputs == 9:
                self._fmc = 3
                self._feat_stride_fpn = [8, 16, 32]
                self._num_anchors = 2
                self._use_kps = True
            elif num_outputs == 10:
                self._fmc = 5
                self._feat_stride_fpn = [8, 16, 32, 64, 128]
                self._num_anchors = 1
                self._use_kps = False
            elif num_outputs == 15:
                self._fmc = 5
                self._feat_stride_fpn = [8, 16, 32, 64, 128]
                self._num_anchors = 1
                self._use_kps = True

            self._initialized = True
            logger.info(
                "FaceEngine initialized (%s) providers=%s det_outputs=%d",
                self.model_name,
                self._det_session.get_providers(),
                num_outputs,
            )

    def _get_anchor_centers(self, height: int, width: int, stride: int) -> np.ndarray:
        key = (height, width, stride)
        if key in self._center_cache:
            return self._center_cache[key]
        anchor_centers = np.stack(np.mgrid[:height, :width][::-1], axis=-1).astype(np.float32)
        anchor_centers = (anchor_centers * stride).reshape((-1, 2))
        if self._num_anchors > 1:
            anchor_centers = np.stack([anchor_centers] * self._num_anchors, axis=1).reshape((-1, 2))
        if len(self._center_cache) < 64:
            self._center_cache[key] = anchor_centers
        return anchor_centers

    def detect_raw(
        self,
        image_bgr: np.ndarray,
        conf_threshold: float | None = None,
        nms_threshold: float = 0.4,
    ) -> tuple[np.ndarray, np.ndarray | None]:
        """Run SCRFD detection. Returns (bboxes[N,5], landmarks[N,5,2]|None)."""
        self.initialize()
        assert self._det_session is not None

        thresh = conf_threshold if conf_threshold is not None else settings.DETECTION_CONFIDENCE_THRESHOLD
        input_w, input_h = self._det_input_size
        orig_h, orig_w = image_bgr.shape[:2]

        im_ratio = float(orig_h) / float(orig_w)
        model_ratio = float(input_h) / float(input_w)
        if im_ratio > model_ratio:
            new_h = input_h
            new_w = int(new_h / im_ratio)
        else:
            new_w = input_w
            new_h = int(new_w * im_ratio)
        det_scale = float(new_h) / float(orig_h)

        resized = cv2.resize(image_bgr, (new_w, new_h))
        canvas = np.zeros((input_h, input_w, 3), dtype=np.uint8)
        canvas[:new_h, :new_w, :] = resized

        blob = cv2.dnn.blobFromImage(
            canvas,
            scalefactor=1.0 / 128.0,
            size=(input_w, input_h),
            mean=(127.5, 127.5, 127.5),
            swapRB=True,
        )

        net_outs = self._det_session.run(None, {self._det_input_name: blob})

        scores_list: list[np.ndarray] = []
        bboxes_list: list[np.ndarray] = []
        kpss_list: list[np.ndarray] = []

        for idx, stride in enumerate(self._feat_stride_fpn):
            scores = net_outs[idx]
            bbox_preds = net_outs[idx + self._fmc] * stride
            kps_preds = net_outs[idx + self._fmc * 2] * stride if self._use_kps else None

            if scores.ndim == 3:
                scores = scores[0]
            if bbox_preds.ndim == 3:
                bbox_preds = bbox_preds[0]
            if kps_preds is not None and kps_preds.ndim == 3:
                kps_preds = kps_preds[0]

            fm_h = input_h // stride
            fm_w = input_w // stride
            anchor_centers = self._get_anchor_centers(fm_h, fm_w, stride)

            pos_inds = np.where(scores.reshape(-1) >= thresh)[0]
            if pos_inds.size == 0:
                continue

            pos_scores = scores.reshape(-1, 1)[pos_inds]
            bboxes = _distance2bbox(anchor_centers[pos_inds], bbox_preds[pos_inds])
            scores_list.append(pos_scores)
            bboxes_list.append(bboxes)

            if self._use_kps and kps_preds is not None:
                kpss = _distance2kps(anchor_centers[pos_inds], kps_preds[pos_inds])
                kpss = kpss.reshape((kpss.shape[0], -1, 2))
                kpss_list.append(kpss)

        if not scores_list:
            return np.zeros((0, 5), dtype=np.float32), None

        scores = np.vstack(scores_list)
        bboxes = np.vstack(bboxes_list) / det_scale
        pre_det = np.hstack((bboxes, scores)).astype(np.float32)

        order = scores.ravel().argsort()[::-1]
        pre_det = pre_det[order, :]
        keep = _nms(pre_det, thresh=nms_threshold)
        det = pre_det[keep, :]

        # Clip boxes to image bounds
        det[:, 0] = np.clip(det[:, 0], 0, orig_w)
        det[:, 1] = np.clip(det[:, 1], 0, orig_h)
        det[:, 2] = np.clip(det[:, 2], 0, orig_w)
        det[:, 3] = np.clip(det[:, 3], 0, orig_h)

        kpss_out: np.ndarray | None = None
        if self._use_kps and kpss_list:
            kpss_all = np.vstack(kpss_list) / det_scale
            kpss_all = kpss_all[order, :, :]
            kpss_out = kpss_all[keep, :, :]

        return det, kpss_out

    def compute_embedding(self, aligned_bgr: np.ndarray) -> np.ndarray:
        """Compute L2-normalized 512-d ArcFace embedding from a 112x112 aligned face."""
        self.initialize()
        assert self._rec_session is not None
        blob = cv2.dnn.blobFromImage(
            aligned_bgr,
            scalefactor=1.0 / 127.5,
            size=(112, 112),
            mean=(127.5, 127.5, 127.5),
            swapRB=True,
        )
        feat = self._rec_session.run(None, {self._rec_input_name: blob})[0][0].astype(np.float32)
        norm = np.linalg.norm(feat)
        if norm > 0:
            feat = feat / norm
        return feat

    def detect_and_embed(
        self,
        image_bgr: np.ndarray,
        *,
        conf_threshold: float | None = None,
        include_crop: bool = False,
    ) -> list[DetectedFace]:
        det, kpss = self.detect_raw(image_bgr, conf_threshold=conf_threshold)
        faces: list[DetectedFace] = []
        for i in range(det.shape[0]):
            x1, y1, x2, y2, score = [float(v) for v in det[i]]
            if x2 - x1 < 12 or y2 - y1 < 12:
                continue
            if kpss is not None:
                landmarks = kpss[i]
                aligned = _align_face(image_bgr, landmarks, 112)
            else:
                landmarks = np.array(
                    [
                        [x1 + 0.3 * (x2 - x1), y1 + 0.38 * (y2 - y1)],
                        [x1 + 0.7 * (x2 - x1), y1 + 0.38 * (y2 - y1)],
                        [x1 + 0.5 * (x2 - x1), y1 + 0.56 * (y2 - y1)],
                        [x1 + 0.35 * (x2 - x1), y1 + 0.76 * (y2 - y1)],
                        [x1 + 0.65 * (x2 - x1), y1 + 0.76 * (y2 - y1)],
                    ],
                    dtype=np.float32,
                )
                crop = image_bgr[int(y1) : int(y2), int(x1) : int(x2)]
                aligned = cv2.resize(crop, (112, 112), interpolation=cv2.INTER_LINEAR)

            embedding = self.compute_embedding(aligned)
            quality = _compute_quality(score, (x1, y1, x2, y2), aligned)
            faces.append(
                DetectedFace(
                    bbox=(round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)),
                    det_score=round(score, 4),
                    landmarks=landmarks,
                    embedding=embedding,
                    quality=quality,
                    crop_bgr=aligned if include_crop else None,
                )
            )
        # Sort largest/most prominent faces first for deterministic selection
        faces.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
        return faces


_face_engine: FaceEngine | None = None
_face_engine_lock = Lock()


def get_face_engine() -> FaceEngine:
    global _face_engine
    if _face_engine is None:
        with _face_engine_lock:
            if _face_engine is None:
                _face_engine = FaceEngine()
    return _face_engine
