"""FastAPI 入口：接收问题和关键词，返回回答和参考片段。"""
import logging
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from pydantic import BaseModel, StrictStr

from document_qa import answer_documents
from model_client import ModelError, ModelTimeout, ask_model
from markdown_reader import read_markdown
from markdown_splitter import split_markdown
from dataclasses import asdict
from upload_file import MAX_BYTES, NameConflict, UploadError, save_upload, validate_filename

UPLOAD_DIR = Path(__file__).with_name("uploads")

app = FastAPI()
DOCUMENT_PATH = Path(__file__).with_name("sample_handbook.md")
logger = logging.getLogger(__name__)


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: StrictStr


class AskRequest(BaseModel):
    question: StrictStr
    mode: Literal["keyword", "vector"] = "keyword"
    keyword: StrictStr = ""
    filenames: list[StrictStr]
    history: list[HistoryMessage] = []


class Source(BaseModel):
    file: str
    heading_path: list[str]
    start_line: int
    end_line: int
    text: str
    score: float | None = None


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    truncated: bool


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/files")
def list_files():
    try:
        if not UPLOAD_DIR.exists():
            return {"files": []}
        names = sorted((p.name for p in UPLOAD_DIR.iterdir()
                        if not p.is_symlink() and p.is_file() and p.suffix.lower() == ".md"), key=str.casefold)
        return {"files": names}
    except OSError:
        logger.exception("读取文件列表失败")
        raise HTTPException(status_code=500, detail="文件列表加载失败。") from None


@app.get("/file")
def read_file(filename: str):
    try:
        validate_filename(filename)
        path = UPLOAD_DIR / filename
        if path.is_symlink() or not path.is_file():
            raise HTTPException(status_code=404, detail="文件不存在或读取失败。")
        return {"filename": filename, "content": path.read_text(encoding="utf-8-sig")}
    except UploadError:
        raise HTTPException(status_code=400, detail="文件名无效。") from None
    except (OSError, UnicodeError):
        logger.exception("读取文件失败")
        raise HTTPException(status_code=500, detail="文件不存在或读取失败。") from None


@app.get("/file/chunks")
def preview_chunks(filename: str):
    try:
        validate_filename(filename)
        path = UPLOAD_DIR / filename
        if path.is_symlink() or not path.is_file():
            raise HTTPException(status_code=404, detail="文件不存在或无法读取。")
        content = read_markdown(path)
        chunks = split_markdown(content)
        return {"filename": filename, "chunks": [asdict(chunk) for chunk in chunks]}
    except UploadError:
        raise HTTPException(status_code=400, detail="文件名无效。") from None
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="文件不存在或无法读取。") from None
    except ValueError:
        raise HTTPException(status_code=400, detail="文件为空或编码无效，无法切分。") from None
    except OSError:
        logger.exception("读取或切分文件失败")
        raise HTTPException(status_code=500, detail="文件读取或切分失败。") from None


@app.delete("/file")
def delete_file(filename: str):
    try:
        validate_filename(filename)
        path = UPLOAD_DIR / filename
        if path.is_symlink():
            raise HTTPException(status_code=404, detail="文件不存在。")
        path.unlink()
        return {"filename": filename, "detail": "文件已删除。"}
    except UploadError:
        raise HTTPException(status_code=400, detail="文件名无效。") from None
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="文件不存在。") from None
    except OSError:
        logger.exception("删除文件失败")
        raise HTTPException(status_code=500, detail="文件删除失败。") from None


@app.post("/upload")
async def upload(file: UploadFile = File(...), filename: str | None = Form(None)):
    try:
        content = await file.read(MAX_BYTES + 1)
        saved = save_upload(UPLOAD_DIR, filename if filename is not None else (file.filename or ""), content)
        return {"filename": saved}
    except NameConflict as exc:
        return JSONResponse(status_code=409, content={"detail": str(exc), "suggestion": exc.suggestion})
    except UploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except OSError:
        logger.exception("保存上传文件失败")
        raise HTTPException(status_code=500, detail="文件保存失败，请检查服务端状态。") from None
    finally:
        await file.close()


@app.post("/ask", response_model=AskResponse, response_model_exclude_none=True)
def ask(request: AskRequest):
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空。")
    if request.mode == "keyword" and not request.keyword.strip():
        raise HTTPException(status_code=400, detail="问题和关键词不能为空。")
    if not request.filenames:
        raise HTTPException(status_code=400, detail="请至少选择一份文件。")
    if len(set(name.casefold() for name in request.filenames)) != len(request.filenames):
        raise HTTPException(status_code=400, detail="不能重复选择同一文件。")
    paths = []
    for name in request.filenames:
        try:
            validate_filename(name)
        except UploadError:
            raise HTTPException(status_code=400, detail="文件名无效。") from None
        path = UPLOAD_DIR / name
        if path.is_symlink() or not path.is_file():
            raise HTTPException(status_code=404, detail=f"文件不存在或无法读取：{name}")
        paths.append(path)
    try:
        history = [{"role": message.role, "content": message.content} for message in request.history]
        return answer_documents(request.question, request.keyword, paths, ask_model, mode=request.mode, history=history)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="选中的文件不存在，请刷新列表后重试。") from None
    except ModelTimeout:
        raise HTTPException(status_code=504, detail="模型服务响应超时。") from None
    except ModelError:
        raise HTTPException(status_code=502, detail="模型服务调用失败。") from None
    except (OSError, ValueError):
        logger.error("文档问答失败：请检查服务端文档、配置或片段长度。")
        raise HTTPException(status_code=500, detail="服务端文档或配置处理失败。") from None
