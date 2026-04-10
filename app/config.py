from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    bot_token: str
    parse_mode: str
    log_db_path: str
    log_level: str
    healthcheck_host: str
    healthcheck_port: int
    model_id: str
    text2image_model_id: str | None
    image2image_model_id: str | None
    model_backend: str
    gguf_repo_id: str | None
    gguf_filename: str | None
    model_revision: str | None
    model_variant: str | None
    model_dtype: str
    model_device: str
    enable_model_cpu_offload: bool
    enable_attention_slicing: bool
    enable_vae_slicing: bool
    enable_vae_tiling: bool
    enable_xformers: bool
    max_concurrent_inferences: int
    default_width: int
    default_height: int
    default_num_inference_steps: int
    default_guidance_scale: float
    default_edit_strength: float
    default_seed: int | None
    hf_token: str | None


def load_settings() -> Settings:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("BOT_TOKEN is not set. Fill in .env before запуском.")

    return Settings(
        bot_token=bot_token,
        parse_mode=os.getenv("BOT_PARSE_MODE", "HTML"),
        log_db_path=os.getenv("LOG_DB_PATH", "data/requests.db"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        healthcheck_host=os.getenv("HEALTHCHECK_HOST", "0.0.0.0"),
        healthcheck_port=int(os.getenv("HEALTHCHECK_PORT", "8080")),
        model_id=os.getenv("MODEL_ID", "").strip(),
        text2image_model_id=os.getenv("TEXT2IMAGE_MODEL_ID", "").strip() or None,
        image2image_model_id=os.getenv("IMAGE2IMAGE_MODEL_ID", "").strip() or None,
        model_backend=os.getenv("MODEL_BACKEND", "auto").strip().lower(),
        gguf_repo_id=os.getenv("GGUF_REPO_ID", "").strip() or None,
        gguf_filename=os.getenv("GGUF_FILENAME", "").strip() or None,
        model_revision=os.getenv("MODEL_REVISION", "").strip() or None,
        model_variant=os.getenv("MODEL_VARIANT", "").strip() or None,
        model_dtype=os.getenv("MODEL_DTYPE", "bf16").strip().lower(),
        model_device=os.getenv("MODEL_DEVICE", "cuda").strip().lower(),
        enable_model_cpu_offload=_get_bool("ENABLE_MODEL_CPU_OFFLOAD", False),
        enable_attention_slicing=_get_bool("ENABLE_ATTENTION_SLICING", False),
        enable_vae_slicing=_get_bool("ENABLE_VAE_SLICING", False),
        enable_vae_tiling=_get_bool("ENABLE_VAE_TILING", False),
        enable_xformers=_get_bool("ENABLE_XFORMERS", False),
        max_concurrent_inferences=int(os.getenv("MAX_CONCURRENT_INFERENCES", "1")),
        default_width=int(os.getenv("DEFAULT_WIDTH", "1024")),
        default_height=int(os.getenv("DEFAULT_HEIGHT", "1024")),
        default_num_inference_steps=int(os.getenv("DEFAULT_NUM_INFERENCE_STEPS", "4")),
        default_guidance_scale=float(os.getenv("DEFAULT_GUIDANCE_SCALE", "4.0")),
        default_edit_strength=float(os.getenv("DEFAULT_EDIT_STRENGTH", "0.75")),
        default_seed=int(os.getenv("DEFAULT_SEED", "0"))
        if os.getenv("DEFAULT_SEED")
        else None,
        hf_token=os.getenv("HF_TOKEN", "").strip() or None,
    )


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
