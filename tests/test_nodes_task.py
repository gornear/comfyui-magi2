import pytest
from nodes import nodes_task


def test_raise_if_terminal_passes_succeeded():
    nodes_task.raise_if_terminal({"status": "succeeded"})


def test_raise_if_terminal_passes_running():
    nodes_task.raise_if_terminal({"status": "processing"})


def test_raise_if_terminal_raises_on_failed():
    with pytest.raises(nodes_task.TaskTerminalError) as exc:
        nodes_task.raise_if_terminal({"status": "failed", "error": {"code": "generation_failed", "message": "nope"}})
    assert "generation_failed" in str(exc.value)


def test_raise_if_terminal_raises_on_canceled():
    with pytest.raises(nodes_task.TaskTerminalError):
        nodes_task.raise_if_terminal({"status": "canceled"})


def test_task_history_node_exists():
    assert nodes_task.Magi2TaskHistory is not None
