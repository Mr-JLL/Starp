"""FastAPI 入口：接收问题和关键词，返回回答和参考片段。"""
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, StrictStr

from document_qa import answer_document
from model_client import ModelError, ModelTimeout, ask_model

app = FastAPI()
DOCUMENT_PATH = Path(__file__).with_name("sample_handbook.md")
logger = logging.getLogger(__name__)


class AskRequest(BaseModel):
    question: StrictStr
    keyword: StrictStr


class Source(BaseModel):
    file: str
    heading_path: list[str]
    start_line: int
    end_line: int
    text: str


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    truncated: bool


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    if not request.question.strip() or not request.keyword.strip():
        raise HTTPException(status_code=400, detail="问题和关键词不能为空。")
    try:
        return answer_document(request.question, request.keyword, DOCUMENT_PATH, ask_model)
    except ModelTimeout:
        raise HTTPException(status_code=504, detail="模型服务响应超时。") from None
    except ModelError:
        raise HTTPException(status_code=502, detail="模型服务调用失败。") from None
    except (OSError, ValueError):
        logger.error("文档问答失败：请检查服务端文档、配置或片段长度。")
        raise HTTPException(status_code=500, detail="服务端文档或配置处理失败。") from None
