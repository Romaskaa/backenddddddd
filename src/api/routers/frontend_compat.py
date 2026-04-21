from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from src.api.routers.vk import _build_text_ai_client
from src.api.routers.vk_knowledge import vk_upload_knowledge_file
from src.api.services.vk_knowledge import VKKnowledgeStore

router = APIRouter(tags=["Frontend Compatibility"])

_KNOWLEDGE_STORE = VKKnowledgeStore()
_CHAT_HISTORY: dict[str, list[dict[str, str]]] = defaultdict(list)
_CHAT_LOCK = threading.Lock()


class CompatChatRequest(BaseModel):
    generation_id: str | None = None
    role: str | None = "user"
    text: str


def _not_implemented(endpoint_name: str) -> None:
    raise HTTPException(
        status_code=501,
        detail=f"{endpoint_name} is not implemented in this backend service",
    )


def _fallback_chat_answer(query: str, snippets: list[dict[str, Any]]) -> str:
    clean_query = " ".join((query or "").split()).strip()
    if not snippets:
        return (
            "No relevant data was found in the knowledge base for this query. "
            "Upload files to /generate/content and try again."
        )
    top = snippets[0]
    title = str(top.get("title") or top.get("filename") or "knowledge base").strip()
    snippet = str(top.get("snippet") or "").strip()
    if len(snippet) > 1200:
        snippet = snippet[:1200].rstrip() + "..."
    if clean_query:
        return (
            f"Based on '{title}', here is the most relevant context for '{clean_query}':\n\n"
            f"{snippet}"
        )
    return f"Based on '{title}', here is relevant context:\n\n{snippet}"


def _build_chat_prompt(
    *,
    query: str,
    snippets: list[dict[str, Any]],
    history: list[dict[str, str]],
) -> str:
    blocks: list[str] = []
    for item in snippets:
        title = str(item.get("title") or item.get("filename") or "Document").strip()
        snippet = str(item.get("snippet") or "").strip()
        if not snippet:
            continue
        blocks.append(f"[{title}]\n{snippet}")
    context = "\n\n".join(blocks).strip() or "No context found."

    rendered_history: list[str] = []
    for message in history[-6:]:
        role = str(message.get("role") or "user").strip()
        text = str(message.get("text") or "").strip()
        if text:
            rendered_history.append(f"{role}: {text}")
    history_text = "\n".join(rendered_history).strip() or "No prior messages."

    return (
        "You are a knowledge-base assistant. "
        "Use only the provided context when possible. "
        "If context is missing, say so briefly.\n\n"
        f"Chat history:\n{history_text}\n\n"
        f"Context:\n{context}\n\n"
        f"User question:\n{query}"
    )


@router.post("/api/v1/upload")
def compat_upload(file: UploadFile = File(...)):
    # Reuse existing knowledge upload workflow.
    response = vk_upload_knowledge_file(file=file, name=None, language="ru", image_caption=None)
    return {"ok": True, "item": response.item.model_dump(mode="json")}


@router.get("/api/v1/knowledge-base/files")
def compat_knowledge_files():
    active = _KNOWLEDGE_STORE.get_active() or {}
    documents = active.get("documents") or []
    files: list[dict[str, str]] = []
    for document in documents:
        source_type = str(document.get("source_type") or "").strip().lower()
        if source_type == "text":
            continue
        name = str(document.get("filename") or document.get("title") or "document").strip()
        link = str(document.get("asset_path") or document.get("filename") or "").strip()
        files.append({"name": name, "link": link})
    return {"files": files}


@router.post("/api/v1/chat")
def compat_chat(payload: CompatChatRequest):
    question = " ".join((payload.text or "").split()).strip()
    if not question:
        raise HTTPException(status_code=400, detail="text is required")

    generation_id = " ".join((payload.generation_id or "").split()).strip() or "default"
    role = " ".join((payload.role or "user").split()).strip() or "user"

    with _CHAT_LOCK:
        history = list(_CHAT_HISTORY[generation_id])
        history.append({"role": role, "text": question})
        _CHAT_HISTORY[generation_id] = history

    snippets = _KNOWLEDGE_STORE.retrieve_relevant(
        query=question,
        max_chunks=5,
        max_chars=5000,
    )

    answer = ""
    try:
        client, _, _, _ = _build_text_ai_client(None)
        chat_fn = getattr(client, "_chat", None)
        if callable(chat_fn):
            answer = str(
                chat_fn(
                    _build_chat_prompt(
                        query=question,
                        snippets=snippets,
                        history=history,
                    )
                )
                or ""
            ).strip()
    except Exception:
        answer = ""

    if not answer:
        answer = _fallback_chat_answer(question, snippets)

    with _CHAT_LOCK:
        _CHAT_HISTORY[generation_id].append({"role": "assistant", "text": answer})

    return {"text": answer}


@router.post("/api/v1/chat/reset")
def compat_chat_reset():
    with _CHAT_LOCK:
        _CHAT_HISTORY.clear()
    return {"ok": True}


@router.get("/api/v1/seo/{user_id}")
def compat_seo_not_implemented(user_id: str):
    _not_implemented("/api/v1/seo")


@router.get("/api/v1/aio/{generation_id}")
def compat_aio_not_implemented(generation_id: str):
    _not_implemented("/api/v1/aio")


@router.get("/api/v1/results")
def compat_results_not_implemented():
    _not_implemented("/api/v1/results")


@router.post("/api/v1/relinking/check")
def compat_relinking_check_not_implemented():
    _not_implemented("/api/v1/relinking/check")


@router.get("/api/v1/relinking/history")
def compat_relinking_history_not_implemented():
    _not_implemented("/api/v1/relinking/history")
