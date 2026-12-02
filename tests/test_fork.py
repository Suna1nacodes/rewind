import os

# agent.py reads this when it is imported, so set a fake one first.
os.environ.setdefault("GEMINI_API_KEY", "test-key")

import pytest

import agent
import recorder


def fake_llm_step(run_id, idx, messages):
    """A pretend model: asks for the laptop price, then answers."""
    last = messages[-1]
    if isinstance(last["content"], str):
        blocks = [{
            "type": "tool_use",
            "id": "call_1",
            "name": "lookup_price",
            "input": {"item": "laptop"},
        }]
    else:
        result = last["content"][0]["content"]
        total = "$3,047" if "999" in result else "$347"
        blocks = [{"type": "text", "text": f"The total is {total}."}]
    messages = messages + [{"role": "assistant", "content": blocks}]
    recorder.add_step(
        run_id, idx, "llm", "fake",
        input={}, output=blocks, snapshot=messages,
    )
    return messages, blocks


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(recorder, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(agent, "llm_step", fake_llm_step)
    recorder.init_db()


def final_text(run_id):
    steps = recorder.get_steps(run_id)
    return steps[-1]["output"][0]["text"]


def test_run_records_three_steps():
    run_id = agent.run_new("What do 3 laptops cost?")
    steps = recorder.get_steps(run_id)
    assert [s["kind"] for s in steps] == ["llm", "tool", "llm"]
    assert "99" in steps[1]["output"]
    assert final_text(run_id) == "The total is $347."


def test_fork_replays_earlier_steps_for_free():
    run_id = agent.run_new("What do 3 laptops cost?")
    new_run = agent.fork(run_id, 1, "The price of laptop is $999.")
    steps = recorder.get_steps(new_run)
    assert steps[0]["replayed"] == 1
    assert steps[0]["tokens_in"] == 0
    assert steps[0]["latency_ms"] == 0


def test_fork_marks_the_edited_step():
    run_id = agent.run_new("What do 3 laptops cost?")
    new_run = agent.fork(run_id, 1, "The price of laptop is $999.")
    steps = recorder.get_steps(new_run)
    assert steps[1]["edited"] == 1
    assert steps[1]["output"] == "The price of laptop is $999."


def test_fork_changes_the_final_answer():
    run_id = agent.run_new("What do 3 laptops cost?")
    new_run = agent.fork(run_id, 1, "The price of laptop is $999.")
    assert final_text(new_run) == "The total is $3,047."
    assert final_text(run_id) == "The total is $347."


def test_fork_remembers_its_parent():
    run_id = agent.run_new("What do 3 laptops cost?")
    new_run = agent.fork(run_id, 1, "The price of laptop is $999.")
    run = recorder.get_run(new_run)
    assert run["parent_run_id"] == run_id
    assert run["forked_at_step"] == 1


def test_fork_does_not_change_the_original_run():
    run_id = agent.run_new("What do 3 laptops cost?")
    before = recorder.get_steps(run_id)
    agent.fork(run_id, 1, "The price of laptop is $999.")
    assert recorder.get_steps(run_id) == before


def test_cannot_fork_a_model_step():
    run_id = agent.run_new("What do 3 laptops cost?")
    with pytest.raises(ValueError):
        agent.fork(run_id, 0, "anything")


def test_cannot_fork_a_missing_step():
    run_id = agent.run_new("What do 3 laptops cost?")
    with pytest.raises(ValueError):
        agent.fork(run_id, 99, "anything")