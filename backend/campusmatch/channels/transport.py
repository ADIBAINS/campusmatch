import json
from typing import Protocol


class ChatTransport(Protocol):
    def send(self, chat_id: int, part: dict) -> None: ...
    def typing(self, chat_id: int) -> None: ...
    def answer(self, callback_id: str, text: str = "") -> None: ...


class CliSimulatorTransport:
    def __init__(self, stdin, stdout):
        self.stdin = stdin
        self.stdout = stdout
        self.last_message = 0

    def emit(self, event):
        print(json.dumps(event, ensure_ascii=False), file=self.stdout, flush=True)

    def send(self, chat_id, part):
        if "edit" not in part:
            self.last_message += 1
        self.emit(
            {
                "chat_id": chat_id,
                "message_id": part.get("edit", self.last_message),
                **part,
            }
        )

    def typing(self, chat_id):
        self.emit({"chat_id": chat_id, "action": "typing"})

    def answer(self, callback_id, text=""):
        self.emit({"callback_id": callback_id, "notice": text})
