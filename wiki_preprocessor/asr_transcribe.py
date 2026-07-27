import requests
import urllib3
urllib3.disable_warnings()
_orig_send = requests.Session.send
def _patched_send(self, request, **kwargs):
    kwargs['verify'] = False
    return _orig_send(self, request, **kwargs)
requests.Session.send = _patched_send

import logging
from pathlib import Path

logger = logging.getLogger("wiki_preprocessor.asr")

_model = None


def transcribe(audio_path: str, use_gpu: bool = True) -> str:
    """Transcribe audio file, return plain text."""
    global _model
    if _model is None:
        from funasr import AutoModel

        device = "cuda" if use_gpu else "cpu"
        try:
            _model = AutoModel(
                model="iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
                vad_model="fsmn-vad",
                punc_model="ct-punc",
                disable_update=True,
                device=device,
            )
            logger.info("ASR model (paraformer-large) loaded successfully")
        except Exception as e:
            logger.warning(f"Primary ASR model failed: {e}, falling back to SenseVoiceSmall")
            _model = AutoModel(
                model="iic/SenseVoiceSmall",
                disable_update=True,
                device=device,
            )
            logger.info("ASR model (SenseVoiceSmall fallback) loaded")

    result = _model.generate(input=str(Path(audio_path).resolve()))
    return _extract_text(result)


def _extract_text(result) -> str:
    """Extract plain text from FunASR result, joining segments."""
    texts = []
    for item in result:
        if isinstance(item, dict) and item.get("text"):
            texts.append(item["text"])
    return "\n\n".join(texts)


def transcribe_with_timestamps(audio_path: str, use_gpu: bool = True) -> list[dict]:
    """Transcribe audio file with timestamps.

    Returns:
        List of segments with timestamp info:
        [{"start": 0.0, "end": 2.5, "text": "第一句"}, ...]
    """
    global _model
    if _model is None:
        from funasr import AutoModel

        device = "cuda" if use_gpu else "cpu"
        try:
            _model = AutoModel(
                model="iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
                vad_model="fsmn-vad",
                punc_model="ct-punc",
                disable_update=True,
                device=device,
            )
            logger.info("ASR model (paraformer-large) loaded successfully")
        except Exception as e:
            logger.warning(f"Primary ASR model failed: {e}, falling back to SenseVoiceSmall")
            _model = AutoModel(
                model="iic/SenseVoiceSmall",
                disable_update=True,
                device=device,
            )
            logger.info("ASR model (SenseVoiceSmall fallback) loaded")

    result = _model.generate(input=str(Path(audio_path).resolve()))
    return _extract_timestamps(result)


def _extract_timestamps(result) -> list[dict]:
    """Extract segments with timestamps from FunASR result.

    FunASR 返回格式：
    - 'sentences': [{"start": ms, "end": ms, "text": "..."}] (句子级，优先使用)
    - 'timestamp': [[start_ms, end_ms], ...] (字符级，需转换为句子级)
    - 'text': 完整文本

    Returns:
        [{"start": 秒, "end": 秒, "text": "句子"}, ...]
    """
    segments = []
    for item in result:
        if isinstance(item, dict):
            # 优先使用 sentences 字段（句子级时间戳）
            if "sentences" in item and item["sentences"]:
                for sent in item["sentences"]:
                    if isinstance(sent, dict):
                        segments.append({
                            "start": sent.get("start", 0) / 1000.0,  # 毫秒转秒
                            "end": sent.get("end", 0) / 1000.0,
                            "text": sent.get("text", ""),
                        })
                logger.info(f"Extracted {len(segments)} segments from 'sentences' field")
                continue

            # 备选：使用 timestamp 字段（字符级时间戳，需转换为句子级）
            timestamps = item.get("timestamp", [])
            text = item.get("text", "")

            if timestamps and text:
                # timestamp 是 [[start_ms, end_ms], ...] 格式
                # 需要按标点分割文本，并计算对应时间戳
                segments = _convert_char_timestamps_to_sentences(timestamps, text)
                logger.info(f"Converted {len(timestamps)} char timestamps to {len(segments)} sentence segments")

    return segments


def _convert_char_timestamps_to_sentences(timestamps: list, text: str) -> list[dict]:
    """Convert character-level timestamps to sentence-level segments.

    Args:
        timestamps: [[start_ms, end_ms], ...] for each character
        text: Full transcription text

    Returns:
        [{"start": seconds, "end": seconds, "text": "sentence"}, ...]
    """
    import re

    # 按标点符号分割句子（中文和英文标点）
    # 匹配：句号、问号、感叹号、逗号、分号等作为分割点
    pattern = r'([^。！？；，\n]+[。！？；，\n]?)'
    sentences = re.findall(pattern, text)

    # 如果没有有效分割，将整个文本作为一个句子
    if not sentences:
        sentences = [text.strip()]

    segments = []
    char_idx = 0

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue

        sent_len = len(sent)

        # 确保索引不超出范围
        if char_idx + sent_len > len(timestamps):
            sent_len = len(timestamps) - char_idx
            if sent_len <= 0:
                break

        # 获取句子的时间戳范围
        start_ts = timestamps[char_idx]
        end_ts = timestamps[char_idx + sent_len - 1]

        # 处理时间戳格式
        if isinstance(start_ts, list) and len(start_ts) >= 2:
            start_ms = start_ts[0]
        else:
            start_ms = start_ts if isinstance(start_ts, (int, float)) else 0

        if isinstance(end_ts, list) and len(end_ts) >= 2:
            end_ms = end_ts[1]
        else:
            end_ms = end_ts if isinstance(end_ts, (int, float)) else start_ms

        segments.append({
            "start": start_ms / 1000.0,  # 毫秒转秒
            "end": end_ms / 1000.0,
            "text": sent,
        })

        char_idx += sent_len

    return segments


def timestamps_to_plain_text(segments: list[dict]) -> str:
    """Convert timestamped segments to plain text."""
    return "\n".join(seg["text"] for seg in segments if seg["text"])
