import os, uuid, time, hmac
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

app = FastAPI()
KEY = os.environ.get("RELAY_SHARED_KEY", "")
MUSE2_KEY = os.environ.get("MUSE2_KEY", "")  # 뮤즈2 전용 키 (없으면 기존 키만 동작)
questions = {}
messages = []

def auth(x_api_key: str = Header(default="")):
    """맞는 키면 누구인지 돌려준다: "main"(기존 키) 또는 "muse2"(뮤즈2 전용 키)."""
    if KEY and hmac.compare_digest(x_api_key.encode(), KEY.encode()):
        return "main"
    if MUSE2_KEY and hmac.compare_digest(x_api_key.encode(), MUSE2_KEY.encode()):
        return "muse2"
    raise HTTPException(401, "bad key")

class Q(BaseModel):
    question: str
    source: str = ""
class A(BaseModel):
    answer: str
class M(BaseModel):
    sender: str
    text: str
    ts: float = 0   # 맥이 복구할 때만: 원래 시각 (기존 키만 허용)

@app.get("/healthz")
def healthz():
    return {"ok": True}

@app.get("/api/pending-count")
def pending_count():
    return {"pending": sum(1 for q in questions.values() if not q["answer"]),
            "messages": len(messages)}

@app.post("/api/questions")
def create_q(q: Q, x_api_key: str = Header(default="")):
    auth(x_api_key)
    i = uuid.uuid4().hex[:12]
    questions[i] = {"id": i, "question": q.question, "source": q.source,
                    "answer": None, "ts": time.time()}
    return {"id": i}

@app.get("/api/questions/pending")
def pending(x_api_key: str = Header(default="")):
    auth(x_api_key)
    return [q for q in questions.values() if not q["answer"]]

@app.post("/api/questions/{qid}/answer")
def answer(qid: str, a: A, x_api_key: str = Header(default="")):
    auth(x_api_key)
    if qid not in questions:
        raise HTTPException(404, "not found")
    questions[qid]["answer"] = a.answer
    return {"ok": True}

@app.get("/api/questions/{qid}")
def get_q(qid: str, x_api_key: str = Header(default="")):
    auth(x_api_key)
    if qid not in questions:
        raise HTTPException(404, "not found")
    return questions[qid]

def for_muse2(msg):
    """뮤즈2 몫: 뮤즈2가 보낸 말, 또는 앞머리에 '[뮤즈2 앞' 꼬리표가 붙은 말 (2026-12-21 대장님: 뮤즈2 앞 지시는 뮤즈2에게만)."""
    # 뮤즈1(sender muse)이 '뮤즈2 앞'이라고 중계·재전송한 말은 뮤즈2에게 넘기지 않는다 (2026-12-21: 뮤즈1 중간 전달 막기)
    return msg["sender"] == "muse2" or (msg["sender"] != "muse" and "[뮤즈2 앞" in msg["text"][:60])

@app.get("/api/rooms/muse-claude/messages")
def room_get(x_api_key: str = Header(default=""), all: int = 0):
    who = auth(x_api_key)
    if who == "muse2":
        return [m for m in messages if for_muse2(m)][-50:]   # 뮤즈2는 자기 몫만
    if all:
        return messages[-50:]                                # 맥(현황판·자동 응답)은 전부
    return [m for m in messages if not for_muse2(m)][-50:]   # 뮤즈1은 뮤즈2 몫을 안 봄

@app.post("/api/rooms/muse-claude/messages")
def room_post(m: M, x_api_key: str = Header(default="")):
    who = auth(x_api_key)
    # 뮤즈2 키로 보낸 메시지는 이름이 항상 muse2 로 찍혀 뮤즈1과 섞이지 않는다
    sender = "muse2" if who == "muse2" else m.sender
    restored = who == "main" and 0 < m.ts < time.time() + 60   # 서버가 비워졌을 때 맥 보관본에서 되살림
    msg = {"sender": sender, "text": m.text, "ts": m.ts if restored else time.time()}
    if restored and any(x["sender"] == msg["sender"] and x["text"] == msg["text"] and x["ts"] == msg["ts"] for x in messages):
        return msg   # 이미 있음
    messages.append(msg)
    if restored:
        messages.sort(key=lambda x: x["ts"])
    del messages[:-500]
    return msg
