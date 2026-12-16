"""Streamlit web UI for the Student Helper Agent.

Run locally:
    streamlit run streamlit_app.py

The chat, memory, tools, and structured study plans are the same code the CLI
uses; this file only adds a browser interface. On Streamlit Community Cloud,
add ``OPENAI_API_KEY`` and ``MODEL_NAME`` in the app's Secrets settings.
"""

from __future__ import annotations

import json
import os
import uuid

import streamlit as st

from agent import (
    build_chat_agent,
    build_checkpointer,
    build_study_plan_agent,
    extract_text_response,
    make_thread_config,
)
from config import get_settings
from conversation import collect_turn_tool_calls, get_relevant_context, new_thread_id
from plan_helpers import build_plan_request, format_plan_markdown
from schemas import StudyPlan

st.set_page_config(
    page_title="Student Helper Agent",
    page_icon="🎓",
    layout="centered",
)

SUGGESTIONS = {
    "When is the LangChain class?": "When is the LangChain class?",
    "What is RAG?": "What is RAG?",
    "How many hours do I need for 5 topics?": "How many hours do I need for 5 topics?",
    "Estimate study hours for -3 topics": "Estimate study hours for -3 topics.",
}


def apply_streamlit_secrets() -> None:
    """Bridge Streamlit Cloud secrets into environment variables.

    Local runs keep using ``.env``; deployment uses the Secrets editor. Real
    environment variables win, so a developer can override either source.
    """
    for name in ("OPENAI_API_KEY", "MODEL_NAME"):
        if os.getenv(name):
            continue
        try:
            value = st.secrets.get(name)
        except Exception:  # no secrets configured for this run
            continue
        if value:
            os.environ[name] = str(value)


@st.cache_resource(show_spinner=False)
def load_agents(model_name: str):
    """Build one shared chat agent and plan agent per model configuration."""
    checkpointer = build_checkpointer()
    chat_agent = build_chat_agent(checkpointer=checkpointer, model_name=model_name)
    plan_agent = build_study_plan_agent(model_name=model_name)
    return chat_agent, plan_agent


def reset_chat() -> None:
    """Start a fresh conversation with its own memory thread."""
    st.session_state.thread_id = new_thread_id()
    st.session_state.messages = []
    st.session_state.plan = None


def message_count(agent, config: dict) -> int:
    """Return how many messages the thread holds before the next turn."""
    try:
        state = agent.get_state(config)
        return len((getattr(state, "values", None) or {}).get("messages", []))
    except Exception:
        return 0


def generate_plan(chat_agent, plan_agent, config: dict, subject: str, days: int, hours: float, constraints: str) -> StudyPlan:
    """Run the structured plan agent and return a validated StudyPlan."""
    context = get_relevant_context(chat_agent, config)
    request = build_plan_request(subject, days, hours, constraints, context)
    result = plan_agent.invoke(
        {"messages": [{"role": "user", "content": request}]},
        config=make_thread_config(f"plan-{uuid.uuid4().hex[:8]}"),
    )

    plan = result.get("structured_response")
    if isinstance(plan, dict):
        plan = StudyPlan.model_validate(plan)
    if not isinstance(plan, StudyPlan):
        raise ValueError("The model did not return a structured StudyPlan.")
    return StudyPlan.model_validate(plan.model_dump())


def chat_error_text(exc: Exception) -> str:
    """Friendly provider-error text that never shows a traceback."""
    return (
        "Sorry, I couldn't reach the model right now.\n\n"
        f"Details: {exc}\n\n"
        "Check the API key, `MODEL_NAME`, and model access in your secrets."
    )


def plan_filename(subject: str) -> str:
    """Build a safe download filename from the plan subject."""
    slug = "".join(char if char.isalnum() else "-" for char in subject.lower()).strip("-")
    return f"study-plan-{slug or 'plan'}.json"


def render_plan(plan: StudyPlan) -> None:
    """Draw the structured plan, its JSON, and a download button."""
    with st.container(border=True):
        st.subheader("Your study plan")
        st.markdown(format_plan_markdown(plan))
        st.download_button(
            "Download plan (JSON)",
            data=json.dumps(plan.model_dump(), indent=2),
            file_name=plan_filename(plan.subject),
            mime="application/json",
            icon=":material/download:",
        )
        with st.expander("Structured JSON"):
            st.json(plan.model_dump())


def render_message(message: dict) -> None:
    """Draw one stored chat message and the tools it used."""
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if tools := message.get("tools"):
            st.caption("Tools used: " + ", ".join(f"`{name}`" for name in tools))


apply_streamlit_secrets()

try:
    settings = get_settings()
except ValueError as exc:
    st.error(str(exc), title="Configuration needed")
    st.info(
        "Locally, copy `.env.example` to `.env` and set the key. "
        "On Streamlit Community Cloud, add `OPENAI_API_KEY` and `MODEL_NAME` "
        "under app settings → Secrets."
    )
    st.stop()

st.session_state.setdefault("thread_id", new_thread_id())
st.session_state.setdefault("messages", [])
st.session_state.setdefault("plan", None)

chat_agent, plan_agent = load_agents(settings.model_name)
chat_config = make_thread_config(st.session_state.thread_id)

with st.sidebar:
    st.header("Session")
    st.caption(f"Model: `{settings.model_name}`")
    st.button(
        "New conversation",
        icon=":material/refresh:",
        width="stretch",
        on_click=reset_chat,
        key="new_conversation",
    )
    st.caption("Memory is temporary: it lives in this browser session and is lost on reset or restart.")

    st.divider()
    st.subheader("Study plan")
    with st.form("plan_form", border=False):
        plan_subject = st.text_input("Subject or course", placeholder="LangChain", key="plan_subject")
        plan_days = st.number_input(
            "Days", min_value=1, max_value=30, value=5, step=1, key="plan_days"
        )
        plan_hours = st.number_input(
            "Hours per day", min_value=0.5, max_value=12.0, value=2.0, step=0.5, key="plan_hours"
        )
        plan_constraints = st.text_input(
            "Constraints (optional)", placeholder="Focus on tools and memory", key="plan_constraints"
        )
        submitted = st.form_submit_button(
            "Create plan", icon=":material/event_note:", width="stretch"
        )

    if submitted:
        if not plan_subject.strip():
            st.error("Enter a subject or course to create a plan.")
        else:
            with st.spinner("Building your plan…"):
                try:
                    study_plan = generate_plan(
                        chat_agent,
                        plan_agent,
                        chat_config,
                        plan_subject.strip(),
                        int(plan_days),
                        float(plan_hours),
                        plan_constraints.strip(),
                    )
                except Exception as exc:
                    st.error(f"Couldn't create the plan: {exc}")
                else:
                    st.session_state.plan = study_plan.model_dump()
                    st.success("Plan ready.")

    st.divider()
    st.caption("Sample data only: schedules and glossary terms come from `tools.py`.")

st.title("Student Helper Agent")
st.caption(
    "Ask about class times, AI terms, or study hours. "
    "Use the sidebar to build a structured study plan."
)

if st.session_state.plan is not None:
    try:
        render_plan(StudyPlan.model_validate(st.session_state.plan))
    except Exception as exc:
        st.error(f"The saved plan is no longer valid: {exc}")

for stored_message in st.session_state.messages:
    render_message(stored_message)

suggestion_slot = None
if not st.session_state.messages:
    suggestion_slot = st.empty()
    choice = suggestion_slot.pills(
        "Try asking",
        list(SUGGESTIONS),
        label_visibility="collapsed",
    )
else:
    choice = None

prompt = st.chat_input("Ask about schedules, AI terms, study hours, or your name", key="chat")

if choice:
    prompt = SUGGESTIONS[choice]

if prompt:
    if suggestion_slot is not None:
        suggestion_slot.empty()

    user_message = {"id": uuid.uuid4().hex, "role": "user", "content": prompt}
    st.session_state.messages.append(user_message)
    render_message(user_message)

    start_index = message_count(chat_agent, chat_config)
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                result = chat_agent.invoke(
                    {"messages": [{"role": "user", "content": prompt}]},
                    config=chat_config,
                )
            except Exception as exc:
                answer = chat_error_text(exc)
                tools: list[str] = []
            else:
                answer = extract_text_response(result)
                tools = list(
                    dict.fromkeys(
                        collect_turn_tool_calls(result.get("messages", []), start_index)
                    )
                )

        st.markdown(answer)
        if tools:
            st.caption("Tools used: " + ", ".join(f"`{name}`" for name in tools))

    st.session_state.messages.append(
        {
            "id": uuid.uuid4().hex,
            "role": "assistant",
            "content": answer,
            "tools": tools,
        }
    )
