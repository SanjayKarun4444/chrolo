from __future__ import annotations

from uuid import uuid4

import pytest

langchain_core = pytest.importorskip("langchain_core")
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field, PrivateAttr

from chrolo.cassette import BoundaryContext, CassetteRecorder, RecordedCallError, ReplayMismatch, ReplaySession
from chrolo.langchain_adapter import BoundaryChatModel


class FakeModel(BaseChatModel):
    _calls: int = PrivateAttr(default=0)
    _fail: bool = PrivateAttr(default=False)

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self._calls += 1
        if self._fail:
            raise RuntimeError("provider unavailable")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="ok"))])


class HumanMessageWithDefaultID(HumanMessage):
    # Exercise newer LangChain defaults even on older supported releases.
    id: str | None = Field(default_factory=lambda: f"lc_{uuid4()}")


@pytest.mark.parametrize("message_type", [HumanMessage, HumanMessageWithDefaultID])
def test_record_then_replay_never_invokes_model_again(message_type):
    model = FakeModel()
    recorder = CassetteRecorder()
    live = BoundaryChatModel(
        model, BoundaryContext.recording(recorder), "fake:stable", context={"node": "planner"}
    )
    response = live.invoke([message_type(content="hello")], temperature=0)
    trace = recorder.to_dict()

    replay_model = FakeModel()
    replay = BoundaryChatModel(
        replay_model,
        BoundaryContext.replaying(ReplaySession.from_dict(trace)),
        "fake:stable",
        context={"node": "planner"},
    )
    assert replay.invoke([message_type(content="hello")], temperature=0) == response
    assert model._calls == 1
    assert replay_model._calls == 0


@pytest.mark.parametrize("changed", [{"content": "different"}, {"id": "explicit-2"}])
def test_request_mismatch_fails_before_provider_call(changed):
    model = FakeModel()
    recorder = CassetteRecorder()
    BoundaryChatModel(model, BoundaryContext.recording(recorder), "fake:stable").invoke(
        [HumanMessage(content="hello", id="explicit-1")]
    )
    replay_model = FakeModel()
    replay = BoundaryChatModel(
        replay_model,
        BoundaryContext.replaying(ReplaySession.from_dict(recorder.to_dict())),
        "fake:stable",
    )
    with pytest.raises(ReplayMismatch, match="request differs"):
        replay.invoke([HumanMessage(**({"content": "hello", "id": "explicit-1"} | changed))])
    assert replay_model._calls == 0


@pytest.mark.parametrize("message_type", [HumanMessage, HumanMessageWithDefaultID])
def test_recorded_provider_error_replays_without_live_call(message_type):
    model = FakeModel()
    model._fail = True
    recorder = CassetteRecorder()
    live = BoundaryChatModel(model, BoundaryContext.recording(recorder), "fake:stable")
    with pytest.raises(RuntimeError, match="provider unavailable"):
        live.invoke([message_type(content="hello")])

    replay_model = FakeModel()
    replay = BoundaryChatModel(
        replay_model,
        BoundaryContext.replaying(ReplaySession.from_dict(recorder.to_dict())),
        "fake:stable",
    )
    with pytest.raises(RecordedCallError, match="provider unavailable"):
        replay.invoke([message_type(content="hello")])
    assert replay_model._calls == 0
