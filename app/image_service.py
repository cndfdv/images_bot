from __future__ import annotations

import asyncio
import io
import logging
import time
from dataclasses import dataclass

import torch
from diffusers import AutoPipelineForImage2Image, AutoPipelineForText2Image
from PIL import Image

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class InferenceResult:
    image_bytes: bytes
    elapsed_seconds: float
    model_id: str


class ImageInferenceService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._text2image_pipeline = None
        self._image2image_pipeline = None
        self._text2image_lock = asyncio.Lock()
        self._image2image_lock = asyncio.Lock()
        self._inference_semaphore = asyncio.Semaphore(settings.max_concurrent_inferences)

    def _resolve_dtype(self) -> torch.dtype:
        mapping = {
            "bf16": torch.bfloat16,
            "fp16": torch.float16,
            "float16": torch.float16,
            "f16": torch.float16,
            "fp32": torch.float32,
            "float32": torch.float32,
        }
        return mapping.get(self.settings.model_dtype, torch.bfloat16)

    def _common_model_kwargs(self) -> dict:
        kwargs = {"torch_dtype": self._resolve_dtype()}
        if self.settings.model_revision:
            kwargs["revision"] = self.settings.model_revision
        if self.settings.model_variant:
            kwargs["variant"] = self.settings.model_variant
        return kwargs

    def _configure_pipeline(self, pipeline) -> None:
        if self.settings.enable_model_cpu_offload and self.settings.model_device == "cuda":
            pipeline.enable_model_cpu_offload()
        else:
            pipeline.to(self.settings.model_device)

        if self.settings.enable_attention_slicing:
            pipeline.enable_attention_slicing()
        if self.settings.enable_vae_slicing and hasattr(pipeline, "enable_vae_slicing"):
            pipeline.enable_vae_slicing()
        if self.settings.enable_vae_tiling and hasattr(pipeline, "enable_vae_tiling"):
            pipeline.enable_vae_tiling()
        if self.settings.enable_xformers and hasattr(pipeline, "enable_xformers_memory_efficient_attention"):
            try:
                pipeline.enable_xformers_memory_efficient_attention()
            except Exception:
                logger.exception("Failed to enable xFormers memory efficient attention")

        pipeline.set_progress_bar_config(disable=True)

    def _load_text2image_pipeline_sync(self):
        model_id = self.settings.text2image_model_id or self.settings.model_id
        if not model_id:
            raise RuntimeError("TEXT2IMAGE model id is not configured in .env")

        logger.info("Loading text-to-image pipeline for model %s", model_id)
        pipeline = AutoPipelineForText2Image.from_pretrained(model_id, **self._common_model_kwargs())
        self._configure_pipeline(pipeline)
        return pipeline

    def _load_image2image_pipeline_sync(self):
        model_id = self.settings.image2image_model_id or self.settings.model_id
        if not model_id:
            raise RuntimeError("IMAGE2IMAGE model id is not configured in .env")

        logger.info("Loading image-to-image pipeline for model %s", model_id)
        pipeline = AutoPipelineForImage2Image.from_pretrained(model_id, **self._common_model_kwargs())
        self._configure_pipeline(pipeline)
        return pipeline

    async def get_text2image_pipeline(self):
        if self._text2image_pipeline is None:
            async with self._text2image_lock:
                if self._text2image_pipeline is None:
                    self._text2image_pipeline = await asyncio.to_thread(self._load_text2image_pipeline_sync)
        return self._text2image_pipeline

    async def get_image2image_pipeline(self):
        if self._image2image_pipeline is None:
            async with self._image2image_lock:
                if self._image2image_pipeline is None:
                    self._image2image_pipeline = await asyncio.to_thread(self._load_image2image_pipeline_sync)
        return self._image2image_pipeline

    def _serialize_image(self, image: Image.Image) -> bytes:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    def _generate_sync(self, pipeline, prompt: str) -> InferenceResult:
        started_at = time.perf_counter()
        result = pipeline(
            prompt=prompt,
            width=self.settings.default_width,
            height=self.settings.default_height,
            num_inference_steps=self.settings.default_num_inference_steps,
            guidance_scale=self.settings.default_guidance_scale,
        )
        image = result.images[0]
        return InferenceResult(
            image_bytes=self._serialize_image(image),
            elapsed_seconds=time.perf_counter() - started_at,
            model_id=self.settings.text2image_model_id or self.settings.model_id,
        )

    def _edit_sync(self, pipeline, prompt: str, image_bytes: bytes) -> InferenceResult:
        started_at = time.perf_counter()
        source_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        result = pipeline(
            prompt=prompt,
            image=source_image,
            strength=self.settings.default_edit_strength,
            num_inference_steps=self.settings.default_num_inference_steps,
            guidance_scale=self.settings.default_guidance_scale,
        )
        image = result.images[0]
        return InferenceResult(
            image_bytes=self._serialize_image(image),
            elapsed_seconds=time.perf_counter() - started_at,
            model_id=self.settings.image2image_model_id or self.settings.model_id,
        )

    async def generate(self, prompt: str) -> InferenceResult:
        async with self._inference_semaphore:
            pipeline = await self.get_text2image_pipeline()
            return await asyncio.to_thread(self._generate_sync, pipeline, prompt)

    async def edit(self, prompt: str, image_bytes: bytes) -> InferenceResult:
        async with self._inference_semaphore:
            pipeline = await self.get_image2image_pipeline()
            return await asyncio.to_thread(self._edit_sync, pipeline, prompt, image_bytes)

