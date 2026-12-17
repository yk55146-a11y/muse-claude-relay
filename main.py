import os, uuid, time
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

app = FastAPI()
KEY = os.environ.get("RELAY_SHARED_KEY", "")
questions = {}
messages = []

def auth(x_api_key: str = Header(default="")):
    if not KEY or x_api_key != KEY:
        raise HTTPException(401, "bad key")

class Q(BaseModel):
    question: str
    source: str = ""
class A(BaseModel):
    answer: str
class M(BaseModel):
    sender: str
    text: str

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

@app.get("/api/rooms/muse-claude/messages")
def room_get(x_api_key: str = Header(default="")):
    auth(x_api_key)
    return messages[-50:]

@app.post("/api/rooms/muse-claude/messages")
def room_post(m: M, x_api_key: str = Header(default="")):
    auth(x_api_key)
    msg = {"sender": m.sender, "text": m.text, "ts": time.time()}
    messages.append(msg)
    return msg
